"""Tests for the real local pipeline worker."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from dtm_sr.application.ports import BandAsset, SceneMetadata, SceneQuery
from dtm_sr.application.processing import TiledSuperResolutionRunner, TilePlanner, TilePlannerConfig
from dtm_sr.application.workers import RealPipelineWorker, RealPipelineWorkerConfig
from dtm_sr.domain import Job, JobId, JobStatus
from dtm_sr.infrastructure.providers import FakeSentinelProvider
from dtm_sr.infrastructure.raster import (
    CogExporter,
    RasterioAoiToWgs84Transformer,
    RasterioInputStackGeoTiffExporter,
    RasterioRealInputStackBuilder,
)
from dtm_sr.infrastructure.repositories import InMemoryJobRepository
from dtm_sr.infrastructure.storage import LocalArtifactStorage
from dtm_sr.ml import FakeSuperResolutionModel

rasterio = cast(Any, pytest.importorskip("rasterio"))
np = cast(Any, pytest.importorskip("numpy"))

VALID_CRS = "EPSG:31983"


def test_worker_real_marks_job_succeeded_with_fixture(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(repository, storage, tmp_path)

    worker = _worker(repository, storage, _scene(tmp_path))

    processed = worker.poll_once()

    completed = repository.get(job_id)
    assert processed == (job_id,)
    assert completed.status is JobStatus.SUCCEEDED
    assert completed.current_step is not None
    assert completed.current_step.value == "completed"
    assert completed.failure_reason is None


def test_worker_real_failure_records_step_and_code(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(repository, storage, tmp_path)
    worker = RealPipelineWorker(
        repository=repository,
        storage=storage,
        imagery_provider=FakeSentinelProvider.no_scene(),
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(FakeSuperResolutionModel()),
        output_exporter=CogExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=_config(),
    )

    worker.process(job_id, correlation_id="corr-failure")

    failed = repository.get(job_id)
    assert failed.status is JobStatus.FAILED
    assert failed.failure_reason is not None
    assert failed.failure_reason.code == "NO_VALID_SENTINEL_SCENE"
    assert failed.failure_reason.retryable is True
    assert failed.failure_reason.details["step"] == "acquiring_sentinel"


def test_worker_real_registers_cog_metadata_and_qa_artifacts(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(repository, storage, tmp_path)
    worker = _worker(repository, storage, _scene(tmp_path), export_input_stack=True)

    worker.process(job_id, correlation_id="corr-artifacts")

    artifacts = repository.list_artifacts(job_id)
    artifacts_by_type = {artifact.artifact_type: artifact for artifact in artifacts}

    assert "mdt_sr_10m" in artifacts_by_type
    assert "metadata" in artifacts_by_type
    assert "qa_report" in artifacts_by_type
    assert "input_stack_10m" in artifacts_by_type
    assert artifacts_by_type["mdt_sr_10m"].filename == "mdt_input_sr_10m.tif"
    assert artifacts_by_type["metadata"].filename == "mdt_input_sr_10m_metadata.json"
    assert artifacts_by_type["qa_report"].filename == "mdt_input_sr_10m_qa_report.json"
    assert artifacts_by_type["mdt_sr_10m"].content_type.startswith("image/tiff")

    metadata = json.loads(
        storage.load_bytes(
            job_id=str(job_id),
            artifact_id=artifacts_by_type["metadata"].artifact_id,
        )
    )
    qa_report = json.loads(
        storage.load_bytes(
            job_id=str(job_id),
            artifact_id=artifacts_by_type["qa_report"].artifact_id,
        )
    )
    cog_bytes = storage.load_bytes(
        job_id=str(job_id),
        artifact_id=artifacts_by_type["mdt_sr_10m"].artifact_id,
    )

    assert cog_bytes.startswith((b"II*\x00", b"MM\x00*"))
    assert metadata["artifact"]["filename"] == "mdt_input_sr_10m.tif"
    assert metadata["associated_reports"]["metadata"] == "mdt_input_sr_10m_metadata.json"
    assert metadata["associated_reports"]["qa_report"] == "mdt_input_sr_10m_qa_report.json"
    assert metadata["model"]["device"] == "not_recorded"
    assert qa_report["summary"]["final_artifact"] == "mdt_input_sr_10m.tif"
    assert qa_report["summary"]["sentinel_scene_count"] == 1


def test_real_worker_uses_wgs84_aoi_for_sentinel_scene_query(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(repository, storage, tmp_path)
    provider = _RecordingSceneProvider(_scene(tmp_path))
    worker = _worker_with_provider(repository, storage, provider)

    worker.process(job_id, correlation_id="corr-wgs84-aoi")

    assert provider.last_query is not None
    query_aoi = provider.last_query.aoi
    min_lon, min_lat, max_lon, max_lat = query_aoi.bounds
    assert query_aoi.crs == "EPSG:4326"
    assert min_lon < max_lon
    assert min_lat < max_lat
    assert -60.0 < min_lon < -40.0
    assert -25.0 < min_lat < -5.0


def test_real_worker_uses_job_sentinel_search_options(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(
        repository,
        storage,
        tmp_path,
        metadata={
            "sentinel": {
                "temporal_start": "2023-01-01",
                "temporal_end": "2023-12-31",
                "max_cloud_cover_percent": 80.0,
            }
        },
    )
    provider = _RecordingSceneProvider(_scene(tmp_path))
    worker = _worker_with_provider(repository, storage, provider)

    worker.process(job_id, correlation_id="corr-job-options")

    assert provider.last_query is not None
    assert provider.last_query.temporal_start == date(2023, 1, 1)
    assert provider.last_query.temporal_end == date(2023, 12, 31)
    assert provider.last_query.max_cloud_cover_percent == 80.0


def test_real_worker_preserves_fabdem_crs_for_target_grid(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(repository, storage, tmp_path)
    worker = _worker(repository, storage, _scene(tmp_path))

    worker.process(job_id, correlation_id="corr-preserve-crs")

    metadata_artifact = next(
        artifact
        for artifact in repository.list_artifacts(job_id)
        if artifact.artifact_type == "metadata"
    )
    metadata = json.loads(
        storage.load_bytes(job_id=str(job_id), artifact_id=metadata_artifact.artifact_id)
    )
    assert metadata["input"]["specs"]["target_grid"]["crs"] == VALID_CRS
    assert metadata["input"]["specs"]["raster_spec"]["crs"] == VALID_CRS


def test_worker_real_stops_after_cancel_during_tiled_inference(tmp_path: Path) -> None:
    repository = InMemoryJobRepository()
    storage = LocalArtifactStorage(tmp_path / "artifacts")
    job_id = _queued_job_with_input(repository, storage, tmp_path)

    def cancel_on_progress(event: Any) -> None:
        if event.event != "job_progress_updated":
            return
        job = repository.get(job_id)
        if not job.is_terminal:
            job.cancel()
            repository.save(job)

    worker = RealPipelineWorker(
        repository=repository,
        storage=storage,
        imagery_provider=_StaticSceneProvider(_scene(tmp_path)),
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(
            FakeSuperResolutionModel(),
            TilePlanner(TilePlannerConfig(tile_size=1, overlap=0)),
        ),
        output_exporter=CogExporter(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=_config(),
        event_sink=cancel_on_progress,
    )

    worker.process(job_id, correlation_id="corr-cancel")

    canceled = repository.get(job_id)
    artifacts = repository.list_artifacts(job_id)
    assert canceled.status is JobStatus.CANCELED
    assert all(artifact.artifact_type == "input_raster" for artifact in artifacts)


def _worker(
    repository: InMemoryJobRepository,
    storage: LocalArtifactStorage,
    scene: SceneMetadata,
    *,
    export_input_stack: bool = False,
) -> RealPipelineWorker:
    return RealPipelineWorker(
        repository=repository,
        storage=storage,
        imagery_provider=_StaticSceneProvider(scene),
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(FakeSuperResolutionModel()),
        output_exporter=CogExporter(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=_config(export_input_stack=export_input_stack),
    )


def _config(*, export_input_stack: bool = False) -> RealPipelineWorkerConfig:
    return RealPipelineWorkerConfig(
        temporal_start=date(2024, 8, 1),
        temporal_end=date(2024, 8, 31),
        max_cloud_cover_percent=30.0,
        export_input_stack=export_input_stack,
    )


def _queued_job_with_input(
    repository: InMemoryJobRepository,
    storage: LocalArtifactStorage,
    tmp_path: Path,
    *,
    metadata: dict[str, Any] | None = None,
) -> JobId:
    job_id = JobId("job_real_pipeline_fixture")
    job = Job.create(job_id)
    job.mark_validating()
    job.enqueue()
    repository.save(job)
    fabdem_path = tmp_path / "mdt_input.tif"
    _write_geotiff(fabdem_path, [[100.0, 101.0], [102.0, 103.0]], nodata=-9999.0)
    artifact = storage.save_bytes(
        job_id=str(job_id),
        artifact_type="input_raster",
        filename="mdt_input.tif",
        content=fabdem_path.read_bytes(),
        content_type="image/tiff; application=geotiff",
        metadata=metadata,
    )
    repository.add_artifact(job_id, artifact)
    return job_id


def _worker_with_provider(
    repository: InMemoryJobRepository,
    storage: LocalArtifactStorage,
    provider: Any,
) -> RealPipelineWorker:
    return RealPipelineWorker(
        repository=repository,
        storage=storage,
        imagery_provider=provider,
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(FakeSuperResolutionModel()),
        output_exporter=CogExporter(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=_config(),
    )


class _RecordingSceneProvider:
    def __init__(self, scene: SceneMetadata) -> None:
        self._scene = scene
        self.last_query: SceneQuery | None = None

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        self.last_query = query
        return self._scene


class _StaticSceneProvider:
    def __init__(self, scene: SceneMetadata) -> None:
        self._scene = scene

    def fetch_sentinel2(self, query: Any) -> SceneMetadata:
        return self._scene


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
