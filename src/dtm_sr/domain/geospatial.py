"""Pure geospatial value objects for the raster domain."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import TypeAlias

from dtm_sr.domain.errors import DomainError, DomainErrorCode

AffineTransform: TypeAlias = tuple[float, float, float, float, float, float]
Bounds: TypeAlias = tuple[float, float, float, float]
Resolution: TypeAlias = tuple[float, float]


def _ensure_non_empty_crs(crs: str) -> str:
    normalized = crs.strip()
    if not normalized:
        raise DomainError(
            DomainErrorCode.INVALID_CRS,
            "CRS must be a non-empty string.",
            {"field": "crs"},
        )
    return normalized


def _ensure_positive_int(value: int, field_name: str) -> None:
    if value <= 0:
        raise DomainError(
            DomainErrorCode.INVALID_DIMENSIONS,
            f"{field_name} must be greater than zero.",
            {"field": field_name, "value": value},
        )


def _ensure_finite_float(value: float, field_name: str, code: DomainErrorCode) -> None:
    if not isfinite(value):
        raise DomainError(
            code,
            f"{field_name} must be finite.",
            {"field": field_name, "value": value},
        )


def _normalize_transform(transform: AffineTransform) -> AffineTransform:
    if len(transform) != 6:
        raise DomainError(
            DomainErrorCode.INVALID_TRANSFORM,
            "Affine transform must contain exactly 6 coefficients.",
            {"field": "transform", "length": len(transform)},
        )

    a = float(transform[0])
    b = float(transform[1])
    c = float(transform[2])
    d = float(transform[3])
    e = float(transform[4])
    f = float(transform[5])
    normalized: AffineTransform = (a, b, c, d, e, f)
    for index, value in enumerate(normalized):
        _ensure_finite_float(value, f"transform[{index}]", DomainErrorCode.INVALID_TRANSFORM)

    determinant = (a * e) - (b * d)
    if determinant == 0.0:
        raise DomainError(
            DomainErrorCode.INVALID_TRANSFORM,
            "Affine transform must be non-degenerate.",
            {"field": "transform", "determinant": determinant},
        )

    return normalized


def _normalize_resolution(resolution: Resolution) -> Resolution:
    if len(resolution) != 2:
        raise DomainError(
            DomainErrorCode.INVALID_RESOLUTION,
            "Resolution must contain x and y pixel sizes.",
            {"field": "resolution", "length": len(resolution)},
        )

    resolution_x = float(resolution[0])
    resolution_y = float(resolution[1])
    normalized: Resolution = (resolution_x, resolution_y)
    for axis, value in zip(("x", "y"), normalized, strict=True):
        _ensure_finite_float(value, f"resolution_{axis}", DomainErrorCode.INVALID_RESOLUTION)
        if value <= 0:
            raise DomainError(
                DomainErrorCode.INVALID_RESOLUTION,
                f"resolution_{axis} must be greater than zero.",
                {"field": f"resolution_{axis}", "value": value},
            )

    return normalized


def _normalize_bounds(bounds: Bounds) -> Bounds:
    if len(bounds) != 4:
        raise DomainError(
            DomainErrorCode.INVALID_BOUNDS,
            "Bounds must contain min_x, min_y, max_x and max_y.",
            {"field": "bounds", "length": len(bounds)},
        )

    min_x = float(bounds[0])
    min_y = float(bounds[1])
    max_x = float(bounds[2])
    max_y = float(bounds[3])
    normalized: Bounds = (min_x, min_y, max_x, max_y)
    for index, value in enumerate(normalized):
        _ensure_finite_float(value, f"bounds[{index}]", DomainErrorCode.INVALID_BOUNDS)

    if min_x >= max_x or min_y >= max_y:
        raise DomainError(
            DomainErrorCode.INVALID_BOUNDS,
            "Bounds must describe a non-empty area.",
            {"field": "bounds", "value": normalized},
        )

    return normalized


@dataclass(frozen=True, slots=True)
class NodataPolicy:
    """Policy describing nodata value and detected nodata ratio."""

    nodata_value: float | None = None
    nodata_ratio: float = 0.0
    valid_mask_value: int = 1
    invalid_mask_value: int = 0

    def __post_init__(self) -> None:
        if self.nodata_value is not None:
            normalized_nodata = float(self.nodata_value)
            _ensure_finite_float(
                normalized_nodata,
                "nodata_value",
                DomainErrorCode.INVALID_NODATA_POLICY,
            )
            object.__setattr__(self, "nodata_value", normalized_nodata)

        ratio = float(self.nodata_ratio)
        _ensure_finite_float(ratio, "nodata_ratio", DomainErrorCode.INVALID_NODATA_POLICY)
        if not 0.0 <= ratio <= 1.0:
            raise DomainError(
                DomainErrorCode.INVALID_NODATA_POLICY,
                "nodata_ratio must be between 0 and 1.",
                {"field": "nodata_ratio", "value": ratio},
            )
        object.__setattr__(self, "nodata_ratio", ratio)

        if self.valid_mask_value == self.invalid_mask_value:
            raise DomainError(
                DomainErrorCode.INVALID_NODATA_POLICY,
                "valid_mask_value and invalid_mask_value must differ.",
                {
                    "field": "mask_values",
                    "valid_mask_value": self.valid_mask_value,
                    "invalid_mask_value": self.invalid_mask_value,
                },
            )


@dataclass(frozen=True, slots=True)
class AreaOfInterest:
    """Axis-aligned geospatial area used by the domain."""

    bounds: Bounds
    crs: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "crs", _ensure_non_empty_crs(self.crs))
        object.__setattr__(self, "bounds", _normalize_bounds(self.bounds))

    @property
    def min_x(self) -> float:
        return self.bounds[0]

    @property
    def min_y(self) -> float:
        return self.bounds[1]

    @property
    def max_x(self) -> float:
        return self.bounds[2]

    @property
    def max_y(self) -> float:
        return self.bounds[3]

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y

    @property
    def area(self) -> float:
        return self.width * self.height


@dataclass(frozen=True, slots=True)
class GridSpec:
    """Raster grid geometry independent from any IO library."""

    crs: str
    transform: AffineTransform
    width: int
    height: int
    resolution: Resolution

    def __post_init__(self) -> None:
        object.__setattr__(self, "crs", _ensure_non_empty_crs(self.crs))
        _ensure_positive_int(self.width, "width")
        _ensure_positive_int(self.height, "height")
        object.__setattr__(self, "transform", _normalize_transform(self.transform))
        object.__setattr__(self, "resolution", _normalize_resolution(self.resolution))

    @property
    def pixel_count(self) -> int:
        return self.width * self.height


@dataclass(frozen=True, slots=True)
class RasterSpec:
    """Domain description of a raster without binding to Rasterio/GDAL objects."""

    crs: str
    transform: AffineTransform
    width: int
    height: int
    resolution: Resolution
    bounds: Bounds
    nodata_policy: NodataPolicy = field(default_factory=NodataPolicy)

    def __post_init__(self) -> None:
        normalized_crs = _ensure_non_empty_crs(self.crs)
        object.__setattr__(self, "crs", normalized_crs)
        _ensure_positive_int(self.width, "width")
        _ensure_positive_int(self.height, "height")
        object.__setattr__(self, "transform", _normalize_transform(self.transform))
        object.__setattr__(self, "resolution", _normalize_resolution(self.resolution))
        object.__setattr__(self, "bounds", _normalize_bounds(self.bounds))

        if not isinstance(self.nodata_policy, NodataPolicy):
            raise DomainError(
                DomainErrorCode.INVALID_NODATA_POLICY,
                "nodata_policy must be a NodataPolicy instance.",
                {"field": "nodata_policy"},
            )

    @property
    def grid(self) -> GridSpec:
        return GridSpec(
            crs=self.crs,
            transform=self.transform,
            width=self.width,
            height=self.height,
            resolution=self.resolution,
        )

    @property
    def aoi(self) -> AreaOfInterest:
        return AreaOfInterest(bounds=self.bounds, crs=self.crs)
