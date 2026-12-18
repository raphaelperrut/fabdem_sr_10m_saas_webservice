"""Synthetic checks for the supplementary hydrological operators."""

import importlib
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r = importlib.import_module("review_sr_m3_ti33")


def test_flood_shared_fill_and_diagonal_outlet():
    a = np.full((8, 8), 5.0)
    a[2:4, 2:4] = 1
    a[3, 3] = 0
    mask = a < 5
    info = r.footprint(r.sinks(a), mask)
    assert info["area_m2"] == 400
    assert info["depth_to_spill_m"]["max"] == 5
    a[1, 1] = a[0, 0] = 0
    assert r.sinks(a)[0].max() == 1


def test_d8_exit_loss():
    a = np.indices((9, 9))[1].astype(float)
    assert r.drainage(a).all()
    a[4, 4] = -1
    assert not r.drainage(a)[4, 5]
    assert r.drainage(a)[2, 5]


def test_interior_and_seams_disjoint():
    z = r.zones((128, 640))
    masks = np.stack([z[k] for k in ("exterior", "internal_seam", "interior")])
    assert np.all(masks.sum(0) == 1)
    assert z["exterior"][0, 128]
    assert z["internal_seam"][64, 128]
    assert z["interior"][64, 64]
    assert z["interior"][95, 607]
    assert z["exterior"][96, 64]
    assert z["exterior"][64, 608]
