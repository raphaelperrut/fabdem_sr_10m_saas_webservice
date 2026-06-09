"""Target grid alignment policy for 10 m model input stacks."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from math import ceil, cos, isfinite, radians

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.domain import AreaOfInterest, GridSpec, RasterSpec
from dtm_sr.domain.geospatial import AffineTransform, Bounds, Resolution

DEFAULT_TARGET_RESOLUTION_M = 10.0
DEFAULT_ALIGNMENT_TOLERANCE_M = 1.0e-6
MIN_METERS_PER_DEGREE_LON = 1.0e-6


class ResamplingMethod(StrEnum):
    """Supported resampling methods for alignment planning."""

    NEAREST = "nearest"
    BILINEAR = "bilinear"
    CUBIC = "cubic"


class RasterDataKind(StrEnum):
    """Raster semantic kind used to choose safe resampling defaults."""

    CONTINUOUS = "continuous"
    MASK = "mask"


@dataclass(frozen=True, slots=True)
class GridAlignmentPolicy:
    """Policy for deterministic target grid creation and alignment checks."""

    target_resolution_m: float = DEFAULT_TARGET_RESOLUTION_M
    alignment_tolerance_m: float = DEFAULT_ALIGNMENT_TOLERANCE_M
    continuous_resampling: ResamplingMethod = ResamplingMethod.BILINEAR
    mask_resampling: ResamplingMethod = ResamplingMethod.NEAREST

    def __post_init__(self) -> None:
        target_resolution_m = float(self.target_resolution_m)
        alignment_tolerance_m = float(self.alignment_tolerance_m)
        if not isfinite(target_resolution_m) or target_resolution_m <= 0:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_GRID_ALIGNMENT,
                "Target grid resolution must be a finite positive number.",
                {"field": "target_resolution_m", "value": self.target_resolution_m},
                retryable=False,
            )
        if not isfinite(alignment_tolerance_m) or alignment_tolerance_m < 0:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_GRID_ALIGNMENT,
                "Alignment tolerance must be a finite non-negative number.",
                {"field": "alignment_tolerance_m", "value": self.alignment_tolerance_m},
                retryable=False,
            )
        object.__setattr__(self, "target_resolution_m", target_resolution_m)
        object.__setattr__(self, "alignment_tolerance_m", alignment_tolerance_m)
        object.__setattr__(
            self,
            "continuous_resampling",
            ResamplingMethod(self.continuous_resampling),
        )
        object.__setattr__(self, "mask_resampling", ResamplingMethod(self.mask_resampling))


@dataclass(frozen=True, slots=True)
class TargetGrid:
    """Deterministic 10 m grid derived from the input FABDEM AOI."""

    grid: GridSpec
    aoi: AreaOfInterest
    covered_bounds: Bounds


@dataclass(frozen=True, slots=True)
class GridAlignmentViolation:
    """One alignment mismatch detected before stack construction."""

    field: str
    expected: object
    actual: object
    tolerance: float


@dataclass(frozen=True, slots=True)
class GridAlignmentReport:
    """Result of checking one candidate grid against a target grid."""

    target_grid: GridSpec
    candidate_grid: GridSpec
    violations: tuple[GridAlignmentViolation, ...]

    @property
    def is_aligned(self) -> bool:
        return not self.violations


@dataclass(frozen=True, slots=True)
class GridAlignmentPlan:
    """Plan describing how a source raster must be aligned to target grid."""

    source_grid: GridSpec
    target_grid: GridSpec
    resampling_method: ResamplingMethod
    requires_reprojection: bool
    requires_resampling: bool
    requires_crop_or_pad: bool

    @property
    def requires_processing(self) -> bool:
        return self.requires_reprojection or self.requires_resampling or self.requires_crop_or_pad


class GridAlignmentService:
    """Create and validate deterministic target grids for model input stacks.

    This service is intentionally library-independent. It does not call Rasterio
    or GDAL. Infrastructure adapters will later execute the reprojection,
    resampling and cropping plan produced here.
    """

    def __init__(self, policy: GridAlignmentPolicy | None = None) -> None:
        self._policy = policy or GridAlignmentPolicy()

    @property
    def policy(self) -> GridAlignmentPolicy:
        return self._policy

    def build_target_grid(self, source: RasterSpec) -> TargetGrid:
        """Build a 10 m target grid covering the source FABDEM AOI.

        Projected CRSs use the target resolution directly because their grid
        units are metres in the real local pipeline. Geographic WGS84/CRS84
        inputs store affine pixel sizes in degrees, so the 10 m policy is
        converted to approximate degree pixel sizes at the AOI centroid. This
        keeps GeoTIFF extents comparable to the FABDEM source instead of
        accidentally creating 10-degree pixels.
        """
        resolution = self._policy.target_resolution_m
        aoi = source.aoi
        pixel_width, pixel_height = _target_pixel_size_in_crs_units(source, resolution)
        width = max(1, ceil(aoi.width / pixel_width))
        height = max(1, ceil(aoi.height / pixel_height))
        transform: AffineTransform = (
            pixel_width,
            0.0,
            aoi.min_x,
            0.0,
            -pixel_height,
            aoi.max_y,
        )
        target_resolution: Resolution = (pixel_width, pixel_height)
        grid = GridSpec(
            crs=source.crs,
            transform=transform,
            width=width,
            height=height,
            resolution=target_resolution,
        )
        covered_bounds: Bounds = (
            aoi.min_x,
            aoi.max_y - (height * pixel_height),
            aoi.min_x + (width * pixel_width),
            aoi.max_y,
        )
        return TargetGrid(grid=grid, aoi=aoi, covered_bounds=covered_bounds)

    def plan_alignment(
        self,
        *,
        source_grid: GridSpec,
        target_grid: GridSpec,
        data_kind: RasterDataKind,
    ) -> GridAlignmentPlan:
        """Describe processing needed to align a source grid to target grid."""
        resampling_method = self.resampling_method_for(data_kind)
        requires_reprojection = source_grid.crs != target_grid.crs
        requires_resampling = not _tuple_close(
            source_grid.resolution,
            target_grid.resolution,
            self._policy.alignment_tolerance_m,
        )
        requires_crop_or_pad = (
            source_grid.width != target_grid.width or source_grid.height != target_grid.height
        )
        return GridAlignmentPlan(
            source_grid=source_grid,
            target_grid=target_grid,
            resampling_method=resampling_method,
            requires_reprojection=requires_reprojection,
            requires_resampling=requires_resampling,
            requires_crop_or_pad=requires_crop_or_pad,
        )

    def resampling_method_for(self, data_kind: RasterDataKind) -> ResamplingMethod:
        """Return safe resampling method for a semantic raster kind."""
        normalized_kind = RasterDataKind(data_kind)
        if normalized_kind is RasterDataKind.MASK:
            return self._policy.mask_resampling
        return self._policy.continuous_resampling

    def validate_alignment(
        self,
        *,
        candidate_grid: GridSpec,
        target_grid: GridSpec,
    ) -> GridAlignmentReport:
        """Validate exact grid compatibility within configured tolerance."""
        tolerance = self._policy.alignment_tolerance_m
        violations: list[GridAlignmentViolation] = []
        if candidate_grid.crs != target_grid.crs:
            violations.append(
                GridAlignmentViolation(
                    field="crs",
                    expected=target_grid.crs,
                    actual=candidate_grid.crs,
                    tolerance=0.0,
                )
            )
        if candidate_grid.width != target_grid.width:
            violations.append(
                GridAlignmentViolation(
                    field="width",
                    expected=target_grid.width,
                    actual=candidate_grid.width,
                    tolerance=0.0,
                )
            )
        if candidate_grid.height != target_grid.height:
            violations.append(
                GridAlignmentViolation(
                    field="height",
                    expected=target_grid.height,
                    actual=candidate_grid.height,
                    tolerance=0.0,
                )
            )
        _append_tuple_violations(
            violations,
            field="resolution",
            expected=target_grid.resolution,
            actual=candidate_grid.resolution,
            tolerance=tolerance,
        )
        _append_tuple_violations(
            violations,
            field="transform",
            expected=target_grid.transform,
            actual=candidate_grid.transform,
            tolerance=tolerance,
        )
        return GridAlignmentReport(
            target_grid=target_grid,
            candidate_grid=candidate_grid,
            violations=tuple(violations),
        )

    def ensure_aligned(
        self,
        *,
        candidate_grid: GridSpec,
        target_grid: GridSpec,
    ) -> GridAlignmentReport:
        """Return report when aligned or fail before model stack/inference."""
        report = self.validate_alignment(
            candidate_grid=candidate_grid,
            target_grid=target_grid,
        )
        if report.is_aligned:
            return report
        raise ApplicationError(
            ApplicationErrorCode.INVALID_GRID_ALIGNMENT,
            "Candidate grid is not aligned to target model grid.",
            {
                "violations": [
                    {
                        "field": violation.field,
                        "expected": violation.expected,
                        "actual": violation.actual,
                        "tolerance": violation.tolerance,
                    }
                    for violation in report.violations
                ]
            },
            retryable=False,
        )


def _target_pixel_size_in_crs_units(source: RasterSpec, target_resolution_m: float) -> Resolution:
    if not _is_wgs84_geographic_crs(source.crs):
        return (target_resolution_m, target_resolution_m)

    center_lat = (source.aoi.min_y + source.aoi.max_y) / 2.0
    meters_per_degree_lon = max(
        abs(_meters_per_degree_longitude(center_lat)),
        MIN_METERS_PER_DEGREE_LON,
    )
    meters_per_degree_lat = abs(_meters_per_degree_latitude(center_lat))
    return (
        target_resolution_m / meters_per_degree_lon,
        target_resolution_m / meters_per_degree_lat,
    )


def _is_wgs84_geographic_crs(crs: str) -> bool:
    normalized = crs.strip().lower().replace(" ", "")
    return normalized in {"epsg:4326", "ogc:crs84", "crs84", "wgs84"}


def _meters_per_degree_latitude(latitude_degrees: float) -> float:
    latitude = radians(latitude_degrees)
    return (
        111_132.92
        - (559.82 * cos(2.0 * latitude))
        + (1.175 * cos(4.0 * latitude))
        - (0.0023 * cos(6.0 * latitude))
    )


def _meters_per_degree_longitude(latitude_degrees: float) -> float:
    latitude = radians(latitude_degrees)
    return (
        (111_412.84 * cos(latitude)) - (93.5 * cos(3.0 * latitude)) + (0.118 * cos(5.0 * latitude))
    )


def _tuple_close(expected: tuple[float, ...], actual: tuple[float, ...], tolerance: float) -> bool:
    return len(expected) == len(actual) and all(
        abs(expected_value - actual_value) <= tolerance
        for expected_value, actual_value in zip(expected, actual, strict=True)
    )


def _append_tuple_violations(
    violations: list[GridAlignmentViolation],
    *,
    field: str,
    expected: tuple[float, ...],
    actual: tuple[float, ...],
    tolerance: float,
) -> None:
    if _tuple_close(expected, actual, tolerance):
        return
    violations.append(
        GridAlignmentViolation(
            field=field,
            expected=expected,
            actual=actual,
            tolerance=tolerance,
        )
    )


__all__ = [
    "DEFAULT_ALIGNMENT_TOLERANCE_M",
    "DEFAULT_TARGET_RESOLUTION_M",
    "GridAlignmentPlan",
    "GridAlignmentPolicy",
    "GridAlignmentReport",
    "GridAlignmentService",
    "GridAlignmentViolation",
    "RasterDataKind",
    "ResamplingMethod",
    "TargetGrid",
]
