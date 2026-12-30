import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import condition_fathom_breach as c
import smooth_fathom_drainage as s


def test_smooth_keeps_ends_and_reduces_steps() -> None:
    x = np.arange(40.0)
    xy = np.column_stack([x * 10, np.floor(x / 2) * 10])
    out = s.smooth(xy, 3)
    assert np.array_equal(out[[0, -1]], xy[[0, -1]])
    assert sh.LineString(out).length < sh.LineString(xy).length
    assert np.abs(out - xy).max() < 10


def test_straight_line_is_unchanged() -> None:
    xy = np.column_stack([np.arange(20.0) * 10, np.zeros(20)])
    assert np.allclose(s.smooth(xy, 3), xy)


@pytest.fixture
def basin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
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
    c.write(tmp_path / "d/A.tif", -acc, tr)


def test_network_prunes_short_and_stays_connected(basin: Any) -> None:
    geoms, area = s.network("d", "A", 10, 2, 30, simplify=0)
    assert len(geoms) == len(area) == 3
    assert all(g.is_valid for g in geoms)
    ends = {tuple(np.round(q, 6)) for g in geoms for q in (g.coords[0], g.coords[-1])}
    assert len(ends) == 4  # duas nascentes, a confluencia e a foz
    assert max(g.coords[-1][0] for g in geoms) == 295


def test_network_keeps_short_when_not_pruning(basin: Any) -> None:
    assert len(s.network("d", "A", 10, 0, 0, simplify=0)[0]) == 5


def test_prune_drops_weak_branches_and_stays_connected() -> None:
    # Y: 0 e 1 desaguam em 2, que desagua em 3 (foz).
    dest = np.array([2, 2, 3, 3])
    z = np.array([9.0, 8.0, 5.0, 1.0])
    strong = s.prune(np.arange(4), dest, z, np.array([0.5, -0.2, -0.1, 0.3]))
    assert sorted(strong) == [0, 2, 3]
    weak = s.prune(np.arange(4), dest, z, np.array([0.05, -0.2, -0.1, 0.3]))
    assert sorted(weak) == [3]


def test_descend_only_lowers_the_bed_until_it_flows() -> None:
    ground = np.array([[5.0, 6.0, 4.0, 4.5]])
    dest = np.array([1, 2, 3, 3])
    out, cut = s.descend(ground, np.arange(4), dest, np.array([4.0, 3.0, 2.0, 1.0]), drop=0.1)
    assert np.allclose(out, [[5.0, 4.9, 4.0, 3.9]])
    assert np.allclose(sorted(cut), [0, 0, 0.6, 1.1])


def test_merge_parallel_moves_the_junction_to_where_the_tributary_leaves() -> None:
    # Rio na linha 5; afluente colado na linha 6 por 20 celulas, depois sobe a coluna 20.
    width = 60
    main = 5 * width + np.arange(50)[::-1]
    side = np.r_[6 * width + np.arange(40, 19, -1), np.arange(7, 30) * width + 20]
    cells = np.r_[main, side]
    a, b = np.arange(50), 50 + np.arange(len(side))
    out = s.merge_parallel(cells, [(-1, a), (8, b)], width)
    toe, path = out[1]
    assert cells[toe] // width == 5
    assert abs(cells[toe] % width - 20) <= 1
    assert cells[path[0]] // width == 9


def test_merge_parallel_does_not_wrap_around_the_raster_edge() -> None:
    # Rio na ultima coluna e afluente na primeira: vizinhos so no indice linear.
    width = 30
    main = np.arange(5, 40)[::-1] * width + width - 1
    side = np.arange(10, 30)[::-1] * width
    a, b = np.arange(len(main)), len(main) + np.arange(len(side))
    out = s.merge_parallel(np.r_[main, side], [(-1, a), (3, b)], width)
    assert out[1][0] == 3
    assert np.array_equal(out[1][1], b)
