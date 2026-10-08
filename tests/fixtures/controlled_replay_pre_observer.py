"""Frozen pre-observer operations from commit 4bffa86; test reference only.

No model architecture, forward or preprocessing is duplicated here.
"""

from __future__ import annotations

import math
from importlib import import_module
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelOutput
from dtm_sr.application.processing import InputStack
from dtm_sr.domain import AreaOfInterest, GridSpec
from dtm_sr.infrastructure.raster.chunked_executor import (
    DEFAULT_MOSAIC_EDGE_NODATA_WIDTH_PIXELS,
    _affine_from_grid,
    _aoi_bounds_for_crs,
    _bounds_polygon,
    _edge_distance_grid,
    _near_zero_missing_threshold,
    _numpy,
    _rasterio_warp,
    _window_for_bounds,
)
from dtm_sr.infrastructure.raster.crs_utils import normalize_crs_for_rasterio


def finalize_residual_model_output(
    *,
    stack: InputStack,
    raw_output: ModelOutput,
    output_precision_decimals: int = 2,
    max_abs_residual_m: float = 50.0,
) -> ModelOutput:
    """Convert model residual output into a final DEM in meters.

    The DeepDEM/FABDEM/Sentinel-2 v0 contract declares a single residual output
    channel. Real model runners therefore emit a residual correction grid, while
    the final user artifact must be an absolute DEM/DTM grid in meters. The CI
    fake model already emits an absolute DEM and is kept as a pass-through to
    preserve deterministic legacy tests.
    """
    if _is_absolute_dem_output(raw_output):
        return raw_output

    dem_base = _stack_channel_values(stack, "dem_base")
    residual = raw_output.values
    rejected_residual_count = 0
    nodata_count = 0
    rows: list[tuple[float, ...]] = []
    for row_index, (base_row, residual_row) in enumerate(zip(dem_base, residual, strict=True)):
        output_row: list[float] = []
        for col_index, (base_value, residual_value) in enumerate(
            zip(base_row, residual_row, strict=True)
        ):
            if stack.invalid_mask[row_index][col_index]:
                output_row.append(-9999.0)
                nodata_count += 1
                continue
            correction = float(residual_value)
            if not math.isfinite(correction) or abs(correction) > max_abs_residual_m:
                correction = 0.0
                rejected_residual_count += 1
            output_row.append(round(float(base_value) + correction, output_precision_decimals))
        rows.append(tuple(output_row))
    values = tuple(rows)
    raw_stats = _grid_statistics(residual)
    final_stats = _grid_statistics(values)
    metadata = {
        **dict(raw_output.metadata),
        "raw_model_output_semantics": raw_output.metadata.get(
            "output_semantics",
            "residual_dem_meters",
        ),
        "output_semantics": "absolute_dem_meters",
        "postprocessing": {
            "operation": "dem_base_plus_model_residual",
            "base_channel": "dem_base",
            "residual_unit": "meter",
            "output_unit": "meter",
            "output_precision_decimals": output_precision_decimals,
            "max_abs_residual_m": max_abs_residual_m,
            "rejected_residual_pixel_count": rejected_residual_count,
            "nodata_pixel_count": nodata_count,
        },
        "raw_model_output_statistics": raw_stats,
        "final_model_output_statistics": final_stats,
    }
    return ModelOutput(
        model_id=raw_output.model_id,
        model_version=raw_output.model_version,
        target_grid=raw_output.target_grid,
        values=values,
        metadata=metadata,
    )


def _is_absolute_dem_output(output: ModelOutput) -> bool:
    explicit_semantics = str(output.metadata.get("output_semantics", "")).lower()
    if explicit_semantics in {"absolute_dem_meters", "dem_meters", "absolute_dem"}:
        return True
    return output.model_id.startswith("fake-")


def _stack_channel_values(stack: InputStack, channel_name: str) -> tuple[tuple[float, ...], ...]:
    try:
        channel_index = stack.channel_order.index(channel_name)
    except ValueError as exc:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_INPUT_STACK,
            "Required stack channel for model output post-processing is missing.",
            {"channel": channel_name, "channel_order": stack.channel_order},
            retryable=False,
        ) from exc
    return tuple(tuple(float(value) for value in row) for row in stack.values[channel_index])


def _grid_statistics(values: Any) -> dict[str, float | int]:
    count = 0
    mean = 0.0
    m2 = 0.0
    min_value: float | None = None
    max_value: float | None = None
    for row in values:
        for raw_value in row:
            value = float(raw_value)
            count += 1
            min_value = value if min_value is None else min(min_value, value)
            max_value = value if max_value is None else max(max_value, value)
            delta = value - mean
            mean += delta / count
            m2 += delta * (value - mean)
    variance = m2 / count if count else 0.0
    return {
        "count": count,
        "min": float(min_value if min_value is not None else 0.0),
        "max": float(max_value if max_value is not None else 0.0),
        "mean": mean,
        "std": variance**0.5,
    }


def _blend_chunk_with_feather(
    *,
    dataset: Any,
    chunk_aoi: AreaOfInterest,
    target_grid: GridSpec,
    mosaic: Any,
    filled: Any,
    weight_sums: Any,
    nodata: float,
) -> None:
    """Blend one expanded chunk using distance-to-edge feather weights."""
    np = _numpy()
    warp = _rasterio_warp()
    features = import_module("rasterio.features")
    windows = import_module("rasterio.windows")
    enums = import_module("rasterio.enums")

    source_nodata = float(dataset.nodata) if dataset.nodata is not None else nodata

    source_data = dataset.read(
        1,
        out_dtype="float32",
    )

    near_zero_threshold = _near_zero_missing_threshold(
        source_data,
        source_nodata,
        np,
    )

    source_edge_distance = _edge_distance_grid(
        int(dataset.height),
        int(dataset.width),
        np,
    )

    edge_region = source_edge_distance <= DEFAULT_MOSAIC_EDGE_NODATA_WIDTH_PIXELS

    near_zero_artifact = edge_region & (np.abs(source_data) <= near_zero_threshold)

    source_valid = np.isfinite(source_data) & (source_data != source_nodata) & ~near_zero_artifact

    source_bounds = _aoi_bounds_for_crs(
        chunk_aoi,
        str(dataset.crs),
    )

    source_mask = features.geometry_mask(
        [_bounds_polygon(source_bounds)],
        out_shape=(
            int(dataset.height),
            int(dataset.width),
        ),
        transform=dataset.transform,
        invert=True,
        all_touched=True,
    )

    source_valid &= source_mask

    source = np.where(
        source_valid,
        source_data,
        nodata,
    ).astype("float32")

    # Quanto mais distante da borda do chunk,
    # maior a confianÃ§a/peso da prediÃ§Ã£o.
    source_weight = np.where(
        source_valid,
        source_edge_distance + 1.0,
        0.0,
    ).astype("float32")

    target_bounds = _aoi_bounds_for_crs(
        chunk_aoi,
        target_grid.crs,
    )

    window = _window_for_bounds(
        target_bounds,
        target_grid,
    )

    if int(window.width) <= 0 or int(window.height) <= 0:
        return

    target_transform = windows.transform(
        window,
        _affine_from_grid(target_grid),
    )

    destination = np.full(
        (int(window.height), int(window.width)),
        nodata,
        dtype="float32",
    )

    destination_weight = np.zeros(
        (int(window.height), int(window.width)),
        dtype="float32",
    )

    warp.reproject(
        source=source,
        destination=destination,
        src_transform=dataset.transform,
        src_crs=normalize_crs_for_rasterio(str(dataset.crs)),
        src_nodata=nodata,
        dst_transform=target_transform,
        dst_crs=normalize_crs_for_rasterio(target_grid.crs),
        dst_nodata=nodata,
        resampling=enums.Resampling.nearest,
    )

    warp.reproject(
        source=source_weight,
        destination=destination_weight,
        src_transform=dataset.transform,
        src_crs=normalize_crs_for_rasterio(str(dataset.crs)),
        src_nodata=0.0,
        dst_transform=target_transform,
        dst_crs=normalize_crs_for_rasterio(target_grid.crs),
        dst_nodata=0.0,
        resampling=enums.Resampling.bilinear,
    )

    row_start = int(window.row_off)
    row_end = row_start + int(window.height)
    col_start = int(window.col_off)
    col_end = col_start + int(window.width)

    valid = (
        np.isfinite(destination)
        & (destination != nodata)
        & np.isfinite(destination_weight)
        & (destination_weight > 0.0)
    )

    if not bool(valid.any()):
        return

    target = mosaic[
        row_start:row_end,
        col_start:col_end,
    ]

    target_filled = filled[
        row_start:row_end,
        col_start:col_end,
    ]

    target_weight_sums = weight_sums[
        row_start:row_end,
        col_start:col_end,
    ]

    old_weight = target_weight_sums[valid]
    new_weight = destination_weight[valid]

    old_value = np.where(
        target_filled[valid],
        target[valid],
        0.0,
    )

    combined_weight = old_weight + new_weight

    target[valid] = ((old_value * old_weight) + (destination[valid] * new_weight)) / combined_weight

    target_weight_sums[valid] = combined_weight
    target_filled[valid] = True
