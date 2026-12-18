"""Guard the TI33 L1 loss and DEV selection."""

import sys
from pathlib import Path

import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import design_sr_m3_retraining as design
import train_sr_m3_ti33_l1 as m


def test_l1_and_derivative():
    torch.manual_seed(42)
    out = torch.randn(2, 160, 160, requires_grad=True)
    b = torch.randn_like(out, dtype=torch.float64) + 750
    y = b + torch.randn_like(b)
    valid = torch.ones_like(b, dtype=torch.bool)
    norm = {
        "TARGET_SCALE": 5.0,
        "W_LOW": 1.0,
        "W_HIGH": 2.0,
        "scales": {"S": 5.0, "S_identity": 0.06, "S_gradient": 1.4, "S_order": 1.7},
    }
    value, terms = m.components(out, b, y, valid, norm)
    expected = m.f.loss_value(out, b, y, valid, norm, design.L1)
    assert terms.keys() == design.loss_contract()[design.L1]["coefficients"].keys()
    assert torch.equal(value, expected)
    assert torch.equal(torch.autograd.grad(value, out)[0], torch.autograd.grad(expected, out)[0])


@pytest.mark.parametrize(
    "gate", ["structural", "hydrological", "periodicity", "identity", "phase", "seams"]
)
def test_dev(gate):
    b = {k: {"MAE": 1.0, "RMSE": 2.0} for k in ["pooled", "g01", "g02"]}
    scores = dict(b, pooled={"MAE": 0.99, "RMSE": 2.0}, g01={"MAE": 1.05, "RMSE": 2.1})
    checks = {k: {gate: True} for k in ["g01", "g02"]}
    assert m.eligible(scores, b, checks)
    assert not m.eligible(b, b, checks)
    assert not m.eligible(dict(scores, g01={"MAE": 1.051, "RMSE": 2.0}), b, checks)
    checks["g02"][gate] = False
    assert not m.eligible(scores, b, checks)


def test_authenticated_supports():
    m.authenticate()
    split = m.read(m.f.OUT / "m3_two_group_split_contract.json")
    patches = m.read(m.f.OUT / "m3_two_group_membership.json")["patches"]
    plan = m.t.geometry(split, [p for p in patches if p["split"] == "TRAIN"])
    assert m.f.encode(plan) == m.f.encode(m.read(m.t.OUT / "geometry.json"))
    for row, p in zip([p for p in patches if p["split"] == "TRAIN"], plan["training"], strict=True):
        boxes = next(g["boxes_rc"] for g in split["groups"] if g["short"] == row["short"])
        assert p["cores"][0] == row["target_bounds_rc"]
        assert m.t.expand(p["cores"][1], 16)[2:] == row["paired_meta_bounds_rc"][2:]
        assert m.f.intersection(boxes["DEV"], boxes["M3_CONFIRM"]) is None
        for support in p["supports"]:
            for role in ["DEV", "M3_CONFIRM"]:
                assert m.f.intersection(support, boxes[role]) is None
