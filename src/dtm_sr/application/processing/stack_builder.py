"""Build model input stacks from already aligned raster channels."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.model_contracts import ModelInputSchema, load_default_input_schema
from dtm_sr.application.ports import BandAsset
from dtm_sr.application.processing.ndvi import BoolGridInput, MaskGrid, NDVIResult, NumericGrid
from dtm_sr.domain import GridSpec, RasterSpec

Number = int | float
NumericRowInput = Sequence[Number]
NumericGridInput = Sequence[NumericRowInput]

_EXPECTED_SENTINEL_BANDS_BY_CHANNEL: Mapping[str, str] = MappingProxyType(
    {
        "red": "B04",
        "green": "B03",
        "blue": "B02",
        "nir": "B08",
    }
)


@dataclass(frozen=True, slots=True)
class AlignedBandData:
    """One Sentinel-2 band already aligned to the target model grid."""

    asset: BandAsset
    values: NumericGridInput
    invalid_mask: BoolGridInput | None = None


@dataclass(frozen=True, slots=True)
class StackBuilderRequest:
    """Inputs required to build the 7-channel model stack.

    All numeric grids must already match the target 10 m grid. The builder does
    not download imagery, reproject rasters, read storage or load a model.
    """

    raster_spec: RasterSpec
    target_grid: GridSpec
    dem_base: NumericGridInput
    red: AlignedBandData
    green: AlignedBandData
    blue: AlignedBandData
    nir: AlignedBandData
    ndvi: NDVIResult
    dem_invalid_mask: BoolGridInput | None = None


@dataclass(frozen=True, slots=True)
class StackChannel:
    """One normalized channel in physical model order."""

    index: int
    name: str
    dtype: str
    values: NumericGrid


@dataclass(frozen=True, slots=True)
class InputStack:
    """Complete channels-first input stack ready for model inference."""

    schema_version: str
    model_id: str
    model_version: str
    target_grid: GridSpec
    channels: tuple[StackChannel, ...]
    invalid_mask: MaskGrid
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    @property
    def values(self) -> tuple[NumericGrid, ...]:
        """Return stack values as [channels, height, width]."""
        return tuple(channel.values for channel in self.channels)

    @property
    def channel_order(self) -> tuple[str, ...]:
        """Return channel names in physical stack order."""
        return tuple(channel.name for channel in self.channels)

    @property
    def shape(self) -> tuple[int, int, int]:
        """Return stack shape as [channels, height, width]."""
        return (len(self.channels), self.target_grid.height, self.target_grid.width)


class StackBuilder:
    """Compose the 7-channel DeepDEM/FABDEM/Sentinel-2 input stack."""

    def __init__(self, schema: ModelInputSchema | None = None) -> None:
        self._schema = schema or load_default_input_schema()

    @property
    def schema(self) -> ModelInputSchema:
        """Return the model input schema used as the channel source of truth."""
        return self._schema

    def build(self, request: StackBuilderRequest) -> InputStack:
        """Build a normalized stack from already aligned grids and assets."""
        shape = (request.target_grid.height, request.target_grid.width)
        dem = _normalize_numeric_grid(request.dem_base, "dem_base", shape)
        red = _normalize_band_grid("red", request.red, shape)
        green = _normalize_band_grid("green", request.green, shape)
        blue = _normalize_band_grid("blue", request.blue, shape)
        nir = _normalize_band_grid("nir", request.nir, shape)
        ndvi = _normalize_numeric_grid(request.ndvi.values, "ndvi", shape)
        ndvi_mask = _ensure_mask_shape(request.ndvi.mask, shape, "ndvi.mask")

        dem_invalid_mask = _normalize_optional_mask(
            request.dem_invalid_mask, shape, "dem_invalid_mask"
        )
        red_invalid_mask = _normalize_optional_mask(
            request.red.invalid_mask, shape, "red.invalid_mask"
        )
        green_invalid_mask = _normalize_optional_mask(
            request.green.invalid_mask, shape, "green.invalid_mask"
        )
        blue_invalid_mask = _normalize_optional_mask(
            request.blue.invalid_mask, shape, "blue.invalid_mask"
        )
        nir_invalid_mask = _normalize_optional_mask(
            request.nir.invalid_mask, shape, "nir.invalid_mask"
        )

        grids_by_channel = {
            "dem_base": dem,
            "red": red,
            "green": green,
            "blue": blue,
            "nir": nir,
            "ndvi": ndvi,
            "nodata_mask": _build_validity_mask_channel(dem_invalid_mask),
        }
        masks_by_channel = {
            "dem_base": dem_invalid_mask,
            "red": _combine_masks(shape, dem_invalid_mask, red_invalid_mask),
            "green": _combine_masks(shape, dem_invalid_mask, green_invalid_mask),
            "blue": _combine_masks(shape, dem_invalid_mask, blue_invalid_mask),
            "nir": _combine_masks(shape, dem_invalid_mask, nir_invalid_mask),
            "ndvi": _combine_masks(shape, dem_invalid_mask, ndvi_mask),
            "nodata_mask": dem_invalid_mask,
        }

        channels: list[StackChannel] = []
        for channel_spec in self._schema.channels:
            raw_grid = grids_by_channel[channel_spec.name]
            values = _prepare_channel_values(
                channel_name=channel_spec.name,
                grid=raw_grid,
                invalid_mask=masks_by_channel[channel_spec.name],
                channel_scale=channel_spec.scale,
            )
            channels.append(
                StackChannel(
                    index=channel_spec.index,
                    name=channel_spec.name,
                    dtype=channel_spec.dtype,
                    values=values,
                )
            )

        stack = InputStack(
            schema_version=self._schema.schema_version,
            model_id=self._schema.model_id,
            model_version=self._schema.model_version,
            target_grid=request.target_grid,
            channels=tuple(channels),
            invalid_mask=dem_invalid_mask,
            metadata={
                "source_raster_crs": request.raster_spec.crs,
                "schema_channel_order": self._schema.channel_order,
                "array_layout": self._schema.array_layout,
                "shape": (self._schema.channel_count, shape[0], shape[1]),
            },
        )
        _ensure_stack_integrity(stack)
        return stack


def _normalize_band_grid(
    channel_name: str,
    band: AlignedBandData,
    expected_shape: tuple[int, int],
) -> NumericGrid:
    expected_band_id = _EXPECTED_SENTINEL_BANDS_BY_CHANNEL[channel_name]
    if band.asset.band_id != expected_band_id:
        raise _invalid_stack(
            "Sentinel-2 band asset does not match the expected model channel.",
            {
                "channel": channel_name,
                "expected_band_id": expected_band_id,
                "actual_band_id": band.asset.band_id,
            },
        )
    return _normalize_numeric_grid(band.values, channel_name, expected_shape)


def _normalize_numeric_grid(
    grid: NumericGridInput,
    name: str,
    expected_shape: tuple[int, int],
) -> NumericGrid:
    if not grid:
        raise _invalid_stack(f"{name} grid must not be empty.", {"channel": name})

    rows: list[tuple[float, ...]] = []
    expected_height, expected_width = expected_shape
    if len(grid) != expected_height:
        raise _invalid_stack(
            f"{name} grid height does not match target grid height.",
            {"channel": name, "expected_height": expected_height, "actual_height": len(grid)},
        )

    for row_index, row in enumerate(grid):
        if len(row) != expected_width:
            raise _invalid_stack(
                f"{name} grid width does not match target grid width.",
                {
                    "channel": name,
                    "row_index": row_index,
                    "expected_width": expected_width,
                    "actual_width": len(row),
                },
            )
        rows.append(tuple(float(value) for value in row))
    return tuple(rows)


def _normalize_optional_mask(
    mask: BoolGridInput | None,
    expected_shape: tuple[int, int],
    name: str,
) -> MaskGrid:
    if mask is None:
        height, width = expected_shape
        return tuple(tuple(False for _ in range(width)) for _ in range(height))
    normalized = tuple(tuple(bool(value) for value in row) for row in mask)
    return _ensure_mask_shape(normalized, expected_shape, name)


def _ensure_mask_shape(mask: MaskGrid, expected_shape: tuple[int, int], name: str) -> MaskGrid:
    expected_height, expected_width = expected_shape
    if len(mask) != expected_height:
        raise _invalid_stack(
            f"{name} height does not match target grid height.",
            {"mask": name, "expected_height": expected_height, "actual_height": len(mask)},
        )
    for row_index, row in enumerate(mask):
        if len(row) != expected_width:
            raise _invalid_stack(
                f"{name} width does not match target grid width.",
                {
                    "mask": name,
                    "row_index": row_index,
                    "expected_width": expected_width,
                    "actual_width": len(row),
                },
            )
    return mask


def _combine_masks(expected_shape: tuple[int, int], *masks: MaskGrid) -> MaskGrid:
    height, width = expected_shape
    return tuple(
        tuple(any(mask[row_index][col_index] for mask in masks) for col_index in range(width))
        for row_index in range(height)
    )


def _build_validity_mask_channel(invalid_mask: MaskGrid) -> NumericGrid:
    return tuple(tuple(0.0 if is_invalid else 1.0 for is_invalid in row) for row in invalid_mask)


def _prepare_channel_values(
    *,
    channel_name: str,
    grid: NumericGrid,
    invalid_mask: MaskGrid,
    channel_scale: Mapping[str, Any],
) -> NumericGrid:
    if channel_name == "nodata_mask":
        return grid

    factor = _scale_factor(channel_name, channel_scale)
    rows: list[tuple[float, ...]] = []
    bounds = _value_bounds(channel_scale)
    for row_index, row in enumerate(grid):
        output_row: list[float] = []
        for col_index, value in enumerate(row):
            if invalid_mask[row_index][col_index]:
                output_row.append(0.0)
                continue
            if not math.isfinite(value):
                raise _invalid_stack(
                    "Input stack contains NaN or Inf outside the nodata mask.",
                    {"channel": channel_name, "row": row_index, "col": col_index},
                )
            scaled_value = value * factor
            if bounds is not None:
                min_value, max_value = bounds
                if not min_value <= scaled_value <= max_value:
                    raise _invalid_stack(
                        "Input stack channel value is outside the configured schema bounds.",
                        {
                            "channel": channel_name,
                            "row": row_index,
                            "col": col_index,
                            "value": scaled_value,
                            "min": min_value,
                            "max": max_value,
                        },
                    )
            output_row.append(scaled_value)
        rows.append(tuple(output_row))
    return tuple(rows)


def _scale_factor(channel_name: str, channel_scale: Mapping[str, Any]) -> float:
    scale_type = channel_scale.get("type")
    if scale_type == "sentinel2_reflectance_scale_factor":
        return _required_float(channel_scale.get("factor"), f"{channel_name}.scale.factor")
    return 1.0


def _value_bounds(channel_scale: Mapping[str, Any]) -> tuple[float, float] | None:
    if channel_scale.get("type") != "bounded_index":
        return None
    min_value = _required_float(channel_scale.get("min"), "scale.min")
    max_value = _required_float(channel_scale.get("max"), "scale.max")
    return (min_value, max_value)


def _required_float(value: object, field_name: str) -> float:
    if isinstance(value, bool) or value is None:
        raise _invalid_stack(
            "Numeric scale field must be a number.",
            {"field": field_name, "value": value},
        )
    if isinstance(value, int | float | str):
        return float(value)
    raise _invalid_stack(
        "Numeric scale field must be a number.",
        {"field": field_name, "value_type": type(value).__name__},
    )


def _ensure_stack_integrity(stack: InputStack) -> None:
    if stack.shape != (7, stack.target_grid.height, stack.target_grid.width):
        raise _invalid_stack(
            "Input stack shape does not match the 7-channel model contract.",
            {"shape": stack.shape},
        )
    for channel in stack.channels:
        if len(channel.values) != stack.target_grid.height:
            raise _invalid_stack(
                "Input stack channel height does not match target grid.",
                {"channel": channel.name},
            )
        for row_index, row in enumerate(channel.values):
            if len(row) != stack.target_grid.width:
                raise _invalid_stack(
                    "Input stack channel width does not match target grid.",
                    {"channel": channel.name, "row_index": row_index},
                )
            for col_index, value in enumerate(row):
                if not math.isfinite(value):
                    raise _invalid_stack(
                        "Input stack contains non-finite values.",
                        {"channel": channel.name, "row": row_index, "col": col_index},
                    )


def _invalid_stack(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_INPUT_STACK,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "AlignedBandData",
    "InputStack",
    "StackBuilder",
    "StackBuilderRequest",
    "StackChannel",
]
