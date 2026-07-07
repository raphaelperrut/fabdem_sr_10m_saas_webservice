"""Tests for WGS84 spatial chunk planning."""

from pathlib import Path
from typing import Any

import pytest

from dtm_sr.application.errors import ApplicationError
from dtm_sr.application.processing import (
    DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS,
    SpatialChunk,
    SpatialChunkPlanner,
    SpatialChunkPlannerConfig,
)
from dtm_sr.domain import AreaOfInterest, GridSpec, ProcessingStep
from dtm_sr.infrastructure.raster.chunked_executor import (
    _chunk_progress_callback,
    _mosaic_outputs,
)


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


def test_chunk_progress_callback_includes_chunk_position() -> None:
    chunk = SpatialChunk(
        index=2,
        row=1,
        col=0,
        core_aoi=AreaOfInterest(bounds=(-47.0, -15.5, -46.9, -15.4), crs="EPSG:4326"),
        expanded_aoi=AreaOfInterest(bounds=(-47.01, -15.51, -46.89, -15.39), crs="EPSG:4326"),
    )
    events: list[dict[str, object]] = []

    callback = _chunk_progress_callback(
        lambda step, completed, total, details: events.append(
            {
                "step": step,
                "completed": completed,
                "total": total,
                **dict(details),
            }
        ),
        chunk,
        8,
    )

    assert callback is not None
    callback(ProcessingStep.INFERENCING, 3, 10, {"progress_kind": "tile"})

    assert events == [
        {
            "step": ProcessingStep.INFERENCING,
            "completed": 3,
            "total": 10,
            "progress_kind": "tile",
            "spatial_chunk_index": 2,
            "spatial_chunk_number": 3,
            "spatial_chunk_count": 8,
        }
    ]


def test_mosaic_outputs_discards_near_zero_chunk_seam_values(tmp_path: Path) -> None:
    rasterio = pytest.importorskip("rasterio")
    np = pytest.importorskip("numpy")

    left_path = tmp_path / "left.tif"
    right_path = tmp_path / "right.tif"
    _write_test_geotiff(
        rasterio,
        np,
        left_path,
        [[1.0, 1.0, 1.0, 0.0], [1.0, 1.0, 1.0, 0.0]],
        x_origin=0.0,
    )
    _write_test_geotiff(
        rasterio,
        np,
        right_path,
        [[0.0141249, 0.0141249, 2.0, 2.0], [0.0141249, 0.0141249, 2.0, 2.0]],
        x_origin=1.0,
    )
    chunks = (
        SpatialChunk(
            index=0,
            row=0,
            col=0,
            core_aoi=AreaOfInterest(bounds=(0.0, 0.0, 2.0, 2.0), crs="EPSG:4326"),
            expanded_aoi=AreaOfInterest(bounds=(0.0, 0.0, 4.0, 2.0), crs="EPSG:4326"),
        ),
        SpatialChunk(
            index=1,
            row=0,
            col=1,
            core_aoi=AreaOfInterest(bounds=(2.0, 0.0, 5.0, 2.0), crs="EPSG:4326"),
            expanded_aoi=AreaOfInterest(bounds=(1.0, 0.0, 5.0, 2.0), crs="EPSG:4326"),
        ),
    )
    target_grid = GridSpec(
        crs="EPSG:4326",
        transform=(1.0, 0.0, 0.0, 0.0, -1.0, 2.0),
        width=5,
        height=2,
        resolution=(1.0, 1.0),
    )

    output = _mosaic_outputs(
        [left_path, right_path],
        chunks,
        "model",
        "v1",
        AreaOfInterest(bounds=(0.0, 0.0, 5.0, 2.0), crs="EPSG:4326"),
        target_grid,
        SpatialChunkPlannerConfig(chunk_size_arc_minutes=10.0, overlap_arc_seconds=15.0),
    )

    assert output.target_grid.width == 5
    assert output.target_grid.height == 2
    assert output.values == ((1.0, 1.0, 1.0, 2.0, 2.0), (1.0, 1.0, 1.0, 2.0, 2.0))
    assert output.metadata["spatial_chunking"]["near_zero_value_policy"] == (
        "treated_as_missing_in_chunk_mosaic"
    )
    assert output.metadata["spatial_chunking"]["unfilled_pixel_count"] == 0
    assert output.metadata["spatial_chunking"]["filled_pixel_count"] == 10
    assert output.metadata["spatial_chunking"]["target_pixel_count"] == 10
    assert output.metadata["spatial_chunking"]["coverage_ratio"] == 1.0
    assert output.metadata["spatial_chunking"]["overlap_arc_seconds"] == 15.0
    assert (
        output.metadata["spatial_chunking"]["mosaic_strategy"]
        == "expanded_overlap_best_distance_to_chunk_edge"
    )


def test_default_spatial_chunk_overlap_leaves_room_for_edge_discard() -> None:
    assert DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS == 45.0


def test_mosaic_outputs_repairs_near_zero_artifacts_from_reference_dem(
    tmp_path: Path,
) -> None:
    rasterio = pytest.importorskip("rasterio")
    np = pytest.importorskip("numpy")

    chunk_path = tmp_path / "chunk.tif"
    reference_path = tmp_path / "reference.tif"
    chunk_values = np.full((70, 70), 100.0, dtype="float32")
    chunk_values[:, 33:38] = 0.0141249
    reference_values = np.full((70, 70), 100.0, dtype="float32")
    reference_values[:, 33:38] = 110.0
    _write_test_geotiff(
        rasterio,
        np,
        chunk_path,
        chunk_values.tolist(),
        x_origin=0.0,
    )
    _write_test_geotiff(
        rasterio,
        np,
        reference_path,
        reference_values.tolist(),
        x_origin=0.0,
    )
    chunks = (
        SpatialChunk(
            index=0,
            row=0,
            col=0,
            core_aoi=AreaOfInterest(bounds=(0.0, -68.0, 70.0, 2.0), crs="EPSG:4326"),
            expanded_aoi=AreaOfInterest(bounds=(0.0, -68.0, 70.0, 2.0), crs="EPSG:4326"),
        ),
    )
    target_grid = GridSpec(
        crs="EPSG:4326",
        transform=(1.0, 0.0, 0.0, 0.0, -1.0, 2.0),
        width=70,
        height=70,
        resolution=(1.0, 1.0),
    )

    output = _mosaic_outputs(
        [chunk_path],
        chunks,
        "model",
        "v1",
        AreaOfInterest(bounds=(0.0, -68.0, 70.0, 2.0), crs="EPSG:4326"),
        target_grid,
        SpatialChunkPlannerConfig(chunk_size_arc_minutes=10.0, overlap_arc_seconds=45.0),
        reference_path,
    )

    assert output.values[35][35] == 110.0
    assert output.values[35][32] == 100.0
    assert output.values[35][38] == 100.0
    assert output.metadata["spatial_chunking"]["unfilled_pixel_count"] == 0
    assert output.metadata["spatial_chunking"]["reference_dem_repaired_pixel_count"] == 350
    assert output.metadata["spatial_chunking"]["reference_dem_repaired_near_zero_pixel_count"] == 16
    scientific = output.metadata["scientific_validation"]
    assert scientific["available"] is True
    assert scientific["sample_count"] == 4900
    assert scientific["interpolation_difference"]["bicubic"]["sample_count"] == 4900


def _write_test_geotiff(
    rasterio: Any,
    np: Any,
    path: Path,
    values: list[list[float]],
    *,
    x_origin: float,
) -> None:
    data = np.array(values, dtype="float32")
    transform = rasterio.transform.from_origin(x_origin, 2.0, 1.0, 1.0)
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
        nodata=-9999.0,
    ) as dataset:
        dataset.write(data, 1)
