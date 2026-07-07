"""Small CRS equivalence helpers that avoid hard failures on WGS84 WKT."""

from __future__ import annotations

from importlib import import_module

WGS84_ALIASES = {"epsg:4326", "ogc:crs84", "crs84"}


def crs_equivalent(left: str, right: str) -> bool:
    """Return whether two CRS strings are equivalent for local raster decisions."""
    normalized_left = _normalize_crs_text(left)
    normalized_right = _normalize_crs_text(right)
    if not normalized_left or not normalized_right:
        return normalized_left == normalized_right
    if normalized_left == normalized_right:
        return True
    if is_wgs84_crs(left) and is_wgs84_crs(right):
        return True

    try:
        crs_module = import_module("rasterio.crs")
        left_crs = crs_module.CRS.from_user_input(left)
        right_crs = crs_module.CRS.from_user_input(right)
        return bool(left_crs == right_crs)
    except Exception:
        return False


def is_wgs84_crs(source_crs: str) -> bool:
    """Return whether a CRS string is recognizably geographic WGS84."""
    normalized = _normalize_crs_text(source_crs)
    if normalized in WGS84_ALIASES:
        return True
    if _looks_like_wgs84_geographic_wkt(source_crs):
        return True

    try:
        crs_module = import_module("rasterio.crs")
        crs = crs_module.CRS.from_user_input(source_crs)
        return bool(crs.to_epsg() == 4326 or crs == crs_module.CRS.from_epsg(4326))
    except Exception:
        return False


def normalize_crs_for_rasterio(source_crs: str) -> str:
    """Return a stable CRS string for Rasterio/GDAL calls and internal grids."""
    stripped = source_crs.strip()
    if is_wgs84_crs(stripped):
        return "EPSG:4326"
    return stripped


def _normalize_crs_text(source_crs: str) -> str:
    return source_crs.strip().lower().replace(" ", "")


def _looks_like_wgs84_geographic_wkt(source_crs: str) -> bool:
    normalized = _normalize_crs_text(source_crs)
    return (
        normalized.startswith("geogcs[")
        and '"wgs84"' in normalized
        and '"worldgeodeticsystem1984"' in normalized
        and 'spheroid["wgs84",6378137' in normalized
        and 'unit["degree"' in normalized
    )


__all__ = ["WGS84_ALIASES", "crs_equivalent", "is_wgs84_crs", "normalize_crs_for_rasterio"]
