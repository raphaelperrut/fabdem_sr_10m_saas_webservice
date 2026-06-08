"""Tests for POST /api/v1/jobs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.application.validation import (
    InputValidationIssue,
    InputValidationIssueCode,
    InputValidationReport,
    InputValidationSeverity,
)
from dtm_sr.domain import JobId, JobStatus
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app

AUTH_HEADERS = {"Authorization": "Bearer test-token-a"}


class AcceptingInputValidator:
    """Test validator that accepts files and returns one warning."""

    def validate(self, path: Path) -> InputValidationReport:
        return InputValidationReport(
            path=path,
            inspection=None,
            warnings=(
                InputValidationIssue(
                    InputValidationIssueCode.UNEXPECTED_RESOLUTION,
                    InputValidationSeverity.WARNING,
                    "Resolution differs from the expected FABDEM resolution.",
                    {"resolution": (29.5, 29.5)},
                ),
            ),
        )


class RejectingInputValidator:
    """Test validator that rejects files as invalid rasters."""

    def validate(self, path: Path) -> InputValidationReport:
        return InputValidationReport(
            path=path,
            inspection=None,
            errors=(
                InputValidationIssue(
                    InputValidationIssueCode.INVALID_RASTER,
                    InputValidationSeverity.ERROR,
                    "Input raster is invalid.",
                    {"reason": "fixture"},
                ),
            ),
        )


def build_test_client(
    tmp_path: Path,
    validator: AcceptingInputValidator | RejectingInputValidator,
) -> tuple[TestClient, InMemoryJobRepository]:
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
        input_validator=validator,
    )
    return TestClient(create_app(container=container)), repository


def test_post_jobs_valid_fixture_returns_202(tmp_path: Path) -> None:
    client, repository = build_test_client(tmp_path, AcceptingInputValidator())

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("fabdem_small.tif", b"fake-geotiff-bytes", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["job_id"].startswith("job_")
    assert payload["status"] == "queued"
    assert payload["warnings"][0]["code"] == "UNEXPECTED_RESOLUTION"

    persisted = repository.get(JobId(payload["job_id"]))
    assert persisted.status is JobStatus.QUEUED
    assert len(repository.list_artifacts(JobId(payload["job_id"]))) == 1


def test_post_jobs_invalid_raster_returns_422(tmp_path: Path) -> None:
    client, _repository = build_test_client(tmp_path, RejectingInputValidator())

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("invalid.tif", b"not-a-geotiff", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "INVALID_RASTER"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["details"]["errors"][0]["code"] == "INVALID_RASTER"


def test_post_jobs_response_has_status_url(tmp_path: Path) -> None:
    client, _repository = build_test_client(tmp_path, AcceptingInputValidator())

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("fabdem_small.tif", b"fake-geotiff-bytes", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 202
    payload = response.json()
    expected_url = f"/api/v1/jobs/{payload['job_id']}"
    assert payload["status_url"] == expected_url
    assert payload["links"] == {
        "self": expected_url,
        "status": expected_url,
        "artifacts": f"{expected_url}/artifacts",
    }


def test_post_jobs_openapi_documents_422_response(tmp_path: Path) -> None:
    client, _repository = build_test_client(tmp_path, AcceptingInputValidator())

    response = client.get("/openapi.json")

    assert response.status_code == 200
    post_jobs = response.json()["paths"]["/api/v1/jobs"]["post"]
    assert "422" in post_jobs["responses"]
