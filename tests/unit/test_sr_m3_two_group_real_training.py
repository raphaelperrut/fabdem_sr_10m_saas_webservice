"""Scientific isolation and approved two-group geometry, without real training."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("train_sr_m3_two_group_real")
r0 = importlib.import_module("design_sr_m3_retraining")


def synthetic_groups():
    return [
        {"short": g, "group_id": g, "grid": {"xmin": 0, "ymax": 6400, "crs": "EPSG:31983"}}
        for g in ("g01", "g02")
    ]


def frozen():
    return m.split_contract(synthetic_groups(), r0.training_contract())


def test_head_authenticated_and_wrong_head_rejected(monkeypatch):
    monkeypatch.setattr(m, "git", lambda *args: m.HEAD if args[0] == "rev-parse" else m.BRANCH)
    m.baseline()
    monkeypatch.setattr(m, "git", lambda *args: "incorrect")
    with pytest.raises(RuntimeError, match="BASELINE_HEAD_MISMATCH"):
        m.baseline()


def test_real_group_opaque_hash_authentication():
    auth = m.authenticate()
    assert len(auth["groups"]) == 2
    assert [g["group_id"] for g in auth["groups"]] == [
        "M3_G01_GEOSAMPA_MDT2020_E326720_N7390300",
        "M3_G02_GEOSAMPA_MDT2020_E321480_N7346470",
    ]
    assert sum(p.endswith(".npz") for p in auth["inputs"]) == 8


def test_approved_strips_pretrain_and_deterministic():
    contract = frozen()
    assert m.encode(contract) == m.encode(frozen())
    assert contract["GEOMETRY_AMENDMENT"] == "TWO_GROUP_FULL_SPAN_STRIPS_V1"
    assert contract["SCIENTIFIC_RESULT_SEEN_BEFORE_AMENDMENT"] is False
    a, b = contract["groups"]
    assert a["boxes_rc"]["DEV"] == [0, 0, 128, 640]
    assert a["boxes_rc"]["M3_CONFIRM"] == [512, 0, 640, 640]
    assert b["boxes_rc"]["DEV"] == [0, 0, 640, 128]
    assert b["boxes_rc"]["M3_CONFIRM"] == [0, 512, 640, 640]
    assert contract["GUARD_WIDTH"] == (224 - 64 - 128) // 2 == 16


def test_split_first_complete_paired_support_and_guard():
    contract = frozen()
    inventory = m.membership(contract)
    assert m.encode(inventory) == m.encode(m.membership(frozen()))
    assert contract["SPLIT_FIRST_PATCH_EXTRACTION_SECOND"]
    for row in inventory["patches"]:
        group = next(g for g in contract["groups"] if g["group_id"] == row["group_id"])
        boxes = group["boxes_rc"]
        support = row["input_support_bounds_rc"]
        assert m.contains(boxes[row["split"]], support)
        for other in m.SPLITS:
            if other != row["split"]:
                assert m.intersection(support, boxes[other]) is None
        if row["split"] == "TRAIN":
            assert m.contains(boxes["TRAIN"], row["paired_meta_bounds_rc"])
            r, c, rr, cc = row["paired_meta_bounds_rc"]
            assert rr - r == cc - c == 224
    assert [sum(r["split"] == s for r in inventory["patches"]) for s in m.SPLITS] == [6, 10, 10]


def test_confirmation_decoder_is_unreachable():
    with pytest.raises(RuntimeError, match="M3_CONFIRM_SCIENTIFIC_READ_FORBIDDEN"):
        m.read_region({}, "M3_CONFIRM", [512, 0, 640, 640])
    assert m.membership(frozen())["confirmation_validity"].startswith("SEALED")


def synthetic_sample():
    rr, cc = np.indices((224, 224))
    x = np.stack([rr * 0.1 + cc * 0.2 + i * cc * 0.01 for i in range(7)])
    x[6] = 1
    t = x[0] + np.where(cc % 2 == 0, 0.05, 2.0)
    return ({"split": "TRAIN"}, x, t, np.ones((224, 224), dtype=bool))


def test_train_only_unique_canonical_normalization():
    sample = synthetic_sample()
    norm = m.fit_normalization([sample])
    assert norm["fit_split"] == "TRAIN"
    assert norm["canonical_valid_cells"] == 128**2
    assert norm["TARGET_SCALE"] == pytest.approx(np.sqrt((0.05**2 + 2**2) / 2))
    assert norm["INPUT_MEAN"][0] == pytest.approx(sample[1][0, 16:144, 16:144].mean())
    assert norm["DEV_contribution"] == norm["M3_CONFIRM_contribution"] == 0
    assert norm["INPUT_MEAN"][6] == 0
    assert norm["INPUT_STD"][6] == 1
    np.testing.assert_array_equal(m.normalize(sample[1], norm)[6], sample[1][6])
    with pytest.raises(RuntimeError, match="NORMALIZATION_NONTRAIN_SAMPLE_FORBIDDEN"):
        m.fit_normalization([({"split": "DEV"}, *sample[1:])])


@pytest.mark.parametrize("box", [[0, 0, 128, 640], [0, 0, 640, 128]])
@pytest.mark.parametrize("phase", [0, 64])
def test_both_inference_phases_exactly_cover_owned_strip(box, phase):
    import torch

    class IdentityBase(torch.nn.Module):
        def forward(self, inputs):
            assert inputs.shape == (1, 7, 160, 160)
            assert torch.all((inputs[:, 6] == 0) | (inputs[:, 6] == 1))
            return inputs[:, :1]

    raw = np.ones((7, box[2] - box[0], box[3] - box[1]))
    raw[0] = 3.0
    norm = {"INPUT_MEAN": [0.0] * 7, "INPUT_STD": [1.0] * 7, "TARGET_SCALE": 2.0}
    prediction = m.infer(IdentityBase(), raw, norm, box, "cpu", phase)
    np.testing.assert_array_equal(prediction, np.full(raw.shape[1:], 6.0))


@pytest.mark.parametrize("loss_id", [r0.L0, r0.L1])
def test_reused_losses_have_finite_gradients(loss_id):
    import torch

    torch.manual_seed(42)
    x, t, valid = synthetic_sample()[1:]
    norm = m.fit_normalization([synthetic_sample()])
    truth = torch.from_numpy(np.stack([t[:160, :160], t[64:, 64:]]))
    base = torch.from_numpy(np.stack([x[0, :160, :160], x[0, 64:, 64:]]))
    mask = torch.from_numpy(np.stack([valid[:160, :160], valid[64:, 64:]]))
    output = torch.zeros(2, 160, 160, requires_grad=True)
    loss = m.loss_value(output, base, truth, mask, norm, loss_id)
    loss.backward()
    assert torch.isfinite(loss)
    assert torch.isfinite(output.grad).all()


def test_candidate_matrix_and_r0_equations_are_reused():
    training = r0.training_contract()
    values = list(training["candidate_matrix"].values())
    assert values == [[r0.A0, r0.L0], [r0.A0, r0.L1], [r0.A1, r0.L0], [r0.A1, r0.L1]]
    assert (training["max_epochs"], training["early_stop_patience"]) == (50, 7)
    assert training["optimizer"]["lr"] == 0.0001
    assert r0.architecture_contract()[r0.A1]["width"] == 264
    source = Path(m.__file__).read_text()
    assert "m2.core_weighted_l1" in source
    assert "r0.synthetic_auxiliary_terms" in source
    assert "module.A1Synthetic(config)" in source
    inventory = m.membership(frozen())
    assert inventory["same_membership_all_four_candidates"]


def test_physical_residual_composition_and_same_dev_baseline():
    base = np.array([[100.0, 200.0]])
    correction = np.array([[2.0, -3.0]])
    truth = np.array([[103.0, 195.0]])
    v = np.ones_like(base, dtype=bool)
    np.testing.assert_array_equal(m.compose(base, correction), [[102.0, 197.0]])
    b0 = m.pixel_metrics(base, truth, v)
    sr = m.pixel_metrics(m.compose(base, correction), truth, v)
    assert b0["valid_cells"] == sr["valid_cells"] == 2
    assert (b0["MAE"], sr["MAE"]) == (4.0, 1.5)


def test_selection_dev_only_finite_strict_improvement_and_ties():
    records = [
        {"candidate": name, "finite_stable": stable, "DEV": {"MAE": mae, "RMSE": rmse}}
        for name, stable, mae, rmse in [
            ("M3_C3", True, 1.0, 2.0),
            ("M3_C2", True, 1.0, 2.0),
            ("M3_C1", True, 1.0, 3.0),
            ("M3_C0", False, 0.1, 0.2),
        ]
    ]
    assert m.choose_candidate(records, 2.0)["candidate"] == "M3_C2"
    assert m.choose_candidate(records[::-1], 2.0)["candidate"] == "M3_C2"
    assert m.choose_candidate(records, 1.0) is None


def test_strip_diagnostics_long_axis_and_geometry_annotation():
    rr, cc = np.indices((128, 640))
    base = rr * 0.13 + cc * 0.2
    truth = base + 0.05 * np.sin(cc / 10)
    group = {
        "short": "g01",
        "group_id": "g01",
        "grid": {"crs": "EPSG:31983", "affine": [10, 0, 326720, 0, -10, 7396700]},
    }
    diagnostics = m.strip_diagnostics(
        group,
        base,
        truth,
        np.ones_like(base, bool),
        np.zeros_like(base),
        np.zeros_like(base),
        [0, 0, 128, 640],
    )
    assert diagnostics["status"] == "GEOMETRY_AMENDED"
    assert diagnostics["long_axis_640"]["B0"]["complete_transects"] == 128
    assert diagnostics["long_axis_640"]["SR"]["length_px"] == 640
    assert diagnostics["phase"]["mean"] == 0
    assert diagnostics["seams"]["1"]["B0_error"]["n"] > 0
    json.dumps(diagnostics, allow_nan=False)


def test_offline_verify_is_read_only_and_detects_tampering(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m, "baseline", lambda: None)
    m.save("payload.json", {"opaque": "no scientific decoding"})
    m.seal(
        {
            "M3_TWO_GROUP_TRAINING_STATUS": "TEST",
            "PRODUCTION_CHANGE": False,
            "M3_CONFIRM_SCIENTIFIC_READS_FOR_SELECTION": 0,
        },
        {},
    )
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    monkeypatch.setattr(m, "read_region", lambda *a: pytest.fail("verify decoded pixels"))
    monkeypatch.setattr(m, "make_model", lambda *a: pytest.fail("verify loaded model"))
    m.verify()
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    (tmp_path / "payload.json").write_text("tampered")
    with pytest.raises(RuntimeError, match="ARTIFACT_DRIFT"):
        m.verify()
