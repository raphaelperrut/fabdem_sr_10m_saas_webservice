"""FastAPI route declarations."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status

from dtm_sr.application import CreateRasterJob, CreateRasterJobCommand
from dtm_sr.interfaces.api.dependencies import AppContainer, get_container, get_settings
from dtm_sr.interfaces.api.schemas import ApiErrorResponse, HealthResponse, JobCreateResponse
from dtm_sr.interfaces.api.settings import AppSettings

router = APIRouter()
health_router = APIRouter(tags=["health"])
jobs_router = APIRouter(tags=["jobs"])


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
            "description": "Input raster failed validation.",
        }
    },
)
def create_job(
    file: Annotated[UploadFile, File(description="FABDEM GeoTIFF/COG input raster.")],
    container: Annotated[AppContainer, Depends(get_container)],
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
        )
        result = use_case.execute(
            CreateRasterJobCommand(
                input_path=temporary_path,
                original_filename=file.filename or "input.tif",
                content_type=file.content_type or "application/octet-stream",
            )
        )
    return JobCreateResponse.from_dto(result, api_prefix=container.settings.api_prefix)


router.include_router(health_router)
router.include_router(jobs_router)
