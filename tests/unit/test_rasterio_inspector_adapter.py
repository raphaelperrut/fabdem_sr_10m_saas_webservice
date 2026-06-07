from __future__ import annotations

from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, Literal, cast

import pytest

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.infrastructure.raster import RasterioRasterInspector
from dtm_sr.infrastructure.raster.rasterio_inspector import RasterDataset


class _FakeCrs:
    def to_string(self) -> str:
        return "EPSG:31983"


class _FakeTransform:
    a = 30.0
    b = 0.0
    c = 500000.0
    d = 0.0
    e = -30.0
    f = 7200000.0


class _FakeBounds:
    left = 500000.0
    bottom = 7199940.0
    right = 500060.0
    top = 7200000.0


class _BrokenDataset:
    crs = _FakeCrs()
    transform = _FakeTransform()
    width = 2
    height = 2
    res = (30.0, 30.0)
    bounds = _FakeBounds()
    nodata = -9999.0
    dtypes = ["float32"]
    count = 1

    def read(self, indexes: int, *, masked: bool = True) -> Any:
        raise RuntimeError("forced read failure")


class _TrackingContextManager:
    def __init__(self) -> None:
        self.closed = False

    def __enter__(self) -> _BrokenDataset:
        return _BrokenDataset()

    def __exit__(
        self,
        exc_type: object,
        exc: object,
        traceback: object,
    ) -> Literal[False]:
        self.closed = True
        return False


def test_rasterio_inspector_closes_dataset_when_read_fails() -> None:
    context_manager = _TrackingContextManager()

    def opener(path: Path) -> AbstractContextManager[RasterDataset]:
        return cast(AbstractContextManager[RasterDataset], context_manager)

    inspector = RasterioRasterInspector(opener=opener)

    with pytest.raises(ApplicationError) as exc_info:
        inspector.inspect(Path("broken.tif"))

    assert exc_info.value.code is ApplicationErrorCode.INVALID_RASTER
    assert context_manager.closed is True
