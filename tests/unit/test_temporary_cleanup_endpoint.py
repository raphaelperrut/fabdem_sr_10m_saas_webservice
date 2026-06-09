"""Tests for explicit temporary-file cleanup endpoint."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dtm_sr.interfaces.api import AppSettings, create_app


def test_cleanup_temporary_files_endpoint_removes_configured_temp_children(tmp_path: Path) -> None:
    temp_root = tmp_path / "tmp"
    temp_root.mkdir()
    (temp_root / "orphan.tmp").write_text("leftover", encoding="utf-8")
    nested = temp_root / "run-cache"
    nested.mkdir()
    (nested / "payload.bin").write_bytes(b"payload")

    settings = AppSettings(
        app_env="test",
        job_repository_backend="memory",
        local_storage_root=tmp_path / "artifacts",
        upload_temp_root=temp_root,
        cleanup_temp_roots="",
        auth_required=False,
    )
    client = TestClient(create_app(settings=settings))

    response = client.post("/api/v1/maintenance/temporary-files/cleanup")

    assert response.status_code == 200
    payload = response.json()
    assert payload["schema_version"] == "temporary-cleanup.v1"
    assert payload["status"] == "completed"
    assert payload["deleted_file_count"] == 1
    assert payload["deleted_dir_count"] == 1
    assert not (temp_root / "orphan.tmp").exists()
    assert not nested.exists()
    assert temp_root.exists()
