"""Static and synthetic controls for the I16A-R0 frozen design."""

from __future__ import annotations

import importlib
import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
design = importlib.import_module("design_sr_tile_context_remediation")


@pytest.mark.parametrize(
    "bad_key", [None, "branch", "HEAD", "origin", "parent", "worktree", "index"]
)
def test_head_and_clean_tracked_state(monkeypatch, bad_key):
    values = {
        ("branch", "--show-current"): ("branch", design.BRANCH),
        ("rev-parse", "HEAD"): ("HEAD", design.HEAD),
        ("rev-parse", f"refs/remotes/origin/{design.BRANCH}"): ("origin", design.HEAD),
        ("rev-parse", "HEAD^"): ("parent", design.PARENT),
        ("diff", "HEAD", "--name-only"): ("worktree", ""),
        ("diff", "--cached", "--name-only"): ("index", ""),
    }

    def git(*args):
        key, value = values[args]
        return "wrong" if key == bad_key else value

    monkeypatch.setattr(design, "git", git)
    if bad_key is None:
        design.authenticate_head()
    else:
        with pytest.raises(ValueError, match="WRONG|MUTATION"):
            design.authenticate_head()


@pytest.fixture
def historical(monkeypatch):
    audit = {"epoch": 49, "global_step": 3724, "parameters_sha256": "weights"}
    real = {
        "decision": {
            "I16A_STATUS": "FAIL",
            "BASELINE_HEAD": design.I16A_PARENT,
            "TRANSFER_STATUS": "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID",
            "M2_CHECKPOINT_SHA256": design.M2_SHA,
            "COMPLETED_ROI_COUNT": 9,
            "NONFINITE_VALID_OUTPUT_COUNT": 0,
            "NODATA_MISMATCH_PIXELS": 0,
            "DETERMINISM_STATUS": "PASS",
            "REFERENCE_VALUES_BLINDED": True,
            "PRODUCTION_CHANGE": False,
        },
        "model_audit_before": {"M2": audit},
        "preregistration": {
            "ROI_names": list(design.ROI_NAMES),
            "tile_core": 128,
            "halo": 16,
            "merge": "COSINE_FEATHER",
            "raw_contribution_rejection_m": 50,
            "M1_M2_target_scale_m": 3.276184347757525,
        },
    }
    for index, name in enumerate(design.ROI_NAMES):
        count = 757 if index == 1 else 0
        real[name] = {
            "seams": {"M2": {"status": "FAIL"}},
            "hydrology": {
                "M2": {
                    "status": "FAIL" if index else "PASS",
                    "new_robust_pits": count,
                    "robust_downslope_loss": count,
                }
            },
        }
    diagnosis = {
        "decision": {
            **design.HYPOTHESES,
            "I16A_DIAG_STATUS": "PASS",
            "I16A_STATUS": "FAIL",
            "PRIMARY_FAILURE_MECHANISM": "TILE_CONTEXT",
            "SECONDARY_FAILURE_MECHANISM": design.SECONDARY,
            "REFERENCE_VALUES_BLINDED": True,
            "REFERENCE_USED": False,
            "PRODUCTION_CHANGE": False,
            "evidence": {
                "dose_pooled": [
                    {
                        "alpha": 1,
                        "TOTAL": {"new_pits": 757, "downloss": 757},
                        "INTERIOR": {"new_pits": 148, "downloss": 148},
                    }
                ]
            },
        },
        "execution": {"model": audit},
        "authentication": {"refs": {"HEAD": design.PARENT}},
        "preregistration": {"ROI_names": list(design.ROI_NAMES)},
    }
    monkeypatch.setattr(design, "authenticate_head", lambda: None)
    monkeypatch.setattr(
        design, "sealed_metadata", lambda root, _: real if root == design.I16A else diagnosis
    )
    monkeypatch.setattr(design, "sha", lambda p: design.M2_SHA if p == design.CHECKPOINT else "")
    return real, diagnosis


def test_authenticate_frozen_baseline(historical):
    result = design.authenticate_baseline()
    assert result["I16A_STATUS"] == "FAIL"
    assert result["I16A_DIAG_STATUS"] == "PASS"
    assert (
        result["H2_TILE_CONTEXT_FAILURE"] == result["H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY_FAILURE"]
    )
    assert result["H2_TILE_CONTEXT_FAILURE"] == "SUPPORTED"
    assert [
        result[key]
        for key in (
            "BASELINE_NEW_PITS",
            "BASELINE_DOWNSLOPE_LOSSES",
            "BASELINE_INTERIOR_PITS",
            "BASELINE_INTERIOR_DOWNSLOPE",
        )
    ] == [
        757,
        757,
        148,
        148,
    ]


@pytest.mark.parametrize(
    ("source", "field", "error"),
    [
        (0, "I16A_STATUS", "I16A_BASELINE"),
        (1, "I16A_DIAG_STATUS", "DIAG_BASELINE"),
        (1, "H2_TILE_CONTEXT_FAILURE", "DIAG_BASELINE"),
        (1, "H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY_FAILURE", "DIAG_BASELINE"),
    ],
)
def test_baseline_rejects_changed_scientific_claim(historical, source, field, error):
    historical[source]["decision"][field] = "WRONG"
    with pytest.raises(ValueError, match=error):
        design.authenticate_baseline()


def test_checkpoint_sha_is_authenticated(historical, monkeypatch):
    monkeypatch.setattr(design, "sha", lambda _: "wrong")
    with pytest.raises(ValueError, match="M2_CHECKPOINT_SHA"):
        design.authenticate_baseline()


def test_seal_only_allows_pinned_metadata_and_rejects_changed_bytes(tmp_path, monkeypatch):
    decision = tmp_path / "decision.json"
    design.write(decision, {"I16A_STATUS": "FAIL"})
    seal = tmp_path / "final_seal.json"
    design.write(
        seal,
        {
            "files": [
                {
                    "path": str(decision),
                    "bytes": decision.stat().st_size,
                    "sha256": design.sha(decision),
                }
            ]
        },
    )
    monkeypatch.setattr(design, "SEALS", {tmp_path: design.sha(seal)})
    assert design.sealed_metadata(tmp_path, ("decision",))["decision"]["I16A_STATUS"] == "FAIL"
    for name in ("S02-I15/targets", "references/MDT_RS", "foo_predictions"):
        with pytest.raises(ValueError, match="FORBIDDEN_HISTORICAL_READ"):
            design.sealed_metadata(tmp_path, (name,))
    decision.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="HISTORICAL_METADATA_CHANGED"):
        design.sealed_metadata(tmp_path, ("decision",))


def test_exact_geometries_and_relative_cost():
    expected = [
        ("C0_CURRENT", 160, 128, 16, 32, "1"),
        ("A1_CORE96", 160, 96, 32, 64, "16/9"),
        ("A2_CORE64", 160, 64, 48, 96, "4"),
        ("B1_SUPPORT192", 192, 128, 32, 64, "36/25"),
        ("B2_SUPPORT256", 256, 128, 64, 128, "64/25"),
    ]
    keys = ("id", "support", "core", "context_margin", "support_overlap", "exact_relative_cost")
    records = [c.record(True) for c in design.GEOMETRIES]
    assert [tuple(r[key] for key in keys) for r in records] == expected
    assert all(r["stride"] == r["core"] for r in records)


def test_static_architecture_spatial_mapping():
    arch = design.architecture()
    assert set(arch["nominal_shapes"]) == {"160", "192", "256"}
    assert not arch["requires_divisible_input_shape"]
    for n, deepest in [(160, 5), (192, 6), (256, 8)]:
        assert arch["nominal_shapes"][str(n)] == {
            "input": [1, 7, n, n],
            "deepest": [deepest, deepest],
            "output": [1, 1, n, n],
        }


def test_synthetic_tiling_uses_frozen_normalized_blend_and_no_exterior_padding():
    controls = design.synthetics()
    assert set(controls) == {c.name for c in design.GEOMETRIES}
    for g in design.GEOMETRIES:
        row = controls[g.name]
        assert row["grid"] == [429, 451]
        assert row["first_support"] == (0, g.core + g.margin, 0, g.core + g.margin)
        assert row["last_support"][1::2] == (429, 451)
        assert row["one_core_per_pixel"]
        assert row["same_nodata"]
        assert row["same_pixel_centers"]
        assert row["normalized_reconstruction_max_abs_m"] <= 1e-12


def metric(pairs=((0.1, 0.05),)):
    return {
        **design.TECHNICAL,
        **design.HYDRO,
        "gate_f_by_roi": dict.fromkeys(design.ROI_NAMES, "PASS"),
        "matched_supported_seam_scores": dict.fromkeys(design.ROI_NAMES, pairs),
    }


@pytest.fixture
def results():
    return {c.name: {} for c in design.GEOMETRIES}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("NONFINITE_VALID_OUTPUT_COUNT", 1),
        ("NODATA_MISMATCH_PIXELS", 1),
        ("DETERMINISM_STATUS", "FAIL"),
        ("MODEL_CHECKPOINT_SHA", "other"),
        ("PRODUCTION_CHANGE", True),
        ("REFERENCES_BLINDED", False),
        ("TOTAL_NEW_ROBUST_PITS", 758),
        ("TOTAL_ROBUST_DOWNSLOPE_LOSSES", 758),
        ("INTERIOR_NEW_ROBUST_PITS", 149),
        ("INTERIOR_ROBUST_DOWNSLOPE_LOSSES", 149),
    ],
)
def test_technical_and_hydro_fail_closed(field, value):
    assert design.eligible(metric())
    assert not design.eligible({**metric(), field: value})
    assert not design.eligible(metric(), feasible=False)


def test_eight_of_nine_loses_and_none_means_redesign(results):
    a, b = "A1_CORE96", "B1_SUPPORT192"
    results[a] = metric(((0.0, 0.0),))
    results[a]["gate_f_by_roi"][design.ROI_NAMES[0]] = "FAIL"
    assert not design.eligible(results[a])
    results[b] = metric()
    assert design.select(results, results)["candidate"] == b
    results[b]["TOTAL_NEW_ROBUST_PITS"] = 758
    decision = design.select(results, results)
    assert decision["decision"] == "NO_ACCEPTABLE_CANDIDATE"
    assert decision["next_stage"] == "S02_I16A_TILE_CONTEXT_REMEDIATION_REDESIGN"


def test_selector_refuses_sixth_or_diagnostic_candidate(results):
    for candidate in ("SUPPORT224", "MONOLITHIC", "PHASE_SHIFT", "ALPHA_0.25"):
        with pytest.raises(ValueError, match="WRONG_CANDIDATE_SET"):
            design.select({**results, candidate: metric()}, results)


def test_lexicographic_priority_at_every_step(results, monkeypatch):
    a, b = "A1_CORE96", "B2_SUPPORT256"

    def winner():
        return design.select(results, results)["candidate"]

    results[a] = metric(((0.03, 0.0), (0.02, 0.0)))
    results[b] = metric(((0.04, 0.1), (0.02, 0.1)))
    results[b]["TOTAL_NEW_ROBUST_PITS"] = 0
    assert winner() == a  # Smaller macro maximum despite worse later metrics.
    results[b] = metric(((0.03, 0.1), (0.02, 0.1)))
    results[a]["TOTAL_NEW_ROBUST_PITS"] = 0
    assert winner() == b  # Smaller signed seam increase despite worse hydro.
    results[b] = metric(((0.03, 0.0), (0.02, 0.0)))
    results[b]["INTERIOR_NEW_ROBUST_PITS"] = 0
    assert winner() == a
    results[a]["TOTAL_NEW_ROBUST_PITS"] = 757
    assert winner() == b
    results[b]["INTERIOR_NEW_ROBUST_PITS"] = 148
    assert winner() == a  # Lower exact compute cost.
    monkeypatch.setattr(design.Geometry, "cost", property(lambda _: Fraction(1)))
    assert winner() == a  # Smaller geometric delta.


def test_rank_uses_equal_roi_weight_and_needs_supported_pairs():
    pairs = dict.fromkeys(design.ROI_NAMES, [(0.0, 0.0)])
    pairs[design.ROI_NAMES[0]] = [(9.0, 0.0)] * 10
    assert design.seam_rank(pairs) == (1.0, 1.0)
    pairs[design.ROI_NAMES[0]] = []
    with pytest.raises(ValueError, match="RANK_REQUIRES_SUPPORTED_PAIRS"):
        design.seam_rank(pairs)


def test_contract_and_verify_are_read_only_after_build(tmp_path, monkeypatch):
    synthetic = {c.name: {"status": "PASS"} for c in design.GEOMETRIES}
    arch = {"nominal_shapes": {"160": {}, "192": {}, "256": {}}}
    out = tmp_path / "run01"
    report = tmp_path / "report.md"
    monkeypatch.setattr(design, "OUT", out)
    monkeypatch.setattr(design, "REPORT", report)
    monkeypatch.setattr(design, "authenticate_baseline", lambda: {})
    monkeypatch.setattr(design, "architecture", lambda: arch)
    monkeypatch.setattr(design, "synthetics", lambda: synthetic)
    design.build()
    contract = design.read(out / design.CONTRACT)
    report.write_text(design.sha(out / design.CONTRACT), encoding="utf-8")
    assert contract["GATE_F_REQUIRED_PASS_ROIS"] == 9
    assert contract["geometry"]["input_padding"].startswith("NONE")
    assert contract["invariants"]["merge"] == "COSINE_FEATHER"
    assert contract["invariants"]["absolute_rejection_threshold_m"] == 50
    assert contract["invariants"]["TARGET_SCALE_M"] == 3.276184347757525
    assert contract["M2_CHECKPOINT_SHA256"] == design.M2_SHA
    for key in ("REAL_MODEL_FORWARDS", "I15_NEW_FORWARDS", "OPTIMIZER_STEPS"):
        assert contract[key] == 0
    for key in ("REFERENCE_USED", "PRODUCTION_CHANGE", "I15_DATA_ACCESS", "TRAINING_EXECUTED"):
        assert contract[key] is False
    assert contract["REFERENCE_VALUES_BLINDED"] is True
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    monkeypatch.setattr(design, "synthetics", lambda: pytest.fail("verify ran synthetic controls"))
    monkeypatch.setattr(design, "write", lambda *_: pytest.fail("verify wrote a file"))
    design.verify()
    assert before == {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    with pytest.raises(ValueError, match="REFUSE_EXISTING_R0_RUN"):
        design.build()
    (out / design.CONTRACT).write_bytes(b"{}")
    with pytest.raises(ValueError, match="CONTRACT_CHANGED"):
        design.verify()
