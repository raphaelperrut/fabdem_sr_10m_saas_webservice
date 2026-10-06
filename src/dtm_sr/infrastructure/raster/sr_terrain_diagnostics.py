"""Native-source terrain attributes for diagnostics only; never warp SR/baseline."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from pyproj import Geod, Transformer
from rasterio.windows import Window

from dtm_sr.infrastructure.raster.sr_diagnostics import FloatArray, _read


def physical_basis(crs: Any, transform: Any, col: float, row: float) -> FloatArray:
    """Column/row displacement vectors in local ellipsoidal east/north meters."""
    geographic = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    geod = Geod(ellps="WGS84")
    x, y = transform * (col, row)
    lon, lat = geographic.transform(x, y)
    vectors = []
    for dc, dr in ((1, 0), (0, 1)):
        xx, yy = transform * (col + dc, row + dr)
        ll, pp = geographic.transform(xx, yy)
        azimuth, _, distance = geod.inv(lon, lat, ll, pp)
        angle = math.radians(azimuth)
        vectors.append([distance * math.sin(angle), distance * math.cos(angle)])
    basis = np.array(vectors, dtype=float).T
    if not np.isfinite(basis).all() or abs(np.linalg.det(basis)) < 1e-9:
        raise ValueError("Source DEM has a degenerate physical pixel basis.")
    return basis


def local_moments(z: FloatArray, ry: int, rx: int) -> tuple[FloatArray, FloatArray]:
    """Rectangular box moments, >=80% valid support; no invented edge elevations."""
    finite = np.isfinite(z)
    # Subtract a reference to reduce cancellation in E[z²]-E[z]².
    reference = float(np.nanmedian(z)) if finite.any() else 0.0
    shifted = np.where(finite, z - reference, 0.0)

    def sums(values: FloatArray) -> FloatArray:
        padded = np.pad(values, ((ry, ry), (rx, rx)))
        integral = np.pad(padded.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        h, w = 2 * ry + 1, 2 * rx + 1
        return np.asarray(
            integral[h:, w:] - integral[:-h, w:] - integral[h:, :-w] + integral[:-h, :-w],
            dtype=np.float64,
        )

    counts = sums(finite.astype(float))
    denominator = np.maximum(counts, 1)
    mean = sums(shifted) / denominator
    std = np.sqrt(np.maximum(0, sums(shifted**2) / denominator - mean**2))
    supported = finite & (counts >= 0.8 * (2 * ry + 1) * (2 * rx + 1))
    return np.where(supported, mean + reference, np.nan), np.where(supported, std, np.nan)


def terrain_attributes(
    z: FloatArray,
    basis: FloatArray,
    radii_m: tuple[float, float],
) -> dict[str, FloatArray]:
    """Central derivatives in local physical coordinates; Laplacian positive = concave."""
    center = z[1:-1, 1:-1]
    dc = (z[1:-1, 2:] - z[1:-1, :-2]) / 2
    dr = (z[2:, 1:-1] - z[:-2, 1:-1]) / 2
    inv = np.linalg.inv(basis)
    east, north = inv[0, 0] * dc + inv[1, 0] * dr, inv[0, 1] * dc + inv[1, 1] * dr
    dcc = z[1:-1, 2:] + z[1:-1, :-2] - 2 * center
    drr = z[2:, 1:-1] + z[:-2, 1:-1] - 2 * center
    dcr = (z[2:, 2:] - z[2:, :-2] - z[:-2, 2:] + z[:-2, :-2]) / 4
    metric = inv @ inv.T
    laplacian = metric[0, 0] * dcc + 2 * metric[0, 1] * dcr + metric[1, 1] * drr
    all_valid = np.ones(center.shape, dtype=bool)
    for r in range(3):
        for c in range(3):
            all_valid &= np.isfinite(z[r : r + center.shape[0], c : c + center.shape[1]])
    slope = np.full(z.shape, np.nan)
    curvature = slope.copy()
    slope[1:-1, 1:-1] = np.where(all_valid, np.degrees(np.arctan(np.hypot(east, north))), np.nan)
    curvature[1:-1, 1:-1] = np.where(all_valid, laplacian, np.nan)
    result = {"elevation": z, "slope": slope, "curvature": curvature}
    dx, dy = np.linalg.norm(basis[:, 0]), np.linalg.norm(basis[:, 1])
    for name, radius in zip(("local", "intermediate"), radii_m, strict=True):
        mean, std = local_moments(z, max(1, math.ceil(radius / dy)), max(1, math.ceil(radius / dx)))
        tpi = z - mean
        normalized = np.divide(tpi, std, out=np.zeros_like(tpi), where=std > 1e-9)
        normalized[~np.isfinite(tpi)] = np.nan
        result[f"tpi_{name}"] = normalized
        if name == "local":
            result["roughness"] = std
    return result


def source_zero_classes(elevation: FloatArray, tolerance: float) -> FloatArray:
    result = np.where(elevation == 0, 0, np.where(np.abs(elevation) <= tolerance, 1, 2)).astype(
        float
    )
    result[~np.isfinite(elevation)] = np.nan
    return result


def classify_terrain(
    attributes: dict[str, FloatArray],
    curvature_limits: tuple[float, float],
    roughness_limits: tuple[float, float],
    near_zero: float,
) -> dict[str, FloatArray]:
    """Classification after nearest native-cell sampling (equivalent to class nearest)."""
    slope = attributes["slope"]
    result = {"slope": np.searchsorted([2, 5, 15, 30], slope, side="right").astype(float)}
    for scale in ("local", "intermediate"):
        tpi = attributes[f"tpi_{scale}"]
        result[f"position_{scale}"] = np.where(tpi < -0.5, 0, np.where(tpi > 0.5, 2, 1)).astype(
            float
        )
        result[f"position_{scale}"][~np.isfinite(tpi)] = np.nan
    curvature = attributes["curvature"]
    result["curvature"] = np.where(
        curvature < curvature_limits[0], 0, np.where(curvature > curvature_limits[1], 2, 1)
    ).astype(float)
    result["roughness"] = np.searchsorted(
        roughness_limits, attributes["roughness"], side="left"
    ).astype(float)
    for name in ("slope", "curvature", "roughness"):
        result[name][~np.isfinite(attributes[name])] = np.nan
    position = result["position_intermediate"]
    result["combined"] = np.where(position == 0, np.where(slope < 5, 0, 1), position + 1).astype(
        float
    )
    result["valley_like"] = ((position == 0) & (result["curvature"] == 2) & (slope < 15)).astype(
        float
    )
    result["combined"][~np.isfinite(position) | ~np.isfinite(slope)] = np.nan
    result["valley_like"][~np.isfinite(position + slope + curvature)] = np.nan
    result["source_zero"] = source_zero_classes(attributes["elevation"], near_zero)
    return result


class SourceTerrain:
    """Read a bounded source patch+halo and sample only derived native attributes."""

    def __init__(self, source: Any, target: Any, scale: float, radii: tuple[float, float]) -> None:
        if source.count != 1 or source.crs is None:
            raise ValueError("Source DEM needs one band and an explicit CRS.")
        # Rasterio reads raw values; only the explicitly supplied diagnostic factor applies.
        # Scale/offset tags remain available in input_source_dem.grid for audit.
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("source-dem-vertical-scale must be finite and positive.")
        self.source, self.target, self.scale = source, target, scale
        self.mapping = Transformer.from_crs(target.crs, source.crs, always_xy=True)
        basis = physical_basis(source.crs, source.transform, source.width / 2, source.height / 2)
        pixel = float(np.linalg.norm(basis, axis=0).max())
        self.radii = (max(radii[0], 3 * pixel), max(radii[1], 10 * pixel))
        self.min_spacing = math.inf
        self.max_spacing = 0.0
        self.max_scale_variation = 0.0
        self.max_patch_pixels = 0

    def read(self, window: Window) -> dict[str, FloatArray]:
        rows, cols = np.mgrid[: int(window.height), : int(window.width)].astype(float)
        x, y = self.target.transform * (cols + window.col_off + 0.5, rows + window.row_off + 0.5)
        sx, sy = self.mapping.transform(x, y)
        cc, rr = ~self.source.transform * (sx, sy)
        if not np.isfinite(cc).all() or not np.isfinite(rr).all():
            raise ValueError("Source coordinate transfer produced nonfinite coordinates.")
        ci, ri = np.floor(cc).astype(np.int64), np.floor(rr).astype(np.int64)
        covered = (ci >= 0) & (ci < self.source.width) & (ri >= 0) & (ri < self.source.height)
        names = ("elevation", "slope", "curvature", "roughness", "tpi_local", "tpi_intermediate")
        result = {name: np.full(ci.shape, np.nan) for name in names}
        if not covered.any():
            return result
        c0, c1 = int(ci[covered].min()), int(ci[covered].max()) + 1
        r0, r1 = int(ri[covered].min()), int(ri[covered].max()) + 1
        basis = physical_basis(self.source.crs, self.source.transform, (c0 + c1) / 2, (r0 + r1) / 2)
        spacing = np.linalg.norm(basis, axis=0)
        self.min_spacing = min(self.min_spacing, float(spacing.min()))
        self.max_spacing = max(self.max_spacing, float(spacing.max()))
        hx, hy = (math.ceil(self.radii[1] / float(v)) + 2 for v in spacing)
        c0, c1 = max(0, c0 - hx), min(self.source.width, c1 + hx)
        r0, r1 = max(0, r0 - hy), min(self.source.height, r1 + hy)
        for c, r in ((c0, r0), (c1, r1)):
            corner_basis = physical_basis(self.source.crs, self.source.transform, c, r)
            variation = float(np.linalg.norm(corner_basis - basis) / np.linalg.norm(basis))
            self.max_scale_variation = max(self.max_scale_variation, variation)
            if variation > 0.01:
                raise ValueError(
                    "Source patch physical basis varies >1%; reduce block size or AOI."
                )
        size = (r1 - r0) * (c1 - c0)
        if size > 2_000_000:
            raise ValueError("Source patch exceeds 2 million pixels; reduce block size/radii.")
        self.max_patch_pixels = max(self.max_patch_pixels, size)
        values, valid = _read(self.source, Window(c0, r0, c1 - c0, r1 - r0))
        with np.errstate(over="raise", invalid="raise"):
            z = np.where(valid, values * self.scale, np.nan)
        if min(z.shape) < 3:
            result["elevation"][covered] = z[ri[covered] - r0, ci[covered] - c0]
            return result
        attributes = terrain_attributes(z, basis, self.radii)
        for name in names:
            result[name][covered] = attributes[name][ri[covered] - r0, ci[covered] - c0]
        return result

    def report(self) -> dict[str, Any]:
        return {
            "terrain_analysis_crs_or_distance_method": (
                "native source grid; WGS84 ellipsoid geodesic column/row vectors "
                "mapped to local east/north tangent meters per patch"
            ),
            "horizontal_unit": "meter",
            "vertical_unit": "meter_after_explicit_scale",
            "physical_basis_max_relative_variation": self.max_scale_variation,
            "physical_basis_variation_limit": 0.01,
            "pixel_spacing_m_range": [self.min_spacing, self.max_spacing]
            if self.max_spacing
            else None,
            "radii_m": dict(zip(("local", "intermediate"), self.radii, strict=True)),
            "window_rule": "odd rectangle; axis radius ceil(radius_m / physical pixel spacing)",
            "max_source_patch_pixels": self.max_patch_pixels,
            "source_patch_limit_pixels": 2_000_000,
            "transfer_method": "nearest native source cell at SR pixel centers; attributes only",
            "slope": "atan(norm(physical central gradient)), degrees; 3x3 valid stencil",
            "curvature": "local tangent-plane Laplacian; positive concave, negative convex; 1/m",
            "tpi": "(z-mean)/std; std<=1e-9 -> zero; classes <-0.5, [-0.5,0.5], >0.5",
            "roughness": "box population std in meters, local radius; >=80% valid box support",
            "limitation": "local constant metric approximation; excludes unsupported derivatives; "
            "physical radii rounded up to native pixel counts; no stream/hydrologic interpretation",
        }
