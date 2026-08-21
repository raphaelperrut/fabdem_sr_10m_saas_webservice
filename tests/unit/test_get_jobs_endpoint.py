"""Tests for GET job status and artifact contract endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.application.ports import ArtifactMetadata
from dtm_sr.application.validation import InputValidationReport
from dtm_sr.domain import Job, JobId, JobStatus, ProcessingStep
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app

AUTH_HEADERS = {"Authorization": "Bearer test-token-a"}


class AcceptingInputValidator:
    """Test validator required by the container but unused by GET endpoints."""

    def validate(self, path: Path) -> InputValidationReport:
        return InputValidationReport(path=path, inspection=None)


def build_test_client(tmp_path: Path) -> tuple[TestClient, InMemoryJobRepository]:
    settings = AppSettings(
        app_env="test",
        local_storage_root=tmp_path / "artifacts",
        internal_auth_tokens="test-token-a:user-a,test-token-b:user-b",
    )
    repository = InMemoryJobRepository()
    container = AppContainer(
        settings=settings,
        job_repository=repository,
        artifact_storage=LocalArtifactStorage(tmp_path / "artifacts"),
        input_validator=AcceptingInputValidator(),
    )
    return TestClient(create_app(container=container)), repository


def test_get_job_existing_returns_status(tmp_path: Path) -> None:
    client, repository = build_test_client(tmp_path)
    job = Job.create(JobId("job_status_existing"))
    job.mark_validating()
    job.enqueue()
    repository.save(job, owner_id="user-a")

    response = client.get("/api/v1/jobs/job_status_existing", headers=AUTH_HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert payload["schema_version"] == "job-status.v1"
    assert payload["job_id"] == "job_status_existing"
    assert payload["status"] == JobStatus.QUEUED.value
    assert payload["progress"] == {
        "current_step": ProcessingStep.WAITING_FOR_WORKER.value,
        "percent": 10,
        "completed_units": None,
        "total_units": None,
        "stage_percent": None,
        "eta_seconds": None,
        "estimated_completion_at": None,
        "message": None,
    }
    assert payload["links"] == {
        "self": "/api/v1/jobs/job_status_existing",
        "artifacts": "/api/v1/jobs/job_status_existing/artifacts",
    }


def test_get_job_missing_returns_404(tmp_path: Path) -> None:
    client, _repository = build_test_client(tmp_path)

    response = client.get("/api/v1/jobs/job_missing", headers=AUTH_HEADERS)

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"] == {
        "code": "JOB_NOT_FOUND",
        "message": "Job was not found.",
        "details": {"job_id": "job_missing"},
        "retryable": False,
    }


def test_cancel_job_endpoint_marks_queued_job_canceled(tmp_path: Path) -> None:
    client, repository = build_test_client(tmp_path)
    job = Job.create(JobId("job_cancel_me"))
    job.mark_validating()
    job.enqueue()
    repository.save(job, owner_id="user-a")

    response = client.post("/api/v1/jobs/job_cancel_me/cancel", headers=AUTH_HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"] == "job_cancel_me"
    assert payload["status"] == "canceled"
    assert payload["progress"]["percent"] == 10
    assert repository.get(JobId("job_cancel_me")).status is JobStatus.CANCELED


def test_create_job_persists_sentinel_search_options(tmp_path: Path) -> None:
    client, repository = build_test_client(tmp_path)

    response = client.post(
        "/api/v1/jobs",
        headers=AUTH_HEADERS,
        data={
            "sentinel_temporal_start": "2024-01-01",
            "sentinel_temporal_end": "2024-03-31",
            "sentinel_max_cloud_cover_percent": "45",
        },
        files={"file": ("fabdem.tif", b"fake-raster", "image/tiff")},
    )

    assert response.status_code == 202
    job_id = JobId(response.json()["job_id"])
    artifacts = repository.list_artifacts(job_id)
    input_artifact = next(
        artifact for artifact in artifacts if artifact.artifact_type == "input_raster"
    )
    assert input_artifact.metadata == {
        "dem": {
            "vertical_scale": 1.0,
            "zero_is_nodata": False,
            "output_precision_decimals": 2,
            "max_abs_residual_m": 50.0,
        },
        "sentinel": {
            "temporal_start": "2024-01-01",
            "temporal_end": "2024-03-31",
            "max_cloud_cover_percent": 45.0,
        },
    }


def test_get_artifacts_before_completion_returns_empty_list(tmp_path: Path) -> None:
    client, repository = build_test_client(tmp_path)
    repository.save(Job.create(JobId("job_no_artifacts")), owner_id="user-a")

    response = client.get("/api/v1/jobs/job_no_artifacts/artifacts", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json() == {
        "schema_version": "job-artifacts.v1",
        "job_id": "job_no_artifacts",
        "artifacts": [],
    }


def test_get_artifacts_returns_registered_public_metadata(tmp_path: Path) -> None:
    client, repository = build_test_client(tmp_path)
    job_id = JobId("job_with_public_artifacts")
    repository.save(Job.create(job_id), owner_id="user-a")
    repository.add_artifact(
        job_id,
        ArtifactMetadata(
            artifact_id="art_input",
            job_id=str(job_id),
            artifact_type="input_raster",
            filename="fabdem.tif",
            content_type="image/tiff",
            size_bytes=12,
            checksum_sha256="b" * 64,
            uri="local://job_with_public_artifacts/art_input",
        ),
    )

    response = client.get("/api/v1/jobs/job_with_public_artifacts/artifacts", headers=AUTH_HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert payload["schema_version"] == "job-artifacts.v1"
    assert payload["artifacts"] == [
        {
            "artifact_id": "art_input",
            "type": "input_raster",
            "filename": "fabdem.tif",
            "content_type": "image/tiff",
            "size_bytes": 12,
            "checksum_sha256": "b" * 64,
            "links": {
                "download": ("/api/v1/jobs/job_with_public_artifacts/artifacts/art_input/download")
            },
        }
    ]


def test_request_validation_error_uses_standard_envelope(tmp_path: Path) -> None:
    client, _repository = build_test_client(tmp_path)

    response = client.post("/api/v1/jobs", headers=AUTH_HEADERS)

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "INVALID_REQUEST"
    assert payload["error"]["retryable"] is False
    assert "errors" in payload["error"]["details"]
