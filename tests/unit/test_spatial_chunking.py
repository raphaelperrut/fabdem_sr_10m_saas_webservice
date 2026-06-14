"""Tests for WGS84 spatial chunk planning."""

import pytest

from dtm_sr.application.errors import ApplicationError
from dtm_sr.application.processing import SpatialChunkPlanner, SpatialChunkPlannerConfig
from dtm_sr.domain import AreaOfInterest


def test_spatial_chunk_planner_splits_aoi_into_10_arc_minute_chunks() -> None:
    planner = SpatialChunkPlanner(
        SpatialChunkPlannerConfig(chunk_size_arc_minutes=10.0, overlap_arc_seconds=15.0)
    )
    aoi = AreaOfInterest(bounds=(-47.0, -15.5, -46.75, -15.25), crs="EPSG:4326")

    chunks = planner.plan(aoi)

    assert len(chunks) == 4
    assert chunks[0].core_aoi.bounds == (-47.0, -15.416666666666666, -46.833333333333336, -15.25)
    assert chunks[-1].core_aoi.bounds == (
        -46.833333333333336,
        -15.5,
        -46.75,
        -15.416666666666666,
    )
    assert all(chunk.core_aoi.width <= 10.0 / 60.0 for chunk in chunks)
    assert all(chunk.core_aoi.height <= 10.0 / 60.0 for chunk in chunks)
    assert all(chunk.expanded_aoi.min_x >= aoi.min_x for chunk in chunks)
    assert all(chunk.expanded_aoi.max_x <= aoi.max_x for chunk in chunks)
    assert all(chunk.expanded_aoi.min_y >= aoi.min_y for chunk in chunks)
    assert all(chunk.expanded_aoi.max_y <= aoi.max_y for chunk in chunks)


def test_spatial_chunk_size_is_capped_at_15_arc_minutes() -> None:
    with pytest.raises(ApplicationError) as exc_info:
        SpatialChunkPlannerConfig(chunk_size_arc_minutes=15.1)

    assert exc_info.value.details["max_chunk_size_arc_minutes"] == 15.0
