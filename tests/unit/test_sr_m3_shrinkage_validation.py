"""Fixed physical shrinkage, immutable provenance and fail-closed experimental scope."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("validate_sr_m3_shrinkage")


def test_physical_alpha_exactly_once_and_endpoints():
    base = np.array([100.0, 200.0, np.nan])
    normalized = np.array([2.0, -3.0, 1.0])
    physical = normalized * 7.0
    np.testing.assert_array_equal(m.compose(base, physical, 0), base)
    np.testing.assert_array_equal(m.compose(base, physical, 1), base + physical)
    np.testing.assert_array_equal(m.compose(base, physical), base + 0.25 * physical)
    with pytest.raises(RuntimeError, match="ALPHA_TUNING_FORBIDDEN"):
        m.compose(base, physical, 0.5)


def test_actual_authentication_and_unchanged_parent():
    auth = m.authenticate()
    assert auth["checkpoint_sha256"] == m.CHECKPOINT_SHA
    assert auth["contract"]["ALPHA"] == 0.25
    assert auth["contract"]["evidence_status"]["PREVIOUS_CONFIRM_CONSUMED"] is True
    assert (
        auth["contract"]["evidence_status"]["ORIGINAL_C2_CONFIRM_REJECTION_REMAINS_VALID"] is True
    )
    assert auth["inputs"]


@pytest.mark.parametrize("constant", ["HEAD", "DESIGN_SHA", "CHECKPOINT_SHA"])
def test_bad_authentication_anchor(monkeypatch, constant):
    monkeypatch.setattr(m, constant, "wrong")
    with pytest.raises(RuntimeError):
        m.authenticate()


def test_historical_cached_replay_without_inference(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m.frozen, "infer", lambda *a, **k: pytest.fail("new inference forbidden"))
    value = m.historical_regression()
    assert value["independent_validation"] is False
    for group in value["groups"].values():
        assert group["alpha0_equals_B0"]
        assert group["alpha1_equals_original_C2"]
        assert group["new_model_forwards"] == 0


def test_deterministic_geometric_rank_and_no_scientific_selection():
    rows = [(3000, 2, 10, 0, 20, 40), (3000, 3, 10, 0, 20, 40), (3000, 3, 10, 0, 10, 40)]
    assert min(rows, key=lambda r: m.rank_key(*r)) == rows[2]
    shuffled = [rows[2], rows[0], rows[1]]
    assert sorted(rows, key=lambda r: m.rank_key(*r)) == sorted(
        shuffled, key=lambda r: m.rank_key(*r)
    )
    tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    selection = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "select_block"
    )
    attributes = {n.attr for n in ast.walk(selection) if isinstance(n, ast.Attribute)}
    assert attributes.isdisjoint({"read_region", "infer", "pixel_metrics", "residual"})


def test_geographic_disjointness_includes_minimum_support_buffer():
    from shapely.geometry import box

    old = box(0, 0, 6400, 6400)
    new = box(8640, 0, 15040, 6400)
    assert new.disjoint(old)
    assert new.distance(old) == 2240
    assert not new.buffer(2241).disjoint(old)


def test_one_block_failure_stops_without_queueing_remaining_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    m.save("independent_block_contract.json", {"id": "fixed"})

    def unavailable(*a):
        raise RuntimeError("HTTP_503")

    adapter = SimpleNamespace(
        r14=SimpleNamespace(r13=SimpleNamespace(r12=SimpleNamespace(__file__=m.__file__))),
        local_module=lambda *a: SimpleNamespace(acquire_one=unavailable),
        acquire=lambda *a: pytest.fail("must stop on unavailable required source"),
    )
    block = {
        "block_id": "fixed",
        "required_source_files": [
            {"articulation_id": "one", "filename": "one.zip", "url": "https://official/one"}
        ],
    }
    with pytest.raises(m.BlockedError, match="OFFICIAL_MDT_REQUIRED_FILE_ACQUISITION_FAILED"):
        m.acquire_build(adapter, block, {}, None)
    assert m.read(tmp_path / "block_attempt_claim.json")["attempt"] == 1
    with pytest.raises(FileExistsError):
        m.save("block_attempt_claim.json", {})


def diagnostics():
    hydro = {
        k: {"support": 10, "new_robust_pit": 0, "downslope_order_loss": 0}
        for k in ("all", "interior")
    }
    spectrum = {"mode_amplitude_m": {"16": 0.1}}
    return {
        "structural": {"slope": {"support": 10, "B0_MAE": 1.0, "SR_MAE": 1.02}},
        "hydro": {"B0": hydro, "SR": hydro},
        "long_axis_640": {a: {"B0": spectrum, "SR": spectrum} for a in ("x", "y")},
        "phase": {"mean": 0.02, "p95": 0.1},
        "identity_LOW": {"support": 10, "mean": 0.05, "p95": 0.1},
    }


def test_frozen_gates_and_undefined_support_fail_closed():
    thresholds = m.read(m.design.OUT / "m3_intervention_contract.json")["acceptance"][
        "per_block_frozen_gates"
    ]
    data = diagnostics()
    assert m.gate_results(data, [{"status": "PASS"}], True, 0, thresholds)["all_applicable_PASS"]
    data["structural"]["slope"]["SR_MAE"] = 1.020001
    assert not m.gate_results(data, [{"status": "PASS"}], True, 0, thresholds)[
        "all_applicable_PASS"
    ]
    data["structural"]["slope"]["SR_MAE"] = 1.0
    data["identity_LOW"]["support"] = 0
    assert not m.gate_results(data, [{"status": "PASS"}], True, 0, thresholds)[
        "all_applicable_PASS"
    ]


def test_zero_training_and_other_holdouts_unchanged():
    decision = m.base_decision()
    assert all(
        decision[k] == 0
        for k in (
            "TRAINING_STEPS",
            "OPTIMIZER_STEPS",
            "PEC_READS",
            "I15_NEW_READS",
            "ALPHA_TUNING_STEPS",
        )
    )
    assert decision["PRODUCTION_CHANGE"] is False
    assert decision["HISTORICAL_CONFIRM_CONSUMED"] is True
    tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert attrs.isdisjoint({"backward", "step", "train", "Adam", "AdamW", "SGD"})
    evaluate = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "evaluate")
    calls = [
        n
        for n in ast.walk(evaluate)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "pixel_metrics"
    ]
    assert len(calls) == 2
    assert ast.dump(calls[0].args[2]) == ast.dump(calls[1].args[2])


def test_verify_uses_only_hashes_no_scientific_execution():
    tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    verify = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "verify")
    calls = {
        n.func.id
        for n in ast.walk(verify)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert calls.isdisjoint({"evaluate", "historical_regression", "load_adapter", "acquire_build"})
    assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(verify))
