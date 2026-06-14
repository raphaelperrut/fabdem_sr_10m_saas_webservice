"""Spatial AOI chunk planning in WGS84 for memory-bounded local processing."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.domain import AreaOfInterest

DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES = 10.0
MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES = 15.0
DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS = 15.0
_WGS84_ALIASES = {"epsg:4326", "ogc:crs84", "crs84"}


@dataclass(frozen=True, slots=True)
class SpatialChunkPlannerConfig:
    """Configuration for WGS84 chunk planning."""

    chunk_size_arc_minutes: float = DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES
    overlap_arc_seconds: float = DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS

    def __post_init__(self) -> None:
        if self.chunk_size_arc_minutes <= 0:
            raise _invalid_chunking(
                "Spatial chunk size must be greater than zero.",
                {"chunk_size_arc_minutes": self.chunk_size_arc_minutes},
            )
        if self.chunk_size_arc_minutes > MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES:
            raise _invalid_chunking(
                "Spatial chunk size must be at most 15 arc-minutes.",
                {
                    "chunk_size_arc_minutes": self.chunk_size_arc_minutes,
                    "max_chunk_size_arc_minutes": MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
                },
            )
        if self.overlap_arc_seconds < 0:
            raise _invalid_chunking(
                "Spatial chunk overlap must not be negative.",
                {"overlap_arc_seconds": self.overlap_arc_seconds},
            )

    @property
    def chunk_size_degrees(self) -> float:
        return self.chunk_size_arc_minutes / 60.0

    @property
    def overlap_degrees(self) -> float:
        return self.overlap_arc_seconds / 3600.0


@dataclass(frozen=True, slots=True)
class SpatialChunk:
    """One planned processing chunk with core and expanded WGS84 AOIs."""

    index: int
    row: int
    col: int
    core_aoi: AreaOfInterest
    expanded_aoi: AreaOfInterest


class SpatialChunkPlanner:
    """Split a WGS84 AOI into deterministic chunks with optional overlap."""

    def __init__(self, config: SpatialChunkPlannerConfig | None = None) -> None:
        self._config = config or SpatialChunkPlannerConfig()

    @property
    def config(self) -> SpatialChunkPlannerConfig:
        return self._config

    def plan(self, aoi: AreaOfInterest) -> tuple[SpatialChunk, ...]:
        """Return chunks covering the AOI in min_lon, min_lat, max_lon, max_lat order."""
        _ensure_wgs84(aoi)
        size = self._config.chunk_size_degrees
        overlap = self._config.overlap_degrees
        cols = max(1, ceil(aoi.width / size))
        rows = max(1, ceil(aoi.height / size))
        chunks: list[SpatialChunk] = []
        index = 0
        for row in range(rows):
            core_max_y = aoi.max_y - (row * size)
            core_min_y = max(aoi.min_y, core_max_y - size)
            for col in range(cols):
                core_min_x = aoi.min_x + (col * size)
                core_max_x = min(aoi.max_x, core_min_x + size)
                core = AreaOfInterest(
                    bounds=(core_min_x, core_min_y, core_max_x, core_max_y),
                    crs="EPSG:4326",
                )
                expanded = AreaOfInterest(
                    bounds=(
                        max(aoi.min_x, core_min_x - overlap),
                        max(aoi.min_y, core_min_y - overlap),
                        min(aoi.max_x, core_max_x + overlap),
                        min(aoi.max_y, core_max_y + overlap),
                    ),
                    crs="EPSG:4326",
                )
                chunks.append(
                    SpatialChunk(
                        index=index,
                        row=row,
                        col=col,
                        core_aoi=core,
                        expanded_aoi=expanded,
                    )
                )
                index += 1
        return tuple(chunks)


def _ensure_wgs84(aoi: AreaOfInterest) -> None:
    if aoi.crs.strip().lower() in _WGS84_ALIASES:
        return
    raise _invalid_chunking(
        "Spatial chunk planning requires an EPSG:4326/CRS84 AOI.",
        {"aoi_crs": aoi.crs, "bounds": aoi.bounds},
    )


def _invalid_chunking(message: str, details: dict[str, object]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_REQUEST,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS",
    "DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES",
    "MAX_SPATIAL_CHUNK_SIZE_ARC_MINUTES",
    "SpatialChunk",
    "SpatialChunkPlanner",
    "SpatialChunkPlannerConfig",
]
