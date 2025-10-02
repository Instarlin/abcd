import asyncio
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import run_inference

from . import minio_utils

logger = logging.getLogger(__name__)


@dataclass
class InferenceRequest:
    job_uuid: str
    input_object: str
    output_object: Optional[str] = None
    profile: str = "balanced"
    threshold: float = 0.55


@dataclass
class InferenceResponse:
    job_uuid: str
    output_object: str
    file_size: int
    duration_seconds: float


class InferenceService:
    def __init__(self, output_dir: str = "jobs/results") -> None:
        self.output_dir = output_dir.rstrip("/")

    async def run(self, request: InferenceRequest) -> InferenceResponse:
        return await asyncio.to_thread(self._run_sync, request)

    def _run_sync(self, request: InferenceRequest) -> InferenceResponse:
        start = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix="ml_service_") as tmpdir:
            local_input = os.path.join(tmpdir, Path(request.input_object).name or "input")
            logger.info("Downloading %s to %s", request.input_object, local_input)
            minio_utils.download_object(request.input_object, local_input)

            logger.info("Running inference for %s", request.job_uuid)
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
        logger.info("Inference for %s completed in %.2fs", request.job_uuid, duration)

        return InferenceResponse(
            job_uuid=request.job_uuid,
            output_object=stored_object,
            file_size=len(xlsx_bytes),
            duration_seconds=duration,
        )

    def _default_output_path(self, job_uuid: str) -> str:
        return f"{self.output_dir}/{job_uuid}/result.xlsx"
