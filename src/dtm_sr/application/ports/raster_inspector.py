"""Raster inspection port used by application services."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from dtm_sr.domain import RasterSpec


@dataclass(frozen=True, slots=True)
class RasterBandStatistics:
    """Basic statistics for one inspected raster band."""

    band_index: int
    min_value: float | None
    max_value: float | None
    mean_value: float | None
    valid_pixel_count: int
    nodata_pixel_count: int
    total_pixel_count: int


@dataclass(frozen=True, slots=True)
class RasterInspection:
    """Structured inspection result produced from a raster file."""

    spec: RasterSpec
    dtype: str
    band_count: int
    statistics: RasterBandStatistics
    driver: str = ""


class RasterInspector(Protocol):
    """Application port for extracting domain specs from raster files."""

    def inspect(self, path: Path) -> RasterInspection:
        """Inspect a raster path and return a structured result."""
