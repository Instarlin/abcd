import io
import os
from pathlib import Path
from typing import Optional

from minio import Minio

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "californiagold")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() in {"1", "true", "yes"}


def get_client() -> Minio:
    return Minio(
        MINIO_ENDPOINT,
        access_key=MINIO_ACCESS_KEY,
        secret_key=MINIO_SECRET_KEY,
        secure=MINIO_SECURE,
    )


def ensure_bucket(client: Minio, bucket_name: str = MINIO_BUCKET) -> None:
    if not client.bucket_exists(bucket_name):
        client.make_bucket(bucket_name)


def download_object(object_name: str, destination_path: str) -> None:
    client = get_client()
    dest_dir = Path(destination_path).parent
    if dest_dir:
        dest_dir.mkdir(parents=True, exist_ok=True)
    client.fget_object(MINIO_BUCKET, object_name, destination_path)


def upload_bytes(
    data: bytes,
    file_name: str,
    content_type: Optional[str] = None,
    object_name: Optional[str] = None,
) -> str:
    client = get_client()
    ensure_bucket(client)

    object_key = object_name or _default_object_name(file_name)
    length = len(data)
    stream = io.BytesIO(data)
    client.put_object(
        MINIO_BUCKET,
        object_key,
        stream,
        length,
        content_type=content_type or "application/octet-stream",
    )
    return object_key


def _default_object_name(file_name: str) -> str:
    return f"jobs/results/{file_name}"
