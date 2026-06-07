"""Robust NDVI calculation and masking for Sentinel-2 auxiliary bands."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode

NumericRow = Sequence[float | int]
NumericGridInput = Sequence[NumericRow]
BoolRow = Sequence[bool]
BoolGridInput = Sequence[BoolRow]
NumericGrid = tuple[tuple[float, ...], ...]
MaskGrid = tuple[tuple[bool, ...], ...]

DEFAULT_NDVI_EPSILON = 1.0e-6


@dataclass(frozen=True, slots=True)
class NDVIStatistics:
    """Summary statistics for valid NDVI pixels.

    Masked pixels are excluded from min, max and mean. When all pixels are
    masked, numeric statistics are `None` and counts still describe the raster.
    """

    min_value: float | None
    max_value: float | None
    mean_value: float | None
    valid_pixel_count: int
    masked_pixel_count: int
    total_pixel_count: int


@dataclass(frozen=True, slots=True)
class NDVIResult:
    """NDVI values, final invalid mask and QA-oriented statistics.

    The mask uses `True` for invalid pixels. Invalid pixels include explicit
    nodata, cloud mask and non-finite input values. NDVI values are finite for
    every cell; masked cells are filled with 0.0 and must be interpreted through
    the mask.
    """

    values: NumericGrid
    mask: MaskGrid
    statistics: NDVIStatistics


class NDVICalculator:
    """Compute NDVI from red and NIR grids with deterministic mask propagation."""

    def __init__(self, *, epsilon: float = DEFAULT_NDVI_EPSILON) -> None:
        if not math.isfinite(epsilon) or epsilon <= 0:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_NDVI_INPUT,
                "NDVI epsilon must be a finite positive number.",
                {"epsilon": epsilon},
                retryable=False,
            )
        self._epsilon = epsilon

    def calculate(
        self,
        *,
        red: NumericGridInput,
        nir: NumericGridInput,
        red_nodata_mask: BoolGridInput | None = None,
        nir_nodata_mask: BoolGridInput | None = None,
        cloud_mask: BoolGridInput | None = None,
    ) -> NDVIResult:
        """Calculate NDVI and propagate nodata/cloud masks.

        The final mask is the logical OR of red nodata, NIR nodata, cloud mask
        and any non-finite input cell. The NDVI formula is `(nir - red) / (nir + red)`
        with epsilon-protected denominator and final clipping to [-1, 1].
        """
        red_grid = _normalize_numeric_grid(red, "red")
        nir_grid = _normalize_numeric_grid(nir, "nir")
        shape = _shape(red_grid)
        _ensure_shape(nir_grid, shape, "nir")

        red_mask = _normalize_optional_mask(red_nodata_mask, shape, "red_nodata_mask")
        nir_mask = _normalize_optional_mask(nir_nodata_mask, shape, "nir_nodata_mask")
        cloud = _normalize_optional_mask(cloud_mask, shape, "cloud_mask")

        result_rows: list[tuple[float, ...]] = []
        mask_rows: list[tuple[bool, ...]] = []
        valid_values: list[float] = []
        masked_pixel_count = 0

        for row_index, red_row in enumerate(red_grid):
            value_row: list[float] = []
            mask_row: list[bool] = []
            for col_index, red_value in enumerate(red_row):
                nir_value = nir_grid[row_index][col_index]
                is_masked = (
                    red_mask[row_index][col_index]
                    or nir_mask[row_index][col_index]
                    or cloud[row_index][col_index]
                    or not math.isfinite(red_value)
                    or not math.isfinite(nir_value)
                )
                if is_masked:
                    value_row.append(0.0)
                    mask_row.append(True)
                    masked_pixel_count += 1
                    continue

                ndvi = _safe_ndvi(red_value=red_value, nir_value=nir_value, epsilon=self._epsilon)
                value_row.append(ndvi)
                mask_row.append(False)
                valid_values.append(ndvi)

            result_rows.append(tuple(value_row))
            mask_rows.append(tuple(mask_row))

        total_pixel_count = shape[0] * shape[1]
        return NDVIResult(
            values=tuple(result_rows),
            mask=tuple(mask_rows),
            statistics=_build_statistics(
                valid_values=valid_values,
                masked_pixel_count=masked_pixel_count,
                total_pixel_count=total_pixel_count,
            ),
        )


def _normalize_numeric_grid(grid: NumericGridInput, name: str) -> NumericGrid:
    if not grid:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_NDVI_INPUT,
            f"{name} grid must not be empty.",
            {"field": name},
            retryable=False,
        )

    rows: list[tuple[float, ...]] = []
    expected_width: int | None = None
    for row_index, row in enumerate(grid):
        if not row:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_NDVI_INPUT,
                f"{name} grid rows must not be empty.",
                {"field": name, "row_index": row_index},
                retryable=False,
            )
        numeric_row = tuple(float(value) for value in row)
        if expected_width is None:
            expected_width = len(numeric_row)
        elif len(numeric_row) != expected_width:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_NDVI_INPUT,
                f"{name} grid must be rectangular.",
                {
                    "field": name,
                    "row_index": row_index,
                    "expected_width": expected_width,
                    "actual_width": len(numeric_row),
                },
                retryable=False,
            )
        rows.append(numeric_row)
    return tuple(rows)


def _normalize_optional_mask(
    mask: BoolGridInput | None,
    shape: tuple[int, int],
    name: str,
) -> MaskGrid:
    if mask is None:
        return tuple(tuple(False for _ in range(shape[1])) for _ in range(shape[0]))
    normalized = tuple(tuple(bool(value) for value in row) for row in mask)
    _ensure_mask_shape(normalized, shape, name)
    return normalized


def _shape(grid: NumericGrid) -> tuple[int, int]:
    return (len(grid), len(grid[0]))


def _ensure_shape(grid: NumericGrid, expected_shape: tuple[int, int], name: str) -> None:
    actual_shape = _shape(grid)
    if actual_shape != expected_shape:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_NDVI_INPUT,
            f"{name} grid shape does not match red grid shape.",
            {"field": name, "expected_shape": expected_shape, "actual_shape": actual_shape},
            retryable=False,
        )


def _ensure_mask_shape(mask: MaskGrid, expected_shape: tuple[int, int], name: str) -> None:
    actual_shape = (len(mask), len(mask[0]) if mask else 0)
    if actual_shape != expected_shape:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_NDVI_INPUT,
            f"{name} shape does not match band grid shape.",
            {"field": name, "expected_shape": expected_shape, "actual_shape": actual_shape},
            retryable=False,
        )
    expected_width = expected_shape[1]
    for row_index, row in enumerate(mask):
        if len(row) != expected_width:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_NDVI_INPUT,
                f"{name} must be rectangular.",
                {
                    "field": name,
                    "row_index": row_index,
                    "expected_width": expected_width,
                    "actual_width": len(row),
                },
                retryable=False,
            )


def _safe_ndvi(*, red_value: float, nir_value: float, epsilon: float) -> float:
    denominator = nir_value + red_value
    if abs(denominator) < epsilon:
        denominator = epsilon if denominator >= 0 else -epsilon
    raw_value = (nir_value - red_value) / denominator
    return max(-1.0, min(1.0, raw_value))


def _build_statistics(
    *,
    valid_values: Sequence[float],
    masked_pixel_count: int,
    total_pixel_count: int,
) -> NDVIStatistics:
    valid_pixel_count = len(valid_values)
    if not valid_values:
        return NDVIStatistics(
            min_value=None,
            max_value=None,
            mean_value=None,
            valid_pixel_count=0,
            masked_pixel_count=masked_pixel_count,
            total_pixel_count=total_pixel_count,
        )
    return NDVIStatistics(
        min_value=min(valid_values),
        max_value=max(valid_values),
        mean_value=sum(valid_values) / valid_pixel_count,
        valid_pixel_count=valid_pixel_count,
        masked_pixel_count=masked_pixel_count,
        total_pixel_count=total_pixel_count,
    )


__all__ = [
    "DEFAULT_NDVI_EPSILON",
    "MaskGrid",
    "NDVICalculator",
    "NDVIResult",
    "NDVIStatistics",
    "NumericGrid",
]
