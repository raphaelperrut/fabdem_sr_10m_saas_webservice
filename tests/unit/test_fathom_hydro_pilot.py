"""Window, station and status regressions."""

import sys
from pathlib import Path

import numpy as np
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import pilot_fathom_hydro_flattening as p


def test_cuts_do_not_add_water():
    w = sh.box(-60, -30, 260, 30).difference(sh.box(20, 5, 35, 15))
    axis = sh.LineString([(0, 0), (200, 0)])
    poly = p.split_reach(w, axis, [p.normal(axis, False), p.normal(axis, True)])
    assert w.covers(poly)
    assert poly.area == 11850
    assert not poly.contains(sh.Point(22, 10))


def test_junction():
    segment = [
        sh.LineString([(-150, 90), (0, 0)]),
        sh.LineString([(-150, -90), (0, 0)]),
        sh.LineString([(0, 0), (170, 0)]),
    ]
    w = sh.union_all([g.buffer(20) for g in segment])
    parts = [
        p.split_reach(w, g, [cut, p.normal(g, i == 2)])
        for i, (g, cut) in enumerate(zip(segment, p.junction_cuts(segment), strict=True))
    ]
    assert sum(g.area for g in parts) - sh.union_all(parts).area < 1e-7


def test_guard_and_coverage():
    a = {"applied": True, "gates": {"safe": True}}
    rows = {k: dict(a, connected_after=20) for k in "abc"}
    assert p.classify(rows, "abc") == "PARTIAL_REAL_PILOT"
    rows.update(d=a, e=a)
    assert p.classify(rows, "abc") == "PASS_REAL_PILOT"
    rows["b"]["gates"] = {"safe": False}
    assert p.classify(rows, "abc") == "REJECT_REAL_PILOT"


def test_connectivity_and_pits():
    z = np.ones((9, 9))
    m = np.ones_like(z, bool)
    exits = np.zeros_like(m)
    exits[4, -1] = True
    assert p.h.connected(z, m, exits).all()
    assert not p.channel(z, m).any()
    z[4, 4] = 0
    assert p.channel(z, m).sum() == 1
    assert not p.h.connected(z, m, exits)[4, 4]
