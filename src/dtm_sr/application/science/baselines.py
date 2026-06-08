"""Deterministic interpolation baselines for scientific benchmarking."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelGrid, ModelGridInput, ModelOutput
from dtm_sr.domain import GridSpec

Number = int | float


class BaselineMethod(StrEnum):
    """Supported interpolation-only baseline methods."""

    BILINEAR = "bilinear"
    BICUBIC = "bicubic"


class HydroConditioningMethod(StrEnum):
    """Optional classic post-processing, kept separate from interpolation."""

    NONE = "none"
    SIMPLE_DEPRESSION_FILL = "simple_depression_fill"


@dataclass(frozen=True, slots=True)
class BaselineConfig:
    """Reproducible configuration for one baseline output."""

    method: BaselineMethod = BaselineMethod.BILINEAR
    hydro_conditioning: HydroConditioningMethod = HydroConditioningMethod.NONE
    seed: int = 0
    model_id: str = "baseline-fabdem-30m-to-10m"
    model_version: str = "0.1.0"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "method", BaselineMethod(self.method))
        object.__setattr__(
            self,
            "hydro_conditioning",
            HydroConditioningMethod(self.hydro_conditioning),
        )
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))
        if not self.model_id.strip():
            raise _invalid_baseline("Baseline model_id must not be empty.", {"field": "model_id"})
        if not self.model_version.strip():
            raise _invalid_baseline(
                "Baseline model_version must not be empty.",
                {"field": "model_version"},
            )


@dataclass(frozen=True, slots=True)
class BaselineResult:
    """Baseline output plus comparable metadata."""

    output: ModelOutput
    method: BaselineMethod
    hydro_conditioning: HydroConditioningMethod
    metadata: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


class DEMBaselineBuilder:
    """Build deterministic FABDEM interpolation baselines on a target grid."""

    def run(
        self,
        *,
        source_values: ModelGridInput,
        source_grid: GridSpec,
        target_grid: GridSpec,
        config: BaselineConfig | None = None,
    ) -> BaselineResult:
        """Create a baseline raster on the same grid used by the model output."""
        resolved_config = config or BaselineConfig()
        normalized_source = _normalize_grid(source_values, "source_values")
        if source_grid.crs != target_grid.crs:
            raise _invalid_baseline(
                "Baseline source and target grids must use the same CRS.",
                {"source_crs": source_grid.crs, "target_crs": target_grid.crs},
            )

        if resolved_config.method is BaselineMethod.BILINEAR:
            values = _resample_bilinear(normalized_source, target_grid.height, target_grid.width)
        elif resolved_config.method is BaselineMethod.BICUBIC:
            values = _resample_bicubic(normalized_source, target_grid.height, target_grid.width)
        else:  # pragma: no cover - enum normalization protects this branch.
            raise _invalid_baseline(
                "Unsupported baseline method.",
                {"method": resolved_config.method.value},
            )

        conditioned_values = _apply_hydro_conditioning(values, resolved_config.hydro_conditioning)
        metadata = {
            "benchmark_component": "baseline",
            "method": resolved_config.method.value,
            "interpolation_method": resolved_config.method.value,
            "hydro_conditioning": resolved_config.hydro_conditioning.value,
            "hydro_conditioning_is_separate_from_interpolation": True,
            "seed": resolved_config.seed,
            "source_grid": _grid_metadata(source_grid),
            "target_grid": _grid_metadata(target_grid),
            **dict(resolved_config.metadata),
        }
        output = ModelOutput(
            model_id=resolved_config.model_id,
            model_version=resolved_config.model_version,
            target_grid=target_grid,
            values=conditioned_values,
            metadata=metadata,
        )
        return BaselineResult(
            output=output,
            method=resolved_config.method,
            hydro_conditioning=resolved_config.hydro_conditioning,
            metadata=metadata,
        )


def _resample_bilinear(source: ModelGrid, target_height: int, target_width: int) -> ModelGrid:
    return tuple(
        tuple(
            _bilinear_sample(source, *_source_coordinate(row, col, target_height, target_width))
            for col in range(target_width)
        )
        for row in range(target_height)
    )


def _resample_bicubic(source: ModelGrid, target_height: int, target_width: int) -> ModelGrid:
    return tuple(
        tuple(
            _bicubic_sample(source, *_source_coordinate(row, col, target_height, target_width))
            for col in range(target_width)
        )
        for row in range(target_height)
    )


def _source_coordinate(
    target_row: int,
    target_col: int,
    target_height: int,
    target_width: int,
) -> tuple[float, float]:
    source_height = max(target_height, 1)
    source_width = max(target_width, 1)
    # Values are overwritten by callers through source grid shape in sampling helpers.
    return (
        float(target_row) / max(source_height - 1, 1),
        float(target_col) / max(source_width - 1, 1),
    )


def _scale_coordinate(index_ratio: float, source_size: int) -> float:
    return index_ratio * max(source_size - 1, 0)


def _bilinear_sample(source: ModelGrid, row_ratio: float, col_ratio: float) -> float:
    row = _scale_coordinate(row_ratio, len(source))
    col = _scale_coordinate(col_ratio, len(source[0]))
    row0 = int(row)
    col0 = int(col)
    row1 = min(row0 + 1, len(source) - 1)
    col1 = min(col0 + 1, len(source[0]) - 1)
    dr = row - row0
    dc = col - col0
    top = (source[row0][col0] * (1.0 - dc)) + (source[row0][col1] * dc)
    bottom = (source[row1][col0] * (1.0 - dc)) + (source[row1][col1] * dc)
    return (top * (1.0 - dr)) + (bottom * dr)


def _bicubic_sample(source: ModelGrid, row_ratio: float, col_ratio: float) -> float:
    row = _scale_coordinate(row_ratio, len(source))
    col = _scale_coordinate(col_ratio, len(source[0]))
    row_base = int(row)
    col_base = int(col)
    row_fraction = row - row_base
    col_fraction = col - col_base
    interpolated_rows = []
    for row_offset in (-1, 0, 1, 2):
        samples = [
            _grid_value(source, row_base + row_offset, col_base + col_offset)
            for col_offset in (-1, 0, 1, 2)
        ]
        interpolated_rows.append(_cubic_interpolate(samples, col_fraction))
    return _cubic_interpolate(interpolated_rows, row_fraction)


def _cubic_interpolate(values: Sequence[float], fraction: float) -> float:
    p0, p1, p2, p3 = values
    return 0.5 * (
        (2.0 * p1)
        + ((-p0 + p2) * fraction)
        + ((2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * fraction * fraction)
        + ((-p0 + 3.0 * p1 - 3.0 * p2 + p3) * fraction * fraction * fraction)
    )


def _grid_value(source: ModelGrid, row: int, col: int) -> float:
    clamped_row = min(max(row, 0), len(source) - 1)
    clamped_col = min(max(col, 0), len(source[0]) - 1)
    return source[clamped_row][clamped_col]


def _apply_hydro_conditioning(
    values: ModelGrid,
    method: HydroConditioningMethod,
) -> ModelGrid:
    if method is HydroConditioningMethod.NONE:
        return values
    if method is HydroConditioningMethod.SIMPLE_DEPRESSION_FILL:
        return _simple_depression_fill(values)
    raise _invalid_baseline("Unsupported hydro-conditioning method.", {"method": method.value})


def _simple_depression_fill(values: ModelGrid) -> ModelGrid:
    rows = [list(row) for row in values]
    height = len(rows)
    width = len(rows[0])
    for row in range(1, height - 1):
        for col in range(1, width - 1):
            neighbors = [
                rows[row - 1][col],
                rows[row + 1][col],
                rows[row][col - 1],
                rows[row][col + 1],
            ]
            minimum_neighbor = min(neighbors)
            if rows[row][col] < minimum_neighbor:
                rows[row][col] = minimum_neighbor
    return tuple(tuple(float(value) for value in row) for row in rows)


def _normalize_grid(values: ModelGridInput, grid_name: str) -> ModelGrid:
    if not values:
        raise _invalid_baseline("Baseline grid must contain at least one row.", {"grid": grid_name})
    width = len(values[0])
    if width == 0:
        raise _invalid_baseline("Baseline grid rows must not be empty.", {"grid": grid_name})
    rows: list[tuple[float, ...]] = []
    for row_index, row in enumerate(values):
        if len(row) != width:
            raise _invalid_baseline(
                "Baseline grid must be rectangular.",
                {"grid": grid_name, "row_index": row_index},
            )
        rows.append(tuple(float(value) for value in row))
    return tuple(rows)


def _grid_metadata(grid: GridSpec) -> dict[str, Any]:
    return {
        "crs": grid.crs,
        "transform": grid.transform,
        "width": grid.width,
        "height": grid.height,
        "resolution": grid.resolution,
    }


def _invalid_baseline(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_REQUEST,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "BaselineConfig",
    "BaselineMethod",
    "BaselineResult",
    "DEMBaselineBuilder",
    "HydroConditioningMethod",
]
