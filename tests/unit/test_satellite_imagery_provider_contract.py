"""Tests for satellite imagery provider port and Sentinel-2 DTOs."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from dtm_sr.application import ApplicationErrorCode
from dtm_sr.application.ports import (
    BandAsset,
    ProviderError,
    ProviderErrorCode,
    SatelliteImageryProvider,
    SceneMetadata,
    SceneQuery,
)
from dtm_sr.application.ports.satellite_imagery import (
    SENTINEL2_REFLECTANCE_SCALE,
    SENTINEL2_REFLECTANCE_UNIT,
    SENTINEL2_REQUIRED_BANDS,
)
from dtm_sr.domain import AreaOfInterest


class ContractFakeProvider:
    """Small fake provider used only to validate the application port contract."""

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        assert query.required_bands == SENTINEL2_REQUIRED_BANDS
        bands = {
            band_id: BandAsset(
                band_id=band_id,
                uri=f"memory://sentinel/{band_id}.tif",
                resolution_m=10,
            )
            for band_id in query.required_bands
        }
        return SceneMetadata(
            provider="fake",
            scene_id="fake-scene-001",
            acquired_at=query.temporal_start,
            cloud_cover_percent=0.0,
            bands=bands,
        )


class RateLimitedProvider:
    """Fake provider that fails with a recoverable provider error."""

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        raise ProviderError(
            ProviderErrorCode.PROVIDER_RATE_LIMITED,
            "Provider rate limit was reached.",
            {"provider": "fake", "date_start": query.temporal_start.isoformat()},
            retryable=True,
        )


def sample_aoi() -> AreaOfInterest:
    return AreaOfInterest(bounds=(0.0, 0.0, 100.0, 100.0), crs="EPSG:31983")


def sample_query() -> SceneQuery:
    return SceneQuery(
        aoi=sample_aoi(),
        temporal_start=date(2024, 1, 1),
        temporal_end=date(2024, 12, 31),
        max_cloud_cover_percent=20,
    )


def test_fake_provider_returns_required_bands() -> None:
    provider: SatelliteImageryProvider = ContractFakeProvider()

    scene = provider.fetch_sentinel2(sample_query())

    assert set(scene.bands) == set(SENTINEL2_REQUIRED_BANDS)
    scene.ensure_required_bands()
    assert scene.provider == "fake"
    assert scene.cloud_cover_percent == 0.0
    assert scene.bands["B02"].unit == SENTINEL2_REFLECTANCE_UNIT
    assert scene.bands["B02"].scale_factor == SENTINEL2_REFLECTANCE_SCALE
    assert scene.bands["B02"].resolution_m == 10.0


def test_provider_error_maps_to_recoverable_failure() -> None:
    provider: SatelliteImageryProvider = RateLimitedProvider()

    with pytest.raises(ProviderError) as exc_info:
        provider.fetch_sentinel2(sample_query())

    provider_error = exc_info.value
    application_error = provider_error.as_application_error()

    assert provider_error.code is ProviderErrorCode.PROVIDER_RATE_LIMITED
    assert provider_error.retryable is True
    assert application_error.code is ApplicationErrorCode.SATELLITE_PROVIDER_ERROR
    assert application_error.retryable is True
    assert application_error.details["provider_code"] == "PROVIDER_RATE_LIMITED"
    assert application_error.details["provider"] == "fake"


def test_scene_query_validates_temporal_window_and_cloud_cover() -> None:
    with pytest.raises(ProviderError) as temporal_error:
        SceneQuery(
            aoi=sample_aoi(),
            temporal_start=date(2024, 12, 31),
            temporal_end=date(2024, 1, 1),
            max_cloud_cover_percent=20,
        )

    assert temporal_error.value.code is ProviderErrorCode.INVALID_SCENE_QUERY

    with pytest.raises(ProviderError) as cloud_error:
        SceneQuery(
            aoi=sample_aoi(),
            temporal_start=date(2024, 1, 1),
            temporal_end=date(2024, 12, 31),
            max_cloud_cover_percent=101,
        )

    assert cloud_error.value.code is ProviderErrorCode.INVALID_SCENE_QUERY


def test_scene_metadata_detects_missing_required_bands() -> None:
    scene = SceneMetadata(
        provider="fake",
        scene_id="fake-missing-band",
        acquired_at=date(2024, 1, 1),
        cloud_cover_percent=0,
        bands={
            "B02": BandAsset("B02", "memory://B02.tif", 10),
            "B03": BandAsset("B03", "memory://B03.tif", 10),
        },
    )

    with pytest.raises(ProviderError) as exc_info:
        scene.ensure_required_bands()

    assert exc_info.value.code is ProviderErrorCode.MISSING_REQUIRED_BANDS
    assert exc_info.value.retryable is True
    assert exc_info.value.details["missing_bands"] == ("B04", "B08")


def test_provider_dtos_are_immutable() -> None:
    scene = ContractFakeProvider().fetch_sentinel2(sample_query())

    with pytest.raises(TypeError):
        scene.bands["B11"] = BandAsset("B11", "memory://B11.tif", 20)  # type: ignore[index]

    with pytest.raises(FrozenInstanceError):
        scene.provider = "other"  # type: ignore[misc]
