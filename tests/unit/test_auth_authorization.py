"""Tests for MVP authentication and per-job authorization."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.application.validation import InputValidationReport
from dtm_sr.domain import Job, JobId
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app

USER_A_HEADERS = {"Authorization": "Bearer token-user-a"}
USER_B_HEADERS = {"Authorization": "Bearer token-user-b"}
INVALID_HEADERS = {"Authorization": "Bearer invalid-token"}


class AcceptingInputValidator:
    """Test validator required by the container but unused by auth checks."""

    def validate(self, path: Path) -> InputValidationReport:
        return InputValidationReport(path=path, inspection=None)


def build_test_client(
    tmp_path: Path,
) -> tuple[TestClient, InMemoryJobRepository, LocalArtifactStorage]:
    """Build an authenticated test app with two isolated users."""
    settings = AppSettings(
        app_env="test",
        local_storage_root=tmp_path / "artifacts",
        internal_auth_tokens="token-user-a:user-a,token-user-b:user-b",
    )
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    container = AppContainer(
        settings=settings,
        job_repository=repository,
        artifact_storage=storage,
        input_validator=AcceptingInputValidator(),
    )
    return TestClient(create_app(container=container)), repository, storage


def test_cross_user_job_access_denied(tmp_path: Path) -> None:
    client, repository, _storage = build_test_client(tmp_path)
    repository.save(Job.create(JobId("job_user_a_only")), owner_id="user-a")

    response = client.get("/api/v1/jobs/job_user_a_only", headers=USER_B_HEADERS)

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "JOB_NOT_FOUND",
        "message": "Job was not found.",
        "details": {"job_id": "job_user_a_only"},
        "retryable": False,
    }


def test_missing_token_returns_401(tmp_path: Path) -> None:
    client, repository, _storage = build_test_client(tmp_path)
    repository.save(Job.create(JobId("job_auth_required")), owner_id="user-a")

    response = client.get("/api/v1/jobs/job_auth_required")

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "UNAUTHENTICATED",
        "message": "Authorization bearer token is required.",
        "details": {},
        "retryable": False,
    }


def test_invalid_token_returns_401(tmp_path: Path) -> None:
    client, repository, _storage = build_test_client(tmp_path)
    repository.save(Job.create(JobId("job_auth_invalid")), owner_id="user-a")

    response = client.get("/api/v1/jobs/job_auth_invalid", headers=INVALID_HEADERS)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert response.json()["error"]["message"] == "Authorization token is invalid."


def test_cross_user_artifact_download_denied(tmp_path: Path) -> None:
    client, repository, storage = build_test_client(tmp_path)
    job_id = JobId("job_user_a_artifact")
    repository.save(Job.create(job_id), owner_id="user-a")
    artifact = storage.save_bytes(
        job_id=str(job_id),
        artifact_type="qa_report",
        filename="qa_report.json",
        content=b"{}",
        content_type="application/json",
    )
    repository.add_artifact(job_id, artifact)

    response = client.get(
        f"/api/v1/jobs/{job_id}/artifacts/{artifact.artifact_id}/download",
        headers=USER_B_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"
