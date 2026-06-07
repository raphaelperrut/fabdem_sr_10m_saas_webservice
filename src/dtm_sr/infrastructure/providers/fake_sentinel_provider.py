"""Deterministic fake Sentinel-2 provider backed by tiny local fixtures."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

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
)

DEFAULT_SENTINEL2_FIXTURE_DIR = (
    Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "sentinel2_fake"
)


class FakeSentinelProviderScenario(StrEnum):
    """Deterministic fake provider scenarios for tests and local development."""

    SUCCESS = "success"
    NO_SCENE = "no_scene"
    MISSING_BAND = "missing_band"


@dataclass(frozen=True, slots=True)
class FakeSentinelProviderConfig:
    """Configuration for the fake Sentinel-2 provider."""

    fixture_dir: Path = DEFAULT_SENTINEL2_FIXTURE_DIR
    scenario: FakeSentinelProviderScenario = FakeSentinelProviderScenario.SUCCESS
    missing_bands: tuple[str, ...] = ("B08",)
    provider_name: str = "fake-sentinel"
    scene_id: str = "fake-sentinel2-composite-001"
    cloud_cover_percent: float = 0.0

    @classmethod
    def from_values(
        cls,
        *,
        fixture_dir: Path | str = DEFAULT_SENTINEL2_FIXTURE_DIR,
        scenario: FakeSentinelProviderScenario | str = FakeSentinelProviderScenario.SUCCESS,
        missing_bands: Iterable[str] = ("B08",),
        provider_name: str = "fake-sentinel",
        scene_id: str = "fake-sentinel2-composite-001",
        cloud_cover_percent: float = 0.0,
    ) -> FakeSentinelProviderConfig:
        """Build config while normalizing user-friendly primitive inputs."""
        return cls(
            fixture_dir=Path(fixture_dir),
            scenario=FakeSentinelProviderScenario(scenario),
            missing_bands=tuple(missing_bands),
            provider_name=provider_name,
            scene_id=scene_id,
            cloud_cover_percent=cloud_cover_percent,
        )


class FakeSentinelProvider(SatelliteImageryProvider):
    """Fake Sentinel-2 provider for deterministic CI and local tests.

    The provider does not call external services. It only reads tiny JSON fixtures
    with aligned grid metadata and returns provider-independent BandAsset DTOs.
    """

    def __init__(self, config: FakeSentinelProviderConfig | None = None) -> None:
        self._config = config or FakeSentinelProviderConfig()

    @classmethod
    def success(
        cls,
        fixture_dir: Path | str = DEFAULT_SENTINEL2_FIXTURE_DIR,
    ) -> FakeSentinelProvider:
        """Return a provider configured for the successful fixture scenario."""
        return cls(FakeSentinelProviderConfig.from_values(fixture_dir=fixture_dir))

    @classmethod
    def no_scene(
        cls,
        fixture_dir: Path | str = DEFAULT_SENTINEL2_FIXTURE_DIR,
    ) -> FakeSentinelProvider:
        """Return a provider that deterministically reports no acceptable scene."""
        return cls(
            FakeSentinelProviderConfig.from_values(
                fixture_dir=fixture_dir,
                scenario=FakeSentinelProviderScenario.NO_SCENE,
            )
        )

    @classmethod
    def missing_band(
        cls,
        missing_bands: Iterable[str] = ("B08",),
        fixture_dir: Path | str = DEFAULT_SENTINEL2_FIXTURE_DIR,
    ) -> FakeSentinelProvider:
        """Return a provider that omits selected bands from the response."""
        return cls(
            FakeSentinelProviderConfig.from_values(
                fixture_dir=fixture_dir,
                scenario=FakeSentinelProviderScenario.MISSING_BAND,
                missing_bands=missing_bands,
            )
        )

    def fetch_sentinel2(self, query: SceneQuery) -> SceneMetadata:
        """Return a deterministic Sentinel-2 scene or raise a coded provider error."""
        if self._config.scenario is FakeSentinelProviderScenario.NO_SCENE:
            raise ProviderError(
                ProviderErrorCode.NO_VALID_SENTINEL_SCENE,
                "Fake Sentinel-2 provider found no scene matching the query.",
                {
                    "provider": self._config.provider_name,
                    "temporal_start": query.temporal_start.isoformat(),
                    "temporal_end": query.temporal_end.isoformat(),
                    "max_cloud_cover_percent": query.max_cloud_cover_percent,
                },
                retryable=True,
            )

        bands = self._load_bands(query.required_bands)
        scene = SceneMetadata(
            provider=self._config.provider_name,
            scene_id=self._config.scene_id,
            acquired_at=query.temporal_start,
            cloud_cover_percent=self._config.cloud_cover_percent,
            bands=bands,
            metadata={
                "fixture_dir": str(self._config.fixture_dir),
                "scenario": self._config.scenario.value,
                "aoi_crs": query.aoi.crs,
                "aoi_bounds": query.aoi.bounds,
            },
        )
        scene.ensure_required_bands(query.required_bands)
        return scene

    def _load_bands(self, required_bands: tuple[str, ...]) -> dict[str, BandAsset]:
        bands: dict[str, BandAsset] = {}
        omitted = set(self._config.missing_bands)
        for band_id in required_bands:
            if (
                self._config.scenario is FakeSentinelProviderScenario.MISSING_BAND
                and band_id in omitted
            ):
                continue

            fixture = self._read_fixture(band_id)
            bands[band_id] = self._asset_from_fixture(fixture)
        return bands

    def _read_fixture(self, band_id: str) -> Mapping[str, Any]:
        fixture_path = (self._config.fixture_dir / f"{band_id}.json").resolve()
        if not fixture_path.exists():
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "Fake Sentinel-2 band fixture is missing.",
                {"band_id": band_id, "path": str(fixture_path)},
                retryable=False,
            )
        try:
            raw = json.loads(fixture_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "Fake Sentinel-2 band fixture is not valid JSON.",
                {"band_id": band_id, "path": str(fixture_path)},
                retryable=False,
            ) from exc
        if not isinstance(raw, dict):
            raise ProviderError(
                ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
                "Fake Sentinel-2 band fixture must be a JSON object.",
                {"band_id": band_id, "path": str(fixture_path)},
                retryable=False,
            )
        return raw

    def _asset_from_fixture(self, fixture: Mapping[str, Any]) -> BandAsset:
        band_id = str(fixture["band_id"])
        expected_alias = SENTINEL2_BAND_ALIASES.get(band_id)
        metadata = dict(fixture)
        metadata["alias"] = expected_alias
        metadata["fixture_format"] = "json-grid-v1"
        fixture_path = (self._config.fixture_dir / f"{band_id}.json").resolve()
        return BandAsset(
            band_id=band_id,
            uri=fixture_path.as_uri(),
            resolution_m=_required_float(
                fixture.get("resolution_m", 10.0),
                "resolution_m",
            ),
            unit=str(fixture.get("unit", SENTINEL2_REFLECTANCE_UNIT)),
            scale_factor=_required_float(
                fixture.get("scale_factor", SENTINEL2_REFLECTANCE_SCALE),
                "scale_factor",
            ),
            nodata_value=_optional_float(fixture.get("nodata_value")),
            metadata=metadata,
        )


def _required_float(value: object, field_name: str) -> float:
    if isinstance(value, bool):
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            f"Fake Sentinel-2 fixture field {field_name} cannot be boolean.",
            {"field": field_name, "value": value},
            retryable=False,
        )
    if isinstance(value, int | float | str):
        return float(value)
    raise ProviderError(
        ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
        f"Fake Sentinel-2 fixture field {field_name} must be numeric.",
        {"field": field_name, "value_type": type(value).__name__},
        retryable=False,
    )


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ProviderError(
            ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
            "Fake Sentinel-2 fixture numeric field cannot be boolean.",
            {"value": value},
            retryable=False,
        )
    if isinstance(value, int | float | str):
        return float(value)
    raise ProviderError(
        ProviderErrorCode.INVALID_PROVIDER_RESPONSE,
        "Fake Sentinel-2 fixture numeric field must be numeric.",
        {"value_type": type(value).__name__},
        retryable=False,
    )


__all__ = [
    "DEFAULT_SENTINEL2_FIXTURE_DIR",
    "FakeSentinelProvider",
    "FakeSentinelProviderConfig",
    "FakeSentinelProviderScenario",
]
