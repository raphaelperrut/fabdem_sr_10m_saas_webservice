"""Read-only provenance and synthetic merge checks for the R2 preregistration."""

from __future__ import annotations

import hashlib
import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
design = importlib.import_module("design_sr_merge_gridlock_remediation")


@pytest.fixture(scope="module")
def contract():
    return design.read(design.CONTRACT)


@pytest.fixture(scope="module")
def breakdown():
    return design.read(design.OUT / "gate_f_decomposition.json")


@pytest.fixture(scope="module")
def synthetic():
    return design.audit_merge()


def test_exact_historical_authentication():
    baseline, _, summaries, _ = design.authenticate()
    assert baseline["BASELINE_HEAD"] == "52a63cc2ad51266a1054a08b4cbaa64b110a1282"
    assert baseline["BASELINE_ORIGIN_TRACKING_HEAD"] == baseline["BASELINE_HEAD"]
    assert baseline["I16A_STATUS"] == "FAIL"
    assert baseline["I16A_DIAG_STATUS"] == "PASS"
    assert baseline["I16A_R0_STATUS"] == "PASS_DESIGN_ONLY"
    assert baseline["I16A_R1_STATUS"] == "PASS"
    assert baseline["TILE_CONTEXT_REMEDIATION_DECISION"] == "NO_ACCEPTABLE_CANDIDATE"
    assert baseline["H2_TILE_CONTEXT_FAILURE"] == "SUPPORTED"
    assert baseline["H2_REMEDIATION_RESPONSE"] == "NOT_SUPPORTED"
    assert baseline["H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY"] == "SUPPORTED"
    assert baseline["R1_RESULT_SHA256"] == (
        "f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa"
    )
    assert baseline["R0_CONTRACT_SHA256"] == (
        "147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb"
    )
    assert baseline["M2_CHECKPOINT_SHA256"] == (
        "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
    )
    assert (baseline["M2_EPOCH"], baseline["M2_GLOBAL_STEP"]) == (49, 3724)
    expected = {
        "C0_CURRENT": (757, 757, 148, 148),
        "A1_CORE96": (741, 741, 147, 147),
        "A2_CORE64": (724, 724, 137, 137),
        "B1_SUPPORT192": (756, 756, 143, 143),
        "B2_SUPPORT256": (771, 771, 136, 136),
    }
    for name, row in summaries.items():
        assert (row["GATE_F_PASS_ROI_COUNT"], row["GATE_F_FAIL_ROI_COUNT"]) == (0, 9)
        assert tuple(row[key] for key in design.r0.HYDRO) == expected[name]
        assert row["HYDRO_GUARDRAIL_ALL_FOUR_PASS"] == (name != "B2_SUPPORT256")
        assert row["CANDIDATE_ELIGIBLE"] is False


def test_frozen_decomposition_retains_unavailable_endpoints(breakdown):
    assert len(breakdown["rows"]) == 45
    for macro in breakdown["macro"].values():
        assert macro["BOUNDARY_FAIL_ROIS"] == macro["GATE_F_FAIL_ROIS"] == 9
        assert macro["PERIODICITY_FAIL_ROIS"] == macro["BOTH_FAIL_ROIS"] == 7
        assert macro["PERIODICITY_PASS_ROIS"] == macro["PERIODICITY_NOT_ASSESSABLE_ROIS"] == 1
    for row in breakdown["rows"]:
        assert len(row["periodicity_modes"]) == len(row["gridlock"]) == 8
        assert row["BOUNDARY_GATE_STATUS"] == row["GATE_F_STATUS"] == "FAIL"
        if row["ROI"] == "multichunk_control":
            assert row["GATE_F_FAILURE_CLASS"] == "NOT_ASSESSABLE"
        elif row["ROI"] == "ocean_core":
            assert row["GATE_F_FAILURE_CLASS"] == "BOUNDARY_ONLY"
        else:
            assert row["GATE_F_FAILURE_CLASS"] == "BOUNDARY_AND_PERIODICITY"
    assert breakdown["historical_monolithic_prior"]["relative_reduction"] == pytest.approx(
        0.46699, abs=1e-5
    )


def test_normalized_cosine_weights_and_shared_fields(synthetic):
    assert synthetic["CURRENT_MERGE_IS_EXACT_POU"] is False
    assert synthetic["MERGE_IMPLEMENTATION_DEFECT"] == "NOT_SUPPORTED"
    assert synthetic["max_abs_effective_difference_vs_exact_cosine"] > 0.19
    shapes = synthetic["shapes_yx"]
    assert set(shapes["47x65"]["weights"]["current"]["by_footprint_count"]) == {"1"}
    for shape in ("72x256", "256x72"):
        assert set(shapes[shape]["weights"]["current"]["by_footprint_count"]) == {"1", "2"}
    for shape in ("384x384", "259x273", "129x131"):
        assert set(shapes[shape]["weights"]["current"]["by_footprint_count"]) == {"1", "2", "4"}
    for row in shapes.values():
        assert row["center_valid_coverage"] == "PASS"
        for kind, weights in row["weights"].items():
            assert weights["post"]["MAX_ABS_WEIGHT_SUM_MINUS_ONE"] <= design.TOL
            if kind != "current":
                assert weights["pre"]["MAX_ABS_WEIGHT_SUM_MINUS_ONE"] <= design.TOL
            errors = row["errors"][kind]
            for name in ("K=0", "K=1", "K=-3.25", "plane"):
                assert errors[name]["max_abs_error"] <= design.TOL
            for axis in ("x", "y"):
                for period in (16, 32, 128, 160):
                    assert abs(errors[f"{axis}/{period}"]["gain"] - 1) <= design.TOL
    assert shapes["384x384"]["weights"]["current"]["pre"]["WEIGHT_SUM_MAX"] == 4
    assert synthetic["guarded_control"]["no_positive_accepted_weight_pixels"] > 0
    mismatch = synthetic["disagreeing_control"]
    assert mismatch["boundary_abs_first_difference"] == 0
    assert mismatch["interior_abs_error_mean"] == 2
    assert mismatch["smaller_disagreement_shared_step"] == {
        "raw_absolute_disagreement": 1,
        "boundary_abs_first_difference": 1,
    }


def test_full_center_crop_and_exact_linear_complement():
    full = next(w for w in design.windows((384, 384)) if w.index == 4)
    assert (full.input_height, full.input_width) == (160, 160)
    assert (full.core_row_offset, full.core_col_offset) == (16, 16)
    assert (full.core_height, full.core_width) == (128, 128)
    assert np.empty((160, 160))[16:144, 16:144].shape == (128, 128)
    for kind in ("linear", "exact_cosine"):
        fall, rise = design.pair_weights(kind)
        assert (fall > 0).all()
        assert (rise > 0).all()
        np.testing.assert_array_equal(fall + rise, np.ones(32))
        assert (np.diff(rise) > 0).all()
    np.testing.assert_array_equal(design.pair_weights("linear")[1], np.arange(1, 64, 2) / 64)


def test_exact_candidate_freeze_and_design_isolation(contract):
    assert contract["ACTIVE_CANDIDATES"] == [
        "R2_C0_CURRENT",
        "R2_M1_CENTER_VALID",
        "R2_M2_LINEAR_POU",
        "R2_M3_EXACT_COSINE_POU",
        "R2_P4_FOUR_PHASE_AVERAGE",
    ]
    assert contract["R2_R0_STATUS"] == "PASS_DESIGN_ONLY"
    assert contract["R2_REMEDIATION_DECISION"] == "NOT_RUN_DESIGN_ONLY"
    assert contract["MONOLITHIC_ORACLE_ROIS"] == ["flat_land", "steep_rough"]
    assert contract["oracle"]["selection_pool"] is False
    assert contract["GATE_F_REQUIRED_PASS_ROIS"] == 9
    assert list(contract["SELECTION_RULE"]) == design.SELECTION
    assert sorted(contract["HYDRO_GUARDRAIL"].values()) == [148, 148, 757, 757]
    for key in (
        "REAL_MODEL_FORWARDS",
        "OPTIMIZER_STEPS",
        "I15_NEW_FORWARDS",
        "PEC_REFERENCE_READS",
    ):
        assert contract[key] == 0
    assert contract["PRODUCTION_CHANGE"] is contract["REFERENCE_USED"] is False
    assert contract["REFERENCE_VALUES_BLINDED"] is True
    for candidate in contract["candidates"]:
        assert candidate["geometry"] == {"support": 160, "core": 128, "stride": 128, "margin": 16}
        phase = candidate["family"] == "P"
        assert candidate["new_forwards"] is phase
        assert candidate["phases_xy"] == (contract["P4_PHASES"] if phase else [[0, 0]])
        if "weights" in candidate:
            definition = candidate["weights"]
            pairs = np.array(definition["pairs_falling_rising"], dtype="<f8")
            assert (
                hashlib.sha256(pairs.tobytes()).hexdigest()
                == (definition["pairs_sha256_float64_le_row_major"])
            )
    assert "R2_M3_EXACT_COSINE_POU" not in [c["id"] for c in design.candidate_design(True)]


def test_p4_phase_controls_and_signature_classifier(contract, synthetic):
    assert contract["P4_PHASES"] == [[0, 0], [64, 0], [0, 64], [64, 64]]
    assert len({(x % 128, y % 128) for x, y in contract["P4_PHASES"]}) == 4
    results = synthetic["phase_synthetics"]
    for period, expected in ((16, 1), (32, 1), (128, 0), (160, 0.30901699437494745)):
        row = results[str(period)]
        assert row["measured_grid_locked_gain"] == pytest.approx(expected, abs=design.TOL)
        assert row["phase_independent_max_error"] == 0
    coefficients = np.full(10, 0.5 + 0.2j)
    assert design.phase_control_label(coefficients, -coefficients, 128)["classification"] == (
        "LOCKED_TO_TILE_GRID"
    )
    assert design.phase_control_label(coefficients, coefficients, 128)["classification"] == (
        "NOT_LOCKED_TO_TILE_GRID"
    )
    assert (
        design.phase_control_label(coefficients, coefficients, 32)["classification"] == "AMBIGUOUS"
    )


def test_verify_is_read_only_and_uses_no_scientific_readers(contract, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Verification tried to compute science or rewrite an artifact")

    monkeypatch.setattr(design, "diagnose", unexpected)
    monkeypatch.setattr(design, "audit_merge", unexpected)
    monkeypatch.setattr(design.r0, "write", unexpected)
    monkeypatch.setattr(design.rasterio, "open", unexpected)
    monkeypatch.setattr(design.np, "load", unexpected)
    paths = [
        *design.OUT.iterdir(),
        design.REPORT,
        design.r0.CHECKPOINT,
        *map(Path, contract["provenance"]["sealed_evidence_sha256"]),
    ]
    before = {path: path.stat().st_mtime_ns for path in paths}
    assert design.verify()["VERIFY_STATUS"] == "PASS"
    assert {path: path.stat().st_mtime_ns for path in paths} == before


def test_verify_rejects_changed_contract(tmp_path, monkeypatch):
    changed = tmp_path / design.CONTRACT.name
    changed.write_bytes(design.CONTRACT.read_bytes() + b" ")
    monkeypatch.setattr(design, "CONTRACT", changed)
    with pytest.raises(ValueError, match="SHA_MISMATCH"):
        design.verify()
