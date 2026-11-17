"""Pragmatic policy, deterministic geometry/numerics, immutable history and no fitting."""

import importlib
import inspect
import shutil
import socket
import sys
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box, mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r = importlib.import_module("build_sr_m3_g03_pragmatic")


def item(name, timestamp, cloud=10, geometry=None):
    return {
        "id": name,
        "collection": "sentinel-2-l2a",
        "properties": {"datetime": timestamp, "eo:cloud_cover": cloud},
        "geometry": mapping(geometry if geometry is not None else box(0, 0, 10000, 10000)),
        "assets": {
            k: {"href": f"https://example.invalid/{name}/{k}.tif"}
            for k in ("red", "green", "blue", "nir")
        },
    }


def vertical():
    return {
        "classification": "SOFT_UNCERTAINTY",
        "interpretation": "documented native heights",
        "method": "one fixed standard geodetic operation",
        "evidence": ["official-report"],
        "fabdem_fitting": False,
    }


def test_head_r20_authentication_and_groups_preserved():
    r.baseline()
    assert r.HEAD == "be11b96f9f4ec0fbf24dd7a7b13a2f36eb04867d"
    assert r.receipt(r.r20.OUT / "result_manifest.json")["sha256"] == r.R20_SHA
    auth = r.read(r.OUT / "g03_r20_authentication.json")
    assert auth["BASELINE_HEAD"] == r.HEAD
    assert auth["closure"] == r.inherited_closure()
    assert auth["G01_UNCHANGED"]
    assert auth["G02_UNCHANGED"]
    assert auth["G01_SPLIT"] == auth["G02_SPLIT"] == "UNASSIGNED"
    assert auth["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2


def test_wrong_head_rejected(monkeypatch):
    monkeypatch.setattr(
        r.r20, "git", lambda *a: "wrong" if a[0] == "rev-parse" else "feature/hydrology-sr-v1.1"
    )
    with pytest.raises(RuntimeError, match="WRONG_HEAD"):
        r.baseline()


def test_wrong_r20_rejected(monkeypatch):
    monkeypatch.setattr(r, "receipt", lambda p: {"sha256": "wrong"})
    with pytest.raises(RuntimeError, match="R20_RESULT_DRIFT"):
        r.inherited_closure()


@pytest.mark.parametrize("code", sorted(r.SOFT_ISSUES))
def test_documentary_gaps_and_old_temporal_gate_are_soft(code):
    assert r.classify_issue(code, "bounded public evidence")["classification"] == "SOFT_UNCERTAINTY"


def test_unknown_issue_never_silently_hard_fails():
    with pytest.raises(RuntimeError, match="UNRECOGNIZED_ISSUE_CODE"):
        r.classify_issue("UNKNOWN", "metadata gap")


def test_deterministic_block_geometry_and_order():
    domain = box(0, 0, 7000, 7000)
    first = r.choose_block(domain, "EPSG:9377")
    second = r.choose_block(domain, "EPSG:9377")
    assert r.encode(first) == r.encode(second)
    assert first["bounds"] == [300, 300, 6700, 6700]
    assert first["shape"] == [640, 640]
    assert domain.covers(box(*first["bounds"]))
    assert not first["elevation_or_model_metrics_used"]
    assert set(inspect.signature(r.choose_block).parameters) == {
        "domain",
        "crs",
        "availability",
        "side",
        "spacing",
    }


def test_availability_limits_block_without_performance_selection():
    domain = box(0, 0, 8000, 7000)
    available = box(1000, 0, 8000, 7000)
    result = r.choose_block(domain, "EPSG:9377", availability=available)
    assert available.covers(box(*result["bounds"]))
    assert "residual" not in result["selection_inputs"]


def test_no_complete_block_is_a_real_geometry_failure():
    with pytest.raises(RuntimeError, match="NO_CONTINUOUS_6P4KM_BLOCK"):
        r.choose_block(box(0, 0, 6300, 9000), "EPSG:9377")


def test_sentinel_accepts_old_gate_failure_within_three_calendar_years():
    ref = r.target_reference(year=2025)
    result = r.select_sentinel([item("allowed", "2026-08-01T00:00:00Z")], box(10, 10, 20, 20), ref)
    assert result["selected_item"]["id"] == "allowed"
    assert result["DELTA_DAYS"] > 365
    assert result["pixel_reads_during_selection"] == 0


def test_sentinel_three_year_boundary_and_leap_day():
    reference = r.r20.instant("2024-02-29T12:00:00Z")
    assert r.calendar_year(reference, 3).isoformat() == "2027-02-28T12:00:00+00:00"
    candidates = [
        item("inside", "2027-02-28T12:00:00Z"),
        item("outside", "2027-02-28T12:00:01Z", cloud=0),
    ]
    result = r.select_sentinel(candidates, box(1, 1, 2, 2), reference)
    assert result["selected_item"]["id"] == "inside"


def test_sentinel_prefers_nearest_clear_and_stable_id():
    ref = r.r20.instant("2025-02-01T00:00:00Z")
    candidates = [
        item("cloudy", "2025-02-01T00:00:00Z", 80),
        item("b", "2025-02-02T00:00:00Z", 20),
        item("a", "2025-02-02T00:00:00Z", 20),
    ]
    result = r.select_sentinel(candidates, box(1, 1, 2, 2), ref)
    assert result["selected_item"]["id"] == "a"
    assert not result["cloud_fallback"]


def test_cloud_fallback_requires_later_pixel_validation():
    ref = r.target_reference(year=2025)
    result = r.select_sentinel([item("cloudy", "2025-02-01T00:00:00Z", 40)], box(1, 1, 2, 2), ref)
    assert result["cloud_fallback"]
    assert result["pixel_validity_confirmation_required"]


def test_missing_bands_and_incomplete_footprint_are_not_usable():
    ref = r.target_reference(year=2025)
    missing = item("missing", "2025-02-01T00:00:00Z")
    del missing["assets"]["nir"]
    partial = item("partial", "2025-02-01T00:00:00Z", geometry=box(1, 1, 1.5, 1.5))
    assert r.select_sentinel([missing, partial], box(1, 1, 2, 2), ref)["selected_item"] is None


def test_exact_100_cell_aggregation_and_95_percent_support():
    raw = np.arange(400, dtype=float).reshape(20, 20)
    valid = np.ones_like(raw, dtype=bool)
    valid[0, :5] = False
    valid[10, :6] = False
    target, support = r.aggregate_aligned_1m(raw, valid)
    assert support[0, 0] == 0.95
    assert target[0, 0] == raw[:10, :10][valid[:10, :10]].mean()
    assert support[1, 0] == 0.94
    assert np.isnan(target[1, 0])


def test_target_fraction_uses_entire_block():
    valid = np.ones((640, 640), bool)
    valid[:32] = False
    assert r.coverage_gate(valid)["target_pass"]
    valid[32, 0] = False
    assert not r.coverage_gate(valid)["target_pass"]


@pytest.mark.parametrize(
    "key",
    [
        "fabdem_fitting",
        "empirical_offset",
        "mean_median_correction",
        "plane_fit",
        "best_match_datum",
        "alternate_methods_selected_by_residual",
    ],
)
def test_fabdem_based_vertical_fitting_forbidden(tmp_path, key):
    method = vertical()
    method[key] = True
    with pytest.raises(RuntimeError, match="FABDEM_BASED_VERTICAL_FITTING_FORBIDDEN"):
        r.freeze_vertical(tmp_path / "vertical.json", method)


def test_vertical_frozen_before_comparison(tmp_path):
    path = tmp_path / "vertical.json"
    target, base = np.ones((10, 10)), np.zeros((10, 10))
    with pytest.raises(FileNotFoundError):
        r.empirical_validation(
            target, base, np.ones_like(base, bool), np.ones((4, 10, 10)), path, {"sha256": "absent"}
        )
    digest = r.freeze_vertical(path, vertical())
    result = r.empirical_validation(
        target, base, np.ones_like(base, bool), np.ones((4, 10, 10)), path, digest
    )
    assert result["R_target"]["mean"] == 1
    assert not result["vertical_fitting_performed"]
    assert not result["gross_constant_vertical_mismatch"]


def test_seven_channels_ch7_and_deterministic_rebuild():
    target = np.full((640, 640), 100.0)
    base = np.full((640, 640), 90.0)
    base_valid = np.ones((640, 640), bool)
    base_valid[0, 0] = False
    spectral = np.stack([np.full((640, 640), x) for x in (0.1, 0.2, 0.3, 0.5)])
    spectral[:, 0, 1] = np.nan
    a = r.assemble(target, base, base_valid, spectral)
    b = r.assemble(target, base, base_valid, spectral)
    assert a[0].shape == (7, 640, 640)
    assert np.array_equal(a[0][6], base_valid.astype(float))
    assert a[0][6, 0, 1] == 1  # Sentinel invalidity must not change ch7.
    assert np.isclose(a[0][5, 1, 1], (0.5 - 0.1) / (0.5 + 0.1 + 1e-6))
    assert a[2][1, 1] == 10
    assert all(np.array_equal(x, y, equal_nan=True) for x, y in zip(a, b, strict=True))


def test_gross_constant_vertical_mismatch_is_rejected_without_correction(tmp_path):
    path = tmp_path / "vertical.json"
    digest = r.freeze_vertical(path, vertical())
    target, base = np.full((10, 10), 100.0), np.full((10, 10), 50.0)
    result = r.empirical_validation(
        target, base, np.ones_like(base, bool), np.ones((4, 10, 10)), path, digest
    )
    assert result["gross_constant_vertical_mismatch"]
    assert result["R_target"]["median"] == 50
    assert np.all(target == 100)
    assert np.all(base == 50)


def test_final_decision_never_rejects_only_documentation():
    decision = r.read(r.OUT / "decision.json")
    assert not decision["SPLITS_ASSIGNED"]
    assert not decision["PRODUCTION_CHANGE"]
    if decision["M3_G03_PRAGMATIC_STATUS"] == "REJECT_BOGOTA_TARGET":
        assert decision["HARD_FAIL_COUNT"] > 0
        assert decision["EARLIEST_HARD_FAIL"] in r.HARD_ISSUES
        assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    else:
        assert decision["M3_G03_PRAGMATIC_STATUS"] == "PASS_THIRD_REAL_GROUP_BUILT"
        assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 3


def test_verify_orchestration_is_offline_read_only(monkeypatch):
    calls = []
    original_open = Path.open

    def guarded_open(path, mode="r", *args, **kwargs):
        assert not any(flag in mode for flag in "wax+")
        return original_open(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden network, writes or rebuild in offline verifier")

    monkeypatch.setattr(r, "baseline", lambda: None)
    monkeypatch.setattr(r.r20, "check_receipts", lambda closure: calls.append(closure))
    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(r, "save", forbidden)
    monkeypatch.setattr(r, "authenticate", forbidden)
    monkeypatch.setattr(r, "assemble", forbidden)
    monkeypatch.setattr(r, "empirical_validation", forbidden)
    r.verify()
    assert calls
    assert len(calls[0]) > 10919


def test_access_hard_fail_requires_real_transport_failures(tmp_path):
    folder = tmp_path / "evidence"
    folder.mkdir()
    for original in (r.OUT / "evidence").glob("*.receipt.json"):
        shutil.copy(original, folder)
    result = r.access_failure_evidence(tmp_path)
    assert result["not_a_documentary_rejection"]
    path = folder / "ckan_resource_download_attempt.bin.receipt.json"
    value = r.read(path)
    value["status"] = 200
    path.write_bytes(r.encode(value))
    with pytest.raises(RuntimeError, match="ACTUAL_ACCESS_FAILURE_REQUIRED"):
        r.access_failure_evidence(tmp_path)


def test_result_tampering_is_rejected_before_any_rebuild(tmp_path, monkeypatch):
    shutil.copy(r.OUT / "result_manifest.json", tmp_path)
    decision = r.read(r.OUT / "decision.json")
    decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] = 3
    (tmp_path / "decision.json").write_bytes(r.encode(decision))
    monkeypatch.setattr(r, "baseline", lambda: None)
    with pytest.raises(RuntimeError, match="RESULT_SEAL_DRIFT"):
        r.verify(tmp_path)


def test_vertical_receipt_drift_blocks_comparison(tmp_path):
    path = tmp_path / "vertical.json"
    digest = r.freeze_vertical(path, vertical())
    path.write_bytes(path.read_bytes() + b" ")
    data = np.ones((10, 10))
    with pytest.raises(RuntimeError, match="VERTICAL_MUST_BE_FROZEN_BEFORE_COMPARISON"):
        r.empirical_validation(
            data, data, np.ones_like(data, bool), np.ones((4, 10, 10)), path, digest
        )


def test_closed_run_refuses_further_source_probes():
    with pytest.raises(RuntimeError, match="SEALED_RUN_USE_VERIFY"):
        r.research_guard()
