"""Tests for deterministic FakeSentinelProvider and Sentinel-2 fixtures."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from dtm_sr.application.ports import ProviderError, ProviderErrorCode, SceneQuery
from dtm_sr.application.ports.satellite_imagery import SENTINEL2_REQUIRED_BANDS
from dtm_sr.domain import AreaOfInterest
from dtm_sr.infrastructure.providers import DEFAULT_SENTINEL2_FIXTURE_DIR, FakeSentinelProvider

EXPECTED_TRANSFORM = [10.0, 0.0, 500000.0, 0.0, -10.0, 7500000.0]
EXPECTED_CRS = "EPSG:31983"
EXPECTED_WIDTH = 4
EXPECTED_HEIGHT = 4


def sample_query() -> SceneQuery:
    return SceneQuery(
        aoi=AreaOfInterest(bounds=(500000.0, 7499960.0, 500040.0, 7500000.0), crs=EXPECTED_CRS),
        temporal_start=date(2024, 6, 1),
        temporal_end=date(2024, 6, 30),
        max_cloud_cover_percent=20,
    )


def fixture_path(band_id: str) -> Path:
    return DEFAULT_SENTINEL2_FIXTURE_DIR / f"{band_id}.json"


def test_fake_provider_returns_required_bands() -> None:
    provider = FakeSentinelProvider.success()

    scene = provider.fetch_sentinel2(sample_query())

    assert scene.provider == "fake-sentinel"
    assert scene.scene_id == "fake-sentinel2-composite-001"
    assert set(scene.bands) == set(SENTINEL2_REQUIRED_BANDS)
    for band_id in SENTINEL2_REQUIRED_BANDS:
        asset = scene.bands[band_id]
        assert asset.uri == fixture_path(band_id).resolve().as_uri()
        assert asset.resolution_m == 10.0
        assert asset.metadata["crs"] == EXPECTED_CRS
        assert asset.metadata["transform"] == EXPECTED_TRANSFORM
        assert asset.metadata["width"] == EXPECTED_WIDTH
        assert asset.metadata["height"] == EXPECTED_HEIGHT


def test_fake_provider_fixtures_have_known_aligned_grid() -> None:
    scene = FakeSentinelProvider.success().fetch_sentinel2(sample_query())

    grids = {
        (
            asset.metadata["crs"],
            tuple(asset.metadata["transform"]),
            asset.metadata["width"],
            asset.metadata["height"],
            asset.metadata["resolution_m"],
        )
        for asset in scene.bands.values()
    }

    assert grids == {
        (
            EXPECTED_CRS,
            tuple(EXPECTED_TRANSFORM),
            EXPECTED_WIDTH,
            EXPECTED_HEIGHT,
            10.0,
        )
    }


def test_fake_provider_no_scene_raises_no_valid_scene() -> None:
    provider = FakeSentinelProvider.no_scene()

    with pytest.raises(ProviderError) as exc_info:
        provider.fetch_sentinel2(sample_query())

    error = exc_info.value
    assert error.code is ProviderErrorCode.NO_VALID_SENTINEL_SCENE
    assert error.retryable is True
    assert error.details["provider"] == "fake-sentinel"


def test_fake_provider_missing_band_raises_missing_band() -> None:
    provider = FakeSentinelProvider.missing_band(missing_bands=("B08",))

    with pytest.raises(ProviderError) as exc_info:
        provider.fetch_sentinel2(sample_query())

    error = exc_info.value
    assert error.code is ProviderErrorCode.MISSING_REQUIRED_BANDS
    assert error.retryable is True
    assert error.details["missing_bands"] == ("B08",)


def test_fake_provider_is_reproducible() -> None:
    query = sample_query()

    first = FakeSentinelProvider.success().fetch_sentinel2(query)
    second = FakeSentinelProvider.success().fetch_sentinel2(query)

    assert first.scene_id == second.scene_id
    assert first.bands["B04"].metadata["data"] == second.bands["B04"].metadata["data"]
