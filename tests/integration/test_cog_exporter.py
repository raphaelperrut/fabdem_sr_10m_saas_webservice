"""Integration tests for final COG output export."""

from __future__ import annotations

from typing import Any

import pytest

from dtm_sr.application.ports import ModelOutput
from dtm_sr.domain import GridSpec
from dtm_sr.infrastructure.raster import CogExporter, CogExportOptions

pytestmark = pytest.mark.integration


def _sample_output() -> ModelOutput:
    grid = GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 500000.0, 0.0, -10.0, 7500000.0),
        width=4,
        height=4,
        resolution=(10.0, 10.0),
    )
    return ModelOutput(
        model_id="fake-super-resolution-model",
        model_version="0.1.0-fake",
        target_grid=grid,
        values=(
            (100.0, 101.0, 102.0, 103.0),
            (104.0, 105.0, 106.0, 107.0),
            (108.0, 109.0, 110.0, 111.0),
            (112.0, 113.0, 114.0, 115.0),
        ),
        metadata={"source": "test"},
    )


def _exported_dataset() -> tuple[Any, Any, Any]:
    rasterio = pytest.importorskip("rasterio")
    result = CogExporter(CogExportOptions(block_size=16)).export(_sample_output())
    memory_file = rasterio.MemoryFile(result.content)
    dataset = memory_file.open()
    return result, memory_file, dataset


def test_cog_can_be_reopened() -> None:
    result, memory_file, dataset = _exported_dataset()
    try:
        assert result.filename == "fabdem_sr_10m.tif"
        assert result.content_type.startswith("image/tiff")
        assert dataset.width == 4
        assert dataset.height == 4
        assert dataset.read(1).shape == (4, 4)
    finally:
        dataset.close()
        memory_file.close()


def test_cog_preserves_transform() -> None:
    _, memory_file, dataset = _exported_dataset()
    try:
        assert str(dataset.crs) == "EPSG:31983"
        assert tuple(float(value) for value in tuple(dataset.transform)[:6]) == (
            10.0,
            0.0,
            500000.0,
            0.0,
            -10.0,
            7500000.0,
        )
    finally:
        dataset.close()
        memory_file.close()


def test_cog_has_expected_band_count() -> None:
    _, memory_file, dataset = _exported_dataset()
    try:
        assert dataset.count == 1
        assert dataset.dtypes == ("float32",)
        assert dataset.nodata == -9999.0
        assert dataset.descriptions == ("fabdem_sr_10m",)
        assert dataset.tags(1)["role"] == "super_resolution_output"
    finally:
        dataset.close()
        memory_file.close()
