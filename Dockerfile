FROM python:3.11-slim

# Install system libraries needed by scientific Python stack / OpenCV
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxrender1 \
        libxext6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /service

ENV PIP_CACHE_DIR=/root/.cache/pip

COPY requirements.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --cache-dir=/root/.cache/pip -r /tmp/requirements.txt

COPY . /service/ml

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/service:/service/ml

CMD ["uvicorn", "ml.server:app", "--host", "0.0.0.0", "--port", "8080"]
