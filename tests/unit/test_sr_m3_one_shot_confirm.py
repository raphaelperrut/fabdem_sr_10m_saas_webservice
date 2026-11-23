"""Confirmation rules, sealed predecessor and one-shot isolation; synthetic only."""

from __future__ import annotations

import ast
import importlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("evaluate_sr_m3_one_shot_confirm")


def metrics(mae=10.0, rmse=20.0):
    return {"MAE": mae, "RMSE": rmse}


def test_expected_head_and_wrong_head_rejected(monkeypatch):
    monkeypatch.setattr(
        m.frozen, "git", lambda *a: m.HEAD if a[0] == "rev-parse" else m.frozen.BRANCH
    )
    m.baseline()
    monkeypatch.setattr(m.frozen, "git", lambda *a: "incorrect")
    with pytest.raises(RuntimeError, match="BASELINE_HEAD_MISMATCH"):
        m.baseline()


def test_real_authentication_without_confirm_pixels(monkeypatch):
    monkeypatch.setattr(
        m.frozen, "read_region", lambda *a: pytest.fail("authentication read pixels")
    )
    auth = m.authenticate()
    assert auth["candidate"] == "M3_C2"
    assert auth["checkpoint_receipt"]["sha256"] == m.CHECKPOINT_SHA
    assert auth["previous_result_sha256"] == m.PREVIOUS
    assert auth["selected_epoch"] == 25
    assert auth["selected_step"] == 150
    assert auth["split"]["GUARD_WIDTH"] == 16
    assert len(auth["confirm_membership"]) == 10
    for group, geometry in zip(auth["groups"], auth["split"]["groups"], strict=True):
        assert geometry["boxes_rc"]["M3_CONFIRM"] == m.BOXES[group["short"]]


@pytest.mark.parametrize(
    ("constant", "message"),
    [
        ("PREVIOUS", "PREVIOUS_RESULT_SHA256_MISMATCH"),
        ("CHECKPOINT_SHA", "CHECKPOINT_SHA_MISMATCH"),
        ("CANDIDATE", "SELECTED_CANDIDATE_MISMATCH"),
    ],
)
def test_auth_mismatch_rejects_before_any_scientific_read(monkeypatch, constant, message):
    monkeypatch.setattr(m, constant, "incorrect")
    monkeypatch.setattr(m.frozen, "read_region", lambda *a: pytest.fail("opened blind data"))
    with pytest.raises(RuntimeError, match=message):
        m.authenticate()


def test_exact_c2_factory_only(monkeypatch):
    monkeypatch.setattr(m.frozen, "make_model", lambda *a: pytest.fail("constructed another model"))
    with pytest.raises(RuntimeError, match="OTHER_CANDIDATE_FORBIDDEN"):
        m.load_model({"candidate": "M3_C3"})


def test_frozen_group_five_percent_rule_and_strict_equality():
    baseline = metrics()
    assert not m.catastrophic(baseline, metrics(10.5, 21.0))
    assert m.catastrophic(baseline, metrics(10.50001, 20.0))
    assert m.catastrophic(baseline, metrics(10.0, 21.00001))
    assert not m.catastrophic(metrics(0, 0), metrics(0, 0))
    assert m.catastrophic(metrics(0, 0), metrics(0.001, 0))


def test_nonfinite_metrics_never_pass_even_if_stability_flag_is_true():
    assert m.classify(metrics(), metrics(float("nan"), 19), [], True) == "TECHNICAL_FAILURE"


@pytest.mark.parametrize(
    ("candidate", "group_candidate", "finite", "expected"),
    [
        (metrics(9, 19), metrics(10.5, 21), True, "PASS_M3_REAL_CONFIRM"),
        (metrics(9, 20), metrics(10.4, 20.5), True, "PASS_M3_REAL_CONFIRM"),
        (metrics(9, 19), metrics(10.50001, 20), True, "MIXED_M3_REAL_CONFIRM"),
        (metrics(9, 19), metrics(10, 21.00001), True, "MIXED_M3_REAL_CONFIRM"),
        (metrics(10, 19), metrics(9, 19), True, "REJECT_M3_REAL_CONFIRM"),
        (metrics(9, 20.00001), metrics(9, 19), True, "REJECT_M3_REAL_CONFIRM"),
        (metrics(9, 19), metrics(9, 19), False, "TECHNICAL_FAILURE"),
    ],
)
def test_frozen_confirmation_classification(candidate, group_candidate, finite, expected):
    groups = [{"B0": metrics(), "C2": group_candidate}]
    assert m.classify(metrics(), candidate, groups, finite) == expected


def test_one_shot_claim_is_append_only_and_guard_is_restored(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    m.save("m3_confirm_rules.json", m.confirm_rules())
    m.save("m3_confirm_authentication.json", {"status": "synthetic"})
    group = {"short": "g01", "group_id": "synthetic"}
    auth = {"authentication_status": "PASS", "confirm_membership": [], "groups": [group]}
    original = m.frozen.allowed_read
    calls = []

    def fake_reader(g, split, box):
        m.frozen.allowed_read(split)
        assert g == group
        assert split == "M3_CONFIRM"
        assert box == [512, 0, 640, 640]
        calls.append(split)
        return "synthetic only"

    monkeypatch.setattr(m.frozen, "read_region", fake_reader)
    opening = m.OneShotOpening(auth)
    assert opening.region(group) == "synthetic only"
    assert m.frozen.allowed_read is original
    with pytest.raises(RuntimeError, match="SECOND_SCIENTIFIC_OPENING_FORBIDDEN"):
        opening.region(group)
    with pytest.raises(FileExistsError):
        m.OneShotOpening(auth)
    assert calls == ["M3_CONFIRM"]


def test_existing_output_cannot_be_reopened(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m, "authenticate", lambda: pytest.fail("retried opening"))
    with pytest.raises(RuntimeError, match="ONE_SHOT_OUTPUT_ALREADY_EXISTS_NO_RETRY"):
        m.run()


def test_physical_composition_paired_masks_and_pooled_vs_macro():
    base = np.array([10.0, 20.0, 30.0])
    truth = np.array([11.0, 18.0, 100.0])
    correction = np.array([1.0, -1.0, 999.0])
    valid = np.array([True, True, False])
    sr = m.frozen.compose(base, correction)
    np.testing.assert_array_equal(sr, [11.0, 19.0, 1029.0])
    b0 = m.frozen.pixel_metrics(base, truth, valid)
    c2 = m.frozen.pixel_metrics(sr, truth, valid)
    assert b0["valid_cells"] == c2["valid_cells"] == 2
    assert b0["MAE"] == 1.5
    assert c2["MAE"] == 0.5
    with pytest.raises(RuntimeError, match="NONFINITE"):
        m.frozen.pixel_metrics(np.array([np.inf, 1.0, 0.0]), truth, valid)


@pytest.mark.parametrize(("short", "shape"), [("g01", (128, 640)), ("g02", (640, 128))])
def test_structural_uses_only_canonical_arrays_and_preserves_640_transects(short, shape):
    rr, cc = np.indices(shape)
    base = rr * 0.2 + cc * 0.1
    truth = base + 0.05 * np.sin((rr + cc) / 10)
    group = {
        "short": short,
        "group_id": short,
        "grid": {"crs": "EPSG:31983", "affine": [10, 0, 326720, 0, -10, 7396700]},
    }
    result = m.structural(group, base, truth, np.ones(shape, bool), np.zeros(shape))
    assert result["status"] == "GEOMETRY_AMENDED"
    assert result["long_axis_640"]["B0"]["length_px"] == 640
    assert result["long_axis_640"]["B0"]["complete_transects"] == 128
    assert result["long_axis_640"]["B0"]["axis"] == ("x" if short == "g01" else "y")
    assert result["phase_consistency"] == "NOT_EVALUATED_ONE_SHOT_CANONICAL_ONLY"
    json.dumps(result, allow_nan=False)


def test_no_training_optimizer_step_repeat_or_other_candidate_evaluation_in_entrypoint():
    tree = ast.parse(Path(m.__file__).read_text())
    calls = [n.func for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert not any(
        isinstance(c, ast.Attribute)
        and c.attr in {"backward", "step", "loss_value", "evaluate", "run"}
        and not (isinstance(c.value, ast.Name) and c.value.id == "parser")
        for c in calls
    )
    infer = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "infer"
    ]
    assert len(infer) == 1
    assert any(
        k.arg == "phase" and isinstance(k.value, ast.Constant) and k.value.value == 0
        for k in infer[0].keywords
    )


def test_hash_only_verify_no_inference_no_writes_and_tamper_detection(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m, "baseline", lambda: None)
    m.save("m3_confirm_group_metrics.json", {"groups": ["g01", "g02"]})
    m.seal(m.base_decision(), {})
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    monkeypatch.setattr(m, "load_model", lambda *a: pytest.fail("verify loaded model"))
    monkeypatch.setattr(m.frozen, "infer", lambda *a: pytest.fail("verify inferred"))
    m.verify()
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    (tmp_path / "m3_confirm_group_metrics.json").write_text("tampered")
    with pytest.raises(RuntimeError, match="ARTIFACT_DRIFT"):
        m.verify()


def test_verifier_imports_no_scientific_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    m.save("payload.json", {"stored_metrics_only": True})
    m.seal(m.base_decision(), {})
    program = """
import sys, importlib.abc
from pathlib import Path
class BlockScientific(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'numpy', 'torch', 'rasterio'}:
            raise AssertionError('Scientific runtime imported by verifier: '+fullname)
sys.meta_path.insert(0, BlockScientific())
sys.path.insert(0, str(Path.cwd()/'scripts'))
import evaluate_sr_m3_one_shot_confirm as stage
stage.OUT=Path(sys.argv[1])
stage.baseline=lambda:None
stage.verify()
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", program, str(tmp_path)],
        cwd=m.ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert '"verify": "PASS"' in result.stdout
