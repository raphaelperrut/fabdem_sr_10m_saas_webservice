"""Altimetric and geomorphological metrics for benchmark reports."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelGrid, ModelGridInput, ModelOutput
from dtm_sr.domain import GridSpec

MaskGridInput = Sequence[Sequence[bool | int | float]]


@dataclass(frozen=True, slots=True)
class ElevationMetrics:
    """Altimetric error metrics."""

    mae: float
    rmse: float
    median_error: float
    mad: float
    sample_count: int


@dataclass(frozen=True, slots=True)
class GeomorphologicalMetrics:
    """Shape-oriented terrain metrics."""

    slope_mae: float
    curvature_mae: float
    roughness_mae: float
    sample_count: int


@dataclass(frozen=True, slots=True)
class BenchmarkMetricReport:
    """Combined benchmark metric report with explicit metric groups."""

    schema_version: str
    metric_family: str
    elevation: ElevationMetrics
    geomorphology: GeomorphologicalMetrics
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return {
            "schema_version": self.schema_version,
            "metric_family": self.metric_family,
            "elevation": {
                "mae": self.elevation.mae,
                "rmse": self.elevation.rmse,
                "median_error": self.elevation.median_error,
                "mad": self.elevation.mad,
                "sample_count": self.elevation.sample_count,
            },
            "geomorphology": {
                "slope_mae": self.geomorphology.slope_mae,
                "curvature_mae": self.geomorphology.curvature_mae,
                "roughness_mae": self.geomorphology.roughness_mae,
                "sample_count": self.geomorphology.sample_count,
            },
            "metadata": dict(self.metadata),
        }


class MetricsCalculator:
    """Compute deterministic benchmark metrics while honoring nodata masks."""

    def compare(
        self,
        *,
        candidate: ModelOutput | ModelGridInput,
        reference: ModelOutput | ModelGridInput,
        grid: GridSpec,
        mask: MaskGridInput | None = None,
        nodata_value: float | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> BenchmarkMetricReport:
        """Compare candidate and reference rasters on a shared grid."""
        candidate_grid = _model_values(candidate)
        reference_grid = _model_values(reference)
        _ensure_same_shape(candidate_grid, reference_grid)
        _ensure_grid_shape(candidate_grid, grid)
        valid_cells = _valid_cells(candidate_grid, reference_grid, mask, nodata_value)
        if not valid_cells:
            raise _invalid_metrics("No valid cells available for benchmark metrics.", {})

        errors = [candidate_grid[row][col] - reference_grid[row][col] for row, col in valid_cells]
        absolute_errors = [abs(value) for value in errors]
        elevation = ElevationMetrics(
            mae=sum(absolute_errors) / len(absolute_errors),
            rmse=math.sqrt(sum(value * value for value in errors) / len(errors)),
            median_error=_median(errors),
            mad=_median([abs(value - _median(errors)) for value in errors]),
            sample_count=len(valid_cells),
        )
        geomorphology = GeomorphologicalMetrics(
            slope_mae=_mean_absolute_grid_error(
                _slope_grid(candidate_grid, grid.resolution),
                _slope_grid(reference_grid, grid.resolution),
                valid_cells,
            ),
            curvature_mae=_mean_absolute_grid_error(
                _curvature_grid(candidate_grid, grid.resolution),
                _curvature_grid(reference_grid, grid.resolution),
                valid_cells,
            ),
            roughness_mae=_mean_absolute_grid_error(
                _roughness_grid(candidate_grid),
                _roughness_grid(reference_grid),
                valid_cells,
            ),
            sample_count=len(valid_cells),
        )
        return BenchmarkMetricReport(
            schema_version="benchmark-metrics.v1",
            metric_family="altimetric_and_geomorphological",
            elevation=elevation,
            geomorphology=geomorphology,
            metadata={
                "nodata_value": nodata_value,
                "masked": mask is not None,
                "groups": ["elevation", "geomorphology"],
                **dict(metadata or {}),
            },
        )


class MetricsExport:
    """Serialize benchmark metrics as JSON or CSV tables."""

    def to_json(self, report: BenchmarkMetricReport) -> str:
        """Serialize a metric report to stable JSON."""
        return json.dumps(report.as_dict(), sort_keys=True, indent=2)

    def to_csv(self, report: BenchmarkMetricReport) -> str:
        """Serialize a metric report to a compact metric table."""
        rows = ["group,metric,value"]
        rows.extend(
            [
                f"elevation,mae,{report.elevation.mae}",
                f"elevation,rmse,{report.elevation.rmse}",
                f"elevation,median_error,{report.elevation.median_error}",
                f"elevation,mad,{report.elevation.mad}",
                f"geomorphology,slope_mae,{report.geomorphology.slope_mae}",
                f"geomorphology,curvature_mae,{report.geomorphology.curvature_mae}",
                f"geomorphology,roughness_mae,{report.geomorphology.roughness_mae}",
            ]
        )
        return "\n".join(rows) + "\n"


def _model_values(value: ModelOutput | ModelGridInput) -> ModelGrid:
    if isinstance(value, ModelOutput):
        return _normalize_grid(value.values)
    return _normalize_grid(value)


def _normalize_grid(values: ModelGridInput) -> ModelGrid:
    if not values:
        raise _invalid_metrics("Metric grid must contain at least one row.", {})
    width = len(values[0])
    if width == 0:
        raise _invalid_metrics("Metric grid rows must not be empty.", {})
    rows: list[tuple[float, ...]] = []
    for row_index, row in enumerate(values):
        if len(row) != width:
            raise _invalid_metrics("Metric grid must be rectangular.", {"row_index": row_index})
        rows.append(tuple(float(value) for value in row))
    return tuple(rows)


def _ensure_same_shape(candidate: ModelGrid, reference: ModelGrid) -> None:
    if len(candidate) != len(reference) or len(candidate[0]) != len(reference[0]):
        raise _invalid_metrics(
            "Candidate and reference grids must have identical shapes.",
            {
                "candidate_shape": (len(candidate), len(candidate[0])),
                "reference_shape": (len(reference), len(reference[0])),
            },
        )


def _ensure_grid_shape(values: ModelGrid, grid: GridSpec) -> None:
    if len(values) != grid.height or len(values[0]) != grid.width:
        raise _invalid_metrics(
            "Metric grid shape does not match GridSpec.",
            {"grid_shape": (grid.height, grid.width), "value_shape": (len(values), len(values[0]))},
        )


def _valid_cells(
    candidate: ModelGrid,
    reference: ModelGrid,
    mask: MaskGridInput | None,
    nodata_value: float | None,
) -> tuple[tuple[int, int], ...]:
    cells: list[tuple[int, int]] = []
    for row_index, row in enumerate(candidate):
        for col_index, candidate_value in enumerate(row):
            reference_value = reference[row_index][col_index]
            if mask is not None and not bool(mask[row_index][col_index]):
                continue
            if nodata_value is not None and (
                candidate_value == nodata_value or reference_value == nodata_value
            ):
                continue
            if not math.isfinite(candidate_value) or not math.isfinite(reference_value):
                continue
            cells.append((row_index, col_index))
    return tuple(cells)


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[midpoint]
    return (ordered[midpoint - 1] + ordered[midpoint]) / 2.0


def _slope_grid(values: ModelGrid, resolution: tuple[float, float]) -> ModelGrid:
    resolution_x, resolution_y = resolution
    rows: list[tuple[float, ...]] = []
    for row in range(len(values)):
        output_row: list[float] = []
        for col in range(len(values[0])):
            dz_dx = (_grid_value(values, row, col + 1) - _grid_value(values, row, col - 1)) / (
                2.0 * resolution_x
            )
            dz_dy = (_grid_value(values, row + 1, col) - _grid_value(values, row - 1, col)) / (
                2.0 * resolution_y
            )
            output_row.append(math.sqrt((dz_dx * dz_dx) + (dz_dy * dz_dy)))
        rows.append(tuple(output_row))
    return tuple(rows)


def _curvature_grid(values: ModelGrid, resolution: tuple[float, float]) -> ModelGrid:
    resolution_x, resolution_y = resolution
    rows: list[tuple[float, ...]] = []
    for row in range(len(values)):
        output_row: list[float] = []
        for col in range(len(values[0])):
            center = values[row][col]
            left = _grid_value(values, row, col - 1)
            right = _grid_value(values, row, col + 1)
            up = _grid_value(values, row - 1, col)
            down = _grid_value(values, row + 1, col)
            d2x = (left - (2.0 * center) + right) / (resolution_x * resolution_x)
            d2y = (up - (2.0 * center) + down) / (resolution_y * resolution_y)
            output_row.append(d2x + d2y)
        rows.append(tuple(output_row))
    return tuple(rows)


def _roughness_grid(values: ModelGrid) -> ModelGrid:
    rows: list[tuple[float, ...]] = []
    for row in range(len(values)):
        output_row: list[float] = []
        for col in range(len(values[0])):
            center = values[row][col]
            neighbors = [
                _grid_value(values, row - 1, col),
                _grid_value(values, row + 1, col),
                _grid_value(values, row, col - 1),
                _grid_value(values, row, col + 1),
            ]
            output_row.append(sum(abs(center - value) for value in neighbors) / len(neighbors))
        rows.append(tuple(output_row))
    return tuple(rows)


def _grid_value(values: ModelGrid, row: int, col: int) -> float:
    clamped_row = min(max(row, 0), len(values) - 1)
    clamped_col = min(max(col, 0), len(values[0]) - 1)
    return values[clamped_row][clamped_col]


def _mean_absolute_grid_error(
    candidate: ModelGrid,
    reference: ModelGrid,
    cells: Sequence[tuple[int, int]],
) -> float:
    return sum(abs(candidate[row][col] - reference[row][col]) for row, col in cells) / len(cells)


def _invalid_metrics(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_REQUEST,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "BenchmarkMetricReport",
    "ElevationMetrics",
    "GeomorphologicalMetrics",
    "MaskGridInput",
    "MetricsCalculator",
    "MetricsExport",
]
