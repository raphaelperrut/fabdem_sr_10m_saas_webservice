"""Routing, context and functional decision controls."""

import io
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import benchmark_fathom_drainage as r


def test_open_flat():
    z = np.ones((9, 10)) * 10
    z[1:-1, 1:-1] = 5
    z[4, -1] = 4
    old = z.copy()
    d, _, closed = r.route(z)
    np.testing.assert_array_equal(d, r.route(z)[0])
    np.testing.assert_array_equal(old, z)
    assert not closed.any()
    acc = r.accumulation(d, np.isfinite(z))
    assert acc[49] == 57
    assert not (z.ravel()[d] > z.ravel()).any()


def test_closed_not_filled():
    z = np.full((8, 8), 4.0)
    z[2:6, 2:6] = 1
    d, _, closed = r.route(z)
    assert closed.sum() == 16
    assert (d[closed] == np.flatnonzero(closed)).sum() == 1
    assert r.accumulation(d, np.isfinite(z))[18] >= 16


def test_nodata_and_reverse_context():
    z = np.tile(np.arange(9, dtype=float), (9, 1))
    z[1, 1] = np.nan
    d, edge, _ = r.route(z)
    assert edge[20]
    assert r.accumulation(d, np.isfinite(z))[10] == 0
    roi = np.zeros_like(z, bool)
    roi[5, 3] = True
    assert r.dependencies(z, d, roi).reshape(z.shape)[5, 7]


def test_area_and_branch_split():
    d = np.array([2, 2, 3, 4, 4])
    stream = io.StringIO()
    edges, counts, _ = r.extract(
        d,
        np.array([100, 101, 202, 203, 204]),
        np.ones(5, int),
        10000,
        rasterio.Affine.identity(),
        5,
        "B0",
        stream,
    )
    assert len(edges) == 4
    assert counts[1] == 3
    assert len(stream.getvalue().splitlines()) == 3


@pytest.mark.parametrize(
    "failure",
    ["switched_m2", "lost_connected_inbound", "physical_external_losses", "physical_exit_losses"],
)
def test_no_threshold_cherry_picking(failure):
    score = {
        "inside_fraction": 0.5,
        "crossed": 1,
        "physical_exit_losses": 0,
        "physical_external_losses": 0,
        "lost_connected_inbound": 0,
        "switched_m2": 0,
    }
    rows = {
        k: {a: {"pooled": dict(score, crossed=1 + (k == "integrated"))} for a in r.AREAS}
        for k in r.MODES
    }
    assert r.decide(rows)[0] == "PARTIAL_FUNCTIONAL_PILOT"
    rows["integrated"][r.AREAS[-1]]["pooled"][failure] = 1
    assert r.decide(rows)[0] == "REJECT_FUNCTIONAL_PILOT"
