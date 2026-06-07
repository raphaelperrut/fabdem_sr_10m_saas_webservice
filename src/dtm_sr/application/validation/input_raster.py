"""FABDEM input validation use case primitives."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol

from dtm_sr.application.errors import ApplicationError
from dtm_sr.application.ports import RasterInspection, RasterInspector
from dtm_sr.domain.errors import DomainError, DomainErrorCode


class InputValidationSeverity(StrEnum):
    """Severity for input validation issues."""

    ERROR = "error"
    WARNING = "warning"


class InputValidationIssueCode(StrEnum):
    """Stable machine-readable issue codes for FABDEM input validation."""

    UNSUPPORTED_EXTENSION = "UNSUPPORTED_EXTENSION"
    UNSUPPORTED_RASTER_FORMAT = "UNSUPPORTED_RASTER_FORMAT"
    INVALID_RASTER = "INVALID_RASTER"
    MISSING_CRS = "MISSING_CRS"
    INVALID_BOUNDS = "INVALID_BOUNDS"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    AREA_TOO_LARGE = "AREA_TOO_LARGE"
    NODATA_RATIO_TOO_HIGH = "NODATA_RATIO_TOO_HIGH"
    UNEXPECTED_RESOLUTION = "UNEXPECTED_RESOLUTION"
    MISSING_NODATA = "MISSING_NODATA"


@dataclass(frozen=True, slots=True)
class InputValidationIssue:
    """One blocking error or non-blocking warning from input validation."""

    code: InputValidationIssueCode
    severity: InputValidationSeverity
    message: str
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "details", MappingProxyType(dict(self.details)))

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation for API/QA mapping."""
        return {
            "code": self.code.value,
            "severity": self.severity.value,
            "message": self.message,
            "details": dict(self.details),
        }


@dataclass(frozen=True, slots=True)
class InputValidationPolicy:
    """Configurable limits used before a FABDEM input is allowed to enqueue."""

    allowed_extensions: tuple[str, ...] = (".tif", ".tiff")
    allowed_drivers: tuple[str, ...] = ("GTiff", "COG")
    max_file_size_bytes: int = 500 * 1024 * 1024
    max_area_square_units: float = 100_000_000.0
    expected_resolution: tuple[float, float] = (30.0, 30.0)
    resolution_tolerance: tuple[float, float] = (3.0, 3.0)
    max_nodata_ratio: float = 0.50
    warn_when_nodata_missing: bool = True

    def __post_init__(self) -> None:
        normalized_extensions = tuple(ext.lower() for ext in self.allowed_extensions)
        if not normalized_extensions:
            raise ValueError("allowed_extensions must not be empty.")
        for extension in normalized_extensions:
            if not extension.startswith("."):
                raise ValueError("allowed_extensions entries must start with '.'.")
        object.__setattr__(self, "allowed_extensions", normalized_extensions)

        if not self.allowed_drivers:
            raise ValueError("allowed_drivers must not be empty.")
        if self.max_file_size_bytes <= 0:
            raise ValueError("max_file_size_bytes must be greater than zero.")
        if self.max_area_square_units <= 0:
            raise ValueError("max_area_square_units must be greater than zero.")
        if not 0.0 <= self.max_nodata_ratio <= 1.0:
            raise ValueError("max_nodata_ratio must be between 0 and 1.")
        _validate_positive_pair(self.expected_resolution, "expected_resolution")
        _validate_positive_pair(self.resolution_tolerance, "resolution_tolerance")


@dataclass(frozen=True, slots=True)
class InputValidationReport:
    """Validation report that separates blocking errors from QA warnings."""

    path: Path
    inspection: RasterInspection | None
    errors: tuple[InputValidationIssue, ...] = ()
    warnings: tuple[InputValidationIssue, ...] = ()

    @property
    def accepted(self) -> bool:
        """Return True when the input can be safely enqueued."""
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation for later persistence."""
        return {
            "path": str(self.path),
            "accepted": self.accepted,
            "errors": [issue.as_dict() for issue in self.errors],
            "warnings": [issue.as_dict() for issue in self.warnings],
        }


class InputRasterValidator(Protocol):
    """Port-like protocol for validating an input raster path."""

    def validate(self, path: Path) -> InputValidationReport:
        """Validate an input raster path and return errors/warnings."""


class FabdemInputValidator:
    """Validate FABDEM-like raster input before creating expensive jobs."""

    def __init__(
        self,
        inspector: RasterInspector,
        policy: InputValidationPolicy | None = None,
    ) -> None:
        self._inspector = inspector
        self._policy = policy or InputValidationPolicy()

    def validate(self, path: Path) -> InputValidationReport:
        """Validate an input raster path and return errors/warnings."""
        errors: list[InputValidationIssue] = []
        warnings: list[InputValidationIssue] = []

        errors.extend(self._validate_path(path))
        if errors:
            return InputValidationReport(
                path=path,
                inspection=None,
                errors=tuple(errors),
                warnings=tuple(warnings),
            )

        try:
            inspection = self._inspector.inspect(path)
        except DomainError as exc:
            errors.append(_issue_from_domain_error(exc))
            return InputValidationReport(path=path, inspection=None, errors=tuple(errors))
        except ApplicationError as exc:
            errors.append(_issue_from_application_error(exc))
            return InputValidationReport(path=path, inspection=None, errors=tuple(errors))

        errors.extend(self._validate_inspection_errors(inspection))
        warnings.extend(self._validate_inspection_warnings(inspection))
        return InputValidationReport(
            path=path,
            inspection=inspection,
            errors=tuple(errors),
            warnings=tuple(warnings),
        )

    def _validate_path(self, path: Path) -> tuple[InputValidationIssue, ...]:
        errors: list[InputValidationIssue] = []
        if path.suffix.lower() not in self._policy.allowed_extensions:
            errors.append(
                InputValidationIssue(
                    InputValidationIssueCode.UNSUPPORTED_EXTENSION,
                    InputValidationSeverity.ERROR,
                    "Input raster extension is not supported.",
                    {
                        "path": str(path),
                        "extension": path.suffix.lower(),
                        "allowed_extensions": self._policy.allowed_extensions,
                    },
                )
            )

        try:
            size_bytes = path.stat().st_size
        except OSError:
            return tuple(errors)

        if size_bytes > self._policy.max_file_size_bytes:
            errors.append(
                InputValidationIssue(
                    InputValidationIssueCode.FILE_TOO_LARGE,
                    InputValidationSeverity.ERROR,
                    "Input raster exceeds the configured file size limit.",
                    {
                        "path": str(path),
                        "size_bytes": size_bytes,
                        "max_file_size_bytes": self._policy.max_file_size_bytes,
                    },
                )
            )
        return tuple(errors)

    def _validate_inspection_errors(
        self,
        inspection: RasterInspection,
    ) -> tuple[InputValidationIssue, ...]:
        errors: list[InputValidationIssue] = []
        normalized_drivers = {driver.upper() for driver in self._policy.allowed_drivers}
        driver = inspection.driver.strip()
        if driver and driver.upper() not in normalized_drivers:
            errors.append(
                InputValidationIssue(
                    InputValidationIssueCode.UNSUPPORTED_RASTER_FORMAT,
                    InputValidationSeverity.ERROR,
                    "Input raster format is not supported.",
                    {
                        "driver": driver,
                        "allowed_drivers": self._policy.allowed_drivers,
                    },
                )
            )

        area = inspection.spec.aoi.area
        if area > self._policy.max_area_square_units:
            errors.append(
                InputValidationIssue(
                    InputValidationIssueCode.AREA_TOO_LARGE,
                    InputValidationSeverity.ERROR,
                    "Input raster area exceeds the configured processing limit.",
                    {
                        "area_square_units": area,
                        "max_area_square_units": self._policy.max_area_square_units,
                        "crs": inspection.spec.crs,
                    },
                )
            )

        nodata_ratio = inspection.spec.nodata_policy.nodata_ratio
        if nodata_ratio > self._policy.max_nodata_ratio:
            errors.append(
                InputValidationIssue(
                    InputValidationIssueCode.NODATA_RATIO_TOO_HIGH,
                    InputValidationSeverity.ERROR,
                    "Input raster nodata ratio exceeds the configured limit.",
                    {
                        "nodata_ratio": nodata_ratio,
                        "max_nodata_ratio": self._policy.max_nodata_ratio,
                    },
                )
            )

        return tuple(errors)

    def _validate_inspection_warnings(
        self,
        inspection: RasterInspection,
    ) -> tuple[InputValidationIssue, ...]:
        warnings: list[InputValidationIssue] = []
        if _resolution_outside_tolerance(
            inspection.spec.resolution,
            self._policy.expected_resolution,
            self._policy.resolution_tolerance,
        ):
            warnings.append(
                InputValidationIssue(
                    InputValidationIssueCode.UNEXPECTED_RESOLUTION,
                    InputValidationSeverity.WARNING,
                    "Input raster resolution differs from the expected FABDEM resolution.",
                    {
                        "resolution": inspection.spec.resolution,
                        "expected_resolution": self._policy.expected_resolution,
                        "resolution_tolerance": self._policy.resolution_tolerance,
                    },
                )
            )

        if (
            self._policy.warn_when_nodata_missing
            and inspection.spec.nodata_policy.nodata_value is None
        ):
            warnings.append(
                InputValidationIssue(
                    InputValidationIssueCode.MISSING_NODATA,
                    InputValidationSeverity.WARNING,
                    "Input raster does not declare a nodata value.",
                    {"field": "nodata"},
                )
            )
        return tuple(warnings)


def _issue_from_domain_error(exc: DomainError) -> InputValidationIssue:
    code = InputValidationIssueCode.INVALID_RASTER
    if exc.code is DomainErrorCode.INVALID_CRS:
        code = InputValidationIssueCode.MISSING_CRS
    elif exc.code is DomainErrorCode.INVALID_BOUNDS:
        code = InputValidationIssueCode.INVALID_BOUNDS

    return InputValidationIssue(
        code,
        InputValidationSeverity.ERROR,
        exc.message,
        {"domain_code": exc.code.value, **dict(exc.details)},
    )


def _issue_from_application_error(exc: ApplicationError) -> InputValidationIssue:
    return InputValidationIssue(
        InputValidationIssueCode.INVALID_RASTER,
        InputValidationSeverity.ERROR,
        exc.message,
        {"application_code": exc.code.value, **dict(exc.details)},
    )


def _resolution_outside_tolerance(
    resolution: tuple[float, float],
    expected: tuple[float, float],
    tolerance: tuple[float, float],
) -> bool:
    delta_x = abs(resolution[0] - expected[0])
    delta_y = abs(resolution[1] - expected[1])
    return delta_x > tolerance[0] or delta_y > tolerance[1]


def _validate_positive_pair(values: tuple[float, ...], field_name: str) -> None:
    if len(values) != 2:
        raise ValueError(f"{field_name} must contain exactly two values.")
    if values[0] <= 0 or values[1] <= 0:
        raise ValueError(f"{field_name} values must be greater than zero.")
