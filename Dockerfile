# syntax=docker/dockerfile:1.7

ARG PYTHON_VERSION=3.11

FROM python:${PYTHON_VERSION}-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    GDAL_CONFIG=/usr/bin/gdal-config \
    LOCAL_STORAGE_ROOT=/var/lib/dtm_sr/artifacts \
    UPLOAD_TEMP_ROOT=/tmp/dtm_sr-uploads

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        gdal-bin \
        libgdal-dev \
        libgeos-dev \
        libproj-dev \
        proj-bin \
        proj-data \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 dtmsr \
    && useradd --system --uid 10001 --gid dtmsr --create-home --home-dir /home/dtmsr dtmsr

WORKDIR /app

FROM base AS python-deps

COPY pyproject.toml README.md ./
COPY docs/model_cards ./docs/model_cards
COPY src ./src

RUN python -m pip install --upgrade pip \
    && python -m pip install -e ".[api,geo,persistence]"

FROM python-deps AS runtime

RUN mkdir -p /var/lib/dtm_sr/artifacts /tmp/dtm_sr-uploads \
    && chown -R dtmsr:dtmsr /var/lib/dtm_sr /tmp/dtm_sr-uploads /app

USER dtmsr

FROM runtime AS api

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import json, urllib.request; data=json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)); raise SystemExit(0 if data.get('status') == 'ok' else 1)"

CMD ["python", "-m", "uvicorn", "dtm_sr.interfaces.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

FROM runtime AS worker

CMD ["python", "-m", "dtm_sr.interfaces.worker"]
