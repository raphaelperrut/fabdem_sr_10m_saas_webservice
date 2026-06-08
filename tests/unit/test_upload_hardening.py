"""Tests for API upload sanitization and hardening."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.application.validation import (
    InputValidationIssue,
    InputValidationIssueCode,
    InputValidationReport,
    InputValidationSeverity,
)
from dtm_sr.infrastructure.queue import InMemoryJobQueue
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.interfaces.api import AppContainer, AppSettings, create_app

AUTH_HEADERS = {"Authorization": "Bearer upload-token"}


class AcceptingUploadValidator:
    """Validator double that accepts the materialized temporary upload."""

    def __init__(self) -> None:
        self.called = False
        self.observed_path: Path | None = None

    def validate(self, path: Path) -> InputValidationReport:
        self.called = True
        self.observed_path = path
        return InputValidationReport(path=path, inspection=None)


class RejectingUploadValidator:
    """Validator double that rejects the materialized upload as malformed."""

    def __init__(self) -> None:
        self.called = False
        self.observed_path: Path | None = None

    def validate(self, path: Path) -> InputValidationReport:
        self.called = True
        self.observed_path = path
        return InputValidationReport(
            path=path,
            inspection=None,
            errors=(
                InputValidationIssue(
                    InputValidationIssueCode.INVALID_RASTER,
                    InputValidationSeverity.ERROR,
                    "Input raster is malformed.",
                    {"reason": "malformed_fixture"},
                ),
            ),
        )


def test_malformed_upload_returns_422(tmp_path: Path) -> None:
    validator = RejectingUploadValidator()
    client, _repository, _queue = _build_client(tmp_path, validator=validator)

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("malformed.tif", b"not-a-valid-geotiff", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_RASTER"
    assert validator.called is True


def test_oversized_upload_returns_413(tmp_path: Path) -> None:
    validator = AcceptingUploadValidator()
    client, repository, queue = _build_client(
        tmp_path,
        validator=validator,
        upload_max_size_bytes=4,
    )

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("too-large.tif", b"12345", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 413
    payload = response.json()
    assert payload["error"]["code"] == "UPLOAD_TOO_LARGE"
    assert payload["error"]["details"]["max_size_bytes"] == 4
    assert validator.called is False
    assert repository.list_by_owner("upload-user") == ()
    assert queue.messages() == ()


def test_temporary_files_cleaned_on_failure(tmp_path: Path) -> None:
    validator = RejectingUploadValidator()
    upload_temp_root = tmp_path / "isolated_uploads"
    client, _repository, _queue = _build_client(
        tmp_path,
        validator=validator,
        upload_temp_root=upload_temp_root,
    )

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("malformed.tif", b"not-a-valid-geotiff", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    assert validator.observed_path is not None
    assert not validator.observed_path.exists()
    assert upload_temp_root.exists()
    assert list(upload_temp_root.iterdir()) == []


def test_archive_upload_returns_422_before_raster_validation(tmp_path: Path) -> None:
    validator = AcceptingUploadValidator()
    client, repository, queue = _build_client(tmp_path, validator=validator)

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("input.zip", b"PK\x03\x04fake-zip", "application/zip")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "INVALID_REQUEST"
    assert payload["error"]["details"]["blocked_reason"] == "compressed_upload"
    assert validator.called is False
    assert repository.list_by_owner("upload-user") == ()
    assert queue.messages() == ()


def test_path_traversal_filename_is_not_used_as_temporary_path(tmp_path: Path) -> None:
    validator = AcceptingUploadValidator()
    client, _repository, _queue = _build_client(tmp_path, validator=validator)

    response = client.post(
        "/api/v1/jobs",
        files={"file": ("../evil.tif", b"fake-geotiff", "image/tiff")},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 202
    assert validator.observed_path is not None
    assert validator.observed_path.name == "input.tif"
    assert "evil" not in str(validator.observed_path)


def _build_client(
    tmp_path: Path,
    *,
    validator: AcceptingUploadValidator | RejectingUploadValidator,
    upload_max_size_bytes: int = 1024,
    upload_temp_root: Path | None = None,
) -> tuple[TestClient, InMemoryJobRepository, InMemoryJobQueue]:
    repository = InMemoryJobRepository()
    queue = InMemoryJobQueue()
    settings = AppSettings(
        app_env="test",
        local_storage_root=tmp_path / "artifacts",
        internal_auth_tokens="upload-token:upload-user",
        upload_max_size_bytes=upload_max_size_bytes,
        upload_temp_root=upload_temp_root,
        quota_max_upload_size_bytes=upload_max_size_bytes,
    )
    container = AppContainer(
        settings=settings,
        job_repository=repository,
        artifact_storage=LocalArtifactStorage(tmp_path / "artifacts"),
        input_validator=validator,
        job_queue=queue,
    )
    return TestClient(create_app(container=container)), repository, queue
