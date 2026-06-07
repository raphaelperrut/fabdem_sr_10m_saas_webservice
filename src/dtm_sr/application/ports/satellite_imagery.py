"""Satellite imagery provider port and Sentinel-2 scene contracts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.domain import AreaOfInterest

SENTINEL2_REQUIRED_BANDS: tuple[str, ...] = ("B02", "B03", "B04", "B08")
SENTINEL2_BAND_ALIASES: Mapping[str, str] = MappingProxyType(
    {
        "B02": "blue",
        "B03": "green",
        "B04": "red",
        "B08": "nir",
    }
)
SENTINEL2_REFLECTANCE_UNIT = "surface_reflectance"
SENTINEL2_REFLECTANCE_SCALE = 0.0001


def _freeze_mapping(value: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return MappingProxyType(dict(value or {}))


def _ensure_non_empty_string(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"{field_name} must be a non-empty string.",
            {"field": field_name},
            retryable=False,
        )
    return normalized


def _ensure_cloud_cover(value: float, field_name: str) -> float:
    normalized = float(value)
    if not 0.0 <= normalized <= 100.0:
        raise ProviderError(
            ProviderErrorCode.INVALID_SCENE_QUERY,
            f"{field_name} must be between 0 and 100 percent.",
            {"field": field_name, "value": normalized},
            retryable=False,
        )
    return normalized


class ProviderErrorCode(StrEnum):
    """Stable error codes emitted by satellite imagery providers."""

    AOI_TOO_LARGE_FOR_PROVIDER = "AOI_TOO_LARGE_FOR_PROVIDER"
    EXPORT_TIMEOUT = "EXPORT_TIMEOUT"
    INVALID_PROVIDER_RESPONSE = "INVALID_PROVIDER_RESPONSE"
    INVALID_SCENE_QUERY = "INVALID_SCENE_QUERY"
    MISSING_REQUIRED_BANDS = "MISSING_REQUIRED_BANDS"
    NO_VALID_SENTINEL_SCENE = "NO_VALID_SENTINEL_SCENE"
    PROVIDER_AUTH_FAILED = "PROVIDER_AUTH_FAILED"
    PROVIDER_RATE_LIMITED = "PROVIDER_RATE_LIMITED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"


class ProviderError(RuntimeError):
    """Recoverable or terminal failure raised by imagery provider adapters."""

    def __init__(
        self,
        code: ProviderErrorCode,
        message: str,
        details: Mapping[str, Any] | None = None,
        *,
        retryable: bool,
    ) -> None:
        self.code = code
        self.message = message
        self.details = _freeze_mapping(details)
        self.retryable = retryable
        super().__init__(f"{code.value}: {message}")

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation suitable for logs and APIs."""
        return {
            "code": self.code.value,
            "message": self.message,
            "details": dict(self.details),
            "retryable": self.retryable,
        }

    def as_application_error(self) -> ApplicationError:
        """Map provider failures to the application error envelope."""
        return ApplicationError(
            ApplicationErrorCode.SATELLITE_PROVIDER_ERROR,
            self.message,
            {
                "provider_code": self.code.value,
                **dict(self.details),
            },
            retryable=self.retryable,
        )


@dataclass(frozen=True, slots=True)
class SceneQuery:
    """Query for Sentinel-2 imagery over an AOI and temporal window."""

    aoi: AreaOfInterest
    temporal_start: date
    temporal_end: date
    max_cloud_cover_percent: float
    required_bands: tuple[str, ...] = SENTINEL2_REQUIRED_BANDS

    def __post_init__(self) -> None:
        if self.temporal_start > self.temporal_end:
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "temporal_start must be before or equal to temporal_end.",
                {
                    "temporal_start": self.temporal_start.isoformat(),
                    "temporal_end": self.temporal_end.isoformat(),
                },
                retryable=False,
            )
        object.__setattr__(
            self,
            "max_cloud_cover_percent",
            _ensure_cloud_cover(self.max_cloud_cover_percent, "max_cloud_cover_percent"),
        )
        normalized_bands = tuple(
            _ensure_non_empty_string(band, "required_bands") for band in self.required_bands
        )
        if len(set(normalized_bands)) != len(normalized_bands):
            raise ProviderError(
                ProviderErrorCode.INVALID_SCENE_QUERY,
                "required_bands must not contain duplicate band identifiers.",
                {"required_bands": normalized_bands},
                retryable=False,
            )
        object.__setattr__(self, "required_bands", normalized_bands)


@dataclass(frozen=True, slots=True)
class BandAsset:
    """Provider-independent description of one Sentinel-2 band asset.

    The MVP Sentinel-2 contract expects surface reflectance values. Providers may
    deliver scaled integers; adapters must expose the scale factor needed to
    convert raw values to reflectance. For common Sentinel-2 L2A assets this is
    usually 0.0001, turning DN values such as 10000 into reflectance 1.0.
    """

    band_id: str
    uri: str
    resolution_m: float
    unit: str = SENTINEL2_REFLECTANCE_UNIT
    scale_factor: float = SENTINEL2_REFLECTANCE_SCALE
    nodata_value: float | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "band_id", _ensure_non_empty_string(self.band_id, "band_id"))
        object.__setattr__(self, "uri", _ensure_non_empty_string(self.uri, "uri"))
        resolution_m = float(self.resolution_m)
        if resolution_m <= 0:
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "resolution_m must be greater than zero.",
                {"field": "resolution_m", "value": resolution_m},
                retryable=False,
            )
        object.__setattr__(self, "resolution_m", resolution_m)
        object.__setattr__(self, "unit", _ensure_non_empty_string(self.unit, "unit"))
        scale_factor = float(self.scale_factor)
        if scale_factor <= 0:
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "scale_factor must be greater than zero.",
                {"field": "scale_factor", "value": scale_factor},
                retryable=False,
            )
        object.__setattr__(self, "scale_factor", scale_factor)
        object.__setattr__(self, "metadata", _freeze_mapping(self.metadata))


@dataclass(frozen=True, slots=True)
class SceneMetadata:
    """Provider-independent Sentinel-2 scene or composite metadata."""

    provider: str
    scene_id: str
    acquired_at: date | datetime
    cloud_cover_percent: float
    bands: Mapping[str, BandAsset]
    source_product: str = "Sentinel-2 L2A surface reflectance"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "provider", _ensure_non_empty_string(self.provider, "provider"))
        object.__setattr__(self, "scene_id", _ensure_non_empty_string(self.scene_id, "scene_id"))
        object.__setattr__(
            self,
            "cloud_cover_percent",
            _ensure_cloud_cover(self.cloud_cover_percent, "cloud_cover_percent"),
        )
        normalized_bands = dict(self.bands)
        for band_id, asset in normalized_bands.items():
            if band_id != asset.band_id:
                raise ProviderError(
                    ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                    "Band mapping key must match BandAsset.band_id.",
                    {"mapping_key": band_id, "asset_band_id": asset.band_id},
                    retryable=False,
                )
        object.__setattr__(self, "bands", MappingProxyType(normalized_bands))
        object.__setattr__(self, "metadata", _freeze_mapping(self.metadata))

    def missing_required_bands(
        self,
        required_bands: tuple[str, ...] = SENTINEL2_REQUIRED_BANDS,
    ) -> tuple[str, ...]:
        """Return required bands absent from this scene."""
        return tuple(band_id for band_id in required_bands if band_id not in self.bands)

    def ensure_required_bands(
        self,
        required_bands: tuple[str, ...] = SENTINEL2_REQUIRED_BANDS,
    ) -> None:
        """Raise a coded provider error when the scene misses contract bands."""
        missing = self.missing_required_bands(required_bands)
        if missing:
            raise ProviderError(
                ProviderErrorCode.MISSING_REQUIRED_BANDS,
                "Sentinel-2 scene does not contain all required 10 m bands.",
                {"missing_bands": missing, "required_bands": required_bands},
                retryable=True,
            )


@runtime_checkable
class SatelliteImageryProvider(Protocol):
    """Application port for Sentinel-2 acquisition.

    Implementations may use fake fixtures, Earth Engine, STAC, Copernicus or
    other providers, but callers depend only on this protocol and the DTOs in
    this module.
    """

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        """Return a Sentinel-2 scene or composite matching the query."""
