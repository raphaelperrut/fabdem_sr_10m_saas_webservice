"""Tests for per-owner quotas enforced before expensive processing."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dtm_sr.application import (
    ApplicationError,
    ApplicationErrorCode,
    CreateRasterJob,
    CreateRasterJobCommand,
    QuotaLimitCode,
    QuotaPolicy,
    QuotaService,
)
from dtm_sr.application.ports import RasterBandStatistics, RasterInspection
from dtm_sr.application.validation import InputValidationReport
from dtm_sr.domain import Job, JobId, NodataPolicy, ProcessingStep, RasterSpec
from dtm_sr.infrastructure.queue import InMemoryJobQueue
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app


class InspectingInputValidator:
    """Test validator that returns a deterministic accepted raster inspection."""

    def __init__(self, area_square_units: float = 900.0) -> None:
        self._area_square_units = area_square_units

    def validate(self, path: Path) -> InputValidationReport:
        return InputValidationReport(
            path=path,
            inspection=_inspection(area_square_units=self._area_square_units),
        )


def test_quota_area_exceeded(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    queue = InMemoryJobQueue()
    use_case = _use_case(
        tmp_path,
        repository,
        queue,
        validator=InspectingInputValidator(area_square_units=10_000.0),
        policy=QuotaPolicy(max_area_square_units=100.0),
    )

    with pytest.raises(ApplicationError) as exc_info:
        use_case.execute(_command(tmp_path, owner_id="user-a"))

    assert exc_info.value.code is ApplicationErrorCode.QUOTA_EXCEEDED
    assert exc_info.value.as_dict()["details"]["limit"] == QuotaLimitCode.AREA_SQUARE_UNITS.value
    assert exc_info.value.as_dict()["details"]["maximum"] == 100.0


def test_quota_concurrent_jobs_exceeded(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    active_job = Job.create(JobId("job_existing_active"))
    active_job.mark_validating()
    active_job.enqueue()
    active_job.start(ProcessingStep.ACQUIRING_SENTINEL)
    repository.save(active_job, owner_id="user-a")
    queue = InMemoryJobQueue()
    use_case = _use_case(
        tmp_path,
        repository,
        queue,
        validator=InspectingInputValidator(),
        policy=QuotaPolicy(max_concurrent_jobs_per_owner=1),
    )

    with pytest.raises(ApplicationError) as exc_info:
        use_case.execute(_command(tmp_path, owner_id="user-a"))

    assert exc_info.value.code is ApplicationErrorCode.QUOTA_EXCEEDED
    assert exc_info.value.as_dict()["details"]["limit"] == QuotaLimitCode.CONCURRENT_JOBS.value
    assert exc_info.value.as_dict()["details"]["actual"] == 1


def test_quota_allows_multiple_jobs_to_wait_in_serial_queue(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    queued_job = Job.create(JobId("job_already_queued"))
    queued_job.mark_validating()
    queued_job.enqueue()
    repository.save(queued_job, owner_id="user-a")
    queue = InMemoryJobQueue()
    use_case = _use_case(
        tmp_path,
        repository,
        queue,
        validator=InspectingInputValidator(),
        policy=QuotaPolicy(max_concurrent_jobs_per_owner=1),
    )

    created = use_case.execute(_command(tmp_path, owner_id="user-a"))

    assert created.job.status.value == "queued"


def test_quota_does_not_enqueue_job(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    queue = InMemoryJobQueue()
    use_case = _use_case(
        tmp_path,
        repository,
        queue,
        validator=InspectingInputValidator(area_square_units=10_000.0),
        policy=QuotaPolicy(max_area_square_units=100.0),
    )

    with pytest.raises(ApplicationError):
        use_case.execute(_command(tmp_path, owner_id="user-a"))

    assert queue.messages() == ()
    assert repository.list_by_owner("user-a") == ()


def test_quota_jobs_per_period_exceeded(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    existing = Job.create(JobId("job_existing_period"))
    existing.cancel()
    repository.save(existing, owner_id="user-a")
    queue = InMemoryJobQueue()
    use_case = _use_case(
        tmp_path,
        repository,
        queue,
        validator=InspectingInputValidator(),
        policy=QuotaPolicy(max_jobs_per_period_per_owner=1),
    )

    with pytest.raises(ApplicationError) as exc_info:
        use_case.execute(_command(tmp_path, owner_id="user-a"))

    assert exc_info.value.code is ApplicationErrorCode.QUOTA_EXCEEDED
    assert exc_info.value.as_dict()["details"]["limit"] == QuotaLimitCode.JOBS_PER_PERIOD.value
    assert queue.messages() == ()


def test_quota_response_returns_429_and_actionable_limit(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    queue = InMemoryJobQueue()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    container = AppContainer(
        settings=AppSettings(
            app_env="test",
            local_storage_root=tmp_path / "artifacts",
            internal_auth_tokens="quota-token:user-a",
        ),
        job_repository=repository,
        artifact_storage=storage,
        input_validator=InspectingInputValidator(area_square_units=10_000.0),
        job_queue=queue,
        quota_service=QuotaService(
            repository,
            QuotaPolicy(max_area_square_units=100.0),
        ),
    )
    client = TestClient(create_app(container=container))

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("input.tif", b"fake-geotiff", "image/tiff")},
        headers={"Authorization": "Bearer quota-token"},
    )

    assert response.status_code == 429
    payload = response.json()
    assert payload["error"]["code"] == ApplicationErrorCode.QUOTA_EXCEEDED.value
    assert payload["error"]["details"]["limit"] == QuotaLimitCode.AREA_SQUARE_UNITS.value
    assert queue.messages() == ()


def _use_case(
    tmp_path: Path,
    repository: InMemoryJobRepository,
    queue: InMemoryJobQueue,
    *,
    validator: InspectingInputValidator,
    policy: QuotaPolicy,
) -> CreateRasterJob:
    return CreateRasterJob(
        repository,
        LocalArtifactStorage(tmp_path / "artifacts"),
        validator,
        queue,
        QuotaService(repository, policy),
    )


def _command(tmp_path: Path, *, owner_id: str) -> CreateRasterJobCommand:
    input_path = tmp_path / "input.tif"
    input_path.write_bytes(b"fake-geotiff")
    return CreateRasterJobCommand(
        input_path=input_path,
        original_filename="input.tif",
        content_type="image/tiff",
        correlation_id="quota-test",
        owner_id=owner_id,
    )


def _inspection(area_square_units: float) -> RasterInspection:
    side = area_square_units**0.5
    spec = RasterSpec(
        crs="EPSG:31983",
        transform=(30.0, 0.0, 0.0, 0.0, -30.0, side),
        width=1,
        height=1,
        resolution=(30.0, 30.0),
        bounds=(0.0, 0.0, side, side),
        nodata_policy=NodataPolicy(nodata_value=-9999.0, nodata_ratio=0.0),
    )
    return RasterInspection(
        spec=spec,
        dtype="float32",
        band_count=1,
        statistics=RasterBandStatistics(
            band_index=1,
            min_value=0.0,
            max_value=1.0,
            mean_value=0.5,
            valid_pixel_count=1,
            nodata_pixel_count=0,
            total_pixel_count=1,
        ),
        driver="GTiff",
    )
