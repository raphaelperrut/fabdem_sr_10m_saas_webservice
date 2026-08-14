"""Optional STAC Sentinel-2 provider adapter behind a feature flag."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from types import MappingProxyType
from typing import Any, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dtm_sr.application.ports import (
    BandAsset,
    ProviderError,
    ProviderErrorCode,
    SatelliteImageryProvider,
    SceneMetadata,
    SceneQuery,
)
from dtm_sr.application.ports.satellite_imagery import (
    SENTINEL2_BAND_ALIASES,
    SENTINEL2_REFLECTANCE_SCALE,
    SENTINEL2_REFLECTANCE_UNIT,
    SENTINEL2_REQUIRED_BANDS,
)

DEFAULT_STAC_ASSET_KEYS: Mapping[str, str] = MappingProxyType(
    {
        "B02": "B02",
        "B03": "B03",
        "B04": "B04",
        "B08": "B08",
    }
)


class StacSearchClient(Protocol):
    """Minimal STAC search client contract used by the adapter.

    Tests can inject a fake implementation. The default implementation uses only
    Python standard library HTTP calls and is created lazily by the provider.
    """

    def search(
        self,
        *,
        api_url: str,
        payload: Mapping[str, Any],
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        """Return the parsed STAC search response."""


@dataclass(frozen=True, slots=True)
class StacSentinelProviderConfig:
    """Configuration for the optional STAC Sentinel-2 adapter."""

    api_url: str
    collection_id: str = "sentinel-2-l2a"
    auth_token: str | None = None
    provider_name: str = "stac"
    max_items: int = 10
    timeout_seconds: float = 30.0
    retry_max_attempts: int = 4
    retry_initial_delay_seconds: float = 2.0
    retry_max_delay_seconds: float = 20.0
    asset_keys: Mapping[str, str] = field(default_factory=lambda: DEFAULT_STAC_ASSET_KEYS)

    def __post_init__(self) -> None:
        api_url = self.api_url.strip()
        if not api_url:
            raise ProviderError(
                ProviderErrorCode.PROVIDER_AUTH_FAILED,
                "STAC provider is enabled, but STAC_API_URL is not configured.",
                {"env": "STAC_API_URL"},
                retryable=False,
            )
        object.__setattr__(self, "api_url", api_url.rstrip("/"))

        collection_id = self.collection_id.strip()
        if not collection_id:
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "STAC collection id must be configured.",
                {"field": "collection_id"},
                retryable=False,
            )
        object.__setattr__(self, "collection_id", collection_id)

        if self.max_items <= 0:
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "STAC max_items must be greater than zero.",
                {"field": "max_items", "value": self.max_items},
                retryable=False,
            )

        if self.timeout_seconds <= 0:
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "STAC timeout_seconds must be greater than zero.",
                {"field": "timeout_seconds", "value": self.timeout_seconds},
                retryable=False,
            )

        if self.retry_max_attempts <= 0:
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "STAC retry_max_attempts must be greater than zero.",
                {"field": "retry_max_attempts", "value": self.retry_max_attempts},
                retryable=False,
            )
        if self.retry_initial_delay_seconds < 0 or self.retry_max_delay_seconds < 0:
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "STAC retry delays must not be negative.",
                {},
                retryable=False,
            )

        normalized_asset_keys = {
            _ensure_band_id(band_id): _ensure_non_empty_string(asset_key, "asset_key")
            for band_id, asset_key in self.asset_keys.items()
        }
        object.__setattr__(self, "asset_keys", MappingProxyType(normalized_asset_keys))

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> StacSentinelProviderConfig:
        """Build config from environment variables or test-provided mapping."""
        values = environ or os.environ
        return cls(
            api_url=values.get("STAC_API_URL", ""),
            collection_id=values.get("STAC_COLLECTION_ID", "sentinel-2-l2a"),
            auth_token=values.get("STAC_AUTH_TOKEN") or None,
            provider_name=values.get("STAC_PROVIDER_NAME", "stac"),
            max_items=int(values.get("STAC_MAX_ITEMS", "10")),
            timeout_seconds=float(values.get("STAC_TIMEOUT_SECONDS", "30")),
            retry_max_attempts=int(values.get("STAC_RETRY_MAX_ATTEMPTS", "4")),
            retry_initial_delay_seconds=float(
                values.get("STAC_RETRY_INITIAL_DELAY_SECONDS", "2")
            ),
            retry_max_delay_seconds=float(values.get("STAC_RETRY_MAX_DELAY_SECONDS", "20")),
        )


class UrllibStacSearchClient:
    """Small standard-library STAC /search client.

    The client is intentionally narrow. It is not used by the default CI path and
    is covered through the provider using fake clients in unit tests.
    """

    def search(
        self,
        *,
        api_url: str,
        payload: Mapping[str, Any],
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        """POST to a STAC search endpoint and return parsed JSON."""
        request_url = f"{api_url}/search"
        request_headers = {
            "Accept": "application/geo+json, application/json",
            "Content-Type": "application/json",
            **dict(headers),
        }
        request = Request(
            request_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=request_headers,
            method="POST",
        )
        try:
            # STAC_API_URL is validated to allow only http/https schemes.
            with urlopen(request, timeout=timeout_seconds) as response:  # nosec B310
                raw_body = response.read().decode("utf-8")
        except HTTPError as exc:
            details = _http_error_details(
                exc,
                api_url=api_url,
                request_url=request_url,
                payload=payload,
            )
            if exc.code in {401, 403}:
                raise ProviderError(
                    ProviderErrorCode.PROVIDER_AUTH_FAILED,
                    "STAC provider rejected authentication.",
                    details,
                    retryable=False,
                ) from exc
            if exc.code == 429:
                raise ProviderError(
                    ProviderErrorCode.PROVIDER_RATE_LIMITED,
                    "STAC provider rate limit reached.",
                    details,
                    retryable=True,
                ) from exc
            raise ProviderError(
                ProviderErrorCode.PROVIDER_UNAVAILABLE,
                "STAC provider returned an HTTP error.",
                details,
                retryable=True,
            ) from exc
        except URLError as exc:
            raise ProviderError(
                ProviderErrorCode.PROVIDER_UNAVAILABLE,
                "STAC provider is unavailable.",
                {"reason": str(exc.reason)},
                retryable=True,
            ) from exc

        try:
            parsed = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "STAC provider returned invalid JSON.",
                {},
                retryable=True,
            ) from exc
        if not isinstance(parsed, dict):
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "STAC provider response must be a JSON object.",
                {},
                retryable=True,
            )
        return parsed


class StacSentinelProvider(SatelliteImageryProvider):
    """Optional Sentinel-2 provider backed by a STAC API.

    This adapter is disabled by default in the composition root. It is intended
    for manual smoke runs and controlled environments, while CI continues to use
    deterministic fake fixtures.
    """

    def __init__(
        self,
        config: StacSentinelProviderConfig,
        client: StacSearchClient | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._client = client or UrllibStacSearchClient()
        self._sleeper = sleeper

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        """Return provider-independent metadata for a STAC Sentinel-2 scene."""
        _ensure_wgs84_query(query)
        payload = self._build_search_payload(query)
        response = self._search_with_retry(payload)
        features = _as_sequence(response.get("features"), "features")
        if not features:
            raise ProviderError(
                ProviderErrorCode.NO_VALID_SENTINEL_SCENE,
                "STAC provider found no Sentinel-2 scene matching the query.",
                self._query_details(query),
                retryable=True,
            )

        candidate_errors: list[dict[str, Any]] = []
        for index, raw_feature in enumerate(sorted(features, key=_feature_cloud_cover)):
            try:
                feature = _as_mapping(raw_feature, f"features[{index}]")
                scene = self._scene_from_feature(feature, query)
                scene.ensure_required_bands(query.required_bands)
                return scene
            except ProviderError as exc:
                candidate_errors.append(
                    {
                        "candidate_index": index,
                        "feature_id": _feature_id(raw_feature),
                        "code": exc.code.value,
                        "message": exc.message,
                        "details": dict(exc.details),
                    }
                )

        raise ProviderError(
            ProviderErrorCode.MISSING_REQUIRED_BANDS,
            "STAC provider returned scenes, but none expose all required Sentinel-2 bands.",
            {
                **self._query_details(query),
                "candidate_count": len(features),
                "candidate_errors": tuple(candidate_errors),
            },
            retryable=True,
        )

    def _search_with_retry(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        """Retry transient STAC transport/provider failures with bounded backoff."""
        for attempt in range(1, self._config.retry_max_attempts + 1):
            try:
                return self._client.search(
                    api_url=self._config.api_url,
                    payload=payload,
                    headers=self._headers(),
                    timeout_seconds=self._config.timeout_seconds,
                )
            except ProviderError as exc:
                if not exc.retryable or attempt >= self._config.retry_max_attempts:
                    if exc.retryable:
                        raise ProviderError(
                            exc.code,
                            exc.message,
                            {
                                **dict(exc.details),
                                "retry_attempts": attempt,
                                "retry_exhausted": True,
                            },
                            retryable=True,
                        ) from exc
                    raise
                delay = min(
                    self._config.retry_initial_delay_seconds * (2 ** (attempt - 1)),
                    self._config.retry_max_delay_seconds,
                )
                if delay > 0:
                    self._sleeper(delay)
        raise AssertionError("STAC retry loop exited unexpectedly.")

    def _build_search_payload(self, query: SceneQuery) -> dict[str, Any]:
        return {
            "collections": [self._config.collection_id],
            "bbox": list(query.aoi.bounds),
            "datetime": _stac_datetime_interval(query.temporal_start, query.temporal_end),
            "limit": self._config.max_items,
            "query": {
                "eo:cloud_cover": {
                    "lte": query.max_cloud_cover_percent,
                }
            },
        }

    def _headers(self) -> dict[str, str]:
        if self._config.auth_token:
            return {"Authorization": f"Bearer {self._config.auth_token}"}
        return {}

    def _query_details(self, query: SceneQuery) -> dict[str, Any]:
        return {
            "collection_id": self._config.collection_id,
            "request_bbox": tuple(query.aoi.bounds),
            "request_aoi_crs": query.aoi.crs,
            "temporal_start": query.temporal_start.isoformat(),
            "temporal_end": query.temporal_end.isoformat(),
            "max_cloud_cover_percent": query.max_cloud_cover_percent,
        }

    def _scene_from_feature(
        self,
        feature: Mapping[str, Any],
        query: SceneQuery,
    ) -> SceneMetadata:
        properties = _as_mapping(feature.get("properties", {}), "properties")
        assets = _as_mapping(feature.get("assets", {}), "assets")
        scene_id = _optional_string(feature.get("id"), default="stac-scene")
        acquired_at = _parse_datetime_or_date(
            properties.get("datetime"),
            fallback=query.temporal_start,
        )
        cloud_cover = _as_float(properties.get("eo:cloud_cover", 0.0), "eo:cloud_cover")
        bands = self._bands_from_assets(assets, query.required_bands)
        return SceneMetadata(
            provider=self._config.provider_name,
            scene_id=scene_id,
            acquired_at=acquired_at,
            cloud_cover_percent=cloud_cover,
            bands=bands,
            metadata={
                "collection_id": self._config.collection_id,
                "source": "stac",
                "required_bands": query.required_bands,
                "feature_collection": _optional_string(feature.get("collection"), default=""),
            },
        )

    def _bands_from_assets(
        self,
        assets: Mapping[str, Any],
        required_bands: tuple[str, ...],
    ) -> dict[str, BandAsset]:
        bands: dict[str, BandAsset] = {}
        missing: list[str] = []
        for band_id in required_bands:
            asset_key = self._config.asset_keys.get(band_id, band_id)
            asset_key, raw_asset = _select_asset_by_candidate_keys(
                assets,
                candidate_keys=_candidate_asset_keys(band_id, asset_key),
            )
            if raw_asset is None:
                missing.append(band_id)
                continue
            asset = _as_mapping(raw_asset, f"assets.{asset_key}")
            href = _ensure_non_empty_string(asset.get("href"), f"assets.{asset_key}.href")
            bands[band_id] = BandAsset(
                band_id=band_id,
                uri=href,
                resolution_m=_as_float(asset.get("gsd", 10.0), f"assets.{asset_key}.gsd"),
                unit=SENTINEL2_REFLECTANCE_UNIT,
                scale_factor=SENTINEL2_REFLECTANCE_SCALE,
                nodata_value=_optional_float(asset.get("nodata"), f"assets.{asset_key}.nodata"),
                metadata={
                    "asset_key": asset_key,
                    "alias": SENTINEL2_BAND_ALIASES.get(band_id),
                    "title": asset.get("title"),
                    "type": asset.get("type"),
                },
            )
        if missing:
            raise ProviderError(
                ProviderErrorCode.MISSING_REQUIRED_BANDS,
                "STAC scene does not contain all required Sentinel-2 band assets.",
                {
                    "missing_bands": tuple(missing),
                    "required_bands": required_bands,
                    "available_asset_keys": tuple(sorted(str(key) for key in assets)),
                },
                retryable=True,
            )
        return bands


def _stac_datetime_interval(temporal_start: date, temporal_end: date) -> str:
    """Return a STAC /search datetime interval using RFC3339 UTC bounds."""
    return f"{temporal_start.isoformat()}T00:00:00Z/{temporal_end.isoformat()}T23:59:59Z"


def _http_error_details(
    exc: HTTPError,
    *,
    api_url: str,
    request_url: str,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Build actionable diagnostics for STAC HTTP errors."""
    response_body = _read_http_error_body(exc)
    details: dict[str, Any] = {
        "status_code": exc.code,
        "provider_url": api_url,
        "request_url": request_url,
    }
    collection_ids = payload.get("collections")
    if isinstance(collection_ids, Sequence) and not isinstance(collection_ids, str):
        details["collection_id"] = tuple(str(value) for value in collection_ids)
    request_bbox = payload.get("bbox")
    if isinstance(request_bbox, Sequence) and not isinstance(request_bbox, str):
        details["request_bbox"] = tuple(request_bbox)
    request_datetime = payload.get("datetime")
    if isinstance(request_datetime, str):
        details["request_datetime"] = request_datetime
    if response_body:
        details["response_body_preview"] = response_body[:2048]
    return details


def _read_http_error_body(exc: HTTPError) -> str:
    try:
        raw_body = exc.read()
    except OSError:
        return ""
    if not raw_body:
        return ""
    return raw_body.decode("utf-8", errors="replace").strip()


def _candidate_asset_keys(band_id: str, configured_asset_key: str) -> tuple[str, ...]:
    alias = SENTINEL2_BAND_ALIASES.get(band_id)
    candidates = [configured_asset_key, band_id]
    if alias is not None:
        candidates.append(alias)
    deduplicated: list[str] = []
    for candidate in candidates:
        if candidate not in deduplicated:
            deduplicated.append(candidate)
    return tuple(deduplicated)


def _feature_cloud_cover(feature: object) -> float:
    if not isinstance(feature, Mapping):
        return float("inf")
    properties = feature.get("properties")
    if not isinstance(properties, Mapping):
        return float("inf")
    raw_cloud_cover = properties.get("eo:cloud_cover")
    if not isinstance(raw_cloud_cover, int | float | str):
        return float("inf")
    try:
        return float(raw_cloud_cover)
    except ValueError:
        return float("inf")


def _feature_id(feature: object) -> str:
    if not isinstance(feature, Mapping):
        return ""
    return _optional_string(feature.get("id"), default="")


def _select_asset_by_candidate_keys(
    assets: Mapping[str, Any],
    *,
    candidate_keys: tuple[str, ...],
) -> tuple[str, Any | None]:
    for candidate_key in candidate_keys:
        raw_asset = assets.get(candidate_key)
        if raw_asset is not None:
            return candidate_key, raw_asset
    return candidate_keys[0], None


class DisabledRealSentinelProvider(SatelliteImageryProvider):
    """Guard object used when a real provider is intentionally disabled."""

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        """Fail clearly when code attempts to use a disabled real provider."""
        raise ProviderError(
            ProviderErrorCode.PROVIDER_AUTH_FAILED,
            "Real Sentinel-2 provider is disabled by configuration.",
            {"feature_flag": "ENABLE_REAL_SENTINEL_PROVIDER"},
            retryable=False,
        )


def _ensure_wgs84_query(query: SceneQuery) -> None:
    crs = query.aoi.crs.strip().lower()
    if crs not in {"epsg:4326", "ogc:crs84", "crs84"}:
        raise ProviderError(
            ProviderErrorCode.INVALID_SCENE_QUERY,
            "Initial STAC adapter expects AOI bounds in EPSG:4326/CRS84.",
            {"aoi_crs": query.aoi.crs},
            retryable=False,
        )


def _ensure_band_id(value: object) -> str:
    band_id = _ensure_non_empty_string(value, "band_id")
    if band_id not in SENTINEL2_REQUIRED_BANDS:
        raise ProviderError(
            ProviderErrorCode.INVALID_SCENE_QUERY,
            "Unsupported Sentinel-2 band id in STAC asset mapping.",
            {"band_id": band_id, "supported_bands": SENTINEL2_REQUIRED_BANDS},
            retryable=False,
        )
    return band_id


def _ensure_non_empty_string(value: object, field_name: str) -> str:
    if not isinstance(value, str):
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"{field_name} must be a string.",
            {"field": field_name, "value_type": type(value).__name__},
            retryable=False,
        )
    normalized = value.strip()
    if not normalized:
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"{field_name} must be a non-empty string.",
            {"field": field_name},
            retryable=False,
        )
    return normalized


def _optional_string(value: object, *, default: str) -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip() or default
    return str(value)


def _as_float(value: object, field_name: str) -> float:
    if isinstance(value, bool):
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"{field_name} cannot be boolean.",
            {"field": field_name},
            retryable=False,
        )
    if isinstance(value, int | float | str):
        return float(value)
    raise ProviderError(
        ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
        f"{field_name} must be numeric.",
        {"field": field_name, "value_type": type(value).__name__},
        retryable=False,
    )


def _optional_float(value: object, field_name: str) -> float | None:
    if value is None:
        return None
    return _as_float(value, field_name)


def _as_mapping(value: object, field_name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"{field_name} must be an object.",
            {"field": field_name, "value_type": type(value).__name__},
            retryable=True,
        )
    return cast(Mapping[str, Any], value)


def _as_sequence(value: object, field_name: str) -> Sequence[Any]:
    if isinstance(value, str) or not isinstance(value, Sequence):
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"{field_name} must be an array.",
            {"field": field_name, "value_type": type(value).__name__},
            retryable=True,
        )
    return value


def _parse_datetime_or_date(value: object, *, fallback: date) -> date | datetime:
    if not isinstance(value, str) or not value.strip():
        return fallback
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return fallback


__all__ = [
    "DEFAULT_STAC_ASSET_KEYS",
    "DisabledRealSentinelProvider",
    "StacSearchClient",
    "StacSentinelProvider",
    "StacSentinelProviderConfig",
    "UrllibStacSearchClient",
]
