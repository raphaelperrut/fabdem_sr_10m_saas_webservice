"""FastAPI route declarations."""

from __future__ import annotations

import logging
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, UploadFile, status
from fastapi.responses import StreamingResponse

from dtm_sr.application import (
    CreateRasterJob,
    CreateRasterJobCommand,
    DownloadArtifact,
    DownloadArtifactQuery,
    GetJob,
    GetJobQuery,
    ListArtifacts,
    ListArtifactsQuery,
)
from dtm_sr.interfaces.api.auth import AuthenticatedUser, get_current_user
from dtm_sr.interfaces.api.dependencies import AppContainer, get_container, get_settings
from dtm_sr.interfaces.api.schemas import (
    ApiErrorResponse,
    HealthResponse,
    JobArtifactsResponse,
    JobCreateResponse,
    JobStatusResponse,
)
from dtm_sr.interfaces.api.settings import AppSettings

router = APIRouter()
health_router = APIRouter(tags=["health"])
jobs_router = APIRouter(tags=["jobs"])
_LOGGER = logging.getLogger(__name__)


@health_router.get("/health", response_model=HealthResponse)
def healthcheck(settings: Annotated[AppSettings, Depends(get_settings)]) -> HealthResponse:
    """Return liveness information without provider, storage or model IO."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
    )


@jobs_router.post(
    "/jobs",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        422: {
            "model": ApiErrorResponse,
            "description": "Input raster or request failed validation.",
        }
    },
)
def create_job(
    file: Annotated[UploadFile, File(description="FABDEM GeoTIFF/COG input raster.")],
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    x_correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> JobCreateResponse:
    """Validate an uploaded raster and create a queued processing job."""
    suffix = Path(file.filename or "input.tif").suffix or ".tif"
    with tempfile.TemporaryDirectory() as temporary_dir:
        temporary_path = Path(temporary_dir) / f"upload{suffix}"
        with temporary_path.open("wb") as temporary_file:
            while chunk := file.file.read(1024 * 1024):
                temporary_file.write(chunk)

        use_case = CreateRasterJob(
            container.job_repository,
            container.artifact_storage,
            container.input_validator,
            container.job_queue,
            container.quota_service,
        )
        result = use_case.execute(
            CreateRasterJobCommand(
                input_path=temporary_path,
                original_filename=file.filename or "input.tif",
                content_type=file.content_type or "application/octet-stream",
                correlation_id=x_correlation_id,
                owner_id=current_user.owner_id,
            )
        )
    return JobCreateResponse.from_dto(result, api_prefix=container.settings.api_prefix)


@jobs_router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    responses={
        404: {"model": ApiErrorResponse, "description": "Job was not found."},
        422: {"model": ApiErrorResponse, "description": "Request validation failed."},
    },
)
def get_job(
    job_id: str,
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> JobStatusResponse:
    """Return status and coarse progress for a job."""
    result = GetJob(container.job_repository).execute(
        GetJobQuery(job_id=job_id, owner_id=current_user.owner_id)
    )
    return JobStatusResponse.from_dto(result, api_prefix=container.settings.api_prefix)


@jobs_router.get(
    "/jobs/{job_id}/artifacts",
    response_model=JobArtifactsResponse,
    responses={
        404: {"model": ApiErrorResponse, "description": "Job was not found."},
        422: {"model": ApiErrorResponse, "description": "Request validation failed."},
    },
)
def list_job_artifacts(
    job_id: str,
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> JobArtifactsResponse:
    """List artifact metadata already registered for a job."""
    artifacts = ListArtifacts(container.job_repository).execute(
        ListArtifactsQuery(job_id=job_id, owner_id=current_user.owner_id)
    )
    return JobArtifactsResponse.from_dtos(
        job_id,
        artifacts,
        api_prefix=container.settings.api_prefix,
    )


@jobs_router.get(
    "/jobs/{job_id}/artifacts/{artifact_id}/download",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Artifact binary stream.",
            "content": {"application/octet-stream": {}},
        },
        404: {"model": ApiErrorResponse, "description": "Job or artifact was not found."},
        422: {"model": ApiErrorResponse, "description": "Request validation failed."},
    },
)
def download_job_artifact(
    job_id: str,
    artifact_id: str,
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    x_correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> StreamingResponse:
    """Stream an authorized artifact by public ids without exposing storage paths."""
    result = DownloadArtifact(
        container.job_repository,
        container.artifact_storage,
    ).execute(
        DownloadArtifactQuery(
            job_id=job_id,
            artifact_id=artifact_id,
            owner_id=current_user.owner_id,
        )
    )
    _log_artifact_download(
        job_id,
        artifact_id,
        result.artifact.size_bytes,
        current_user.owner_id,
        x_correlation_id,
    )
    return StreamingResponse(
        BytesIO(result.content),
        media_type=result.artifact.content_type,
        headers={
            "Content-Disposition": _content_disposition(result.artifact.filename),
            "X-Artifact-Id": result.artifact.artifact_id,
            "X-Checksum-SHA256": result.artifact.checksum_sha256,
        },
    )


def _content_disposition(filename: str) -> str:
    display_name = Path(filename).name.strip() or "artifact.bin"
    safe_name = display_name.replace("\\", "_").replace('"', "_")
    return f'attachment; filename="{safe_name}"'


def _log_artifact_download(
    job_id: str,
    artifact_id: str,
    size_bytes: int,
    owner_id: str,
    correlation_id: str | None,
) -> None:
    _LOGGER.info(
        "artifact_downloaded",
        extra={
            "event": "artifact_downloaded",
            "job_id": job_id,
            "artifact_id": artifact_id,
            "owner_id": owner_id,
            "size_bytes": size_bytes,
            "correlation_id": correlation_id or job_id,
        },
    )


router.include_router(health_router)
router.include_router(jobs_router)
