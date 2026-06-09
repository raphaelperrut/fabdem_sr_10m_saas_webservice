"""Tests for the local real-pipeline CLI orchestration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dtm_sr.interfaces.local_pipeline import (
    REAL_LOCAL_PIPELINE_SCHEMA_VERSION,
    RUN_CONFIG_FILENAME,
    RealLocalPipelineConfig,
    RealLocalPipelineError,
    RealLocalPipelineErrorCode,
    RealLocalPipelineStep,
    run_real_local_pipeline,
)


def _config(
    tmp_path: Path,
    *,
    fabdem_path: Path | None = None,
    checkpoint_path: Path | None = None,
    dry_run: bool = True,
) -> RealLocalPipelineConfig:
    return RealLocalPipelineConfig.from_values(
        fabdem_path=fabdem_path or tmp_path / "input" / "fabdem_recorte.tif",
        checkpoint_path=checkpoint_path or tmp_path / "models" / "deepdem_model.ckpt",
        output_dir=tmp_path / "run",
        device="cpu",
        temporal_start="2024-08-01",
        temporal_end="2024-08-31",
        max_cloud_cover_percent=30.0,
        stac_api_url="https://planetarycomputer.microsoft.com/api/stac/v1",
        stac_collection_id="sentinel-2-l2a",
        bbox="-46.80,-23.75,-46.70,-23.65",
        export_input_stack=True,
        dry_run=dry_run,
    )


def test_real_local_pipeline_dry_run_validates_config(tmp_path: Path) -> None:
    result = run_real_local_pipeline(_config(tmp_path, dry_run=True))

    assert result.status == "dry_run"
    assert result.run_config_path.exists()
    assert "read_fabdem" in result.planned_steps
    assert "model inference were intentionally skipped" in result.message


def test_real_local_pipeline_rejects_missing_checkpoint(tmp_path: Path) -> None:
    fabdem_path = tmp_path / "fabdem_recorte.tif"
    fabdem_path.write_bytes(b"fake-geotiff-placeholder")
    missing_checkpoint = tmp_path / "models" / "deepdem_model.ckpt"

    with pytest.raises(RealLocalPipelineError) as exc_info:
        run_real_local_pipeline(
            _config(
                tmp_path,
                fabdem_path=fabdem_path,
                checkpoint_path=missing_checkpoint,
                dry_run=False,
            )
        )

    error = exc_info.value
    assert error.code == RealLocalPipelineErrorCode.CHECKPOINT_NOT_FOUND
    assert error.step == RealLocalPipelineStep.VALIDATE_CONFIG
    assert error.details["checkpoint"] == str(missing_checkpoint.resolve())


def test_real_local_pipeline_writes_run_config(tmp_path: Path) -> None:
    config = _config(tmp_path, dry_run=True)

    result = run_real_local_pipeline(config)

    payload = json.loads((tmp_path / "run" / RUN_CONFIG_FILENAME).read_text(encoding="utf-8"))
    assert result.run_config_path == tmp_path / "run" / RUN_CONFIG_FILENAME
    assert payload["schema_version"] == REAL_LOCAL_PIPELINE_SCHEMA_VERSION
    assert payload["status"] == "dry_run"
    assert payload["config"]["fabdem_path"] == str(config.fabdem_path)
    assert payload["config"]["checkpoint"] == str(config.checkpoint_path)
    assert payload["config"]["output_dir"] == str(config.output_dir)
    assert payload["config"]["device"] == "cpu"
    assert payload["config"]["temporal_start"] == "2024-08-01"
    assert payload["config"]["temporal_end"] == "2024-08-31"
    assert payload["config"]["max_cloud_cover"] == 30.0
    assert payload["config"]["stac_collection_id"] == "sentinel-2-l2a"
    assert payload["config"]["bbox"] == [-46.8, -23.75, -46.7, -23.65]
    assert payload["config"]["export_input_stack"] is True
    assert payload["config"]["dry_run"] is True
    assert "run_model" in payload["planned_steps"]
