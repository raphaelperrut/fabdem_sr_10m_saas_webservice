"""Tests for the optional STAC Sentinel-2 provider adapter."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from email.message import Message
from io import BytesIO
from typing import Any
from urllib.error import HTTPError

import pytest

from dtm_sr.application.ports import ProviderError, ProviderErrorCode, SceneQuery
from dtm_sr.domain import AreaOfInterest
from dtm_sr.infrastructure.providers import (
    FakeSentinelProvider,
    StacSentinelProvider,
    StacSentinelProviderConfig,
)
from dtm_sr.interfaces.api import AppSettings, build_container


class RecordingStacClient:
    """Mock STAC client that records request arguments and returns one scene."""

    def __init__(self) -> None:
        self.api_url: str | None = None
        self.payload: dict[str, Any] | None = None
        self.headers: dict[str, str] | None = None
        self.timeout_seconds: float | None = None

    def search(
        self,
        *,
        api_url: str,
        payload: Mapping[str, Any],
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> dict[str, Any]:
        self.api_url = api_url
        self.payload = dict(payload)
        self.headers = dict(headers)
        self.timeout_seconds = timeout_seconds
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "id": "S2A_FAKE_SCENE",
                    "collection": "sentinel-2-l2a",
                    "properties": {
                        "datetime": "2024-08-01T10:00:00Z",
                        "eo:cloud_cover": 3.5,
                    },
                    "assets": {
                        "B02": {"href": "https://example.test/B02.tif", "gsd": 10},
                        "B03": {"href": "https://example.test/B03.tif", "gsd": 10},
                        "B04": {"href": "https://example.test/B04.tif", "gsd": 10},
                        "B08": {"href": "https://example.test/B08.tif", "gsd": 10},
                    },
                }
            ],
        }


def scene_query() -> SceneQuery:
    """Build a WGS84 query suitable for STAC bbox search."""
    return SceneQuery(
        aoi=AreaOfInterest(bounds=(-47.95, -15.90, -47.90, -15.85), crs="EPSG:4326"),
        temporal_start=date(2024, 8, 1),
        temporal_end=date(2024, 8, 31),
        max_cloud_cover_percent=20.0,
    )


def test_stac_provider_uses_mock_client_and_returns_scene_metadata() -> None:
    client = RecordingStacClient()
    provider = StacSentinelProvider(
        StacSentinelProviderConfig(
            api_url="https://stac.example.test",
            collection_id="sentinel-2-l2a",
            auth_token="secret-token",
            max_items=5,
            timeout_seconds=12.0,
        ),
        client=client,
    )

    scene = provider.fetch_sentinel2(scene_query())

    assert scene.scene_id == "S2A_FAKE_SCENE"
    assert scene.provider == "stac"
    assert scene.cloud_cover_percent == 3.5
    assert set(scene.bands) == {"B02", "B03", "B04", "B08"}
    assert scene.bands["B04"].uri == "https://example.test/B04.tif"
    assert scene.bands["B04"].scale_factor == 0.0001
    assert client.api_url == "https://stac.example.test"
    assert client.headers == {"Authorization": "Bearer secret-token"}
    assert client.timeout_seconds == 12.0
    assert client.payload is not None
    assert client.payload["bbox"] == [-47.95, -15.90, -47.90, -15.85]
    assert client.payload["collections"] == ["sentinel-2-l2a"]
    assert client.payload["datetime"] == "2024-08-01T00:00:00Z/2024-08-31T23:59:59Z"
    assert client.payload["query"] == {"eo:cloud_cover": {"lte": 20.0}}


def test_stac_provider_retries_retryable_search_failure_with_bounded_backoff() -> None:
    class FlakyClient(RecordingStacClient):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def search(self, **kwargs: Any) -> dict[str, Any]:
            self.attempts += 1
            if self.attempts < 3:
                raise ProviderError(
                    ProviderErrorCode.PROVIDER_UNAVAILABLE,
                    "temporary TLS failure",
                    {},
                    retryable=True,
                )
            return super().search(**kwargs)

    client = FlakyClient()
    delays: list[float] = []
    provider = StacSentinelProvider(
        StacSentinelProviderConfig(
            api_url="https://stac.example.test",
            retry_max_attempts=4,
            retry_initial_delay_seconds=1.5,
            retry_max_delay_seconds=2.0,
        ),
        client=client,
        sleeper=delays.append,
    )

    scene = provider.fetch_sentinel2(scene_query())

    assert scene.scene_id == "S2A_FAKE_SCENE"
    assert client.attempts == 3
    assert delays == [1.5, 2.0]


def test_stac_provider_does_not_retry_non_retryable_failure() -> None:
    class AuthFailureClient:
        attempts = 0

        def search(self, **kwargs: Any) -> dict[str, Any]:
            del kwargs
            self.attempts += 1
            raise ProviderError(
                ProviderErrorCode.PROVIDER_AUTH_FAILED,
                "invalid token",
                {},
                retryable=False,
            )

    client = AuthFailureClient()
    provider = StacSentinelProvider(
        StacSentinelProviderConfig(api_url="https://stac.example.test"),
        client=client,
        sleeper=lambda _: None,
    )

    with pytest.raises(ProviderError):
        provider.fetch_sentinel2(scene_query())

    assert client.attempts == 1


def test_stac_provider_skips_candidate_without_required_bands() -> None:
    class MixedCandidateClient:
        def search(
            self,
            *,
            api_url: str,
            payload: Mapping[str, Any],
            headers: Mapping[str, str],
            timeout_seconds: float,
        ) -> dict[str, Any]:
            del api_url, payload, headers, timeout_seconds
            return {
                "type": "FeatureCollection",
                "features": [
                    {
                        "id": "S2A_MISSING_BANDS",
                        "collection": "sentinel-2-l2a",
                        "properties": {
                            "datetime": "2024-08-01T10:00:00Z",
                            "eo:cloud_cover": 1.0,
                        },
                        "assets": {
                            "thumbnail": {"href": "https://example.test/preview.png"},
                        },
                    },
                    {
                        "id": "S2A_VALID_BANDS",
                        "collection": "sentinel-2-l2a",
                        "properties": {
                            "datetime": "2024-08-02T10:00:00Z",
                            "eo:cloud_cover": 4.0,
                        },
                        "assets": {
                            "B02": {"href": "https://example.test/B02.tif", "gsd": 10},
                            "B03": {"href": "https://example.test/B03.tif", "gsd": 10},
                            "B04": {"href": "https://example.test/B04.tif", "gsd": 10},
                            "B08": {"href": "https://example.test/B08.tif", "gsd": 10},
                        },
                    },
                ],
            }

    provider = StacSentinelProvider(
        StacSentinelProviderConfig(api_url="https://stac.example.test"),
        client=MixedCandidateClient(),
    )

    scene = provider.fetch_sentinel2(scene_query())

    assert scene.scene_id == "S2A_VALID_BANDS"
    assert set(scene.bands) == {"B02", "B03", "B04", "B08"}


def test_stac_provider_no_scene_error_includes_request_bbox() -> None:
    class EmptyClient:
        def search(
            self,
            *,
            api_url: str,
            payload: Mapping[str, Any],
            headers: Mapping[str, str],
            timeout_seconds: float,
        ) -> dict[str, Any]:
            del api_url, payload, headers, timeout_seconds
            return {"type": "FeatureCollection", "features": []}

    provider = StacSentinelProvider(
        StacSentinelProviderConfig(api_url="https://stac.example.test"),
        client=EmptyClient(),
    )

    with pytest.raises(ProviderError) as exc_info:
        provider.fetch_sentinel2(scene_query())

    assert exc_info.value.code is ProviderErrorCode.NO_VALID_SENTINEL_SCENE
    assert exc_info.value.details["request_bbox"] == (-47.95, -15.90, -47.90, -15.85)
    assert exc_info.value.details["request_aoi_crs"] == "EPSG:4326"


def test_urllib_stac_search_client_reports_http_error_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dtm_sr.infrastructure.providers.stac_sentinel_provider as stac_provider_module
    from dtm_sr.infrastructure.providers.stac_sentinel_provider import UrllibStacSearchClient

    def raise_http_error(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise HTTPError(
            url="https://stac.example.test/search",
            code=400,
            msg="Bad Request",
            hdrs=Message(),
            fp=BytesIO(b'{"code":"BadRequest","description":"datetime value is invalid"}'),
        )

    monkeypatch.setattr(stac_provider_module, "urlopen", raise_http_error)
    client = UrllibStacSearchClient()

    with pytest.raises(ProviderError) as exc_info:
        client.search(
            api_url="https://stac.example.test",
            payload={
                "collections": ["sentinel-2-l2a"],
                "bbox": [-55.9, -22.9, -55.8, -22.8],
                "datetime": "2024-08-01T00:00:00Z/2024-08-31T23:59:59Z",
                "limit": 1,
            },
            headers={},
            timeout_seconds=30.0,
        )

    assert exc_info.value.code is ProviderErrorCode.PROVIDER_UNAVAILABLE
    assert exc_info.value.details["status_code"] == 400
    assert exc_info.value.details["provider_url"] == "https://stac.example.test"
    assert exc_info.value.details["request_url"] == "https://stac.example.test/search"
    assert exc_info.value.details["collection_id"] == ("sentinel-2-l2a",)
    assert exc_info.value.details["request_bbox"] == (-55.9, -22.9, -55.8, -22.8)
    assert exc_info.value.details["request_datetime"] == "2024-08-01T00:00:00Z/2024-08-31T23:59:59Z"
    assert "datetime value is invalid" in str(exc_info.value.details["response_body_preview"])


def test_stac_provider_missing_credential_configuration_is_coded() -> None:
    with pytest.raises(ProviderError) as exc_info:
        StacSentinelProviderConfig(api_url="")

    assert exc_info.value.code is ProviderErrorCode.PROVIDER_AUTH_FAILED
    assert exc_info.value.retryable is False


def test_stac_provider_rejects_non_wgs84_aoi_before_external_call() -> None:
    client = RecordingStacClient()
    provider = StacSentinelProvider(
        StacSentinelProviderConfig(api_url="https://stac.example.test"),
        client=client,
    )
    query = SceneQuery(
        aoi=AreaOfInterest(bounds=(500000.0, 7500000.0, 500100.0, 7500100.0), crs="EPSG:31983"),
        temporal_start=date(2024, 8, 1),
        temporal_end=date(2024, 8, 31),
        max_cloud_cover_percent=20.0,
    )

    with pytest.raises(ProviderError) as exc_info:
        provider.fetch_sentinel2(query)

    assert exc_info.value.code is ProviderErrorCode.INVALID_SCENE_QUERY
    assert client.payload is None


def test_default_container_keeps_real_provider_disabled() -> None:
    container = build_container(
        AppSettings(
            app_env="test",
            job_repository_backend="memory",
            enable_real_sentinel_provider=False,
            sentinel_provider="stac",
            stac_api_url="https://stac.example.test",
        )
    )

    assert isinstance(container.satellite_provider, FakeSentinelProvider)


def test_container_builds_stac_provider_only_when_feature_flag_is_enabled() -> None:
    container = build_container(
        AppSettings(
            app_env="test",
            job_repository_backend="memory",
            enable_real_sentinel_provider=True,
            sentinel_provider="stac",
            stac_api_url="https://stac.example.test",
        )
    )

    assert isinstance(container.satellite_provider, StacSentinelProvider)


def test_sentinel_asset_key_mapping_supports_b02_and_semantic_names() -> None:
    class SemanticAssetClient:
        def search(
            self,
            *,
            api_url: str,
            payload: Mapping[str, Any],
            headers: Mapping[str, str],
            timeout_seconds: float,
        ) -> dict[str, Any]:
            del api_url, payload, headers, timeout_seconds
            return {
                "type": "FeatureCollection",
                "features": [
                    {
                        "id": "S2A_SEMANTIC_ASSET_KEYS",
                        "collection": "sentinel-2-l2a",
                        "properties": {
                            "datetime": "2024-08-01T10:00:00Z",
                            "eo:cloud_cover": 1.0,
                        },
                        "assets": {
                            "blue": {"href": "https://example.test/blue.tif", "gsd": 10},
                            "green": {"href": "https://example.test/green.tif", "gsd": 10},
                            "red": {"href": "https://example.test/red.tif", "gsd": 10},
                            "nir": {"href": "https://example.test/nir.tif", "gsd": 10},
                        },
                    }
                ],
            }

    provider = StacSentinelProvider(
        StacSentinelProviderConfig(api_url="https://stac.example.test"),
        client=SemanticAssetClient(),
    )

    scene = provider.fetch_sentinel2(scene_query())

    assert set(scene.bands) == {"B02", "B03", "B04", "B08"}
    assert scene.bands["B02"].metadata["asset_key"] == "blue"
    assert scene.bands["B03"].metadata["asset_key"] == "green"
    assert scene.bands["B04"].metadata["asset_key"] == "red"
    assert scene.bands["B08"].metadata["asset_key"] == "nir"
