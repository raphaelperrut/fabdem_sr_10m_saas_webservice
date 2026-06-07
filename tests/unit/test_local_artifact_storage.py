from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from dtm_sr.application import ApplicationError, ApplicationErrorCode
from dtm_sr.infrastructure.storage import LocalArtifactStorage


def test_storage_roundtrip_preserves_bytes(tmp_path: Path) -> None:
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    content = b"fake raster bytes"

    metadata = storage.save_bytes(
        job_id="job_123",
        artifact_type="input",
        filename="fabdem.tif",
        content=content,
        content_type="image/tiff",
    )

    assert metadata.job_id == "job_123"
    assert metadata.filename == "fabdem.tif"
    assert metadata.content_type == "image/tiff"
    assert metadata.uri == f"local://job_123/{metadata.artifact_id}"
    assert storage.load_bytes(job_id="job_123", artifact_id=metadata.artifact_id) == content


def test_artifact_metadata_has_checksum(tmp_path: Path) -> None:
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    content = b"metadata checksum payload"

    metadata = storage.save_bytes(
        job_id="job_123",
        artifact_type="qa_report",
        filename="qa_report.json",
        content=content,
        content_type="application/json",
    )
    loaded_metadata = storage.load_metadata(job_id="job_123", artifact_id=metadata.artifact_id)

    assert loaded_metadata.size_bytes == len(content)
    assert loaded_metadata.checksum_sha256 == hashlib.sha256(content).hexdigest()
    assert loaded_metadata.as_dict()["checksum_sha256"] == loaded_metadata.checksum_sha256


def test_storage_rejects_path_traversal(tmp_path: Path) -> None:
    storage = LocalArtifactStorage(tmp_path / "artifacts")

    with pytest.raises(ApplicationError) as exc_info:
        storage.save_bytes(
            job_id="job_123",
            artifact_type="input",
            filename="../fabdem.tif",
            content=b"payload",
            content_type="image/tiff",
        )

    assert exc_info.value.code is ApplicationErrorCode.INVALID_ARTIFACT_REFERENCE


def test_storage_rejects_unsafe_job_id(tmp_path: Path) -> None:
    storage = LocalArtifactStorage(tmp_path / "artifacts")

    with pytest.raises(ApplicationError) as exc_info:
        storage.load_bytes(job_id="../job_123", artifact_id="art_123")

    assert exc_info.value.code is ApplicationErrorCode.INVALID_ARTIFACT_REFERENCE


def test_original_filename_does_not_define_final_path(tmp_path: Path) -> None:
    storage_root = tmp_path / "artifacts"
    storage = LocalArtifactStorage(storage_root)

    metadata = storage.save_bytes(
        job_id="job_123",
        artifact_type="input",
        filename="fabdem_original_name.tif",
        content=b"payload",
        content_type="image/tiff",
    )

    artifact_dir = storage_root / "job_123" / metadata.artifact_id
    assert (artifact_dir / "payload").exists()
    assert not (artifact_dir / "fabdem_original_name.tif").exists()
