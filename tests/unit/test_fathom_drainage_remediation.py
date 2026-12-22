"""R3 intervention checks on tiny directed water examples."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import remediate_fathom_drainage as m


def example():
    y, x = np.indices((7, 12))
    mask = ((y >= 2) & (y <= 4) & (x >= 1) & (x <= 9)).astype(int).ravel()
    b = np.where(mask, 50.0, 51.0)
    b[17] = 50.125
    b[46] = 49.75
    hf = np.where(mask, 50.25, b)
    hf[45] = 50.0
    geom = x.ravel() * 10.0, abs(y - 3).ravel() * 10.0
    return (
        b,
        hf,
        mask,
        12,
        geom,
        {1: 45},
        [{"id": 17, "contact": 29}],
        {1: float(np.spacing(np.float32(50)))},
    )


def test_route():
    b, z, mask, w, geom, roots, *_ = example()
    orig = np.arange(len(b))
    orig[45] = 46
    d = m.assist(z, mask, w, geom, roots, orig)
    assert (z[d[mask == 1]] <= z[mask == 1]).all()
    assert (m.r.terminal(d, np.zeros_like(mask, bool))[mask == 1] == 46).all()
    np.testing.assert_array_equal(d[mask == 0], orig[mask == 0])
    np.testing.assert_array_equal(d, m.assist(z, mask, w, geom, roots, orig))


def test_repair():
    args = example()
    b, hf, mask = args[:3]
    a = m.candidates(*args)
    assert a["HF_R2"][29] == b[29] < b[17]
    for name, v in a.items():
        np.testing.assert_array_equal(v[mask == 0], b[mask == 0])
        np.testing.assert_allclose(
            m.candidates(*args, offset=800)[name] - 800, v, rtol=0, atol=1e-9
        )
    np.testing.assert_array_equal(a["HF_R1"], hf)
    np.testing.assert_array_equal(a["HF_R2"], a["HF_R3"])
    assert (a["standalone"] >= a["HF_R2"]).all()
    assert a["standalone"][45] == hf[45]
    assert a["standalone"][29] == b[29]


def test_no_unsupported_outlet_or_uphill():
    b, hf, mask, w, geom, roots, contacts, q = example()
    a = m.candidates(b, hf, mask, w, geom, {}, contacts, q)
    np.testing.assert_array_equal(a["standalone"], hf)
    hf[45] = 55
    np.testing.assert_array_equal(
        m.assist(hf, mask, w, geom, roots, np.arange(len(b))), np.arange(len(b))
    )


def test_closed_barrier():
    b, hf, mask, w, geom, roots, contacts, q = example()
    hf[45] = 52
    result = m.candidates(b, hf, mask, w, geom, roots, contacts, q)
    np.testing.assert_array_equal(result["HF_R2"], hf)
