import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import condition_fathom_breach as c
import smooth_fathom_drainage as s


def test_smooth_keeps_ends_and_reduces_steps():
    x = np.arange(40.0)
    xy = np.column_stack([x * 10, np.floor(x / 2) * 10])
    out = s.smooth(xy, 3)
    assert np.array_equal(out[[0, -1]], xy[[0, -1]])
    assert sh.LineString(out).length < sh.LineString(xy).length
    assert np.abs(out - xy).max() < 10


def test_straight_line_is_unchanged():
    xy = np.column_stack([np.arange(20.0) * 10, np.zeros(20)])
    assert np.allclose(s.smooth(xy, 3), xy)


@pytest.fixture
def basin(tmp_path, monkeypatch):
    # Rio principal para leste na linha 5, afluente longo na coluna 10 e um curto na coluna 15.
    monkeypatch.setattr(c, "OUT", tmp_path)
    monkeypatch.setattr(c, "DOMAINS", {"d": (0, 0, 300, 100)})
    (tmp_path / "d").mkdir()
    p = np.zeros((10, 30), "i2")
    acc = np.zeros((10, 30), "f4")
    p[5, :29] = 2
    acc[5] = 5000 + np.arange(30)
    p[0:5, 10], acc[0:5, 10] = 8, 2000 + np.arange(5)
    p[4, 15], acc[4, 15] = 8, 1500
    tr, _ = c.grid((0, 0, 300, 100))
    c.write(tmp_path / "d/A_d8.tif", p, tr, nodata=-1)
    c.write(tmp_path / "d/A_acc.tif", acc, tr)


def test_network_prunes_short_and_stays_connected(basin):
    geoms, area = s.network("d", "A", 10, 2, 30, simplify=0)
    assert len(geoms) == len(area) == 3
    assert all(g.is_valid for g in geoms)
    ends = {tuple(np.round(q, 6)) for g in geoms for q in (g.coords[0], g.coords[-1])}
    assert len(ends) == 4  # duas nascentes, a confluencia e a foz
    assert max(g.coords[-1][0] for g in geoms) == 295


def test_network_keeps_short_when_not_pruning(basin):
    assert len(s.network("d", "A", 10, 0, 0, simplify=0)[0]) == 5
