"""Tests for secure artifact download endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.application.validation import InputValidationReport
from dtm_sr.domain import Job, JobId
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app

AUTH_HEADERS = {"Authorization": "Bearer test-token-a"}


class AcceptingInputValidator:
    """Test validator required by the container but unused by download endpoints."""

    def validate(self, path: Path) -> InputValidationReport:
        return InputValidationReport(path=path, inspection=None)


def build_test_client(
    tmp_path: Path,
) -> tuple[TestClient, InMemoryJobRepository, LocalArtifactStorage]:
    """Build a test client with explicit repository and storage adapters."""
    settings = AppSettings(
        app_env="test",
        local_storage_root=tmp_path / "artifacts",
        internal_auth_tokens="test-token-a:user-a,test-token-b:user-b",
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


def register_artifact(
    repository: InMemoryJobRepository,
    storage: LocalArtifactStorage,
    *,
    job_id: str,
    content: bytes = b"artifact payload",
) -> str:
    """Create a job and register one artifact for download tests."""
    domain_job_id = JobId(job_id)
    repository.save(Job.create(domain_job_id), owner_id="user-a")
    metadata = storage.save_bytes(
        job_id=job_id,
        artifact_type="qa_report",
        filename="qa_report.json",
        content=content,
        content_type="application/json",
    )
    repository.add_artifact(domain_job_id, metadata)
    return metadata.artifact_id


def test_download_existing_artifact_ok(tmp_path: Path) -> None:
    client, repository, storage = build_test_client(tmp_path)
    content = b'{"ok": true}'
    artifact_id = register_artifact(
        repository,
        storage,
        job_id="job_download_ok",
        content=content,
    )

    response = client.get(
        f"/api/v1/jobs/job_download_ok/artifacts/{artifact_id}/download",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["x-artifact-id"] == artifact_id
    assert response.headers["content-disposition"] == 'attachment; filename="qa_report.json"'


def test_download_missing_artifact_404(tmp_path: Path) -> None:
    client, repository, _storage = build_test_client(tmp_path)
    repository.save(Job.create(JobId("job_without_artifact")), owner_id="user-a")

    response = client.get(
        "/api/v1/jobs/job_without_artifact/artifacts/art_missing/download",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "ARTIFACT_NOT_FOUND",
            "message": "Artifact was not found.",
            "details": {"job_id": "job_without_artifact", "artifact_id": "art_missing"},
            "retryable": False,
        }
    }


def test_download_does_not_expose_internal_path(tmp_path: Path) -> None:
    client, repository, storage = build_test_client(tmp_path)
    artifact_id = register_artifact(repository, storage, job_id="job_no_path_leak")

    response = client.get(
        f"/api/v1/jobs/job_no_path_leak/artifacts/{artifact_id}/download",
        headers=AUTH_HEADERS,
    )

    headers = "\n".join(f"{key}: {value}" for key, value in response.headers.items())
    assert response.status_code == 200
    assert "local://" not in headers
    assert str(tmp_path) not in headers
    assert "payload" not in headers


def test_download_artifact_from_another_job_returns_404(tmp_path: Path) -> None:
    client, repository, storage = build_test_client(tmp_path)
    artifact_id = register_artifact(repository, storage, job_id="job_owner")
    repository.save(Job.create(JobId("job_other")), owner_id="user-a")

    response = client.get(
        f"/api/v1/jobs/job_other/artifacts/{artifact_id}/download",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ARTIFACT_NOT_FOUND"
