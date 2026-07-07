"""Rasterio-backed exporter for input stack audit GeoTIFF artifacts."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.model_contracts import ModelInputSchema, load_default_input_schema
from dtm_sr.application.ports import InputStackChannelStatistics, InputStackExportResult
from dtm_sr.application.processing import InputStack, StackChannel
from dtm_sr.infrastructure.raster.crs_utils import ensure_rasterio_proj_data

DEFAULT_INPUT_STACK_FILENAME = "input_stack_10m.tif"
DEFAULT_INPUT_STACK_CONTENT_TYPE = "image/tiff; application=geotiff"


@dataclass(frozen=True, slots=True)
class InputStackGeoTiffExportOptions:
    """Options used when writing an input stack audit GeoTIFF."""

    filename: str = DEFAULT_INPUT_STACK_FILENAME
    content_type: str = DEFAULT_INPUT_STACK_CONTENT_TYPE
    driver: str = "GTiff"
    dtype: str = "float32"
    compress: str = "deflate"
    tiled: bool = False


class RasterioInputStackGeoTiffExporter:
    """Export channels-first input stacks as multiband GeoTIFF bytes.

    Rasterio is imported lazily inside export() so the default dev/test harness
    can run without geospatial native libraries unless this adapter is exercised.
    """

    def __init__(
        self,
        *,
        schema: ModelInputSchema | None = None,
        options: InputStackGeoTiffExportOptions | None = None,
    ) -> None:
        self._schema = schema or load_default_input_schema()
        self._options = options or InputStackGeoTiffExportOptions()

    def export(self, stack: InputStack) -> InputStackExportResult:
        """Write stack to an in-memory multiband GeoTIFF and return bytes."""
        _ensure_stack_matches_schema(stack, self._schema)
        try:
            rasterio_module: Any = import_module("rasterio")
            ensure_rasterio_proj_data(rasterio_module)
            transform_module: Any = import_module("rasterio.transform")
            memory_file_type = rasterio_module.MemoryFile
            affine_type = transform_module.Affine
        except ImportError as exc:  # pragma: no cover - exercised only without rasterio installed
            raise ApplicationError(
                ApplicationErrorCode.INPUT_STACK_EXPORT_ERROR,
                "Rasterio is required to export input stack GeoTIFF artifacts.",
                {"package": "rasterio"},
                retryable=False,
            ) from exc

        profile: dict[str, Any] = {
            "driver": self._options.driver,
            "height": stack.target_grid.height,
            "width": stack.target_grid.width,
            "count": len(stack.channels),
            "dtype": self._options.dtype,
            "crs": stack.target_grid.crs,
            "transform": affine_type(*stack.target_grid.transform),
            "compress": self._options.compress,
            "tiled": self._options.tiled,
        }
        statistics = channel_statistics_for_stack(stack, self._schema)
        tags = band_tags_for_stack(stack, self._schema)

        try:
            with memory_file_type() as memory_file:
                with memory_file.open(**profile) as dataset:
                    for band_index, channel in enumerate(stack.channels, start=1):
                        dataset.write(_grid_to_float32_array(channel.values), band_index)
                        dataset.set_band_description(band_index, channel.name)
                        dataset.update_tags(band_index, **tags[channel.name])
                    dataset.update_tags(
                        schema_version=stack.schema_version,
                        model_id=stack.model_id,
                        model_version=stack.model_version,
                        array_layout="channels_first",
                    )
                content = memory_file.read()
        except Exception as exc:  # pragma: no cover
            raise ApplicationError(
                ApplicationErrorCode.INPUT_STACK_EXPORT_ERROR,
                "Could not export input stack GeoTIFF artifact.",
                {"schema_version": stack.schema_version, "shape": stack.shape},
                retryable=False,
            ) from exc

        return InputStackExportResult(
            content=content,
            filename=self._options.filename,
            content_type=self._options.content_type,
            channel_statistics=statistics,
            metadata={
                "schema_version": stack.schema_version,
                "model_id": stack.model_id,
                "model_version": stack.model_version,
                "shape": stack.shape,
                "band_tags": tags,
            },
        )


def band_tags_for_stack(
    stack: InputStack,
    schema: ModelInputSchema | None = None,
) -> dict[str, dict[str, str]]:
    """Return deterministic per-band GeoTIFF tags for an input stack."""
    active_schema = schema or load_default_input_schema()
    specs_by_name = {channel.name: channel for channel in active_schema.channels}
    tags: dict[str, dict[str, str]] = {}
    for channel in stack.channels:
        spec = specs_by_name[channel.name]
        tags[channel.name] = {
            "index": str(spec.index),
            "name": spec.name,
            "display_name": spec.display_name,
            "source": spec.source,
            "target_resolution_m": _format_float(spec.target_resolution_m),
            "dtype": spec.dtype,
            "unit": spec.unit,
            "scale_type": str(spec.scale.get("type", "unknown")),
            "mask_role": str(spec.mask.get("role", "unknown")),
        }
    return tags


def channel_statistics_for_stack(
    stack: InputStack,
    schema: ModelInputSchema | None = None,
) -> tuple[InputStackChannelStatistics, ...]:
    """Compute QA statistics per channel, ignoring invalid pixels where relevant."""
    active_schema = schema or load_default_input_schema()
    specs_by_name = {channel.name: channel for channel in active_schema.channels}
    return tuple(
        _statistics_for_channel(channel, stack.invalid_mask, specs_by_name[channel.name].mask)
        for channel in stack.channels
    )


def _statistics_for_channel(
    channel: StackChannel,
    invalid_mask: tuple[tuple[bool, ...], ...],
    mask_contract: Mapping[str, Any],
) -> InputStackChannelStatistics:
    values: list[float] = []
    total = 0
    masked = 0
    mask_role = str(mask_contract.get("role", ""))
    ignore_invalid_mask = channel.name == "nodata_mask" or mask_role == "validity_mask"

    for row_index, row in enumerate(channel.values):
        for col_index, value in enumerate(row):
            total += 1
            if not ignore_invalid_mask and invalid_mask[row_index][col_index]:
                masked += 1
                continue
            if math.isfinite(value):
                values.append(value)

    if not ignore_invalid_mask and total > 0:
        masked = sum(sum(1 for value in row if value) for row in invalid_mask)

    if values:
        min_value: float | None = min(values)
        max_value: float | None = max(values)
        mean_value: float | None = sum(values) / len(values)
    else:
        min_value = None
        max_value = None
        mean_value = None

    return InputStackChannelStatistics(
        index=channel.index,
        name=channel.name,
        valid_pixel_count=len(values),
        masked_pixel_count=masked,
        total_pixel_count=total,
        min_value=min_value,
        max_value=max_value,
        mean_value=mean_value,
    )


def _grid_to_float32_array(grid: tuple[tuple[float, ...], ...]) -> Any:
    numpy_module: Any = import_module("numpy")
    return numpy_module.asarray(grid, dtype="float32")


def _ensure_stack_matches_schema(stack: InputStack, schema: ModelInputSchema) -> None:
    if stack.channel_order != schema.channel_order:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_INPUT_STACK,
            "Input stack channel order does not match the export schema.",
            {"expected": schema.channel_order, "actual": stack.channel_order},
            retryable=False,
        )
    if stack.shape != (schema.channel_count, stack.target_grid.height, stack.target_grid.width):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_INPUT_STACK,
            "Input stack shape does not match the export schema.",
            {"shape": stack.shape},
            retryable=False,
        )


def _format_float(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return str(value)


__all__ = [
    "DEFAULT_INPUT_STACK_CONTENT_TYPE",
    "DEFAULT_INPUT_STACK_FILENAME",
    "InputStackGeoTiffExportOptions",
    "RasterioInputStackGeoTiffExporter",
    "band_tags_for_stack",
    "channel_statistics_for_stack",
]
