import logging
import os
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .container_adapter import DEFAULT_PROFILE, DEFAULT_THRESHOLD, InferenceRequest, InferenceResponse, InferenceService

logger = logging.getLogger("ml.server")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="ML Inference Service", version="0.1.0")
service = InferenceService()


class InferencePayload(BaseModel):
    job_uuid: str = Field(..., description="Job UUID")
    input_object: str = Field(..., description="MinIO object containing input data")
    output_object: Optional[str] = Field(None, description="Desired output object path in MinIO")
    profile: str = Field(DEFAULT_PROFILE, description="Inference profile")
    threshold: float = Field(DEFAULT_THRESHOLD, description="Decision threshold")


class InferenceResult(BaseModel):
    job_uuid: str
    output_object: str
    file_size: int
    duration_seconds: float

    @classmethod
    def from_dataclass(cls, result: InferenceResponse) -> "InferenceResult":
        return cls(
            job_uuid=result.job_uuid,
            output_object=result.output_object,
            file_size=result.file_size,
            duration_seconds=result.duration_seconds,
        )


@app.post("/infer", response_model=InferenceResult)
async def infer(payload: InferencePayload) -> InferenceResult:
    try:
        request = InferenceRequest(
            job_uuid=payload.job_uuid,
            input_object=payload.input_object,
            output_object=payload.output_object,
            profile=payload.profile,
            threshold=payload.threshold,
        )
        result = await service.run(request)
        return InferenceResult.from_dataclass(result)
    except Exception as exc:  # pragma: no cover - runtime errors are logged and surfaced
        logger.exception("Inference failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/health", response_model=dict)
async def health() -> dict:
    return {"status": "ok"}
