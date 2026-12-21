"""Synthetic and safety checks only. No dependency on a real water source."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString, box

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import evaluate_fathom_hydro_flattening as e
import fathom_hydro_flattening as h


def test_integrated():
    z, units, origin, protected, outlets = e.scene()
    a, d = h.flatten(z, units, origin, protected, outlets)
    assert len(d["applied"]) == 7
    assert d["abstained"] == {"unknown": "unknown downstream direction"}
    for k in ["north", "south", "main", "bend"]:
        idx = d["stations"][k]
        assert all(np.ptp(a[idx == i]) == 0 for i in range(idx.max() + 1))
        assert (np.diff(d["levels"][k]) <= 0).all()
    s = d["levels"]
    assert s["north"][-1] == s["south"][-1] == s["main"][0]
    assert s["main"][-1] == s["island_lake"][0]
    for k in ["upper", "lower", "island_lake"]:
        assert np.ptp(a[d["stations"][k] == 0]) == 0
    assert s["upper"][0] > s["lower"][0]
    assert not d["water"][20, 86]
    keep = ~d["water"] | protected | ~np.isfinite(z) | d["masks"]["unknown"]
    np.testing.assert_array_equal(z[keep], a[keep])
    w = d["water"] & ~protected
    assert not (h.connected(z, w, outlets) & ~h.connected(a, w, outlets)).any()


@pytest.mark.parametrize("c", [-800.0, 0.0, 400.0, 800.0])
def test_equivariance_and_partition(c):
    z, *args = e.scene()
    a, d = h.flatten(z, *args)
    changed, row = h.flatten(z + c, *args, partition=7)
    assert d["applied"] == row["applied"]
    np.testing.assert_allclose(changed, a + c, rtol=0, atol=1e-10)
    np.testing.assert_array_equal(a, h.flatten(z, *args, partition=1)[0])


def test_direction_and_support():
    z, u, o, p, q = e.scene()
    for bad in (
        replace(u[0], verified=False),
        replace(u[0], line=None),
        replace(u[0], downstream_known=False),
        replace(u[0], line=LineString([(40, 0), (400, 0)])),
    ):
        a, d = h.flatten(z, [bad], o, p, q)
        assert bad.name in d["abstained"]
        np.testing.assert_array_equal(a, z)
    z[14:20, :] = np.nan
    assert not h.flatten(z, [u[0]], o, p, q)[1]["applied"]


def test_discontinuity_and_unverified_contact():
    z, u, o, p, q = e.scene()
    assert not h.flatten(z, [u[5], u[6]], o, np.zeros_like(p), q)[1]["applied"]
    a, d = h.flatten(z, [u[5], u[6]], o, p, q)
    np.testing.assert_array_equal(a[p], z[p])
    assert set(d["applied"]) == {"upper", "lower"}
    # An identified waterfall separates two reaches and is never smoothed across.
    pair = [
        h.Unit(
            str(i), "river", box(left, 40, r, 200), True, LineString([(left, 120), (r, 120)]), True
        )
        for i, (left, r) in enumerate([(50, 350), (360, 650)])
    ]
    a, d = h.flatten(z, pair, o, p, q)
    assert len(d["applied"]) == 2
    assert d["levels"]["0"][-1] > d["levels"]["1"][0]
    np.testing.assert_array_equal(a[p], z[p])


def test_flat_connectivity():
    z = np.ones((10, 20))
    w = np.ones_like(z, bool)
    outlets = np.zeros_like(w)
    outlets[5, -1] = True
    assert h.connected(z, w, outlets).all()
    z[:, 10] = 2
    assert not h.connected(z, w, outlets)[:, :10].any()


def test_unlevel_interface():
    z, u, o, p, q = e.scene()
    z[:30, 76:] += 30
    a, d = h.flatten(z, u, o, p, q)
    assert "main" in d["abstained"]
    assert "island_lake" in d["abstained"]
    assert not h.flatten(*e.scene(), mode="river")[1]["applied"].count("main")
