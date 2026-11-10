"""Tests for the frozen R2 evaluator. All test fields and forward controls are synthetic."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
evaluation = importlib.import_module("evaluate_sr_merge_gridlock_remediation")
design = evaluation.design


@pytest.fixture(scope="module")
def authenticated():
    return evaluation.authenticate()


@pytest.fixture(scope="module")
def contract(authenticated):
    return authenticated[0]


def test_historical_authentication_and_isolation(authenticated):
    contract, sources, audit = authenticated
    assert evaluation.HEAD == "1e741f41d8302d16651c917393c16c9e2bc68d72"
    assert evaluation.r0.git("rev-parse", "HEAD") == evaluation.HEAD
    assert evaluation.r0.git("rev-parse", f"origin/{design.r0.BRANCH}") == evaluation.HEAD
    assert design.sha(design.CONTRACT) == (
        "4cdf3b9f16001f68df4af43b4caa6a9c8f7e1b4dba85b6b5312d0b6129542491"
    )
    assert contract["R1_RESULT_SHA256"] == (
        "f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa"
    )
    assert contract["M2_CHECKPOINT_SHA256"] == (
        "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
    )
    assert (audit["epoch"], audit["global_step"]) == (49, 3724)
    assert contract["ACTIVE_CANDIDATES"] == [
        "R2_C0_CURRENT",
        "R2_M1_CENTER_VALID",
        "R2_M2_LINEAR_POU",
        "R2_M3_EXACT_COSINE_POU",
        "R2_P4_FOUR_PHASE_AVERAGE",
    ]
    assert contract["MONOLITHIC_ORACLE_ROIS"] == ["flat_land", "steep_rough"]
    assert contract["oracle"]["selection_pool"] is False
    for item in sources:
        path = item["path"].lower()
        assert not any(token in path for token in ("s02-i15", "pec", "m1_raw", "m1_residual"))
    assert evaluation.ISOLATION["OPTIMIZER_STEPS"] == 0
    assert evaluation.ISOLATION["I15_NEW_FORWARDS"] == 0
    assert evaluation.ISOLATION["PEC_REFERENCE_READS"] == 0
    assert evaluation.ISOLATION["REFERENCE_VALUES_BLINDED"] is True
    assert evaluation.ISOLATION["REFERENCE_USED"] is False
    assert evaluation.ISOLATION["PRODUCTION_CHANGE"] is False


@pytest.mark.parametrize("field", ["plane", "constant"])
@pytest.mark.parametrize("shape", [(384, 384), (129, 131), (23, 49)])
@pytest.mark.parametrize("index", [1, 2, 3])
def test_same_tiles_merge_with_complete_partial_coverage(contract, index, shape, field):
    candidate = contract["candidates"][index]
    windows = evaluation.phase_windows(shape, (0, 0))
    y, x = np.indices(shape)
    full = x / 16 - y / 32 + 0.5 if field == "plane" else np.full(shape, -3.25)
    tiles = [(tile, full[design.region(tile)]) for tile in windows]
    result, metrics = evaluation.merge_only(candidate, reversed(tiles), shape)
    np.testing.assert_allclose(result, full, atol=design.TOL, rtol=0)
    assert metrics["rejected"] == metrics["abstained"] == 0
    if index > 1:
        assert metrics["nominal_max_abs_sum_minus_one"] <= design.TOL
    if shape == (384, 384):
        center = windows[4]
        assert (center.core_row_offset, center.core_col_offset) == (16, 16)
        assert (center.core_height, center.core_width) == (128, 128)
        assert tiles[4][1][16:144, 16:144].shape == (128, 128)


def test_frozen_pou_weight_authentication_and_distinct_cosine(contract):
    from copy import deepcopy

    linear, exact = contract["candidates"][2:4]
    for spec in (linear, exact):
        pair = evaluation.frozen_pairs(spec)
        np.testing.assert_array_equal(pair.sum(axis=1), np.ones(32))
        changed = deepcopy(spec)
        changed["weights"]["pairs_falling_rising"].reverse()
        with pytest.raises(ValueError, match="POU_WEIGHT_SHA"):
            evaluation.frozen_pairs(changed)
    np.testing.assert_array_equal(evaluation.frozen_pairs(linear)[:, 1], np.arange(1, 64, 2) / 64)
    current = design.read(design.OUT / "synthetic_merge_audit.json")
    assert not np.allclose(
        current["full_overlap_left_effective"], evaluation.frozen_pairs(exact)[:, 0]
    )


def test_reject_abstain_without_clipping(contract):
    for spec in contract["candidates"][1:4]:
        shape = (30, 100)
        tile = evaluation.phase_windows(shape, (0, 0))[0]
        field = np.full(shape, 51.0)
        field[0, :3] = [50, -50, np.nan]
        result, metrics = evaluation.merge_only(spec, [(tile, field)], shape)
        np.testing.assert_array_equal(result[0, :4], [50, -50, 0, 0])
        assert metrics["rejected"] == metrics["abstained"] == field.size - 2


def test_p4_has_exact_phases_and_equal_weights():
    assert evaluation.PHASES == {"P0": (0, 0), "PX": (64, 0), "PY": (0, 64), "PXY": (64, 64)}
    for name, (x, y) in evaluation.PHASES.items():
        windows = evaluation.phase_windows((129, 131), (x, y))
        evaluation.covered_cores(windows, (129, 131))
        if name != "P0":
            assert any(64 in (w.core_col_start, w.core_row_start) for w in windows)
    with pytest.raises(ValueError, match="UNREGISTERED_PHASE"):
        evaluation.phase_windows((129, 131), (32, 32))
    mask = np.array([[True, False], [True, True]])
    phases = {key: np.where(mask, i**2, np.nan) for i, key in enumerate(evaluation.PHASES)}
    np.testing.assert_array_equal(
        evaluation.phase_average(phases, mask), np.where(mask, 3.5, np.nan)
    )
    phases["PXY"][0, 0] = np.nan
    with pytest.raises(ValueError, match="PHASE_COMMON_MASK_DRIFT"):
        evaluation.phase_average(phases, mask)


def test_fixed_c0_primary_boundary_and_shifted_diagnostics(monkeypatch):
    base = np.zeros((260, 261))
    seen = []

    def gate(row, residual, legacy, stride, q):
        seen.append((row["ROI"], stride, q))
        return {"status": "FAIL"}

    monkeypatch.setattr(evaluation.r1, "gate_f", gate)
    assert evaluation.primary_gate({"ROI": "flat_land"}, base, base, 0.01)["status"] == "FAIL"
    assert seen == [("flat_land", 128, 0.01)]
    c0 = evaluation.boundary_diagnostics(base, evaluation.PHASES["P0"])["axes"]
    px = evaluation.boundary_diagnostics(base, evaluation.PHASES["PX"])["axes"]
    assert c0["x"]["coordinates_pixels"] == [128, 256]
    assert px["x"]["coordinates_pixels"] == [64, 192]
    assert c0["y"]["coordinates_pixels"] == px["y"]["coordinates_pixels"]


@pytest.fixture
def frozen_support():
    def endpoint(coords, status):
        return {"status": status, "candidate": {"coordinates_pixels": coords}}

    def group(coords, status):
        return {
            **endpoint(coords, status),
            "individual_boundaries": [endpoint([c], status) for c in coords],
        }

    unavailable = "NOT_ASSESSABLE_NO_SUPPORTED_BOUNDARY"
    axes = {
        "x": group([128, 256], "FAIL"),
        "chunk_x": group([512], "PASS"),
        "chunk_y": {"status": unavailable, "candidate": {"n": 0}, "individual_boundaries": []},
    }
    return {"axes": axes, "periodicity": {"modes": {"x": {}, "y": {}}}}


def test_frozen_support_matches_shuffled_json_order(frozen_support):
    import json

    serialized = json.loads(evaluation.r0.encode(frozen_support))
    x = serialized["axes"]["x"]
    x["candidate"]["coordinates_pixels"].reverse()
    x["individual_boundaries"].reverse()
    assert evaluation.support_preserved(serialized, frozen_support)


@pytest.mark.parametrize("mismatch", ["axis", "comparison_type", "coordinate", "support"])
def test_frozen_support_rejects_semantic_mismatch(frozen_support, mismatch):
    from copy import deepcopy

    changed = deepcopy(frozen_support)
    axes = changed["axes"]
    x = axes["x"]
    if mismatch == "axis":
        axes["legacy_tile_x"] = axes.pop("chunk_x")
    elif mismatch == "comparison_type":
        individual = x["individual_boundaries"][0]
        x["candidate"], individual["candidate"] = individual["candidate"], x["candidate"]
    elif mismatch == "coordinate":
        axes["chunk_x"]["individual_boundaries"][0]["candidate"]["coordinates_pixels"] = [640]
    else:
        axes["chunk_x"]["status"] = "NOT_ASSESSABLE_NO_SUPPORTED_BOUNDARY"
    assert not evaluation.support_preserved(changed, frozen_support)


def test_retry_revalidates_preserved_center_without_merging(contract, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("The retry tried to recompute or rewrite CENTER_VALID")

    assert evaluation.retry_source()["sha256"] == evaluation.RUN01_FAILURE_SEAL_SHA
    data = evaluation.preflight(contract)
    monkeypatch.setattr(evaluation, "merge_only", unexpected)
    monkeypatch.setattr(evaluation, "write_products", unexpected)
    for roi, item in data.items():
        result = evaluation.reuse_center(item, contract["GATE_F"]["quantum_m"])
        assert result["support_preserved"]
        assert result["ROI"] == roi
        assert len(result["run01_products"]) == 2
        for product in result["run01_products"]:
            assert Path(product["path"]).is_relative_to(evaluation.RUN01_STORAGE)


def passing(contract):
    return {
        **contract["HYDRO_GUARDRAIL"],
        **dict.fromkeys(contract["SELECTION_RULE"], 0),
        "FULL_GATE_F_PASS_ROIS": 9,
        "TECHNICAL_ELIGIBILITY": True,
        "BOUNDARY_FAIL_ROIS": 0,
        "PERIODICITY_FAIL_ROIS": 0,
        "NONFINITE_VALID_OUTPUT_COUNT": 0,
        "NODATA_MISMATCH_PIXELS": 0,
    }


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("FULL_GATE_F_PASS_ROIS", 8),
        ("BOUNDARY_FAIL_ROIS", 1),
        ("PERIODICITY_FAIL_ROIS", 1),
        ("TOTAL_NEW_ROBUST_PITS", 758),
        ("TOTAL_ROBUST_DOWNSLOPE_LOSSES", 758),
        ("INTERIOR_NEW_ROBUST_PITS", 149),
        ("INTERIOR_ROBUST_DOWNSLOPE_LOSSES", 149),
        ("NONFINITE_VALID_OUTPUT_COUNT", 1),
        ("NODATA_MISMATCH_PIXELS", 1),
        ("TECHNICAL_ELIGIBILITY", False),
    ],
)
def test_eligibility_is_all_or_nothing(contract, key, value):
    result = passing(contract)
    assert evaluation.eligible(result, contract)
    result[key] = value
    assert not evaluation.eligible(result, contract)


def test_no_eligible_one_eligible_and_oracle_never_selected(contract):
    results = {name: {**passing(contract), "FULL_GATE_F_PASS_ROIS": 8} for name in evaluation.NAMES}
    results[evaluation.ORACLE] = passing(contract)
    decision = evaluation.select(results, contract)
    assert decision["SELECTED_CANDIDATE"] is None
    assert decision["R2_REMEDIATION_DECISION"] == "NO_ACCEPTABLE_CANDIDATE"
    results[evaluation.P4] = passing(contract)
    assert evaluation.select(results, contract)["SELECTED_CANDIDATE"] == evaluation.P4


@pytest.mark.parametrize("rank_index", range(7))
def test_every_lexicographic_key_precedes_subsequent_keys(contract, rank_index):
    result = {name: {**passing(contract), "FULL_GATE_F_PASS_ROIS": 8} for name in evaluation.NAMES}
    keys = contract["SELECTION_RULE"]
    left, right = evaluation.LINEAR, evaluation.P4
    result[left], result[right] = passing(contract), passing(contract)
    result[right][keys[rank_index]] = 1
    for later in keys[rank_index + 1 :]:
        result[left][later] = 1000
    assert evaluation.select(result, contract)["SELECTED_CANDIDATE"] == left


def test_verify_reads_receipts_only(tmp_path, monkeypatch):
    out, storage = tmp_path / "metadata", tmp_path / "large"
    out.mkdir()
    storage.mkdir()
    report = tmp_path / "report.md"
    monkeypatch.setattr(evaluation, "OUT", out)
    monkeypatch.setattr(evaluation, "STORAGE", storage)
    monkeypatch.setattr(evaluation, "REPORT", report)
    contract = {"candidates": []}
    monkeypatch.setattr(evaluation, "authenticate", lambda: (contract, [], None))

    def unexpected(*args, **kwargs):
        pytest.fail("verify attempted scientific work")

    monkeypatch.setattr(evaluation, "preflight", unexpected)
    monkeypatch.setattr(evaluation.r1, "load_m2", unexpected)
    monkeypatch.setattr(evaluation.diag, "model_forward", unexpected)
    source = storage / "one.tif"
    source.write_bytes(b"not decoded")
    execution = out / "execution_receipt.json"
    evaluation.write(
        execution,
        {
            "sources": [],
            "R2_CONTRACT_SHA256": evaluation.R2_SHA,
            "candidates": [],
            "script": evaluation.receipt(Path(__file__)),
            "tests": evaluation.receipt(Path(__file__)),
        },
    )
    package, decision = out / "result_manifest.json", out / "decision.json"
    record = {"R2_R1_STATUS": "PASS"}
    evaluation.write(
        package,
        {
            "decision": record,
            "artifacts": [evaluation.receipt(p) for p in (source, execution)],
        },
    )
    digest = evaluation.sha(package)
    evaluation.write(decision, {**record, evaluation.RESULT_SHA_KEY: digest})
    report.write_text(digest, encoding="utf-8")
    evaluation.write(
        out / "final_seal.json",
        {
            "files": [evaluation.receipt(p) for p in (report, package, decision)],
        },
    )
    paths = [p for p in tmp_path.rglob("*") if p.is_file()]
    mtimes = {p: p.stat().st_mtime_ns for p in paths}
    result = evaluation.verify()
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["MODEL_FORWARDS"] == result["I15_READS"] == result["REFERENCE_READS"] == 0
    assert result["SEALED_FILE_COUNT"] == 5
    assert mtimes == {p: p.stat().st_mtime_ns for p in paths}
    source.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="CHANGED_BYTES"):
        evaluation.verify()
