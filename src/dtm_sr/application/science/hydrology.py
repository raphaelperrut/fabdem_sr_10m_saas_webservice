"""Optional hydrological and cartographic evaluation when references exist."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

BinaryGridInput = Sequence[Sequence[bool | int | float]]


@dataclass(frozen=True, slots=True)
class HydrologyMetrics:
    """Hydrological network agreement metrics."""

    precision: float
    recall: float
    f1: float
    true_positive: int
    false_positive: int
    false_negative: int
    predicted_disconnections: int
    mean_lateral_distance_cells: float | None
    headwater_recall: float | None


@dataclass(frozen=True, slots=True)
class HydrologyEvaluationReport:
    """Hydrology metric report or explicit skip with warning."""

    schema_version: str
    skipped: bool
    metrics: HydrologyMetrics | None
    warnings: tuple[str, ...]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible report."""
        metrics = None
        if self.metrics is not None:
            metrics = {
                "precision": self.metrics.precision,
                "recall": self.metrics.recall,
                "f1": self.metrics.f1,
                "true_positive": self.metrics.true_positive,
                "false_positive": self.metrics.false_positive,
                "false_negative": self.metrics.false_negative,
                "predicted_disconnections": self.metrics.predicted_disconnections,
                "mean_lateral_distance_cells": self.metrics.mean_lateral_distance_cells,
                "headwater_recall": self.metrics.headwater_recall,
            }
        return {
            "schema_version": self.schema_version,
            "skipped": self.skipped,
            "metrics": metrics,
            "warnings": list(self.warnings),
            "metadata": dict(self.metadata),
        }


class HydrologyEvaluator:
    """Evaluate network utility only when adequate reference data is available."""

    def evaluate(
        self,
        *,
        predicted_network: BinaryGridInput,
        reference_network: BinaryGridInput | None,
        geomorphic_domain: str = "unspecified",
        reference_uncertainty: str | None = None,
    ) -> HydrologyEvaluationReport:
        """Return hydrological metrics or a skip report with an explicit warning."""
        if reference_network is None:
            return HydrologyEvaluationReport(
                schema_version="hydrology-benchmark.v1",
                skipped=True,
                metrics=None,
                warnings=(
                    "Hydrology metrics skipped because no adequate reference network was provided.",
                ),
                metadata={
                    "geomorphic_domain": geomorphic_domain,
                    "reference_uncertainty": reference_uncertainty,
                    "recommendation": "Do not claim downstream hydrological improvement.",
                },
            )

        predicted = _normalize_binary_grid(predicted_network)
        reference = _normalize_binary_grid(reference_network)
        _ensure_same_shape(predicted, reference)
        true_positive = 0
        false_positive = 0
        false_negative = 0
        for row in range(len(predicted)):
            for col in range(len(predicted[0])):
                if predicted[row][col] and reference[row][col]:
                    true_positive += 1
                elif predicted[row][col] and not reference[row][col]:
                    false_positive += 1
                elif not predicted[row][col] and reference[row][col]:
                    false_negative += 1

        precision = _safe_divide(true_positive, true_positive + false_positive)
        recall = _safe_divide(true_positive, true_positive + false_negative)
        f1 = _safe_divide(2.0 * precision * recall, precision + recall)
        predicted_components = _component_count(predicted)
        reference_components = _component_count(reference)
        metrics = HydrologyMetrics(
            precision=precision,
            recall=recall,
            f1=f1,
            true_positive=true_positive,
            false_positive=false_positive,
            false_negative=false_negative,
            predicted_disconnections=max(0, predicted_components - reference_components),
            mean_lateral_distance_cells=_mean_lateral_distance(predicted, reference),
            headwater_recall=_headwater_recall(predicted, reference),
        )
        warnings = _hydrology_warnings(metrics)
        return HydrologyEvaluationReport(
            schema_version="hydrology-benchmark.v1",
            skipped=False,
            metrics=metrics,
            warnings=warnings,
            metadata={
                "geomorphic_domain": geomorphic_domain,
                "reference_uncertainty": reference_uncertainty,
                "reference_required": True,
                "recommendation": _recommendation(metrics),
            },
        )


def _normalize_binary_grid(values: BinaryGridInput) -> tuple[tuple[bool, ...], ...]:
    if not values:
        raise ValueError("Hydrology network grid must contain at least one row.")
    width = len(values[0])
    if width == 0:
        raise ValueError("Hydrology network grid rows must not be empty.")
    rows: list[tuple[bool, ...]] = []
    for row_index, row in enumerate(values):
        if len(row) != width:
            raise ValueError(f"Hydrology network grid must be rectangular at row {row_index}.")
        rows.append(tuple(bool(value) for value in row))
    return tuple(rows)


def _ensure_same_shape(
    predicted: tuple[tuple[bool, ...], ...],
    reference: tuple[tuple[bool, ...], ...],
) -> None:
    if len(predicted) != len(reference) or len(predicted[0]) != len(reference[0]):
        raise ValueError("Predicted and reference networks must have identical shapes.")


def _safe_divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _component_count(grid: tuple[tuple[bool, ...], ...]) -> int:
    visited: set[tuple[int, int]] = set()
    components = 0
    for row in range(len(grid)):
        for col in range(len(grid[0])):
            if not grid[row][col] or (row, col) in visited:
                continue
            components += 1
            queue: deque[tuple[int, int]] = deque([(row, col)])
            visited.add((row, col))
            while queue:
                current_row, current_col = queue.popleft()
                for neighbor in _neighbors(grid, current_row, current_col):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
    return components


def _neighbors(
    grid: tuple[tuple[bool, ...], ...],
    row: int,
    col: int,
) -> tuple[tuple[int, int], ...]:
    candidates = ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1))
    return tuple(
        (candidate_row, candidate_col)
        for candidate_row, candidate_col in candidates
        if 0 <= candidate_row < len(grid)
        and 0 <= candidate_col < len(grid[0])
        and grid[candidate_row][candidate_col]
    )


def _mean_lateral_distance(
    predicted: tuple[tuple[bool, ...], ...],
    reference: tuple[tuple[bool, ...], ...],
) -> float | None:
    predicted_cells = _true_cells(predicted)
    reference_cells = _true_cells(reference)
    if not predicted_cells or not reference_cells:
        return None
    distances = [
        min(abs(row - ref_row) + abs(col - ref_col) for ref_row, ref_col in reference_cells)
        for row, col in predicted_cells
    ]
    return sum(distances) / len(distances)


def _headwater_recall(
    predicted: tuple[tuple[bool, ...], ...],
    reference: tuple[tuple[bool, ...], ...],
) -> float | None:
    headwaters = tuple(
        cell for cell in _true_cells(reference) if len(_neighbors(reference, cell[0], cell[1])) <= 1
    )
    if not headwaters:
        return None
    matched = sum(1 for row, col in headwaters if predicted[row][col])
    return matched / len(headwaters)


def _true_cells(grid: tuple[tuple[bool, ...], ...]) -> tuple[tuple[int, int], ...]:
    return tuple(
        (row, col) for row in range(len(grid)) for col in range(len(grid[0])) if grid[row][col]
    )


def _hydrology_warnings(metrics: HydrologyMetrics) -> tuple[str, ...]:
    warnings: list[str] = []
    if metrics.f1 < 0.5:
        warnings.append("Hydrology F1 is low; restrict downstream drainage use.")
    if metrics.predicted_disconnections > 0:
        warnings.append("Predicted network has more disconnected components than reference.")
    return tuple(warnings)


def _recommendation(metrics: HydrologyMetrics) -> str:
    if metrics.f1 < 0.5 or metrics.predicted_disconnections > 0:
        return "Restrict use for drainage-sensitive workflows until downstream validation improves."
    return "Hydrology metrics are acceptable for this reference, subject to reference uncertainty."


__all__ = [
    "BinaryGridInput",
    "HydrologyEvaluationReport",
    "HydrologyEvaluator",
    "HydrologyMetrics",
]
