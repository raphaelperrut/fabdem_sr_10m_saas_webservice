#!/usr/bin/env python3
"""Manual smoke check for the optional STAC Sentinel-2 provider."""

from __future__ import annotations

import os
import sys
from datetime import date

from dtm_sr.application.ports import ProviderError, SceneQuery
from dtm_sr.domain import AreaOfInterest
from dtm_sr.infrastructure.providers import StacSentinelProvider, StacSentinelProviderConfig


def _parse_date(value: str, field_name: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.") from exc


def _parse_bbox(value: str) -> tuple[float, float, float, float]:
    parts = [part.strip() for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("STAC_SMOKE_BBOX must contain min_lon,min_lat,max_lon,max_lat.")
    min_lon, min_lat, max_lon, max_lat = (float(part) for part in parts)
    return (min_lon, min_lat, max_lon, max_lat)


def main() -> int:
    api_url = os.environ.get("STAC_API_URL", "").strip()
    if not api_url:
        print("STAC_API_URL is required for manual STAC smoke.", file=sys.stderr)
        return 2

    bbox = _parse_bbox(os.environ.get("STAC_SMOKE_BBOX", "-47.95,-15.90,-47.90,-15.85"))
    temporal_start = _parse_date(
        os.environ.get("STAC_SMOKE_START", "2024-08-01"),
        "STAC_SMOKE_START",
    )
    temporal_end = _parse_date(os.environ.get("STAC_SMOKE_END", "2024-08-31"), "STAC_SMOKE_END")
    cloud_cover = float(os.environ.get("STAC_SMOKE_MAX_CLOUD", "30"))

    provider = StacSentinelProvider(StacSentinelProviderConfig.from_env())
    query = SceneQuery(
        aoi=AreaOfInterest(bounds=bbox, crs="EPSG:4326"),
        temporal_start=temporal_start,
        temporal_end=temporal_end,
        max_cloud_cover_percent=cloud_cover,
    )

    try:
        scene = provider.fetch_sentinel2(query)
    except ProviderError as exc:
        print(exc.as_dict(), file=sys.stderr)
        return 1

    print(
        {
            "provider": scene.provider,
            "scene_id": scene.scene_id,
            "cloud_cover_percent": scene.cloud_cover_percent,
            "bands": sorted(scene.bands),
            "source_product": scene.source_product,
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
