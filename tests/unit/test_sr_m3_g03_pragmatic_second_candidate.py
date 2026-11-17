"""Medellín attempt: preserve history, pragmatic policy, deterministic build kernels."""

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
r = importlib.import_module("build_sr_m3_g03_pragmatic_second_candidate")


def method():
    return {
        "classification": "SOFT_UNCERTAINTY",
        "interpretation": "official native physical heights",
        "method": "single documented standard operation",
        "evidence": ["official-vertical-report"],
        "fabdem_fitting": False,
    }


def item(name, timestamp, cloud=10):
    return {
        "id": name,
        "collection": "sentinel-2-l2a",
        "properties": {"datetime": timestamp, "eo:cloud_cover": cloud},
        "geometry": mapping(box(0, 0, 10000, 10000)),
        "assets": {
            a: {"href": f"https://example.invalid/{name}/{a}.tif"}
            for a in ("red", "green", "blue", "nir")
        },
    }


def test_expected_head_and_branch():
    assert r.HEAD == "30cb15ed45dad5e89d65e89529715d9076987811"
    r.baseline()


def test_wrong_head_fails(monkeypatch):
    monkeypatch.setattr(
        r.bogota.r20,
        "git",
        lambda *a: "wrong" if a[0] == "rev-parse" else "feature/hydrology-sr-v1.1",
    )
    with pytest.raises(RuntimeError, match="WRONG_HEAD"):
        r.baseline()


def test_bogota_seal_and_quality_interpretation_preserved():
    assert r.receipt(r.bogota.OUT / "result_manifest.json")["sha256"] == r.BOGOTA_SHA
    old = r.read(r.bogota.OUT / "decision.json")
    assert old["M3_G03_PRAGMATIC_STATUS"] == "REJECT_BOGOTA_TARGET"
    assert old["EARLIEST_HARD_FAIL"] == "SCIENTIFIC_RASTER_INACCESSIBLE"
    auth = r.read(r.OUT / "g03_medellin_authentication.json")
    assert auth["BOGOTA_FAILURE_IS_NOT_A_MDT_QUALITY_FINDING"]
    assert auth["BOGOTA_RESULT_SHA256"] == r.BOGOTA_SHA
    assert auth["closure"] == r.inherited_closure()
    for path in r.bogota.OUT.rglob("*"):
        if path.is_file():
            assert auth["closure"][path.as_posix()] == r.receipt(path)


def test_g01_g02_immutable_and_unassigned():
    auth = r.read(r.OUT / "g03_medellin_authentication.json")
    assert auth["G01_UNCHANGED"]
    assert auth["G02_UNCHANGED"]
    assert auth["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert not auth["SPLITS_ASSIGNED"]
    assert not auth["PRODUCTION_CHANGE"]
    prior = r.read(r.bogota.OUT / "result_manifest.json")["inputs"]
    assert all(auth["closure"][p] == v for p, v in prior.items())


@pytest.mark.parametrize(
    "url",
    [
        "https://mirror.example/medellin.tif",
        "https://procalculo.com/metadata",
        "https://luxcarta.com/data",
        "https://www.medellin.gov.co.evil.invalid/raster.tif",
        "http://www.medellin.gov.co/data",
    ],
)
def test_only_official_alcaldia_source_urls(url):
    with pytest.raises(RuntimeError, match="OFFICIAL_ALCALDIA_SOURCE_REQUIRED"):
        r.official_url(url)


def test_official_service_url_allowed():
    r.official_url("https://www.medellin.gov.co/servidormapas/rest/services")


@pytest.mark.parametrize(
    "code",
    [
        "APPROXIMATE_ACQUISITION_DATE",
        "INCOMPLETE_VERTICAL_REALIZATION",
        "INCOMPLETE_PRODUCTION_CHAIN",
        "INCOMPLETE_METADATA",
    ],
)
def test_documentary_gaps_are_soft(code):
    assert r.classify_issue(code, "bounded public metadata")["classification"] == "SOFT_UNCERTAINTY"


def test_deterministic_geometry_only_block():
    domain = box(0, 0, 7000, 7000)
    a = r.choose_block(domain, "EPSG:32618")
    b = r.choose_block(domain, "EPSG:32618")
    assert r.encode(a) == r.encode(b)
    assert "MEDELLIN_DTM2025" in a["BLOCK_ID"]
    assert "BOGOTA" not in a["BLOCK_ID"]
    assert a["bounds"] == [300, 300, 6700, 6700]
    assert a["shape"] == [640, 640]
    assert not a["elevation_or_model_metrics_used"]
    assert set(inspect.signature(r.choose_block).parameters) == {"domain", "crs", "availability"}


def test_no_valid_geometric_interior_fails_without_scientific_selection():
    with pytest.raises(RuntimeError, match="NO_CONTINUOUS_6P4KM_BLOCK"):
        r.choose_block(box(0, 0, 6390, 8000), "EPSG:32618")


def test_sentinel_year_only_reference_and_plus_minus_three_years():
    reference = r.target_reference(year=2025)
    assert reference.isoformat() == "2025-07-02T12:00:00+00:00"
    candidates = [
        item("outside", "2028-07-02T12:00:01Z", 0),
        item("inside", "2028-07-02T12:00:00Z"),
    ]
    value = r.select_sentinel(candidates, box(1, 1, 2, 2), reference)
    assert value["selected_item"]["id"] == "inside"
    assert value["DELTA_DAYS"] > 365
    assert value["pixel_reads_during_selection"] == 0


def test_sentinel_deterministic_ranking_cloud_preference():
    reference = r.target_reference(year=2025)
    candidates = [
        item("cloudy", "2025-07-02T12:00:00Z", 90),
        item("b", "2025-07-03T12:00:00Z", 10),
        item("a", "2025-07-03T12:00:00Z", 10),
    ]
    result = r.select_sentinel(candidates, box(1, 1, 2, 2), reference)
    assert result["selected_item"]["id"] == "a"
    assert not result["cloud_fallback"]


def test_sentinel_cloud_fallback_is_explicit_and_requires_pixel_validation():
    result = r.select_sentinel(
        [item("cloudy", "2025-07-02T12:00:00Z", 31)], box(1, 1, 2, 2), r.target_reference(year=2025)
    )
    assert result["cloud_fallback"]
    assert result["pixel_validity_confirmation_required"]


def test_vertical_freeze_before_fabdem_comparison(tmp_path):
    path = tmp_path / "vertical.json"
    target = np.ones((10, 10))
    base = np.zeros_like(target)
    with pytest.raises(FileNotFoundError):
        r.empirical_validation(
            target, base, np.ones_like(base, bool), np.ones((4, 10, 10)), path, {"sha256": "absent"}
        )
    digest = r.freeze_vertical(path, method())
    value = r.empirical_validation(
        target, base, np.ones_like(base, bool), np.ones((4, 10, 10)), path, digest
    )
    assert value["R_target"]["mean"] == 1
    assert not value["vertical_fitting_performed"]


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
def test_no_fabdem_vertical_fitting(tmp_path, key):
    value = method()
    value[key] = True
    with pytest.raises(RuntimeError, match="FABDEM_BASED_VERTICAL_FITTING_FORBIDDEN"):
        r.freeze_vertical(tmp_path / "vertical.json", value)


def test_horizontal_crs_without_vertical_interpretation_is_not_a_method(tmp_path):
    with pytest.raises(RuntimeError, match="MINIMAL_VERTICAL_INTERPRETATION_REQUIRED"):
        r.freeze_vertical(
            tmp_path / "vertical.json",
            {
                "classification": "SOFT_UNCERTAINTY",
                "horizontal": "WGS84 / UTM 18N",
            },
        )


def test_correct_channels_ch7_and_deterministic_numerical_rebuild():
    native = np.arange(400, dtype=float).reshape(20, 20)
    mask = np.ones_like(native, bool)
    t1, s1 = r.aggregate_aligned_1m(native, mask)
    t2, s2 = r.aggregate_aligned_1m(native.copy(), mask.copy())
    assert np.array_equal(t1, t2)
    assert np.array_equal(s1, s2)
    target = np.full((640, 640), 100.0)
    base = np.full_like(target, 90.0)
    valid = np.ones_like(target, bool)
    valid[0, 0] = False
    spectral = np.stack([np.full_like(target, x) for x in (0.1, 0.2, 0.3, 0.5)])
    spectral[:, 0, 1] = np.nan
    a = r.assemble(target, base, valid, spectral)
    b = r.assemble(target.copy(), base.copy(), valid.copy(), spectral.copy())
    assert a[0].shape == (7, 640, 640)
    assert np.array_equal(a[0][6], valid.astype(float))
    assert a[0][6, 0, 1] == 1
    assert np.isclose(a[0][5, 1, 1], (0.5 - 0.1) / (0.5 + 0.1 + 1e-6))
    assert a[2][1, 1] == 10
    assert all(np.array_equal(x, y, equal_nan=True) for x, y in zip(a, b, strict=True))


def test_95_percent_local_support_without_gap_filling():
    source = np.ones((10, 20))
    valid = np.ones_like(source, bool)
    valid[0, :5] = False
    valid[0, 10:16] = False
    target, support = r.aggregate_aligned_1m(source, valid)
    assert target[0, 0] == 1
    assert support[0, 0] == 0.95
    assert np.isnan(target[0, 1])
    assert support[0, 1] == 0.94


def test_final_decision_is_evidence_backed_and_no_training():
    decision = r.read(r.OUT / "decision.json")
    assert decision["SOURCE_ID"] == r.SOURCE
    assert decision["TARGET_DATE_STATUS"] == "SOFT_UNCERTAINTY_YEAR_ONLY"
    assert decision["REAL_MODEL_FORWARDS"] == decision["M3_TRAINING_STEPS"] == 0
    assert not decision["SPLITS_ASSIGNED"]
    assert not decision["PRODUCTION_CHANGE"]
    if decision["M3_G03_PRAGMATIC_STATUS"] == "REJECT_MEDELLIN_TARGET":
        assert decision["HARD_FAIL_COUNT"] > 0
        assert decision["EARLIEST_HARD_FAIL"] in r.bogota.HARD_ISSUES
        assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2


def test_read_only_offline_verify_orchestration(monkeypatch):
    checks = []
    original_open = Path.open

    def guarded_open(path, mode="r", *args, **kwargs):
        assert not any(flag in mode for flag in "wax+")
        return original_open(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network/write/scientific operation during verify")

    monkeypatch.setattr(r, "baseline", lambda: None)
    monkeypatch.setattr(r.bogota.r20, "check_receipts", lambda values: checks.append(values))
    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(r, "save", forbidden)
    monkeypatch.setattr(r, "probe_access", forbidden)
    monkeypatch.setattr(r, "authenticate", forbidden)
    monkeypatch.setattr(r, "assemble", forbidden)
    monkeypatch.setattr(r, "empirical_validation", forbidden)
    r.verify()
    assert checks
    assert len(checks[0]) > 10943


def test_result_tampering_rejected(tmp_path, monkeypatch):
    shutil.copy(r.OUT / "result_manifest.json", tmp_path)
    decision = r.read(r.OUT / "decision.json")
    decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] = 3
    (tmp_path / "decision.json").write_bytes(r.encode(decision))
    monkeypatch.setattr(r, "baseline", lambda: None)
    with pytest.raises(RuntimeError, match="RESULT_SEAL_DRIFT"):
        r.verify(tmp_path)


def test_documentary_uncertainties_cannot_alone_reject():
    with pytest.raises(RuntimeError, match="DOCUMENTARY_REJECTION_FORBIDDEN"):
        r.decision_for_access_failure(
            {
                "issues": [r.classify_issue("INCOMPLETE_METADATA", "date and lineage incomplete")],
                "access_failure": None,
            }
        )


def test_hard_access_failure_requires_actual_failed_requests(tmp_path):
    folder = tmp_path / "evidence"
    folder.mkdir()
    for path in (r.OUT / "evidence").glob("*.receipt.json"):
        shutil.copy(path, folder)
    value = r.acquisition_failure(tmp_path)
    assert not value["physical_MDT_quality_finding"]
    assert not value["documentary_gap_used_as_hard_fail"]
    path = folder / "official_image_bank_directory.json.receipt.json"
    row = r.read(path)
    row["status"] = 200
    path.write_bytes(r.encode(row))
    with pytest.raises(RuntimeError, match="ACTUAL_OFFICIAL_ACCESS_FAILURE_REQUIRED"):
        r.acquisition_failure(tmp_path)


def test_wrong_bogota_hash_rejected(monkeypatch):
    monkeypatch.setattr(r, "receipt", lambda p: {"sha256": "wrong"})
    with pytest.raises(RuntimeError, match="BOGOTA_RESULT_DRIFT"):
        r.inherited_closure()


def test_closed_run_refuses_new_research():
    with pytest.raises(RuntimeError, match="SEALED_RUN_USE_VERIFY"):
        r.research_guard()
