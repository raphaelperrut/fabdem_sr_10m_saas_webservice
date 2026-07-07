"""Rasterio-based raster inspection adapter."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from importlib import import_module
from pathlib import Path
from typing import Any, Protocol, cast

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import RasterBandStatistics, RasterInspection, RasterInspector
from dtm_sr.domain import NodataPolicy, RasterSpec
from dtm_sr.domain.errors import DomainError
from dtm_sr.infrastructure.raster.crs_utils import ensure_rasterio_proj_data


class CrsLike(Protocol):
    """Subset of rasterio CRS used by this adapter."""

    def to_string(self) -> str:
        """Return a stable CRS string."""


class TransformLike(Protocol):
    """Subset of rasterio Affine used by this adapter."""

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float


class BoundsLike(Protocol):
    """Subset of rasterio BoundingBox used by this adapter."""

    left: float
    bottom: float
    right: float
    top: float


class RasterDataset(Protocol):
    """Subset of rasterio dataset reader used by this adapter."""

    crs: CrsLike | None
    transform: TransformLike
    width: int
    height: int
    res: tuple[float, float]
    bounds: BoundsLike
    nodata: float | int | None
    dtypes: tuple[str, ...] | list[str]
    count: int
    driver: str

    def read(self, indexes: int, *, masked: bool = True) -> Any:
        """Read one band as an array-like object."""


RasterOpen = Callable[[Path], AbstractContextManager[RasterDataset]]


class RasterioRasterInspector(RasterInspector):
    """Inspect GeoTIFF/COG files using Rasterio without leaking datasets to the domain."""

    def __init__(self, opener: RasterOpen | None = None) -> None:
        self._opener = opener or _default_rasterio_open

    def inspect(self, path: Path) -> RasterInspection:
        """Inspect a raster path and return a structured application DTO."""
        try:
            with self._opener(path) as dataset:
                return _inspect_dataset(dataset)
        except DomainError:
            raise
        except ApplicationError:
            raise
        except Exception as exc:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_RASTER,
                "Raster could not be opened or inspected.",
                {"path": str(path), "cause": exc.__class__.__name__},
                retryable=False,
            ) from exc


def _default_rasterio_open(path: Path) -> AbstractContextManager[RasterDataset]:
    try:
        rasterio_module = import_module("rasterio")
        ensure_rasterio_proj_data(rasterio_module)
    except ImportError as exc:  # pragma: no cover - depends on optional environment
        raise ApplicationError(
            ApplicationErrorCode.INVALID_RASTER,
            "Rasterio optional dependency is not installed.",
            {"extra": "geo", "path": str(path)},
            retryable=False,
        ) from exc

    rasterio_open = cast(
        Callable[[Path], AbstractContextManager[RasterDataset]],
        rasterio_module.open,
    )
    return rasterio_open(path)


def _inspect_dataset(dataset: RasterDataset) -> RasterInspection:
    statistics = _read_primary_band_statistics(dataset)
    nodata_ratio = _nodata_ratio(statistics)
    transform = dataset.transform
    bounds = dataset.bounds
    crs = dataset.crs.to_string() if dataset.crs is not None else ""
    dtype = str(dataset.dtypes[0]) if dataset.dtypes else "unknown"
    driver = str(getattr(dataset, "driver", ""))

    spec = RasterSpec(
        crs=crs,
        transform=(
            float(transform.a),
            float(transform.b),
            float(transform.c),
            float(transform.d),
            float(transform.e),
            float(transform.f),
        ),
        width=int(dataset.width),
        height=int(dataset.height),
        resolution=(abs(float(dataset.res[0])), abs(float(dataset.res[1]))),
        bounds=(
            float(bounds.left),
            float(bounds.bottom),
            float(bounds.right),
            float(bounds.top),
        ),
        nodata_policy=NodataPolicy(
            nodata_value=float(dataset.nodata) if dataset.nodata is not None else None,
            nodata_ratio=nodata_ratio,
        ),
    )

    return RasterInspection(
        spec=spec,
        dtype=dtype,
        band_count=int(dataset.count),
        statistics=statistics,
        driver=driver,
    )


def _read_primary_band_statistics(dataset: RasterDataset) -> RasterBandStatistics:
    band = dataset.read(1, masked=True)

    np = cast(Any, import_module("numpy"))

    masked_band = np.ma.asarray(band)
    total_pixel_count = int(masked_band.size)
    valid_pixel_count = int(masked_band.count())
    nodata_pixel_count = total_pixel_count - valid_pixel_count

    if valid_pixel_count == 0:
        return RasterBandStatistics(
            band_index=1,
            min_value=None,
            max_value=None,
            mean_value=None,
            valid_pixel_count=valid_pixel_count,
            nodata_pixel_count=nodata_pixel_count,
            total_pixel_count=total_pixel_count,
        )

    compressed = masked_band.compressed().astype(float)
    return RasterBandStatistics(
        band_index=1,
        min_value=float(compressed.min()),
        max_value=float(compressed.max()),
        mean_value=float(compressed.mean()),
        valid_pixel_count=valid_pixel_count,
        nodata_pixel_count=nodata_pixel_count,
        total_pixel_count=total_pixel_count,
    )


def _nodata_ratio(statistics: RasterBandStatistics) -> float:
    if statistics.total_pixel_count == 0:
        return 0.0
    return statistics.nodata_pixel_count / statistics.total_pixel_count
