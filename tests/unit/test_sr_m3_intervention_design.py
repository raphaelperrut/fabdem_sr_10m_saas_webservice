"""Design-only evidence authentication, physical alpha contract and zero model execution."""

from __future__ import annotations

import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("design_sr_m3_intervention")


@pytest.fixture(scope="module")
def authentication():
    return m.authenticate()


def test_expected_head_and_wrong_head_fail_closed(monkeypatch):
    monkeypatch.setattr(
        m.frozen, "git", lambda *a: m.HEAD if a[0] == "rev-parse" else m.frozen.BRANCH
    )
    m.baseline()
    monkeypatch.setattr(m.frozen, "git", lambda *a: "incorrect")
    with pytest.raises(RuntimeError, match="BASELINE_HEAD_MISMATCH"):
        m.baseline()


def test_actual_diagnosis_and_exact_unchanged_checkpoint_authentication(authentication):
    assert authentication["DIAGNOSIS_RESULT_SHA256"] == m.DIAGNOSIS_SHA
    assert authentication["checkpoint_receipt"]["sha256"] == m.CHECKPOINT_SHA
    assert authentication["parent_candidate"] == "M3_C2"
    assert (authentication["parent_epoch"], authentication["parent_step"]) == (25, 150)
    assert authentication["MODEL_FORWARDS"] == authentication["TRAINING_STEPS"] == 0
    assert authentication["scientific_pixel_reads"] == 0


@pytest.mark.parametrize(
    ("constant", "message"),
    [
        ("DIAGNOSIS_SHA", "DIAGNOSIS_RESULT_SHA256_MISMATCH"),
        ("CHECKPOINT_SHA", "CHECKPOINT_MISMATCH"),
    ],
)
def test_anchor_mismatch_rejected(monkeypatch, constant, message):
    monkeypatch.setattr(m, constant, "incorrect")
    with pytest.raises(RuntimeError, match=message):
        m.authenticate()


def test_predecessor_guard_restored_on_authentication_failure(monkeypatch):
    original = m.diagnosis.baseline
    monkeypatch.setattr(
        m.diagnosis, "verify", lambda: (_ for _ in ()).throw(RuntimeError("auth failure"))
    )
    with pytest.raises(RuntimeError, match="auth failure"):
        m.authenticate()
    assert m.diagnosis.baseline is original


def test_confirmation_must_remain_consumed_and_original_rejection_valid(monkeypatch):
    original_read = m.read

    def read(path):
        value = original_read(path)
        if Path(path) == m.diagnosis.confirm.OUT / "decision.json":
            value["SCIENTIFIC_CONFIRM_EVALUATIONS"] = 0
        return value

    monkeypatch.setattr(m, "read", read)
    with pytest.raises(RuntimeError, match="CONSUMED_CONFIRM_STATE_MISMATCH"):
        m.authenticate()


def test_fixed_physical_composition_once_without_scaling_base_or_network_output():
    contract = m.composition_contract()
    operations = contract["ordered_operations"]
    assert contract["ALPHA"] == 0.25
    assert [node["id"] for node in operations] == ["denormalize", "shrink_once", "compose"]
    assert operations[1]["application_count"] == 1
    assert operations[1]["input_units"] == "metres"
    assert contract["B10_coefficient"] == 1.0
    assert contract["normalized_network_output_unchanged"]
    # Algebraic synthetic reference only: no production/model wrapper exists in this stage.
    b10_m, target_scale_m, output_normalized = 100.0, 50.0, 0.2
    p_c2_m = target_scale_m * output_normalized
    sr_m = b10_m + contract["ALPHA"] * p_c2_m
    assert sr_m == 102.5
    assert sr_m != contract["ALPHA"] * (b10_m + p_c2_m)
    assert sr_m != b10_m + contract["ALPHA"] ** 2 * p_c2_m
    assert not contract["runtime_implementation_this_stage"]


def test_variant_is_exploratory_and_not_independently_validated(authentication):
    contract = m.make_contract(authentication)
    status = contract["evidence_status"]
    assert contract["SELECTED_INTERVENTION"] == "M3_C2_S025"
    assert status["ALPHA_SELECTED_FROM_EXPLORATORY_EVIDENCE"]
    assert status["PREVIOUS_CONFIRM_CONSUMED"]
    assert status["ORIGINAL_C2_CONFIRM_REJECTION_REMAINS_VALID"]
    assert not status["SHRINKAGE_CANDIDATE_INDEPENDENTLY_VALIDATED"]
    assert status["INDEPENDENT_VALIDATION"] == "PENDING"
    assert not status["ALPHA_FURTHER_OPTIMIZATION_ALLOWED"]
    assert not contract["future_implementation"]["new_checkpoint_weights"]
    assert all(
        value == 0
        for key, value in contract["this_stage"].items()
        if key not in ("PRODUCTION_CHANGE", "INTERVENTION_IMPLEMENTED")
    )


def test_exactly_one_future_geosampa_attempt_no_training_g03_requirement(authentication):
    contract = m.make_contract(authentication)
    block = contract["independent_block_protocol"]
    assert block["max_block_acquisition_attempts"] == 1
    assert block["max_independent_confirmation_assessments"] == 1
    assert block["block_id"] is None
    assert block["new_block_grid"]["shape"] == [640, 640]
    assert block["minimum_edge_distance_from_exposed_domains_m"] == 2240
    assert not block["source_family_search_allowed"]
    assert not block["G03_REQUIRED"]
    assert not block["block_replacement_after_failure"]
    assert "UNAVAILABLE_NOT_CONFIRMED" in block["unavailability_action"]
    assert "INITIAL compute halo" in block["source_support_independence"]


def test_applicable_gates_are_exact_frozen_r0_values(authentication):
    contract = m.make_contract(authentication)
    r0 = m.read(m.frozen.R0 / "m3_selection_contract.json")
    for gate, definition in contract["acceptance"]["per_block_frozen_gates"].items():
        assert definition == r0["dev_gates"][gate]
    assert contract["acceptance"]["MAE"] == "candidate < B0"
    assert contract["acceptance"]["RMSE"] == "candidate <= B0"
    assert contract["acceptance"]["no_adjustment_after_confirmation"]
    assert contract["validation_sequence"][0].startswith("Authenticate C2")
    assert len(contract["validation_sequence"]) == 5


def test_design_source_has_no_model_or_scientific_execution_calls():
    tree = ast.parse(Path(m.__file__).read_text())
    attributes = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert not attributes.intersection(
        {
            "load_model",
            "make_model",
            "infer",
            "read_region",
            "load",
            "backward",
            "step",
            "train",
            "select_block",
            "acquire",
        }
    )


def test_existing_design_is_never_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m, "authenticate", lambda: pytest.fail("overwrote design"))
    with pytest.raises(RuntimeError, match="DESIGN_OUTPUT_EXISTS_USE_VERIFY"):
        m.run()


def test_default_design_and_verify_work_without_scientific_runtimes(tmp_path):
    program = """
import sys,importlib.abc
from pathlib import Path
class NoScience(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.split('.')[0] in {'torch','numpy','scipy','rasterio','pyproj','shapely'}:
   raise AssertionError('Scientific runtime imported: '+fullname)
sys.meta_path.insert(0,NoScience())
sys.path.insert(0,str(Path.cwd()/'scripts'))
import design_sr_m3_intervention as stage
stage.OUT=Path(sys.argv[1])/'design'
stage.run()
paths={p for p in stage.OUT.rglob('*') if p.is_file()}
before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in paths}
stage.verify()
assert before=={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in paths}
decision=stage.read(stage.OUT/'decision.json')
assert decision['MODEL_FORWARDS']==decision['TRAINING_STEPS']==0
assert not decision['PRODUCTION_CHANGE']
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", program, str(tmp_path)],
        cwd=m.ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert '"verify": "PASS"' in result.stdout


def test_hash_tampering_is_detected_without_recompute(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "OUT", tmp_path)
    monkeypatch.setattr(m, "baseline", lambda: None)
    decision = {
        "M3_INTERVENTION_DESIGN_STATUS": "PASS_DESIGN_ONLY",
        "DIAGNOSIS_RESULT_SHA256": m.DIAGNOSIS_SHA,
        "FROZEN_C2_CHECKPOINT_SHA256": m.CHECKPOINT_SHA,
        "SELECTED_INTERVENTION": m.CANDIDATE,
        "ALPHA": 0.25,
        "INDEPENDENT_VALIDATION": "PENDING",
        "TRAINING_STEPS": 0,
        "MODEL_FORWARDS": 0,
        "SCIENTIFIC_PIXEL_READS": 0,
        "ACQUISITION_ATTEMPTS": 0,
        "PEC_REFERENCE_READS": 0,
        "I15_NEW_SCIENTIFIC_READS": 0,
        "PRODUCTION_CHANGE": False,
        "INTERVENTION_IMPLEMENTED": False,
    }
    m.save("m3_intervention_contract.json", m.composition_contract())
    m.seal(decision, {})
    monkeypatch.setattr(m, "make_contract", lambda *a: pytest.fail("verify rebuilt design"))
    m.verify()
    (tmp_path / "m3_intervention_contract.json").write_text("tampered")
    with pytest.raises(RuntimeError, match="ARTIFACT_DRIFT"):
        m.verify()
