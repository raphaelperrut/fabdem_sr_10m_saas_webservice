"""Tests for the local real-pipeline CLI orchestration."""

from __future__ import annotations

import inspect
import json
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from dtm_sr.application.artifacts import build_sr_output_filename, build_sr_report_filenames
from dtm_sr.application.ports import (
    BandAsset,
    ModelInput,
    ModelOutput,
    SceneMetadata,
    SceneQuery,
)
from dtm_sr.application.processing import TiledSuperResolutionRunner
from dtm_sr.application.workers import RealPipelineExecutionConfig, RealPipelineExecutor
from dtm_sr.application.workers.real_pipeline_worker import RealPipelineWorker
from dtm_sr.infrastructure.providers import FakeSentinelProvider
from dtm_sr.infrastructure.raster import (
    CogExporter,
    RasterioAoiToWgs84Transformer,
    RasterioInputStackGeoTiffExporter,
    RasterioRealInputStackBuilder,
)
from dtm_sr.interfaces.local_pipeline import (
    FAILURE_REPORT_FILENAME,
    REAL_LOCAL_PIPELINE_SCHEMA_VERSION,
    RUN_CONFIG_FILENAME,
    RealLocalPipelineConfig,
    RealLocalPipelineError,
    RealLocalPipelineErrorCode,
    RealLocalPipelineStep,
    run_real_local_pipeline,
)
from dtm_sr.ml import FakeSuperResolutionModel

rasterio = cast(Any, pytest.importorskip("rasterio"))
np = cast(Any, pytest.importorskip("numpy"))

VALID_CRS = "EPSG:31983"


def _config(
    tmp_path: Path,
    *,
    fabdem_path: Path | None = None,
    checkpoint_path: Path | None = None,
    dry_run: bool = True,
    export_input_stack: bool = True,
    bbox: str | None = "-46.80,-23.75,-46.70,-23.65",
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
        bbox=bbox,
        export_input_stack=export_input_stack,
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
    assert payload["config"]["chunk_size_arc_minutes"] == 10.0
    assert payload["config"]["chunk_overlap_arc_seconds"] == 45.0
    assert "run_model" in payload["planned_steps"]


def test_real_local_pipeline_full_run_writes_expected_artifacts_with_fixtures(
    tmp_path: Path,
) -> None:
    fabdem_path = _write_fabdem(tmp_path)
    checkpoint_path = _write_checkpoint_placeholder(tmp_path)
    provider = _RecordingSceneProvider(_scene(tmp_path))
    config = _config(
        tmp_path,
        fabdem_path=fabdem_path,
        checkpoint_path=checkpoint_path,
        dry_run=False,
        export_input_stack=True,
        bbox=None,
    )

    result = run_real_local_pipeline(config, executor=_executor(provider, export_input_stack=True))

    output_filename = build_sr_output_filename(fabdem_path.name)
    output_path = tmp_path / "run" / output_filename

    assert result.status == "succeeded"
    assert (tmp_path / "run" / "run_config.json").exists()
    assert output_path.exists()
    assert (tmp_path / "run" / f"{fabdem_path.stem}_sr_10m_metadata.json").exists()
    assert (tmp_path / "run" / f"{fabdem_path.stem}_sr_10m_qa_report.json").exists()
    assert (tmp_path / "run" / "input_stack_10m.tif").exists()
    assert result.metadata["target_grid_crs"] == VALID_CRS

    metadata = json.loads(
        (tmp_path / "run" / f"{fabdem_path.stem}_sr_10m_metadata.json").read_text(encoding="utf-8")
    )
    qa_report = json.loads(
        (tmp_path / "run" / f"{fabdem_path.stem}_sr_10m_qa_report.json").read_text(encoding="utf-8")
    )

    assert metadata["artifact"]["filename"] == output_filename
    assert metadata["input"]["specs"]["target_grid"]["crs"] == VALID_CRS
    assert qa_report["summary"]["final_artifact"] == output_filename


def test_real_local_pipeline_final_output_adds_deepdem_residual_to_dem_base(
    tmp_path: Path,
) -> None:
    fabdem_path = _write_fabdem(tmp_path)
    checkpoint_path = _write_checkpoint_placeholder(tmp_path)
    provider = _RecordingSceneProvider(_scene(tmp_path))
    config = _config(
        tmp_path,
        fabdem_path=fabdem_path,
        checkpoint_path=checkpoint_path,
        dry_run=False,
        export_input_stack=True,
        bbox=None,
    )

    result = run_real_local_pipeline(
        config,
        executor=_executor(
            provider,
            export_input_stack=True,
            model=_ConstantResidualModel(residual_meters=1.5),
        ),
    )

    assert result.status == "succeeded"
    output_path = tmp_path / "run" / build_sr_output_filename(fabdem_path.name)

    with rasterio.open(output_path) as dataset:
        output = dataset.read(1)
    with rasterio.open(tmp_path / "run" / "input_stack_10m.tif") as dataset:
        dem_base = dataset.read(1)

    np.testing.assert_allclose(output, dem_base + 1.5, rtol=0.0, atol=1.0e-6)

    metadata = json.loads(
        (tmp_path / "run" / f"{fabdem_path.stem}_sr_10m_metadata.json").read_text(encoding="utf-8")
    )
    source_metadata = metadata["output"]["export_metadata"]["source_metadata"]
    assert source_metadata["output_semantics"] == "absolute_dem_meters"
    assert source_metadata["postprocessing"]["operation"] == "dem_base_plus_model_residual"
    assert source_metadata["raw_model_output_semantics"] == "residual_dem_meters"


def test_real_local_pipeline_geographic_fabdem_exports_non_degenerate_bounds(
    tmp_path: Path,
) -> None:
    fabdem_path = _write_geographic_fabdem(tmp_path)
    checkpoint_path = _write_checkpoint_placeholder(tmp_path)
    provider = _RecordingSceneProvider(_geographic_scene(tmp_path))
    config = _config(
        tmp_path,
        fabdem_path=fabdem_path,
        checkpoint_path=checkpoint_path,
        dry_run=False,
        export_input_stack=True,
        bbox=None,
    )

    result = run_real_local_pipeline(config, executor=_executor(provider, export_input_stack=True))

    assert result.status == "succeeded"
    assert result.metadata["target_grid_crs"] == "EPSG:4326"
    assert result.metadata["output_shape"][0] > 1
    assert result.metadata["output_shape"][1] > 1

    output_path = tmp_path / "run" / build_sr_output_filename(fabdem_path.name)
    input_stack_path = tmp_path / "run" / "input_stack_10m.tif"
    with rasterio.open(output_path) as dataset:
        assert str(dataset.crs) == "EPSG:4326"
        assert dataset.width > 1
        assert dataset.height > 1
        assert dataset.bounds.left == pytest.approx(-55.9)
        assert dataset.bounds.top == pytest.approx(-22.8)
        assert dataset.bounds.right - dataset.bounds.left < 0.002
        assert dataset.bounds.top - dataset.bounds.bottom < 0.002
    with rasterio.open(input_stack_path) as dataset:
        assert dataset.count == 7
        assert str(dataset.crs) == "EPSG:4326"
        assert dataset.width > 1
        assert dataset.height > 1
        assert dataset.bounds.right - dataset.bounds.left < 0.002
        assert dataset.bounds.top - dataset.bounds.bottom < 0.002


def test_real_local_pipeline_full_run_uses_wgs84_bbox_for_stac(tmp_path: Path) -> None:
    fabdem_path = _write_geographic_fabdem(tmp_path)
    checkpoint_path = _write_checkpoint_placeholder(tmp_path)
    provider = _RecordingSceneProvider(_geographic_scene(tmp_path))
    bbox = "-55.90,-22.80055,-55.89972,-22.80028"
    config = _config(
        tmp_path,
        fabdem_path=fabdem_path,
        checkpoint_path=checkpoint_path,
        dry_run=False,
        export_input_stack=False,
        bbox=bbox,
    )

    result = run_real_local_pipeline(config, executor=_executor(provider, export_input_stack=False))

    assert provider.last_query is not None
    assert provider.last_query.aoi.crs == "EPSG:4326"
    assert provider.last_query.aoi.bounds == (-55.90, -22.80055, -55.89972, -22.80028)
    assert result.metadata["stac_aoi"] == [-55.9, -22.80055, -55.89972, -22.80028]
    assert result.metadata["processing_aoi"] == [-55.9, -22.80055, -55.89972, -22.80028]
    assert result.metadata["output_shape"][0] < 10
    assert result.metadata["output_shape"][1] < 10


def test_real_local_pipeline_blocks_large_runs_without_explicit_override(tmp_path: Path) -> None:
    fabdem_path = _write_geographic_fabdem(tmp_path)
    checkpoint_path = _write_checkpoint_placeholder(tmp_path)
    provider = _RecordingSceneProvider(_geographic_scene(tmp_path))
    config = RealLocalPipelineConfig.from_values(
        fabdem_path=fabdem_path,
        checkpoint_path=checkpoint_path,
        output_dir=tmp_path / "run",
        device="cpu",
        temporal_start="2024-08-01",
        temporal_end="2024-08-31",
        max_cloud_cover_percent=30.0,
        stac_api_url="https://earth-search.aws.element84.com/v1",
        stac_collection_id="sentinel-2-l2a",
        bbox=None,
        export_input_stack=False,
        dry_run=False,
        max_output_pixels=1,
    )

    with pytest.raises(RealLocalPipelineError) as exc_info:
        run_real_local_pipeline(
            config,
            executor=_executor(provider, export_input_stack=False, max_output_pixels=1),
        )

    assert exc_info.value.code == "QUOTA_EXCEEDED"
    assert exc_info.value.retryable is False
    assert "max_output_pixels" in exc_info.value.details


def test_real_local_pipeline_dry_run_remains_hermetic(tmp_path: Path) -> None:
    result = run_real_local_pipeline(_config(tmp_path, dry_run=True))

    assert result.status == "dry_run"
    assert not (tmp_path / "input" / "fabdem_recorte.tif").exists()
    assert not (tmp_path / "models" / "deepdem_model.ckpt").exists()
    assert (tmp_path / "run" / RUN_CONFIG_FILENAME).exists()


def test_real_local_pipeline_failure_reports_step_code_and_retryable(tmp_path: Path) -> None:
    fabdem_path = _write_fabdem(tmp_path)
    checkpoint_path = _write_checkpoint_placeholder(tmp_path)
    config = _config(
        tmp_path,
        fabdem_path=fabdem_path,
        checkpoint_path=checkpoint_path,
        dry_run=False,
        bbox=None,
    )

    with pytest.raises(RealLocalPipelineError) as exc_info:
        run_real_local_pipeline(
            config,
            executor=_executor(FakeSentinelProvider.no_scene(), export_input_stack=False),
        )

    error = exc_info.value
    assert error.code == "NO_VALID_SENTINEL_SCENE"
    assert error.step == RealLocalPipelineStep.ACQUIRE_SENTINEL
    assert error.retryable is True

    failure_payload = json.loads(
        (tmp_path / "run" / FAILURE_REPORT_FILENAME).read_text(encoding="utf-8")
    )
    assert failure_payload["failure"]["code"] == "NO_VALID_SENTINEL_SCENE"
    assert failure_payload["failure"]["step"] == "acquire_sentinel"
    assert failure_payload["failure"]["retryable"] is True


def test_real_local_pipeline_and_worker_share_real_execution_service() -> None:
    pipeline_signature = inspect.signature(run_real_local_pipeline)
    worker_signature = inspect.signature(RealPipelineWorker)

    assert "executor" in pipeline_signature.parameters
    assert "executor" in worker_signature.parameters
    assert pipeline_signature.parameters["executor"].default is None
    assert worker_signature.parameters["executor"].default is None


def _executor(
    provider: Any,
    *,
    export_input_stack: bool,
    max_output_pixels: int | None = None,
    model: Any | None = None,
) -> RealPipelineExecutor:
    return RealPipelineExecutor(
        imagery_provider=provider,
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(model or FakeSuperResolutionModel()),
        output_exporter=CogExporter(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=RealPipelineExecutionConfig(
            temporal_start=date(2024, 8, 1),
            temporal_end=date(2024, 8, 31),
            max_cloud_cover_percent=30.0,
            export_input_stack=export_input_stack,
            max_output_pixels=max_output_pixels,
        ),
    )


class _ConstantResidualModel:
    def __init__(self, *, residual_meters: float) -> None:
        self._residual_meters = residual_meters

    def predict(self, model_input: ModelInput) -> ModelOutput:
        height = model_input.target_grid.height
        width = model_input.target_grid.width
        values = tuple(tuple(self._residual_meters for _ in range(width)) for _ in range(height))
        return ModelOutput(
            model_id="deepdem-fabdem-s2-v0",
            model_version="0.1.0-test",
            target_grid=model_input.target_grid,
            values=values,
            metadata={
                "runner": "unit-test-residual",
                "output_semantics": "residual_dem_meters",
            },
        )


class _RecordingSceneProvider:
    def __init__(self, scene: SceneMetadata) -> None:
        self._scene = scene
        self.last_query: SceneQuery | None = None

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        self.last_query = query
        return self._scene


def _write_fabdem(tmp_path: Path) -> Path:
    path = tmp_path / "mdt_input.tif"
    _write_geotiff(path, [[100.0, 101.0], [102.0, 103.0]], nodata=-9999.0)
    return path


def test_build_sr_output_filename_uses_input_stem() -> None:
    assert build_sr_output_filename("meu_mdt.tif") == "meu_mdt_sr_10m.tif"
    assert build_sr_output_filename("area.v2.tiff") == "area.v2_sr_10m.tif"


def test_build_sr_report_filenames_use_input_stem() -> None:
    assert build_sr_report_filenames("meu_mdt.tif") == (
        "meu_mdt_sr_10m_metadata.json",
        "meu_mdt_sr_10m_qa_report.json",
    )


def _write_geographic_fabdem(tmp_path: Path) -> Path:
    path = tmp_path / "fabdem_wgs84.tif"
    _write_geographic_geotiff(path, [[100.0, 101.0], [102.0, 103.0]], nodata=-9999.0)
    return path


def _geographic_scene(tmp_path: Path) -> SceneMetadata:
    values_by_band = {
        "B02": [[1200.0, 2200.0], [3200.0, 4200.0]],
        "B03": [[1100.0, 2100.0], [3100.0, 4100.0]],
        "B04": [[1000.0, 2000.0], [3000.0, 4000.0]],
        "B08": [[1300.0, 2300.0], [3300.0, 4300.0]],
    }
    bands: dict[str, BandAsset] = {}
    for band_id, values in values_by_band.items():
        path = tmp_path / f"wgs84_{band_id}.tif"
        _write_geographic_geotiff(path, values, nodata=0.0)
        bands[band_id] = BandAsset(
            band_id=band_id,
            uri=str(path),
            resolution_m=10.0,
            scale_factor=0.0001,
            nodata_value=0.0,
            metadata={"asset_key": band_id},
        )
    return SceneMetadata(
        provider="fixture",
        scene_id="S2_WGS84_FIXTURE",
        acquired_at=date(2024, 8, 1),
        cloud_cover_percent=2.0,
        bands=bands,
    )


def _write_checkpoint_placeholder(tmp_path: Path) -> Path:
    path = tmp_path / "deepdem_model.ckpt"
    path.write_bytes(b"checkpoint-placeholder-used-only-for-config-validation")
    return path


def _scene(tmp_path: Path) -> SceneMetadata:
    values_by_band = {
        "B02": [[1200.0, 2200.0], [3200.0, 4200.0]],
        "B03": [[1100.0, 2100.0], [3100.0, 4100.0]],
        "B04": [[1000.0, 2000.0], [3000.0, 4000.0]],
        "B08": [[1300.0, 2300.0], [3300.0, 4300.0]],
    }
    bands: dict[str, BandAsset] = {}
    for band_id, values in values_by_band.items():
        path = tmp_path / f"{band_id}.tif"
        _write_geotiff(path, values, nodata=0.0)
        bands[band_id] = BandAsset(
            band_id=band_id,
            uri=str(path),
            resolution_m=10.0,
            scale_factor=0.0001,
            nodata_value=0.0,
            metadata={"asset_key": band_id},
        )
    return SceneMetadata(
        provider="fixture",
        scene_id="S2_FIXTURE",
        acquired_at=date(2024, 8, 1),
        cloud_cover_percent=2.0,
        bands=bands,
    )


def _write_geotiff(
    path: Path,
    values: list[list[float]],
    *,
    nodata: float | None = None,
) -> None:
    data = np.array(values, dtype="float32")
    transform = rasterio.transform.from_origin(500_000.0, 7_500_000.0, 10.0, 10.0)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        crs=VALID_CRS,
        transform=transform,
        nodata=nodata,
    ) as dataset:
        dataset.write(data, 1)


def _write_geographic_geotiff(
    path: Path,
    values: list[list[float]],
    *,
    nodata: float | None = None,
) -> None:
    data = np.array(values, dtype="float32")
    transform = rasterio.transform.from_origin(
        -55.9,
        -22.8,
        0.0002777777777777778,
        0.0002777777777777778,
    )
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=nodata,
    ) as dataset:
        dataset.write(data, 1)
