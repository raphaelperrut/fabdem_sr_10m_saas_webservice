"""Integration tests for Rasterio input stack GeoTIFF export."""

from __future__ import annotations

from typing import Any

import pytest

from dtm_sr.application import InputStack, StackBuilder
from dtm_sr.infrastructure.raster import (
    RasterioInputStackGeoTiffExporter,
    band_tags_for_stack,
    channel_statistics_for_stack,
)
from tests.unit.test_stack_builder import make_request

pytest.importorskip("rasterio")
MemoryFile: Any = pytest.importorskip("rasterio.io").MemoryFile


def build_stack() -> InputStack:
    return StackBuilder().build(make_request())


def test_exported_stack_can_be_reopened() -> None:
    stack = build_stack()
    exporter = RasterioInputStackGeoTiffExporter()

    exported = exporter.export(stack)

    assert exported.filename == "input_stack_10m.tif"
    assert exported.content_type == "image/tiff; application=geotiff"
    assert exported.channel_statistics
    with MemoryFile(exported.content) as memory_file, memory_file.open() as dataset:
        assert dataset.count == 7
        assert dataset.width == stack.target_grid.width
        assert dataset.height == stack.target_grid.height
        assert str(dataset.crs) == stack.target_grid.crs
        assert dataset.descriptions[0] == "dem_base"
        assert dataset.read(1).shape == (stack.target_grid.height, stack.target_grid.width)


def test_band_tags_match_schema() -> None:
    stack = build_stack()
    exporter = RasterioInputStackGeoTiffExporter()

    exported = exporter.export(stack)

    with MemoryFile(exported.content) as memory_file, memory_file.open() as dataset:
        assert dataset.tags(1)["name"] == "dem_base"
        assert dataset.tags(1)["index"] == "1"
        assert dataset.tags(2)["name"] == "red"
        assert dataset.tags(7)["name"] == "nodata_mask"
        assert dataset.tags(7)["mask_role"] == "validity_mask"


def test_band_tags_helper_is_schema_aligned() -> None:
    stack = build_stack()

    tags = band_tags_for_stack(stack)

    assert "B04" in tags["red"]["source"]
    assert tags["nir"]["scale_type"] == "sentinel2_reflectance_scale_factor"
    assert tags["nodata_mask"]["mask_role"] == "validity_mask"


def test_channel_statistics_ignore_invalid_pixels() -> None:
    stack = StackBuilder().build(
        make_request(
            dem_base=[[100.0, 101.0], [102.0, 103.0]],
            dem_invalid_mask=((True, False), (False, False)),
        )
    )

    stats = channel_statistics_for_stack(stack)
    by_name = {item.name: item for item in stats}

    assert by_name["dem_base"].valid_pixel_count == 3
    assert by_name["dem_base"].masked_pixel_count == 1
    assert by_name["dem_base"].min_value == 101.0
    assert by_name["nodata_mask"].valid_pixel_count == 4
