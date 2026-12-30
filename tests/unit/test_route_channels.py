import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

pytest.importorskip("numba")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import route_channels as t


def run(z: Any) -> tuple[Any, Any, Any]:
    way, order = t.route(z.astype("f4"), t.DR, t.DC)
    acc, low = t.accumulate(z.astype("f4"), way, order, t.DR, t.DC, 0.001)
    return way, acc, low


def test_every_cell_drains_to_the_border_and_the_surface_descends() -> None:
    z = np.random.default_rng(0).random((40, 50)) * 5
    way, acc, low = run(z)
    assert (way[1:-1, 1:-1] >= 0).all()
    assert acc[way < 0].sum() == z.size
    r, k = np.nonzero(way >= 0)
    d = way[r, k]
    assert (low[r + t.DR[d], k + t.DC[d]] < low[r, k]).all()


def test_pit_drains_through_the_low_path_and_not_through_the_ridge() -> None:
    # Fosso no centro; saida por um sulco em L, crista alta em volta.
    z = np.full((21, 21), 50.0)
    z[10, 4:11] = 10.0
    z[10:, 4] = 10.0
    z[10, 10] = 5.0
    _, acc, low = run(z)
    assert acc[20, 4] > acc[0].max()
    assert (z - low).max() < 6
