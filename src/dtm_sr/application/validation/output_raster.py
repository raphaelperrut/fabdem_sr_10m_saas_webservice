"""Post-processing validation for final super-resolution outputs."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelGridInput, ModelOutput
from dtm_sr.domain import GridSpec

Number = int | float
BoolGridInput = Sequence[Sequence[bool]]
Bounds = tuple[float, float, float, float]


class OutputValidationSeverity(StrEnum):
    """Severity levels emitted by output validation."""

    ERROR = "error"
    WARNING = "warning"


class OutputValidationIssueCode(StrEnum):
    """Stable issue codes for output integrity validation."""

    EMPTY_OUTPUT = "EMPTY_OUTPUT"
    INVALID_OUTPUT_SHAPE = "INVALID_OUTPUT_SHAPE"
    NON_FINITE_VALUE = "NON_FINITE_VALUE"
    INVALID_CRS = "INVALID_CRS"
    INVALID_RESOLUTION = "INVALID_RESOLUTION"
    INVALID_BOUNDS = "INVALID_BOUNDS"
    INVALID_NODATA = "INVALID_NODATA"
    NO_VALID_PIXELS = "NO_VALID_PIXELS"
    EXTREME_VALUE_RANGE = "EXTREME_VALUE_RANGE"
    EXTREME_MIN_VALUE = "EXTREME_MIN_VALUE"
    EXTREME_MAX_VALUE = "EXTREME_MAX_VALUE"


@dataclass(frozen=True, slots=True)
class OutputValidationIssue:
    """One blocking error or non-blocking warning from output validation."""

    code: OutputValidationIssueCode
    severity: OutputValidationSeverity
    message: str
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.message.strip():
            raise ValueError("Output validation issue message must not be empty.")
        object.__setattr__(self, "details", MappingProxyType(dict(self.details)))

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-ready representation."""
        return {
            "code": self.code.value,
            "severity": self.severity.value,
            "message": self.message,
            "details": dict(self.details),
        }


@dataclass(frozen=True, slots=True)
class OutputValidationPolicy:
    """Configurable limits used to validate final output rasters."""

    expected_crs: str | None = None
    expected_resolution: tuple[float, float] = (10.0, 10.0)
    resolution_tolerance_m: float = 1.0e-6
    expected_bounds: Bounds | None = None
    bounds_tolerance_m: float = 1.0e-6
    nodata_value: float | None = -9999.0
    min_plausible_value: float = -500.0
    max_plausible_value: float = 9000.0
    max_value_range: float = 9500.0

    def __post_init__(self) -> None:
        if self.resolution_tolerance_m < 0:
            raise _invalid_output(
                "Output resolution tolerance must be greater than or equal to zero.",
                {"field": "resolution_tolerance_m", "value": self.resolution_tolerance_m},
            )
        if self.bounds_tolerance_m < 0:
            raise _invalid_output(
                "Output bounds tolerance must be greater than or equal to zero.",
                {"field": "bounds_tolerance_m", "value": self.bounds_tolerance_m},
            )
        if self.max_value_range <= 0:
            raise _invalid_output(
                "Output max_value_range must be greater than zero.",
                {"field": "max_value_range", "value": self.max_value_range},
            )
        if self.min_plausible_value >= self.max_plausible_value:
            raise _invalid_output(
                "Output plausible value range is invalid.",
                {
                    "min_plausible_value": self.min_plausible_value,
                    "max_plausible_value": self.max_plausible_value,
                },
            )
        if self.nodata_value is not None and not math.isfinite(self.nodata_value):
            raise _invalid_output(
                "Output nodata value must be finite when configured.",
                {"field": "nodata_value", "value": self.nodata_value},
            )
        _ensure_positive_resolution(self.expected_resolution, "expected_resolution")


@dataclass(frozen=True, slots=True)
class OutputValidationRequest:
    """Raw final output raster data and expected grid metadata to validate."""

    target_grid: GridSpec
    values: ModelGridInput
    invalid_mask: BoolGridInput | None = None
    expected_grid: GridSpec | None = None
    nodata_value: float | None = None

    @classmethod
    def from_model_output(
        cls,
        output: ModelOutput,
        *,
        expected_grid: GridSpec | None = None,
        invalid_mask: BoolGridInput | None = None,
        nodata_value: float | None = None,
    ) -> OutputValidationRequest:
        """Build a request from a validated model output DTO."""
        return cls(
            target_grid=output.target_grid,
            values=output.values,
            invalid_mask=invalid_mask,
            expected_grid=expected_grid,
            nodata_value=nodata_value,
        )


@dataclass(frozen=True, slots=True)
class OutputValidationReport:
    """Structured result of output validation."""

    errors: tuple[OutputValidationIssue, ...]
    warnings: tuple[OutputValidationIssue, ...]
    statistics: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "statistics", MappingProxyType(dict(self.statistics)))

    @property
    def is_valid(self) -> bool:
        """Return True when there are no blocking validation errors."""
        return not self.errors

    @property
    def issues(self) -> tuple[OutputValidationIssue, ...]:
        """Return errors and warnings in stable order."""
        return (*self.errors, *self.warnings)

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-ready representation for QA reports."""
        return {
            "is_valid": self.is_valid,
            "errors": [issue.as_dict() for issue in self.errors],
            "warnings": [issue.as_dict() for issue in self.warnings],
            "statistics": dict(self.statistics),
        }

    def raise_for_errors(self) -> None:
        """Raise a classified application error if blocking issues exist."""
        if self.is_valid:
            return
        raise _invalid_output(
            "Final output raster failed post-processing integrity validation.",
            {
                "errors": [issue.as_dict() for issue in self.errors],
                "warnings": [issue.as_dict() for issue in self.warnings],
                "statistics": dict(self.statistics),
            },
        )


class OutputValidator:
    """Validate final super-resolution outputs before artifact delivery."""

    def __init__(self, policy: OutputValidationPolicy | None = None) -> None:
        self._policy = policy or OutputValidationPolicy()

    @property
    def policy(self) -> OutputValidationPolicy:
        """Return the configured validation policy."""
        return self._policy

    def validate(self, request: OutputValidationRequest) -> OutputValidationReport:
        """Validate output structure, grid metadata and plausible statistics."""
        errors: list[OutputValidationIssue] = []
        warnings: list[OutputValidationIssue] = []

        grid = request.target_grid
        expected_grid = request.expected_grid
        expected_crs = self._policy.expected_crs or (expected_grid.crs if expected_grid else None)
        expected_resolution = (
            expected_grid.resolution if expected_grid else self._policy.expected_resolution
        )
        expected_bounds = (
            _grid_bounds(expected_grid) if expected_grid else self._policy.expected_bounds
        )
        nodata_value = (
            request.nodata_value if request.nodata_value is not None else self._policy.nodata_value
        )

        self._validate_grid_metadata(
            grid=grid,
            expected_crs=expected_crs,
            expected_resolution=expected_resolution,
            expected_bounds=expected_bounds,
            errors=errors,
        )
        if nodata_value is not None and not math.isfinite(nodata_value):
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_NODATA,
                    OutputValidationSeverity.ERROR,
                    "Output nodata value must be finite.",
                    {"nodata_value": nodata_value},
                )
            )

        mask = _normalize_optional_mask(request.invalid_mask, grid.height, grid.width, errors)
        stats = _validate_values(
            values=request.values,
            invalid_mask=mask,
            height=grid.height,
            width=grid.width,
            nodata_value=nodata_value,
            errors=errors,
        )
        if stats.valid_pixel_count == 0:
            errors.append(
                _issue(
                    OutputValidationIssueCode.NO_VALID_PIXELS,
                    OutputValidationSeverity.ERROR,
                    "Output raster must contain at least one valid pixel.",
                    {"height": grid.height, "width": grid.width},
                )
            )

        if stats.valid_pixel_count > 0:
            self._append_plausibility_warnings(stats, warnings)

        statistics = {
            "width": grid.width,
            "height": grid.height,
            "crs": grid.crs,
            "resolution": [grid.resolution[0], grid.resolution[1]],
            "bounds": list(_grid_bounds(grid)),
            "nodata_value": nodata_value,
            "valid_pixel_count": stats.valid_pixel_count,
            "nodata_pixel_count": stats.nodata_pixel_count,
            "non_finite_pixel_count": stats.non_finite_pixel_count,
            "min": stats.minimum,
            "max": stats.maximum,
            "mean": stats.mean,
            "value_range": stats.value_range,
        }
        return OutputValidationReport(
            errors=tuple(errors),
            warnings=tuple(warnings),
            statistics=statistics,
        )

    def _validate_grid_metadata(
        self,
        *,
        grid: GridSpec,
        expected_crs: str | None,
        expected_resolution: tuple[float, float],
        expected_bounds: Bounds | None,
        errors: list[OutputValidationIssue],
    ) -> None:
        if expected_crs is not None and grid.crs != expected_crs:
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_CRS,
                    OutputValidationSeverity.ERROR,
                    "Output CRS does not match expected CRS.",
                    {"expected_crs": expected_crs, "actual_crs": grid.crs},
                )
            )
        _ensure_positive_resolution(grid.resolution, "grid.resolution")
        if not _resolution_close(
            grid.resolution,
            expected_resolution,
            self._policy.resolution_tolerance_m,
        ):
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_RESOLUTION,
                    OutputValidationSeverity.ERROR,
                    "Output resolution does not match expected resolution.",
                    {
                        "expected_resolution": expected_resolution,
                        "actual_resolution": grid.resolution,
                        "tolerance_m": self._policy.resolution_tolerance_m,
                    },
                )
            )
        bounds = _grid_bounds(grid)
        if not _bounds_are_valid(bounds):
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_BOUNDS,
                    OutputValidationSeverity.ERROR,
                    "Output bounds are structurally invalid.",
                    {"bounds": bounds},
                )
            )
        if expected_bounds is not None and not _bounds_close(
            bounds,
            expected_bounds,
            self._policy.bounds_tolerance_m,
        ):
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_BOUNDS,
                    OutputValidationSeverity.ERROR,
                    "Output bounds do not match expected bounds.",
                    {
                        "expected_bounds": expected_bounds,
                        "actual_bounds": bounds,
                        "tolerance_m": self._policy.bounds_tolerance_m,
                    },
                )
            )

    def _append_plausibility_warnings(
        self,
        stats: _OutputStats,
        warnings: list[OutputValidationIssue],
    ) -> None:
        if stats.minimum is not None and stats.minimum < self._policy.min_plausible_value:
            warnings.append(
                _issue(
                    OutputValidationIssueCode.EXTREME_MIN_VALUE,
                    OutputValidationSeverity.WARNING,
                    "Output minimum value is outside the configured plausible range.",
                    {
                        "minimum": stats.minimum,
                        "min_plausible_value": self._policy.min_plausible_value,
                    },
                )
            )
        if stats.maximum is not None and stats.maximum > self._policy.max_plausible_value:
            warnings.append(
                _issue(
                    OutputValidationIssueCode.EXTREME_MAX_VALUE,
                    OutputValidationSeverity.WARNING,
                    "Output maximum value is outside the configured plausible range.",
                    {
                        "maximum": stats.maximum,
                        "max_plausible_value": self._policy.max_plausible_value,
                    },
                )
            )
        if stats.value_range is not None and stats.value_range > self._policy.max_value_range:
            warnings.append(
                _issue(
                    OutputValidationIssueCode.EXTREME_VALUE_RANGE,
                    OutputValidationSeverity.WARNING,
                    "Output value range is unusually large and should be reviewed in QA.",
                    {
                        "value_range": stats.value_range,
                        "max_value_range": self._policy.max_value_range,
                    },
                )
            )


@dataclass(frozen=True, slots=True)
class _OutputStats:
    valid_pixel_count: int
    nodata_pixel_count: int
    non_finite_pixel_count: int
    minimum: float | None
    maximum: float | None
    mean: float | None

    @property
    def value_range(self) -> float | None:
        if self.minimum is None or self.maximum is None:
            return None
        return self.maximum - self.minimum


def _validate_values(
    *,
    values: ModelGridInput,
    invalid_mask: tuple[tuple[bool, ...], ...],
    height: int,
    width: int,
    nodata_value: float | None,
    errors: list[OutputValidationIssue],
) -> _OutputStats:
    if not values:
        errors.append(
            _issue(
                OutputValidationIssueCode.EMPTY_OUTPUT,
                OutputValidationSeverity.ERROR,
                "Output raster values must not be empty.",
                {},
            )
        )
        return _OutputStats(0, 0, 0, None, None, None)

    if len(values) != height:
        errors.append(
            _issue(
                OutputValidationIssueCode.INVALID_OUTPUT_SHAPE,
                OutputValidationSeverity.ERROR,
                "Output raster height does not match the target grid height.",
                {"expected_height": height, "actual_height": len(values)},
            )
        )
        return _OutputStats(0, 0, 0, None, None, None)

    valid_values: list[float] = []
    nodata_count = 0
    non_finite_count = 0
    for row_index, row in enumerate(values):
        if len(row) != width:
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_OUTPUT_SHAPE,
                    OutputValidationSeverity.ERROR,
                    "Output raster width does not match the target grid width.",
                    {
                        "row": row_index,
                        "expected_width": width,
                        "actual_width": len(row),
                    },
                )
            )
            continue
        for col_index, raw_value in enumerate(row):
            value = float(raw_value)
            is_masked = invalid_mask[row_index][col_index]
            is_nodata = nodata_value is not None and value == nodata_value
            if is_masked or is_nodata:
                nodata_count += 1
                continue
            if not math.isfinite(value):
                non_finite_count += 1
                errors.append(
                    _issue(
                        OutputValidationIssueCode.NON_FINITE_VALUE,
                        OutputValidationSeverity.ERROR,
                        "Output raster contains NaN or Inf outside the invalid mask.",
                        {"row": row_index, "col": col_index},
                    )
                )
                continue
            valid_values.append(value)

    if not valid_values:
        return _OutputStats(0, nodata_count, non_finite_count, None, None, None)
    total = sum(valid_values)
    return _OutputStats(
        valid_pixel_count=len(valid_values),
        nodata_pixel_count=nodata_count,
        non_finite_pixel_count=non_finite_count,
        minimum=min(valid_values),
        maximum=max(valid_values),
        mean=total / len(valid_values),
    )


def _normalize_optional_mask(
    mask: BoolGridInput | None,
    height: int,
    width: int,
    errors: list[OutputValidationIssue],
) -> tuple[tuple[bool, ...], ...]:
    if mask is None:
        return tuple(tuple(False for _ in range(width)) for _ in range(height))
    rows: list[tuple[bool, ...]] = []
    if len(mask) != height:
        errors.append(
            _issue(
                OutputValidationIssueCode.INVALID_OUTPUT_SHAPE,
                OutputValidationSeverity.ERROR,
                "Output invalid mask height does not match target grid height.",
                {"expected_height": height, "actual_height": len(mask)},
            )
        )
    for row_index, row in enumerate(mask):
        if len(row) != width:
            errors.append(
                _issue(
                    OutputValidationIssueCode.INVALID_OUTPUT_SHAPE,
                    OutputValidationSeverity.ERROR,
                    "Output invalid mask width does not match target grid width.",
                    {
                        "row": row_index,
                        "expected_width": width,
                        "actual_width": len(row),
                    },
                )
            )
        rows.append(tuple(bool(value) for value in row[:width]))
    while len(rows) < height:
        rows.append(tuple(False for _ in range(width)))
    return tuple(
        row if len(row) == width else row + (False,) * (width - len(row)) for row in rows[:height]
    )


def _grid_bounds(grid: GridSpec) -> Bounds:
    a, b, c, d, e, f = grid.transform
    xs = (c, c + a * grid.width + b * grid.height)
    ys = (f, f + d * grid.width + e * grid.height)
    return (min(xs), min(ys), max(xs), max(ys))


def _bounds_are_valid(bounds: Bounds) -> bool:
    min_x, min_y, max_x, max_y = bounds
    return all(math.isfinite(value) for value in bounds) and min_x < max_x and min_y < max_y


def _resolution_close(
    actual: tuple[float, float],
    expected: tuple[float, float],
    tolerance: float,
) -> bool:
    return all(abs(float(a) - float(e)) <= tolerance for a, e in zip(actual, expected, strict=True))


def _bounds_close(actual: Bounds, expected: Bounds, tolerance: float) -> bool:
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=True))


def _ensure_positive_resolution(resolution: tuple[float, float], field_name: str) -> None:
    if any(value <= 0 for value in resolution):
        raise _invalid_output(
            f"{field_name} must contain two positive values.",
            {"field": field_name, "resolution": resolution},
        )


def _issue(
    code: OutputValidationIssueCode,
    severity: OutputValidationSeverity,
    message: str,
    details: Mapping[str, Any],
) -> OutputValidationIssue:
    return OutputValidationIssue(code=code, severity=severity, message=message, details=details)


def _invalid_output(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_OUTPUT_RASTER,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "OutputValidationIssue",
    "OutputValidationIssueCode",
    "OutputValidationPolicy",
    "OutputValidationReport",
    "OutputValidationRequest",
    "OutputValidationSeverity",
    "OutputValidator",
]
