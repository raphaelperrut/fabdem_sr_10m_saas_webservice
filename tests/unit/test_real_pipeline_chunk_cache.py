"""Tests for durable spatial chunk workspaces."""

from datetime import date
from pathlib import Path

from dtm_sr.application.processing import SpatialChunk, SpatialChunkPlannerConfig
from dtm_sr.application.workers.real_pipeline_execution import (
    RealPipelineExecutionConfig,
    RealPipelineExecutionRequest,
)
from dtm_sr.domain import AreaOfInterest
from dtm_sr.infrastructure.raster.chunked_executor import _chunk_workspace


def _request(fabdem_path: Path, *, cloud_cover: float = 20.0) -> RealPipelineExecutionRequest:
    return RealPipelineExecutionRequest(
        fabdem_path=fabdem_path,
        job_id="job_resume",
        correlation_id="corr_resume",
        execution_config_override=RealPipelineExecutionConfig(
            temporal_start=date(2024, 1, 1),
            temporal_end=date(2024, 12, 31),
            max_cloud_cover_percent=cloud_cover,
        ),
    )


def _chunks() -> tuple[SpatialChunk, ...]:
    aoi = AreaOfInterest(bounds=(-50.0, -28.0, -49.9, -27.9), crs="EPSG:4326")
    return (SpatialChunk(index=0, row=0, col=0, core_aoi=aoi, expanded_aoi=aoi),)


def test_chunk_workspace_preserves_files_for_matching_retry(tmp_path: Path) -> None:
    fabdem = tmp_path / "input.tif"
    fabdem.write_bytes(b"stable-input")
    cache_root = tmp_path / "cache"
    config = SpatialChunkPlannerConfig()

    with _chunk_workspace(
        cache_root=cache_root,
        request=_request(fabdem),
        chunks=_chunks(),
        planner_config=config,
    ) as workspace:
        cached_chunk = workspace / "chunk_00000.tif"
        cached_chunk.write_bytes(b"cached-result")

    with _chunk_workspace(
        cache_root=cache_root,
        request=_request(fabdem),
        chunks=_chunks(),
        planner_config=config,
    ) as workspace:
        assert (workspace / "chunk_00000.tif").read_bytes() == b"cached-result"


def test_chunk_workspace_preserves_cache_when_cloud_limit_is_relaxed(tmp_path: Path) -> None:
    fabdem = tmp_path / "input.tif"
    fabdem.write_bytes(b"stable-input")
    cache_root = tmp_path / "cache"
    config = SpatialChunkPlannerConfig()

    with _chunk_workspace(
        cache_root=cache_root,
        request=_request(fabdem, cloud_cover=2.0),
        chunks=_chunks(),
        planner_config=config,
    ) as workspace:
        (workspace / "chunk_00000.tif").write_bytes(b"stale-result")

    with _chunk_workspace(
        cache_root=cache_root,
        request=_request(fabdem, cloud_cover=5.0),
        chunks=_chunks(),
        planner_config=config,
    ) as workspace:
        assert (workspace / "chunk_00000.tif").read_bytes() == b"stale-result"


def test_chunk_workspace_invalidates_cache_when_cloud_limit_is_tightened(tmp_path: Path) -> None:
    fabdem = tmp_path / "input.tif"
    fabdem.write_bytes(b"stable-input")
    cache_root = tmp_path / "cache"
    config = SpatialChunkPlannerConfig()

    with _chunk_workspace(
        cache_root=cache_root,
        request=_request(fabdem, cloud_cover=20.0),
        chunks=_chunks(),
        planner_config=config,
    ) as workspace:
        (workspace / "chunk_00000.tif").write_bytes(b"stale-result")

    with _chunk_workspace(
        cache_root=cache_root,
        request=_request(fabdem, cloud_cover=5.0),
        chunks=_chunks(),
        planner_config=config,
    ) as workspace:
        assert not (workspace / "chunk_00000.tif").exists()
