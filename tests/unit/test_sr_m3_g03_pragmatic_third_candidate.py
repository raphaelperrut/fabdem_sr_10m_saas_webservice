"""Uruguay G03: historical preservation, deterministic geometry, EGM2008 and tensor."""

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
r = importlib.import_module("build_sr_m3_g03_pragmatic_third_candidate")


def test_expected_head_and_clean_scope():
    assert r.HEAD == "8f61559459ac9ac59ad0d3b6727821a1353ae14f"
    r.baseline()


def test_wrong_head_rejected(monkeypatch):
    monkeypatch.setattr(
        r.second.bogota.r20,
        "git",
        lambda *a: "wrong" if a[0] == "rev-parse" else "feature/hydrology-sr-v1.1",
    )
    with pytest.raises(RuntimeError, match="WRONG_HEAD"):
        r.baseline()


def test_historical_bogota_medellin_and_groups_preserved():
    auth = r.read(r.OUT / "g03_uruguay_authentication.json")
    assert auth["BASELINE_HEAD"] == r.HEAD
    assert auth["MEDELLIN_RESULT_SHA256"] == r.SECOND_SHA
    assert auth["BOGOTA_RESULT_SHA256"] == r.second.BOGOTA_SHA
    assert auth["historical_failures_remain_access_failures_only"]
    assert auth["G01_UNCHANGED"]
    assert auth["G02_UNCHANGED"]
    assert auth["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert not auth["SPLITS_ASSIGNED"]
    assert not auth["PRODUCTION_CHANGE"]
    assert auth["closure"] == r.inherited_closure()
    for directory in (r.second.OUT, r.second.bogota.OUT):
        old = r.read(directory / "decision.json")
        assert old["EARLIEST_HARD_FAIL"] == "SCIENTIFIC_RASTER_INACCESSIBLE"
        for path in directory.rglob("*"):
            if path.is_file():
                assert auth["closure"][path.as_posix()] == r.receipt(path)


def test_wrong_prior_seal_rejected(monkeypatch):
    monkeypatch.setattr(r, "receipt", lambda p: {"sha256": "wrong"})
    with pytest.raises(RuntimeError, match="MEDELLIN_RESULT_DRIFT"):
        r.inherited_closure()


def test_deterministic_maximum_clearance_and_lexicographic_tie():
    domain = box(0, 0, 7100, 7100)
    first = r.choose_block(domain, "EPSG:32721")
    second = r.choose_block(domain, "EPSG:32721")
    assert r.encode(first) == r.encode(second)
    assert first["bounds"] == [300, 300, 6700, 6700]
    assert first["shape"] == [640, 640]
    assert first["boundary_clearance_m"] == 300
    assert first["ranking"][-2:] == ["easting_ascending", "northing_ascending"]
    assert set(inspect.signature(r.choose_block).parameters) == {"domain", "crs", "spacing"}
    assert not first["elevation_slope_residual_spectral_appearance_model_performance_used"]


def test_block_uses_coverage_holes_without_reading_z():
    domain = box(0, 0, 15000, 7000).difference(box(7400, 0, 7600, 7000))
    block = r.choose_block(domain, "EPSG:32721")
    assert domain.covers(box(*block["bounds"]))
    assert block["bounds"][0] < 7400


def test_insufficient_geometric_interior_is_real_failure():
    with pytest.raises(RuntimeError, match="NO_CONTIGUOUS_6P4KM_INTERIOR"):
        r.choose_block(box(0, 0, 6300, 12000), "EPSG:32721")


def test_required_sheets_excludes_edge_only_touch_and_stably_sorts():
    features = [
        {"id": "b", "geometry": mapping(box(0, 0, 1000, 1000))},
        {"id": "a", "geometry": mapping(box(1000, 0, 2000, 1000))},
        {"id": "outside", "geometry": mapping(box(2000, 0, 3000, 1000))},
    ]
    chosen = r.required_sheets(features, box(0, 0, 2000, 1000))
    assert [f["id"] for f in chosen] == ["a", "b"]


def test_native_egm2008_identity_without_fitting(tmp_path):
    path = tmp_path / "vertical.json"
    digest = r.freeze_identity_vertical(path, ["official exact MDT series documentation"])
    value = r.read(path)
    assert value["status"] == "PASS"
    assert value["height_type"] == "orthometric"
    assert value["vertical_reference"] == "EGM2008"
    assert not value["FABDEM_fitting"]
    assert not value["empirical_offset"]
    assert value["alternate_methods"] == []
    assert digest == r.receipt(path)


@pytest.mark.parametrize("kwargs", [{"units": "feet"}, {"consistent": False}])
def test_inconsistent_native_units_or_documentation_does_not_pass(tmp_path, kwargs):
    with pytest.raises(RuntimeError, match="NATIVE_EGM2008_DOCUMENTATION_OR_UNITS_INCONSISTENT"):
        r.freeze_identity_vertical(tmp_path / "vertical.json", ["official"], **kwargs)


def test_vertical_frozen_before_residual_comparison_and_no_offset_fit(tmp_path):
    path = tmp_path / "vertical.json"
    target, base = np.full((2, 2), 100.0), np.full((2, 2), 50.0)
    spectral, valid = np.ones((4, 2, 2)), np.ones((2, 2), bool)
    with pytest.raises(FileNotFoundError):
        r.assemble_frozen(target, base, valid, spectral, path, {})
    digest = r.freeze_identity_vertical(path, ["official"])
    result = r.assemble_frozen(target, base, valid, spectral, path, digest)
    assert np.all(result[2] == 50)
    assert np.all(target == 100)
    assert np.all(base == 50)
    value = r.read(path)
    value["empirical_offset"] = 50
    path.write_bytes(r.encode(value))
    with pytest.raises(RuntimeError, match="FABDEM_VERTICAL_FITTING_FORBIDDEN"):
        r.assemble_frozen(target, base, valid, spectral, path, r.receipt(path))


def item(name, date, cloud=10):
    return {
        "id": name,
        "collection": "sentinel-2-l2a",
        "properties": {"datetime": date, "eo:cloud_cover": cloud},
        "geometry": mapping(box(0, 0, 10000, 10000)),
        "assets": {
            a: {"href": f"https://example.invalid/{name}/{a}.tif"}
            for a in ("red", "green", "blue", "nir")
        },
    }


def test_sentinel_plus_minus_three_calendar_years_for_july_2017():
    reference = r.target_reference(["2017-07-01T00:00:00Z", "2017-07-31T23:59:59Z"])
    upper = r.second.bogota.calendar_year(reference, 3)
    value = r.select_sentinel(
        [item("edge", upper.isoformat()), item("outside", "2021-01-01T00:00:00Z")],
        box(1, 1, 2, 2),
        reference,
    )
    assert value["selected_item"]["id"] == "edge"
    assert value["eligible_count"] == 1
    assert value["pixel_reads_during_selection"] == 0


def test_sentinel_complete_coverage_clear_preference_and_stable_ranking():
    reference = r.target_reference(["2017-07-01T00:00:00Z", "2017-07-31T23:59:59Z"])
    bad = item("partial", "2017-07-16T00:00:00Z", 0)
    bad["geometry"] = mapping(box(1, 1, 1.5, 1.5))
    candidates = [
        bad,
        item("cloudy", "2017-07-16T00:00:00Z", 90),
        item("b", "2017-07-20T00:00:00Z", 10),
        item("a", "2017-07-20T00:00:00Z", 10),
    ]
    chosen = r.select_sentinel(candidates, box(1, 1, 2, 2), reference)
    assert chosen["selected_item"]["id"] == "a"
    assert not chosen["cloud_fallback"]


def test_correct_7_channels_ch7_and_deterministic_rebuild(tmp_path):
    native = np.arange(400, dtype=float).reshape(20, 20)
    valid = np.ones_like(native, bool)
    a, support_a = r.aggregate_aligned_1m(native, valid)
    b, support_b = r.aggregate_aligned_1m(native.copy(), valid.copy())
    assert np.array_equal(a, b)
    assert np.array_equal(support_a, support_b)
    path = tmp_path / "vertical.json"
    digest = r.freeze_identity_vertical(path, ["official"])
    target = np.full((640, 640), 100.0)
    base = np.full_like(target, 90.0)
    base_valid = np.ones_like(target, bool)
    base_valid[0, 0] = False
    spectral = np.stack([np.full_like(target, x) for x in (0.1, 0.2, 0.3, 0.5)])
    spectral[:, 0, 1] = np.nan
    first = r.assemble_frozen(target, base, base_valid, spectral, path, digest)
    second = r.assemble_frozen(target, base, base_valid, spectral, path, digest)
    assert first[0].shape == (7, 640, 640)
    assert np.array_equal(first[0][6], base_valid.astype(float))
    assert first[0][6, 0, 1] == 1
    assert np.isclose(first[0][5, 1, 1], (0.5 - 0.1) / (0.5 + 0.1 + 1e-6))
    assert first[2][1, 1] == 10
    assert all(np.array_equal(x, y, equal_nan=True) for x, y in zip(first, second, strict=True))


def test_local_support_does_not_fill_large_gaps():
    native, valid = np.ones((10, 20)), np.ones((10, 20), bool)
    valid[0, :5] = False
    valid[0, 10:16] = False
    target, support = r.aggregate_aligned_1m(native, valid)
    assert target[0, 0] == 1
    assert support[0, 0] == 0.95
    assert np.isnan(target[0, 1])
    assert support[0, 1] == 0.94


def test_actual_grid_and_block_are_frozen_before_source_elevations():
    block = r.read(r.OUT / "g03_uruguay_block_contract.json")
    grid = r.OUT / "evidence/mdt_urbana_grilla.geojson"
    assert block["official_grid"] == {"path": grid.as_posix(), **r.receipt(grid)}
    assert block["Montevideo_current_grid_count"] == 477
    assert block["historical_RU01_report_sheet_count"] == 485
    assert block["selected_sheet_count"] == len(block["selected_sheets"]) == 72
    assert block["source_pixel_reads_at_freeze"] == 0
    assert block["FABDEM_pixel_reads_at_freeze"] == 0
    assert block["Sentinel_pixel_reads_at_freeze"] == 0
    assert all(f["properties"]["localidad"] == "MVD" for f in block["selected_sheets"])
    assert all(f["properties"]["remesa"] == "01" for f in block["selected_sheets"])


def test_no_unnecessary_sheet_can_be_requested():
    block = r.read(r.OUT / "g03_uruguay_block_contract.json")
    f = block["selected_sheets"][0]
    assert r.selected_sheet_request(f["properties"]["mdt_geotiff"], block) == f["id"]
    with pytest.raises(RuntimeError, match="SCIENTIFIC_SHEET_NOT_IN_FROZEN_BLOCK"):
        r.selected_sheet_request("https://visualizador.ide.uy/not-selected.tif", block)


def test_actual_download_failures_not_metadata_gaps_bind_this_attempt():
    value = r.access_failure()
    assert value["code"] == "SCIENTIFIC_RASTER_INACCESSIBLE"
    assert value["scientific_sheet_attempts"] == 7
    assert value["scientific_sheets_obtained"] == 0
    assert not value["documentary_issue_used_as_hard_fail"]
    assert not value["physical_terrain_quality_claimed_bad"]
    downloads = r.read(r.OUT / "g03_uruguay_download_manifest.json")
    assert downloads["unavailable_central_sheet_geometric_fraction"] > 0.05
    assert downloads["area_bounds_are_not_measured_target_validity"]
    assert all(p["actual_scientific_file_sha256"] is None for p in downloads["planned_sheets"])


def test_successful_tiff_response_prevents_false_access_rejection(tmp_path):
    folder = tmp_path / "evidence"
    folder.mkdir()
    shutil.copy(r.OUT / "g03_uruguay_block_contract.json", tmp_path)
    for path in (r.OUT / "evidence").glob("*.receipt.json"):
        shutil.copy(path, folder)
    path = folder / "central_J29C1M8.tif.receipt.json"
    row = r.read(path)
    row["status"] = 200
    path.write_bytes(r.encode(row))
    with pytest.raises(RuntimeError, match="ACTUAL_SCIENTIFIC_SHEET_ACCESS_FAILURE_REQUIRED"):
        r.access_failure(tmp_path)


def test_documentary_only_rejection_forbidden():
    with pytest.raises(RuntimeError, match="DOCUMENTARY_ONLY_REJECTION_FORBIDDEN"):
        r.rejection_decision(
            {"issues": [{"classification": "SOFT_UNCERTAINTY"}], "access_failure": None}, {}
        )


def test_closed_run_cannot_acquire_more_data():
    with pytest.raises(RuntimeError, match="SEALED_RUN_USE_VERIFY"):
        r.research_guard()


def test_verify_is_offline_read_only(monkeypatch):
    checked = []
    original = Path.open

    def safe_open(path, mode="r", *args, **kwargs):
        assert not any(c in mode for c in "wax+")
        return original(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network/write/scientific rebuild in offline verifier")

    monkeypatch.setattr(r, "baseline", lambda: None)
    monkeypatch.setattr(
        r.second.bogota.r20, "check_receipts", lambda values: checked.append(values)
    )
    monkeypatch.setattr(Path, "open", safe_open)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(r, "save", forbidden)
    monkeypatch.setattr(r, "fetch", forbidden)
    monkeypatch.setattr(r, "authenticate", forbidden)
    monkeypatch.setattr(r, "assemble_frozen", forbidden)
    r.verify()
    assert checked
    assert len(checked[0]) > 10972


def test_result_tampering_rejected(tmp_path, monkeypatch):
    shutil.copy(r.OUT / "result_manifest.json", tmp_path)
    value = r.read(r.OUT / "decision.json")
    value["M3_ELIGIBLE_TARGET_GROUP_COUNT"] = 100
    (tmp_path / "decision.json").write_bytes(r.encode(value))
    monkeypatch.setattr(r, "baseline", lambda: None)
    with pytest.raises(RuntimeError, match="RESULT_SEAL_DRIFT"):
        r.verify(tmp_path)
