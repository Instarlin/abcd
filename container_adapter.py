import asyncio
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx

from . import run_inference
from . import minio_utils

logger = logging.getLogger(__name__)

DEFAULT_PROFILE = os.getenv("ML_DEFAULT_PROFILE", "fast_debug")
DEFAULT_THRESHOLD = float(os.getenv("ML_DECISION_THRESHOLD", "0.55"))


@dataclass
class InferenceRequest:
    job_uuid: str
    input_object: str
    output_object: Optional[str] = None
    profile: str = DEFAULT_PROFILE
    threshold: float = DEFAULT_THRESHOLD


@dataclass
class InferenceResponse:
    job_uuid: str
    output_object: str
    file_size: int
    duration_seconds: float


class InferenceService:
    def __init__(self, output_dir: str = "jobs/results") -> None:
        self.output_dir = output_dir.rstrip("/")
        self.backend_url = os.getenv("BACKEND_URL", "http://backend:8000")
        self.backend_token = os.getenv("ML_SERVICE_TOKEN")

    async def run(self, request: InferenceRequest) -> InferenceResponse:
        logger.info(
            "Starting inference job %s | profile=%s threshold=%s",
            request.job_uuid,
            request.profile,
            request.threshold,
        )

        result = await asyncio.to_thread(self._run_sync, request)

        logger.info(
            "Inference job %s completed | object=%s | size=%s bytes | duration=%.2fs",
            result.job_uuid,
            result.output_object,
            result.file_size,
            result.duration_seconds,
        )

        await self._notify_backend(result)
        return result

    def _run_sync(self, request: InferenceRequest) -> InferenceResponse:
        start = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix="ml_service_") as tmpdir:
            local_input = os.path.join(tmpdir, Path(request.input_object).name or "input")
            logger.info("Job %s: downloading input %s", request.job_uuid, request.input_object)
            minio_utils.download_object(request.input_object, local_input)

            logger.info("Job %s: running model", request.job_uuid)
            xlsx_bytes = run_inference.run_inference_from_path(
                input_path=local_input,
                profile=request.profile,
                thr=request.threshold,
            )

            if not xlsx_bytes:
                raise RuntimeError("Inference produced empty output")

            object_name = request.output_object or self._default_output_path(request.job_uuid)
            stored_object = minio_utils.upload_bytes(
                data=xlsx_bytes,
                file_name=os.path.basename(object_name) or f"{request.job_uuid}.xlsx",
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                object_name=object_name,
            )

        duration = time.perf_counter() - start
        return InferenceResponse(
            job_uuid=request.job_uuid,
            output_object=stored_object,
            file_size=len(xlsx_bytes),
            duration_seconds=duration,
        )

    def _default_output_path(self, job_uuid: str) -> str:
        return f"{self.output_dir}/{job_uuid}/result.xlsx"

    async def _notify_backend(self, result: InferenceResponse) -> None:
        payload = {
            "status": "succeeded",
            "output_object": result.output_object,
            "file_size": result.file_size,
            "file_name": os.path.basename(result.output_object),
        }

        headers = {}
        if self.backend_token:
            headers["Authorization"] = f"Bearer {self.backend_token}"

        url = f"{self.backend_url}/internal/jobs/{result.job_uuid}/completion"

        async with httpx.AsyncClient(timeout=30) as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                logger.info("Job %s: backend notified successfully", result.job_uuid)
            except httpx.HTTPError as exc:
                logger.exception("Job %s: backend notification failed", result.job_uuid)
