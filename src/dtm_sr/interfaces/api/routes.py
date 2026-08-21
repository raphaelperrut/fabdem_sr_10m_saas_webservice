"""FastAPI route declarations."""

from __future__ import annotations

import logging
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile, status
from fastapi.responses import StreamingResponse

from dtm_sr.application import (
    CancelJob,
    CancelJobCommand,
    CreateRasterJob,
    CreateRasterJobCommand,
    DownloadArtifact,
    DownloadArtifactQuery,
    GetJob,
    GetJobQuery,
    ListArtifacts,
    ListArtifactsQuery,
    RetryJob,
    RetryJobCommand,
)
from dtm_sr.infrastructure.storage import TemporaryFileCleaner
from dtm_sr.interfaces.api.auth import AuthenticatedUser, get_current_user
from dtm_sr.interfaces.api.dependencies import AppContainer, get_container, get_settings
from dtm_sr.interfaces.api.schemas import (
    ApiErrorResponse,
    HealthResponse,
    JobArtifactsResponse,
    JobCreateResponse,
    JobStatusResponse,
    TemporaryCleanupResponse,
)
from dtm_sr.interfaces.api.settings import AppSettings
from dtm_sr.interfaces.api.upload_security import (
    UploadHardeningPolicy,
    hardened_upload_file,
)

router = APIRouter()
health_router = APIRouter(tags=["health"])
jobs_router = APIRouter(tags=["jobs"])
maintenance_router = APIRouter(tags=["maintenance"])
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
    reference_file: Annotated[
        UploadFile | None,
        File(description="Optional reference DEM/MDT GeoTIFF for scientific QA benchmark."),
    ] = None,
    sentinel_temporal_start: Annotated[
        date | None,
        Form(description="Optional Sentinel-2 search start date, YYYY-MM-DD."),
    ] = None,
    sentinel_temporal_end: Annotated[
        date | None,
        Form(description="Optional Sentinel-2 search end date, YYYY-MM-DD."),
    ] = None,
    sentinel_max_cloud_cover_percent: Annotated[
        float | None,
        Form(ge=0.0, le=100.0, description="Optional Sentinel-2 maximum cloud cover percent."),
    ] = None,
    dem_vertical_scale: Annotated[
        float,
        Form(
            gt=0.0,
            description="Positive scale applied to stored DEM elevations before processing.",
        ),
    ] = 1.0,
    dem_zero_is_nodata: Annotated[
        bool,
        Form(description="Treat stored DEM value zero as nodata before resampling."),
    ] = False,
    x_correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> JobCreateResponse:
    """Validate an uploaded raster and create a queued processing job."""
    upload_policy = UploadHardeningPolicy(
        max_size_bytes=container.settings.upload_max_size_bytes,
        temp_root=container.settings.upload_temp_root,
    )
    with hardened_upload_file(file, upload_policy) as upload:
        use_case = CreateRasterJob(
            container.job_repository,
            container.artifact_storage,
            container.input_validator,
            container.job_queue,
            container.quota_service,
        )
        if reference_file is None:
            result = use_case.execute(
                CreateRasterJobCommand(
                    input_path=upload.path,
                    original_filename=upload.original_filename,
                    content_type=upload.content_type,
                    correlation_id=x_correlation_id,
                    owner_id=current_user.owner_id,
                    sentinel_temporal_start=sentinel_temporal_start,
                    sentinel_temporal_end=sentinel_temporal_end,
                    sentinel_max_cloud_cover_percent=sentinel_max_cloud_cover_percent,
                    dem_vertical_scale=dem_vertical_scale,
                    dem_zero_is_nodata=dem_zero_is_nodata,
                )
            )
        else:
            with hardened_upload_file(reference_file, upload_policy) as reference_upload:
                result = use_case.execute(
                    CreateRasterJobCommand(
                        input_path=upload.path,
                        original_filename=upload.original_filename,
                        content_type=upload.content_type,
                        correlation_id=x_correlation_id,
                        owner_id=current_user.owner_id,
                        sentinel_temporal_start=sentinel_temporal_start,
                        sentinel_temporal_end=sentinel_temporal_end,
                        sentinel_max_cloud_cover_percent=sentinel_max_cloud_cover_percent,
                        dem_vertical_scale=dem_vertical_scale,
                        dem_zero_is_nodata=dem_zero_is_nodata,
                        reference_path=reference_upload.path,
                        reference_original_filename=reference_upload.original_filename,
                        reference_content_type=reference_upload.content_type,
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


@jobs_router.post(
    "/jobs/{job_id}/cancel",
    response_model=JobStatusResponse,
    responses={
        404: {"model": ApiErrorResponse, "description": "Job was not found."},
        422: {"model": ApiErrorResponse, "description": "Job cannot be canceled."},
    },
)
def cancel_job(
    job_id: str,
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> JobStatusResponse:
    """Cancel a queued/running job cooperatively."""
    result = CancelJob(container.job_repository).execute(
        CancelJobCommand(job_id=job_id, owner_id=current_user.owner_id)
    )
    return JobStatusResponse.from_dto(result, api_prefix=container.settings.api_prefix)


@jobs_router.post(
    "/jobs/{job_id}/retry",
    response_model=JobStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {"model": ApiErrorResponse, "description": "Job was not found."},
        422: {"model": ApiErrorResponse, "description": "Job cannot be retried."},
    },
)
def retry_job(
    job_id: str,
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    x_correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
    sentinel_max_cloud_cover_percent: float | None = None,
    recover_running: bool = False,
) -> JobStatusResponse:
    """Requeue a failed job whose failure was classified as retryable."""
    result = RetryJob(container.job_repository, container.job_queue).execute(
        RetryJobCommand(
            job_id=job_id,
            owner_id=current_user.owner_id,
            correlation_id=x_correlation_id,
            sentinel_max_cloud_cover_percent=sentinel_max_cloud_cover_percent,
            recover_running=recover_running,
        )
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


@maintenance_router.post(
    "/maintenance/temporary-files/cleanup",
    response_model=TemporaryCleanupResponse,
    responses={401: {"model": ApiErrorResponse, "description": "Authentication failed."}},
)
def cleanup_temporary_files(
    container: Annotated[AppContainer, Depends(get_container)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> TemporaryCleanupResponse:
    """Remove leftover local temporary files from explicitly configured temp roots."""
    result = TemporaryFileCleaner(container.settings.cleanup_roots).cleanup()
    _LOGGER.info(
        "temporary_files_cleanup_requested",
        extra={
            "event": "temporary_files_cleanup_requested",
            "owner_id": current_user.owner_id,
            "deleted_file_count": result.deleted_file_count,
            "deleted_dir_count": result.deleted_dir_count,
            "error_count": len(result.errors),
        },
    )
    return TemporaryCleanupResponse.from_result(result)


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
router.include_router(maintenance_router)
