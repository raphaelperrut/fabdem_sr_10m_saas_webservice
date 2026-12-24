"""Synthetic constrained D8 tests, independent of pilot scores."""

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import graph_fathom_hydro as g


@pytest.mark.parametrize("kind", ["straight", "bend", "variable", "junction"])
def test_graph_routes_to_single_outlet(kind):
    w = 19
    b = np.full(w * w, 110.0)
    lab = np.zeros_like(b, dtype=int)
    along = np.zeros_like(b)
    dist = np.zeros_like(b)
    for y in range(3, 16):
        x = 9 + int(kind == "bend") * round(2 * np.sin(y / 3))
        width = 2 if kind == "variable" and y < 9 else 1
        for dx in range(-width, width + 1):
            i = y * w + x + dx
            lab[i] = 1
            b[i] = 101.0
            along[i] = 10 * y
            dist[i] = abs(dx) * 10
    if kind == "junction":
        for i in range(9 * w + 4, 9 * w + 9):
            lab[i] = 1
            b[i] = 101.0
            along[i] = i % w * 10
    root = 15 * w + 9 + int(kind == "bend") * round(2 * np.sin(5))
    b[root + w] = 99.0
    ids = np.flatnonzero(lab)
    quantum = float(np.spacing(np.float32(100)))
    target = g.graph(b, lab, 1, root, w, (along, dist), {root}, {}, quantum)
    assert all(g.m.trace(target | {root: root}, i)[-1] == root for i in ids)
    y, log = g.optimize(b, ids, w, target, {root}, 100.0, [], quantum)
    assert log["status"] == 0
    d = g.r.route(y.reshape(w, w))[0]
    assert all(d[i] == j for i, j in target.items())
    assert np.array_equal(y[lab == 0], b[lab == 0])
    assert d[root] == root + w


def test_infeasible_bank_and_outlet():
    b = np.full(49, 105.0)
    y, log = g.optimize(b, np.array([24]), 7, {}, [24], 100.0, [(24, 1, 99.0, 23)], 1e-5)
    assert y is None
    assert log["status"] == 2
    assert log["diagnostic_only_slacks"]


@pytest.mark.parametrize(("cap", "winner"), [(101.0, 49), (100.5, 40)])
def test_multiple_inflows_competition_and_float32(tmp_path, cap, winner):
    w = 9
    b = np.full(w * w, 110.0)
    b[[39, 41]] = 103.0
    b[58] = 99.0
    ids = np.array([31, 40, 49])
    b[ids] = 103.0
    b[30] = 102.5
    y, log = g.optimize(
        b,
        ids,
        w,
        {31: 40, 40: 49},
        {49},
        100.0,
        [(40, 1, cap, 39), (40, 1, cap, 41)],
        np.spacing(np.float32(100.0)).item(),
    )
    assert log["status"] == 0
    with patch.object(g.q, "OUT", tmp_path):
        z = g.q.surface(
            "test", y, {"labels": b.reshape(w, w), "tr": from_origin(0, 100, 10, 10)}, "float32"
        )
    d = g.r.route(z.reshape(w, w))[0]
    assert np.array_equal(d, g.r.route(y.reshape(w, w))[0])
    assert list(d[[31, 40, 39, 41]]) == [40, 49, winner, winner]


def test_fixed_dry_flat_conflict():
    b = np.full(49, 101.0)
    b[[23, 24]] = 100.0
    lab = np.zeros(49)
    ref = {"closed": b == 100, "first": (np.arange(49) == 24).astype(int)}
    assert g.flat_witnesses(b, lab, ref, ref["first"] == 1, 1, 7, 10, 9)[0]["no_capture"] == [23]


def test_ambiguous_excluded_and_no_false_pass():
    assert g.UNITS == [3, 5, 6]
    assert not {4, 7, 10, 11, 12}.intersection(g.UNITS)
    assert g.assess({}, {}, {}, [], {3: {"status": 2}})[0] == "INFEASIBLE_HYDRAULIC_CONSTRAINTS"
