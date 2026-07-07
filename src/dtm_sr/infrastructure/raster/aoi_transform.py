"""AOI CRS transformation helpers for STAC search boundaries."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from dtm_sr.domain import AreaOfInterest
from dtm_sr.infrastructure.raster.real_input_alignment import (
    RasterAlignmentError,
    RasterAlignmentErrorCode,
    RasterAlignmentStep,
)

STAC_WGS84_CRS = "EPSG:4326"
DEFAULT_TRANSFORM_BOUNDS_DENSIFY_POINTS = 21
_WGS84_ALIASES = {"epsg:4326", "ogc:crs84", "crs84"}


class RasterioAoiToWgs84Transformer:
    """Transform raster AOI bounds to the WGS84/CRS84 lon-lat order expected by STAC."""

    def __init__(self, *, densify_points: int = DEFAULT_TRANSFORM_BOUNDS_DENSIFY_POINTS) -> None:
        if densify_points < 0:
            raise ValueError("densify_points must be greater than or equal to zero.")
        self._densify_points = densify_points

    def transform(self, aoi: AreaOfInterest) -> AreaOfInterest:
        """Return the AOI in EPSG:4326 as min_lon, min_lat, max_lon, max_lat."""
        return transform_aoi_to_wgs84(aoi, densify_points=self._densify_points)


def transform_aoi_to_wgs84(
    aoi: AreaOfInterest,
    *,
    densify_points: int = DEFAULT_TRANSFORM_BOUNDS_DENSIFY_POINTS,
) -> AreaOfInterest:
    """Transform an AOI from its source CRS to the WGS84 bounds used by STAC.

    Only the search AOI is transformed. The raster grid and downstream alignment stay in
    the source FABDEM CRS.
    """
    source_crs = aoi.crs.strip()
    if not source_crs:
        raise _missing_crs_error(aoi)

    if _is_wgs84_crs(source_crs):
        return AreaOfInterest(bounds=_float_bounds(aoi.bounds), crs=STAC_WGS84_CRS)

    warp = _rasterio_warp_for_aoi_transform()
    try:
        min_lon, min_lat, max_lon, max_lat = warp.transform_bounds(
            source_crs,
            STAC_WGS84_CRS,
            float(aoi.min_x),
            float(aoi.min_y),
            float(aoi.max_x),
            float(aoi.max_y),
            densify_pts=densify_points,
        )
    except Exception as exc:
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.AOI_TRANSFORM_FAILED,
            RasterAlignmentStep.TRANSFORM_AOI_TO_WGS84,
            "FABDEM AOI could not be transformed to EPSG:4326 for STAC search.",
            {
                "source_crs": aoi.crs,
                "source_bounds": aoi.bounds,
                "target_crs": STAC_WGS84_CRS,
                "cause": exc.__class__.__name__,
            },
            retryable=False,
        ) from exc

    return AreaOfInterest(
        bounds=(float(min_lon), float(min_lat), float(max_lon), float(max_lat)),
        crs=STAC_WGS84_CRS,
    )


def _float_bounds(bounds: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (float(bounds[0]), float(bounds[1]), float(bounds[2]), float(bounds[3]))


def _is_wgs84_crs(source_crs: str) -> bool:
    if source_crs.lower() in _WGS84_ALIASES:
        return True
    if _looks_like_wgs84_geographic_wkt(source_crs):
        return True

    try:
        crs_module = import_module("rasterio.crs")
        crs = crs_module.CRS.from_user_input(source_crs)
        return bool(crs.to_epsg() == 4326 or crs == crs_module.CRS.from_epsg(4326))
    except Exception:
        return False


def _looks_like_wgs84_geographic_wkt(source_crs: str) -> bool:
    normalized = source_crs.lower().replace(" ", "")
    return (
        normalized.startswith("geogcs[")
        and '"wgs84"' in normalized
        and '"worldgeodeticsystem1984"' in normalized
        and 'spheroid["wgs84",6378137' in normalized
        and 'unit["degree"' in normalized
    )


def _missing_crs_error(aoi: AreaOfInterest) -> RasterAlignmentError:
    return RasterAlignmentError(
        RasterAlignmentErrorCode.FABDEM_CRS_MISSING,
        RasterAlignmentStep.TRANSFORM_AOI_TO_WGS84,
        "FABDEM CRS is required before deriving a WGS84 STAC search AOI.",
        {"source_bounds": aoi.bounds, "target_crs": STAC_WGS84_CRS},
        retryable=False,
    )


def _rasterio_warp_for_aoi_transform() -> Any:
    try:
        return import_module("rasterio.warp")
    except ImportError as exc:  # pragma: no cover - depends on optional environment
        raise RasterAlignmentError(
            RasterAlignmentErrorCode.OPTIONAL_DEPENDENCY_MISSING,
            RasterAlignmentStep.TRANSFORM_AOI_TO_WGS84,
            "Rasterio warp support is required to transform FABDEM AOI for STAC search.",
            {"extra": "geo"},
            retryable=False,
        ) from exc


__all__ = [
    "DEFAULT_TRANSFORM_BOUNDS_DENSIFY_POINTS",
    "STAC_WGS84_CRS",
    "RasterioAoiToWgs84Transformer",
    "transform_aoi_to_wgs84",
]
