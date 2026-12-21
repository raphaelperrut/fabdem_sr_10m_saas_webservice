"""Synthetic invariants for the single hybrid policy."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import evaluate_sr_m3_hybrid_conditioning as h


def process(b, p):
    return h.pipeline(b, p, h.low_weight(b), h.routes(b), h.pond(b))[0]


def test_mask_rollback():
    b = np.indices((31, 45))[1].astype(float)
    b[10, 10] -= 4
    b[3:5, 20] = np.nan
    p = np.full_like(b, 0.05)
    p[10, 10] = 10
    p[22, 30] = -15
    result = process(b, p)
    a = b + result["HYBRID"]
    assert a[10, 10] == b[10, 10]
    assert a[22, 30] == b[22, 30]
    assert result["LOW"][8, 32] == result["HYBRID"][8, 32] != 0
    np.testing.assert_array_equal(np.isnan(a), np.isnan(b))
    np.testing.assert_array_equal(h.routes(a)[1], h.routes(b)[1])
    assert not h.flat_edges(a, b).any()
    assert not (h.routes(b)[3] & ~h.routes(a)[3]).any()


@pytest.mark.parametrize("c", h.t.SHIFTS)
def test_translation_and_stitch(c):
    b = np.random.default_rng(9).normal(size=(33, 255))
    p = np.sin(b)
    weight = h.low_weight(b)
    np.testing.assert_allclose(weight[:, :128], h.low_weight(b[:, :132])[:, :128])
    stitched = np.concatenate([p[:, :128], p[:, 128:]], axis=1)
    a = process(b, p)["HYBRID"]
    np.testing.assert_array_equal(a, process(b, stitched)["HYBRID"])
    np.testing.assert_allclose(a, process(b + c, p)["HYBRID"], atol=1e-9, rtol=0)
    np.testing.assert_array_equal(h.routes(b + a)[3], h.r.drainage(b + a))


def test_flat_and_relocation():
    b = np.indices((17, 21))[1].astype(float)
    p = np.zeros_like(b)
    p[5, 4] = -1
    p[4, 7] = -3
    result, _, steps = h.condition(b, p, h.routes(b), h.pond(b))
    assert steps > 0
    assert not result.any()
    assert not h.low_weight(b * 0).any()


def test_gate_veto():
    b = {k: {"MAE": 1.0, "RMSE": 2.0} for k in ("g01", "g02", "pooled")}
    scores = {"B0": b, "HYBRID": dict(b, pooled={"MAE": 0.9, "RMSE": 2.0})}
    flags = {"g01": {"seams": True}, "g02": {"identity": True}}
    assert h.passes(scores, flags, True)
    assert not h.passes(scores, flags, False)
    flags["g01"]["seams"] = False
    assert not h.passes(scores, flags, True)
