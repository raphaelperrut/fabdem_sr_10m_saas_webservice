"""Frozen diagnosis isolation, populations and deterministic descriptive statistics."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("diagnose_sr_m3_real_training")


def data(prediction=None):
    residual = np.array([[-2.0, -0.5, 0.0, 0.5, 2.0]])
    return {
        "B10": np.full(residual.shape, 100.0),
        "T10": 100.0 + residual,
        "P": residual.copy() if prediction is None else prediction,
        "valid": np.ones(residual.shape, bool),
        "origin_rc": [0, 0],
    }


def test_correct_and_incorrect_head(monkeypatch):
    monkeypatch.setattr(
        m.frozen, "git", lambda *a: m.HEAD if a[0] == "rev-parse" else m.frozen.BRANCH
    )
    m.baseline()
    monkeypatch.setattr(m.frozen, "git", lambda *a: "incorrect")
    with pytest.raises(RuntimeError, match="BASELINE_HEAD_MISMATCH"):
        m.baseline()


def test_authenticates_exact_one_shot_checkpoint_membership_without_pixels(monkeypatch):
    monkeypatch.setattr(
        m.frozen, "read_region", lambda *a: pytest.fail("authentication decoded pixels")
    )
    auth = m.authenticate()
    assert auth["ONE_SHOT_RESULT_SHA256"] == m.ONE_SHOT
    assert auth["candidate"] == "M3_C2"
    assert (auth["selected_epoch"], auth["selected_step"]) == (25, 150)
    assert (
        auth["checkpoint_sha256"]
        == "ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67"
    )
    assert len(auth["membership"]["patches"]) == 26
    assert auth["frozen_authentication"]["split"]["GUARD_WIDTH"] == 16


def test_wrong_result_rejected_before_scientific_reads(monkeypatch):
    monkeypatch.setattr(m, "ONE_SHOT", "incorrect")
    with pytest.raises(RuntimeError, match="ONE_SHOT_RESULT_SHA256_MISMATCH"):
        m.authenticate()


def test_wrong_checkpoint_rejected(monkeypatch):
    monkeypatch.setattr(m.confirm, "CHECKPOINT_SHA", "incorrect")
    with pytest.raises(RuntimeError, match="CHECKPOINT_MISMATCH"):
        m.authenticate()


def test_residual_sign_correlations_and_effectiveness():
    result = m.core_diagnostics(data())
    assert result["C2"]["MAE"] == result["C2"]["RMSE"] == 0
    assert result["Pearson_P_R"] == pytest.approx(1.0)
    assert result["Spearman_P_R"] == pytest.approx(1.0)
    assert result["sign_agreement_abs_R_ge_05"] == 1
    assert result["sign_domain_count"] == 4
    assert result["fraction_pixels_improved"] == 0.8
    reverse = m.core_diagnostics(data(-data()["P"]))
    assert reverse["Pearson_P_R"] == pytest.approx(-1.0)
    assert reverse["sign_agreement_abs_R_ge_05"] == 0
    assert m.correlation(np.ones(3), np.arange(3)) is None


def test_magnitude_bins_cover_boundaries_once():
    r = np.array([0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 10.001])
    bins = m.magnitude_bins(r, np.zeros_like(r))
    assert [row["count"] for row in bins] == [1, 1, 1, 1, 1, 2, 1]
    assert sum(row["count"] for row in bins) == r.size


def test_ks_and_gradient_are_deterministic_and_have_explicit_support():
    assert m.ks_distance(np.arange(10), np.arange(10)) == 0
    assert m.ks_distance(np.arange(10), np.arange(20, 30)) == 1
    rr, cc = np.indices((10, 12))
    gradient = m.target_gradient(2.0 * rr + 3.0 * cc)
    np.testing.assert_allclose(gradient[1:-1, 1:-1], np.hypot(0.2, 0.3))
    assert np.isnan(gradient[0]).all()


def test_fixed_alpha_oracle_has_no_selection_and_reuses_same_masks():
    domains = {"g01_DEV": data(), "g01_CONFIRM": data(), "g02_DEV": data(), "g02_CONFIRM": data()}
    result = m.shrinkage(domains)
    assert result["alpha_set"] == [0.0, 0.25, 0.5, 0.75, 1.0]
    assert not result["alpha_selected_or_deployed"]
    assert result["domains"]["g01_CONFIRM"]["1.00"]["MAE"] == 0
    assert (
        result["domains"]["g01_CONFIRM"]["0.00"]["MAE"] == m.core_diagnostics(data())["B0"]["MAE"]
    )
    assert {v["valid_cells"] for v in result["domains"]["g01_CONFIRM"].values()} == {5}


def test_known_overshoot_supports_amplitude_hypothesis_without_alpha_selection():
    def constant_domain(residual, prediction):
        return {
            "B10": np.ones((4, 5)) * 100.0,
            "T10": np.ones((4, 5)) * (100.0 + residual),
            "P": np.ones((4, 5)) * prediction,
            "valid": np.ones((4, 5), bool),
        }

    domains = {
        "g01_CONFIRM": constant_domain(-1.0, -4.0),
        "g02_CONFIRM": constant_domain(-2.0, -2.0),
    }
    core = {k: m.core_diagnostics(v) for k, v in domains.items()}
    oracle = m.shrinkage(domains)
    distributions = {
        g: {
            v: {
                "CONFIRM_minus_DEV_KS": 0.05,
                "KS_TRAIN_CONFIRM": 0.15,
                "DEV_more_similar_to_TRAIN": True,
            }
            for v in ("R_target", "B10", "NDVI", "gradient")
        }
        for g in ("g01", "g02")
    }
    spatial = {
        "g01_CONFIRM": {
            "bands": {
                "strip_edge_RF42": {"delta_MAE": 2.0},
                "strip_interior_RF42": {"delta_MAE": 2.0},
            },
            "trends": {"rows_mean_P": {"position_Spearman": None}},
        }
    }
    result = m.hypothesis_decisions(core, distributions, spatial, oracle)
    assert result["hypotheses"]["H2_OUTPUT_AMPLITUDE_MISCALE"] == "SUPPORTED"
    assert result["RECOMMENDED_INTERVENTION_FAMILY"] == "A"
    assert not oracle["alpha_selected_or_deployed"]
    assert core["g01_CONFIRM"]["MSE_decomposition"]["bias_fraction_of_MSE_regression"] == 1.0


def test_unique_paired_train_population_and_canonical_priority(monkeypatch):
    import torch

    class Identity(torch.nn.Module):
        def forward(self, x):
            return x[:, :1]

    def fake_reader(group, split, box):
        assert split == "TRAIN"
        rr, cc = np.indices((224, 224))
        base = (rr + box[0]) * 0.1 + (cc + box[1]) * 0.2
        x = np.stack([base] * 7)
        x[6] = 1
        return x, base + 0.5, np.ones(base.shape, bool)

    monkeypatch.setattr(m.frozen, "read_region", fake_reader)
    members = {
        "patches": [
            {"group_id": "g01", "split": "TRAIN", "paired_meta_bounds_rc": [240, c, 464, c + 224]}
            for c in (112, 240, 368)
        ]
    }
    norm = {"INPUT_MEAN": [0.0] * 7, "INPUT_STD": [1.0] * 7, "TARGET_SCALE": 1.0}
    result = m.train_domain(torch, Identity(), {"group_id": "g01"}, members, norm, "cpu")
    assert int(result["valid"].sum()) == 77824
    assert int(result["canonical_mask"].sum()) == 49152
    np.testing.assert_allclose(
        result["P"][result["valid"]], result["B10"][result["valid"]], rtol=1e-6
    )


def test_consumed_confirm_uses_cached_prediction_and_never_infers(tmp_path, monkeypatch):
    monkeypatch.setattr(m.confirm, "OUT", tmp_path)
    monkeypatch.setattr(m.frozen, "infer", lambda *a, **k: pytest.fail("new CONFIRM inference"))
    x = np.ones((7, 2, 3))
    truth = np.ones((2, 3)) * 2
    valid = np.ones((2, 3), bool)
    monkeypatch.setattr(m, "read_confirm", lambda group: (x, truth, valid))
    (tmp_path / "predictions").mkdir()
    np.savez(
        tmp_path / "predictions/g01_confirm.npz",
        B0=x[0],
        T10=truth,
        P=np.ones((2, 3)),
        SR=truth,
        paired_valid=valid,
    )
    group = {"short": "g01", "group_id": "g01"}
    auth = {
        "frozen_authentication": {
            "split": {
                "groups": [{"group_id": "g01", "boxes_rc": {"M3_CONFIRM": [512, 0, 640, 640]}}]
            }
        }
    }
    result = m.held_out_domain(None, group, "CONFIRM", auth, "cpu")
    np.testing.assert_array_equal(result["P"], 1.0)


def test_spatial_profiles_cover_all_rows_and_columns_without_cherry_picking():
    rr, cc = np.indices((128, 640))
    item = {
        "B10": np.zeros(rr.shape),
        "T10": np.ones(rr.shape),
        "P": rr * 0.01 + cc * 0.001,
        "valid": np.ones(rr.shape, bool),
        "origin_rc": [512, 0],
    }
    spatial = m.spatial_diagnostics(item)
    assert len(spatial["profiles"]["rows"]["mean_P"]) == 128
    assert len(spatial["profiles"]["columns"]["C2_MAE"]) == 640
    assert (
        spatial["bands"]["strip_edge_RF42"]["count"]
        + spatial["bands"]["strip_interior_RF42"]["count"]
        == rr.size
    )


def test_no_optimizer_retraining_other_model_or_reserved_reference_calls():
    tree = ast.parse(Path(m.__file__).read_text())
    attrs = [
        n.func.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
    ]
    assert not {"step", "backward", "train", "loss_value", "OneShotOpening"}.intersection(attrs)
    assert "PEC_REFERENCE_READS" in Path(m.__file__).read_text()
    assert m.plan()["alpha_selection"] == "FORBIDDEN"
    assert m.plan()["CONFIRM_prediction"].endswith("no new CONFIRM forward")


def test_verify_hashes_only_no_recompute_no_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m, "baseline", lambda: None)
    decision = {
        "M3_REAL_TRAINING_DIAGNOSIS_STATUS": "PASS_DIAGNOSIS_COMPLETE",
        "ONE_SHOT_RESULT_SHA256": m.ONE_SHOT,
        "TRAINING_STEPS_THIS_STAGE": 0,
        "OTHER_CANDIDATE_CONFIRM_EVALUATIONS": 0,
        "PEC_REFERENCE_READS": 0,
        "I15_NEW_SCIENTIFIC_READS": 0,
        "PRODUCTION_CHANGE": False,
    }
    m.save("m3_diag_summary.json", {"stored_metrics": True})
    m.seal(decision, {})
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    monkeypatch.setattr(m, "core_diagnostics", lambda *a: pytest.fail("verify recomputed science"))
    monkeypatch.setattr(m.confirm, "load_model", lambda *a: pytest.fail("verify loaded model"))
    m.verify()
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    (tmp_path / "m3_diag_summary.json").write_text("tampered")
    with pytest.raises(RuntimeError, match="ARTIFACT_DRIFT"):
        m.verify()
