"""Dependency composition for the FastAPI interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request

from dtm_sr.application.ports import (
    ArtifactStorage,
    JobQueue,
    JobRepository,
    SatelliteImageryProvider,
)
from dtm_sr.application.quotas import QuotaPolicy, QuotaService
from dtm_sr.application.validation import (
    FabdemInputValidator,
    InputRasterValidator,
    InputValidationPolicy,
)
from dtm_sr.infrastructure.providers import (
    FakeSentinelProvider,
    StacSentinelProvider,
    StacSentinelProviderConfig,
)
from dtm_sr.infrastructure.queue import InMemoryJobQueue
from dtm_sr.infrastructure.raster import RasterioRasterInspector
from dtm_sr.infrastructure.repositories import InMemoryJobRepository, PostgresJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api.settings import AppSettings


@dataclass(frozen=True, slots=True)
class AppContainer:
    """Composition root dependencies used by interface handlers."""

    settings: AppSettings
    job_repository: JobRepository
    artifact_storage: ArtifactStorage
    input_validator: InputRasterValidator
    satellite_provider: SatelliteImageryProvider = field(default_factory=FakeSentinelProvider)
    job_queue: JobQueue = field(default_factory=InMemoryJobQueue)
    quota_service: QuotaService | None = None


def build_container(settings: AppSettings | None = None) -> AppContainer:
    """Build the default adapter graph for local/API execution."""
    resolved_settings = settings or AppSettings()
    validation_policy = InputValidationPolicy(
        max_file_size_bytes=resolved_settings.max_file_size_bytes,
        max_area_square_units=resolved_settings.max_job_area_square_units,
        expected_resolution=resolved_settings.expected_fabdem_resolution,
        resolution_tolerance=resolved_settings.resolution_tolerance,
        max_nodata_ratio=resolved_settings.max_nodata_ratio,
    )
    job_repository = _build_job_repository(resolved_settings)
    return AppContainer(
        settings=resolved_settings,
        job_repository=job_repository,
        artifact_storage=LocalArtifactStorage(resolved_settings.local_storage_root),
        input_validator=FabdemInputValidator(
            RasterioRasterInspector(),
            validation_policy,
        ),
        satellite_provider=_build_satellite_provider(resolved_settings),
        job_queue=InMemoryJobQueue(),
        quota_service=QuotaService(
            job_repository,
            QuotaPolicy(
                max_upload_size_bytes=resolved_settings.quota_max_upload_size_bytes,
                max_area_square_units=resolved_settings.quota_max_area_square_units,
                max_concurrent_jobs_per_owner=(
                    resolved_settings.quota_max_concurrent_jobs_per_owner
                ),
                max_jobs_per_period_per_owner=(
                    resolved_settings.quota_max_jobs_per_period_per_owner
                ),
                period_seconds=resolved_settings.quota_period_seconds,
            ),
        ),
    )


def _build_job_repository(settings: AppSettings) -> JobRepository:
    """Build the configured job repository adapter."""
    backend = settings.job_repository_backend.strip().lower()
    if backend == "postgres":
        return PostgresJobRepository(settings.database_url)
    if backend == "memory":
        return InMemoryJobRepository()
    return InMemoryJobRepository()


def _build_satellite_provider(settings: AppSettings) -> SatelliteImageryProvider:
    """Build imagery provider without enabling real external calls by default."""
    if not settings.enable_real_sentinel_provider:
        return FakeSentinelProvider.success()

    provider_name = settings.sentinel_provider.strip().lower()
    if provider_name == "stac":
        return StacSentinelProvider(
            StacSentinelProviderConfig(
                api_url=settings.stac_api_url,
                collection_id=settings.stac_collection_id,
                auth_token=settings.stac_auth_token,
                provider_name=settings.stac_provider_name,
                max_items=settings.stac_max_items,
                timeout_seconds=settings.stac_timeout_seconds,
                retry_max_attempts=settings.stac_retry_max_attempts,
                retry_initial_delay_seconds=settings.stac_retry_initial_delay_seconds,
                retry_max_delay_seconds=settings.stac_retry_max_delay_seconds,
            )
        )

    return FakeSentinelProvider.success()


def get_container(request: Request) -> AppContainer:
    """Return the app container attached by the app factory."""
    container = getattr(request.app.state, "container", None)
    if not isinstance(container, AppContainer):  # pragma: no cover - defensive boot guard
        raise RuntimeError("Application container was not configured.")
    return container


def get_settings(container: Annotated[AppContainer, Depends(get_container)]) -> AppSettings:
    """Return runtime settings without touching the domain layer."""
    return container.settings
