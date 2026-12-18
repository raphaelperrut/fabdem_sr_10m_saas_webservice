"""Pre-optimization TI33 invariants."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import train_sr_m3_ti33 as m


def surface():
    x = np.random.default_rng(77).uniform(-100, 4000, (312, 355))
    x[45:109, 100:223] = np.nan
    x[0, 4] = np.nan
    return x


@pytest.mark.parametrize("offset", m.SHIFTS)
def test_offset(offset):
    x = surface()
    np.testing.assert_allclose(
        m.relative(x + offset), m.relative(x), atol=m.TOL["relative_m"], rtol=0, equal_nan=True
    )


def test_tiled():
    x = surface()
    y = m.relative(x)
    domain = [0, 0, *x.shape]
    for r in range(0, 312, 128):
        for c in range(0, 355, 128):
            core = m.f.intersection(domain, [r, c, r + 128, c + 128])
            tile = m.f.intersection(domain, m.expand(core, 16))
            z = m.relative(m.crop(x, domain, tile))
            np.testing.assert_allclose(
                m.crop(z, tile, core),
                m.crop(y, domain, core),
                atol=m.TOL["relative_m"],
                rtol=0,
                equal_nan=True,
            )


def test_stability_edges_voids():
    x = surface()
    a = m.relative(x)
    assert np.array_equal(np.isfinite(a), np.isfinite(x))
    assert abs(a[0, 0] - (x[0, 0] - np.nanmean(x[:17, :17]))) < m.TOL["relative_m"]
    assert abs(a[45, 99] - (x[45, 99] - np.nanmean(x[29:62, 83:116]))) < m.TOL["relative_m"]
    assert np.isnan(m.relative(np.full((33, 33), np.nan))).all()
    assert np.max(np.abs(m.relative(np.full((100, 105), 1e6)))) < 1e-8


def test_supports():
    _, _, split, rows, _, _ = m.auth()
    plan = m.geometry(split, rows)
    for p, row in zip(plan["training"], rows, strict=True):
        boxes = next(g["boxes_rc"] for g in split["groups"] if row["short"] == g["short"])
        for support in p["supports"]:
            for split_name in ["DEV", "M3_CONFIRM"]:
                assert m.f.intersection(support, boxes[split_name]) is None
        assert p["cores"][0] == row["target_bounds_rc"]
        assert m.expand(p["cores"][1], 16)[2:] == row["paired_meta_bounds_rc"][2:]
        assert m.f.intersection(boxes["DEV"], boxes["M3_CONFIRM"]) is None


def test_context_and_composition():
    x = surface()
    box = [0, 0, *x.shape]
    core = [0, 0, 128, 128]
    tile = m.context(m.relative(x), box, m.expand(core, 42))
    assert tile.shape == (212, 212)
    assert not tile[:42].any()
    np.testing.assert_array_equal(tile[42:170, 42:170], m.relative(x)[:128, :128])
    np.testing.assert_allclose(m.f.compose(x, 2.0), x + 2)
    delta = m.f.compose(x + 800, 2.0) - m.f.compose(x, 2.0)
    np.testing.assert_array_equal(np.isnan(delta), np.isnan(x))
    np.testing.assert_allclose(delta[np.isfinite(x)], 800, atol=m.TOL["relative_m"], rtol=0)
