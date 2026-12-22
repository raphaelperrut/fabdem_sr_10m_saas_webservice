"""Synthetic guards for the standalone R4 policy."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import preserve_fathom_lateral_capture as q


def test_first_contact_balance():
    lab = np.array([0, 0, 0, 1, 2])
    ref = {"first": np.array([1, 2, 0, 1, 2])}
    old = {"first": np.array([0, 1, 1, 1, 2])}
    a = q.attribution(ref, old, lab)
    assert [list(np.flatnonzero(v)) for v in a.values()] == [[0], [2], [1]]


def test_first_divergence_and_contact():
    ref = {"d": np.array([1, 2, 3, 3])}
    later = {"d": np.array([1, 1, 3, 3])}
    entry, first, end = q.contact_maps(ref, later, np.array([0, 0, 0, 1]))
    assert list(entry[:3]) == [2, 2, 2]
    assert list(first[:2]) == [1, 1]
    assert list(end[:2]) == [1, 1]


def small():
    z = np.array(
        [
            101.0,
            101.0,
            101.0,
            101.0,
            101.0,
            100.0,
            100.5,
            100.4,
            99.0,
            98.0,
            101.0,
            101.0,
            101.0,
            101.0,
            101.0,
        ]
    )
    b = z.copy()
    b[6] = 99.9
    lab = np.zeros(15, int)
    lab[6:9] = 3
    args = {"roots": {3: 8}, "width": 5, "flat": lab, "geom": (np.arange(15), np.zeros(15))}
    d = np.arange(15)
    d[8] = 9
    return {"code": 3, "bank": 5, "water": 6}, z, b, args, {"d": d}


def test_downstream_preserved():
    g, z, b, args, old = small()
    ids, h = q.proposal(g, z, b, args, old)
    assert list(ids) == [6, 7, 8]
    assert h[0] < b[5]
    assert h[-1] == z[8]
    assert np.all(np.diff(h) <= 0)
    assert np.all(h <= z[ids])
    for c in [-800, 800]:
        idx, height = q.proposal(g, z + c, b + c, args, old)
        np.testing.assert_array_equal(ids, idx)
        np.testing.assert_allclose(h, height - c, rtol=0, atol=1e-9)


def test_abstain_if_outlet_too_high():
    g, z, b, args, old = small()
    z[8:10] = 100.2
    assert q.proposal(g, z, b, args, old) is None


def test_no_unrelated_switch():
    g, z, b, args, old = small()
    args["outlet"] = np.zeros(15)
    ref = {"first": np.zeros(15), "closed": np.zeros(15, bool), "hit": np.zeros(15, bool)}
    ref["first"][5] = 3
    ref["first"][1] = 6
    trial = dict(ref, d=old["d"], first=ref["first"].copy())
    trial["first"][1] = 3
    trial["d"][5:8] = [6, 7, 8]
    args["outlet"][9] = 2
    assert q.screen(g, trial, ref, ref, args, []) == "lost_or_switched"
    old = dict(ref, first=ref["first"].copy())
    old["first"][1] = 0
    assert q.screen(g, trial, old, ref, args, []) == "capture"
