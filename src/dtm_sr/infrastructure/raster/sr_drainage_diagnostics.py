"""Optional user-supplied vector distance context, never drainage extraction."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import shapely  # type: ignore[import-untyped]
from pyproj import CRS, Geod, Transformer
from shapely.geometry import shape  # type: ignore[import-untyped]
from shapely.ops import transform, unary_union  # type: ignore[import-untyped]

from dtm_sr.infrastructure.raster.sr_diagnostics import FloatArray
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import file_identity


class ReferenceDrainage:
    """Regional AEQD distances; explicit distortion bound and line-only GeoJSON."""

    def __init__(self, path: Path, sr: Any) -> None:
        if path.suffix.lower() not in {".json", ".geojson"}:
            raise ValueError(
                "Reference drainage supports line GeoJSON only; convert externally with CRS."
            )
        if path.stat().st_size > 32_000_000:
            raise ValueError("Reference drainage GeoJSON exceeds the 32 MB diagnostic limit.")
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("type") != "FeatureCollection":
            raise ValueError("Reference drainage must be a GeoJSON FeatureCollection.")
        geo = Transformer.from_crs(sr.crs, "EPSG:4326", always_xy=True)
        cx, cy = sr.transform * (sr.width / 2, sr.height / 2)
        lon, lat = geo.transform(cx, cy)
        self.crs = CRS.from_proj4(f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m")
        self.mapping = Transformer.from_crs(sr.crs, self.crs, always_xy=True)
        geod = Geod(ellps="WGS84")
        max_distance = 0.0
        for corner in ((0, 0), (sr.width, 0), (0, sr.height), (sr.width, sr.height)):
            x, y = sr.transform * corner
            ll, pp = geo.transform(x, y)
            max_distance = max(max_distance, geod.inv(lon, lat, ll, pp)[2])
        if max_distance > 500_000:
            raise ValueError(
                "Drainage metric AOI exceeds 500 km from center; subdivide externally."
            )
        vector_crs = data.get("crs", {}).get("properties", {}).get("name", "EPSG:4326")
        mapping = Transformer.from_crs(vector_crs, self.crs, always_xy=True)
        lines = []
        for feature in data["features"]:
            geometry = shape(feature["geometry"])
            if geometry.geom_type not in {"LineString", "MultiLineString"} or not geometry.is_valid:
                raise ValueError(
                    "Reference drainage requires valid LineString/MultiLineString features."
                )
            projected = transform(mapping.transform, geometry)
            if not projected.is_empty and np.isfinite(projected.bounds).all():
                lines.append(projected)
        if not lines:
            raise ValueError("Reference drainage contains no usable lines.")
        self.geometry = unary_union(lines)
        angle = max_distance / 6_371_000
        self.description = {
            "status": "executed",
            "input": file_identity(path),
            "independence": (
                "user-supplied external reference; independence cannot be proved from geometry"
            ),
            "distance_method": (
                "planar nearest polyline in AOI-centered WGS84 azimuthal equidistant CRS"
            ),
            "analysis_crs": self.crs.to_wkt(),
            "units": "meter",
            "aoi_max_center_distance_m": max_distance,
            "approximate_spherical_transverse_scale_excess": angle / math.sin(angle) - 1
            if angle
            else 0,
            "intervals_m": "[0,20),[20,50),[50,100),[100,250),[250,infinity)",
            "limitation": (
                "regional distance approximation, not exact ellipsoidal point-to-line; "
                "long sparse source segments may need external densification; no vectors "
                "generated from SR/baseline"
            ),
        }

    def classes(self, sr: Any, window: Any) -> FloatArray:
        row, col = np.mgrid[: int(window.height), : int(window.width)]
        x, y = sr.transform * (col + window.col_off + 0.5, row + window.row_off + 0.5)
        xx, yy = self.mapping.transform(x, y)
        distance = shapely.distance(shapely.points(xx, yy), self.geometry)
        return np.asarray(
            np.searchsorted([20, 50, 100, 250], distance, side="right"), dtype=np.float64
        )
