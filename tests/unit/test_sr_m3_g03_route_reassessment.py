"""R18 frozen-time arithmetic, metadata pruning, immutable lineage and seals."""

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
r = importlib.import_module("build_sr_m3_g03_route_reassessment")


@pytest.fixture
def contract():
    return r.read(r.OUT / "m3_g03_frozen_sentinel_contract.json")


def item(**changes):
    value = {
        "id": "S2_TEST",
        "collection": "sentinel-2-l2a",
        "properties": {"datetime": "2026-08-15T12:00:00Z", "eo:cloud_cover": 5},
        "geometry": mapping(box(0, 0, 10, 10)),
        "assets": dict.fromkeys(("red", "green", "blue", "nir"), {}),
    }
    return {**value, **changes}


def unit(**changes):
    value = {
        "project_id": "1",
        "project": "TEST",
        "workunit": "AZ_TEST",
        "collect_start": "2024/01/01",
        "collect_end": "2024/01/02",
        "vert_crs": "5703",
        "horiz_crs": "6341",
        "geoid": "GEOID18",
        "p_method": "linear lidar",
    }
    return {**value, **changes}


def test_r17_temporal_failure_exact(contract):
    a = r.sentinel_temporal_eligibility("2025/05/10", "2025/05/25", contract, {})
    assert a["allowed_start"] == "2024-05-17T12:00:00+00:00"
    assert a["allowed_end"] == "2026-05-17T12:00:00+00:00"
    assert a["reference"] == "2025-05-17T12:00:00+00:00"
    assert a["catalog_intersection_start"] == "2026-08-01T00:00:00+00:00"
    assert a["catalog_intersection_end"] == a["allowed_end"]
    assert a["intersection_days"] == 0
    assert a["intersection_empty"]
    assert not a["eligible"]
    assert a["reason"] == "FROZEN_OFFSET_WINDOW_NONINTERSECTION"


def test_frozen_contract_exact_rules(contract):
    assert contract["interval_utc"] == "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
    assert contract["maximum_absolute_offset_days"] == 365
    assert contract["cloud_cover_max_pct"] == 30
    assert contract["collection"] == "sentinel-2-l2a"
    assert contract["bands"] == ["B04", "B03", "B02", "B08"]
    assert contract["reference_rule"] == "midpoint_of_project_min_start_max_end"
    assert contract["minimum_target_acquisition_year"] == 2018
    assert contract["reflectance_factor_once"] == 0.0001
    assert contract["ranking"] == [
        "minimum_absolute_temporal_offset",
        "lower_cloud_metadata",
        "lexicographic_item_id",
    ]


def test_nonempty_window_requires_actual_item_metadata(contract):
    a = r.sentinel_temporal_eligibility("2026-08-10", "2026-08-20", contract, {})
    assert a["temporal_window_compatible"]
    assert not a["eligible"]
    assert a["reason"] == "NO_ELIGIBLE_ITEM_METADATA"
    b = r.sentinel_temporal_eligibility("2026-08-10", "2026-08-20", contract, {"items": [item()]})
    assert b["eligible"]
    assert b["best_item"]["id"] == "S2_TEST"


@pytest.mark.parametrize(
    "bad",
    [
        {"assets": {}},
        {"collection": "sentinel-2-l1c"},
        {"properties": {"datetime": "2026-08-15T12:00:00Z", "eo:cloud_cover": 31}},
        {"properties": {"datetime": "2026-07-15T12:00:00Z", "eo:cloud_cover": 0}},
        {"properties": {"datetime": "2026-08-15T12:00:00Z"}},
    ],
)
def test_bad_item_metadata_cannot_qualify(contract, bad):
    a = r.sentinel_temporal_eligibility(
        "2026-08-10", "2026-08-20", contract, {"items": [item(**bad)]}
    )
    assert not a["eligible"]


def test_cloud_threshold_full_coverage_and_deterministic_id_tie(contract):
    contract = {**contract, "search_geometry": mapping(box(1, 1, 2, 2))}
    small = item(id="small", geometry=mapping(box(1, 1, 1.5, 1.5)))
    b, a = item(id="B"), item(id="A")
    result = r.sentinel_temporal_eligibility(
        "2026-08-10", "2026-08-20", contract, {"items": [small, b, a]}
    )
    assert result["metadata_candidate_count"] == 2
    assert result["best_item"]["id"] == "A"


def test_catalog_extent_cannot_broaden_frozen_dates(contract):
    result = r.sentinel_temporal_eligibility(
        "2026-08-10",
        "2026-08-20",
        contract,
        {"interval": ["2015-01-01T00:00:00Z", "2020-12-31T00:00:00Z"], "items": [item()]},
    )
    assert result["reason"] == "SENTINEL_CATALOG_METADATA_NONINTERSECTION"
    assert not result["eligible"]
    assert result["intersection_days"] == 0


def test_single_instant_intersection_is_not_empty(contract):
    result = r.sentinel_temporal_eligibility("2025-08-01", "2025-08-01", contract, {})
    assert result["temporal_window_compatible"]
    assert result["intersection_days"] == 0
    assert not result["intersection_empty"]


def test_invalid_acquisition_interval_fails(contract):
    with pytest.raises(RuntimeError, match="INVALID_ACQUISITION_INTERVAL"):
        r.sentinel_temporal_eligibility("2026-08-20", "2026-08-10", contract, {})


def test_inventory_cannot_decode_target_or_sentinel_pixels(contract, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Scientific pixel access during metadata screening")

    monkeypatch.setattr(r.r17.rasterio, "open", forbidden)
    monkeypatch.setattr(r.requests, "get", forbidden)
    monkeypatch.setattr(r.r17.subprocess, "run", forbidden)
    features = [{"attributes": {"project_id": 1, "project": "TEST", "OBJECTID": 1}}]
    records = r.screen_projects(features, [unit()], contract, {}, "OLD")
    assert len(records) == 1
    assert records[0]["sentinel_temporal"]["intersection_empty"]
    assert records[0]["target_elevation_decodes"] == 0
    assert records[0]["spectral_pixel_reads"] == 0
    assert records[0]["block_id"] is None


def test_r17_project_is_quarantined_even_with_new_synthetic_dates(contract):
    features = [{"attributes": {"project_id": 1, "project": "OLD", "OBJECTID": 1}}]
    u = unit(collect_start="2026/08/10", collect_end="2026/08/20")
    rows = r.screen_projects(features, [u], contract, {"items": [item()]}, "OLD")
    assert rows[0]["R17_PROJECT_QUARANTINED"]
    assert "R17_PROJECT_QUARANTINED" in rows[0]["rejection_reasons"]
    assert not rows[0]["eligible"]


def test_all_project_parts_preserved_and_ambiguous_identity_rejected(contract):
    a = {"attributes": {"project_id": 1, "project": "TEST", "OBJECTID": 1}}
    b = {"attributes": {"project_id": 1, "project": "TEST", "OBJECTID": 2}}
    rows = r.screen_projects([a, b], [unit()], contract, {}, "OLD")
    assert len(rows) == 1
    assert len(rows[0]["index_parts"]) == 2
    b["attributes"]["project"] = "OTHER"
    with pytest.raises(RuntimeError, match="AMBIGUOUS_PROJECT_LINEAGE"):
        r.screen_projects([a, b], [unit()], contract, {}, "OLD")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"collect_start": "2017/12/31"}, "ACQUISITION_INTERVAL_NOT_ELIGIBLE"),
        ({"workunit": "AK_TEST"}, "OUTSIDE_CONUS"),
        ({"vert_crs": ""}, "INCOMPLETE_EXPLICIT_VERTICAL_METADATA"),
        ({"p_method": "topobathy lidar"}, "NOT_TOPOGRAPHIC_LIDAR"),
    ],
)
def test_source_rules_preserve_r17_age_conus_and_realization(change, reason):
    assert reason in r.source_rejections([unit(**change)])


def test_live_candidate_cannot_be_misreported_as_zero_or_silently_retried():
    with pytest.raises(RuntimeError, match="LIVE_CANDIDATES_REQUIRE_FULL_BUILD"):
        r.seal_zero_candidates(
            {}, {}, {}, {"temporally_compatible_project_count": 1, "metadata_survivor_count": 1}
        )


def test_only_metadata_endpoint_downloads_are_permitted():
    with pytest.raises(RuntimeError, match="NON_METADATA_DOWNLOAD_FORBIDDEN"):
        r.fetch_metadata("https://example.com/B04.tif", "never.tif")


def test_r17_adapters_and_physical_channel_contract_remain_unchanged():
    # These are the sealed adapters R18 retains; no real scientific input is opened.
    assert "BLOCKED_G03_EGM2008_TRANSFORM" in inspect.getsource(r.r17.run_vertical_gate)
    assert r.r17.CHANNELS == ["B10", "Red", "Green", "Blue", "NIR", "NDVI", "B10 validity mask"]
    t, b = np.full((640, 640), 1234.56789), np.full((640, 640), 1200.12345)
    valid = np.ones((640, 640), dtype=bool)
    spectral = np.full((4, 640, 640), 0.2)
    spectral[3] = 0.8
    spectral[:, 0, 0] = np.nan
    stack, tv, truth, residual = r.r17.assemble(t, b, valid, spectral)
    assert stack.shape == (7, 640, 640)
    np.testing.assert_array_equal(stack[6], valid)
    np.testing.assert_array_equal(residual, t - b)
    assert tv.all()
    assert truth.all()
    assert stack[5, 1, 1] == (0.8 - 0.2) / (0.8 + 0.2 + 1e-6)


def test_real_zero_candidate_decision_and_isolation():
    decision = r.read(r.OUT / "decision.json")
    inventory = r.read(r.OUT / "m3_g03_r18_candidate_inventory.json")
    assert decision["M3_R18_STATUS"] == r.STATUS
    assert decision["R18_PROJECTS_SCREENED"] == len(inventory["projects"]) > 0
    assert inventory["temporally_compatible_project_count"] == 0
    assert all(not p["eligible"] for p in inventory["projects"])
    assert decision["R18_ELIGIBLE_PROJECT_BLOCK_COUNT"] == 0
    assert decision["G03_PROJECT_ID"] is None
    assert decision["G03_SENTINEL_ITEM_ID"] is None
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert all(decision[k] == 0 for k in r.r17.ZERO_KEYS)
    assert decision["G01_UNCHANGED"]
    assert decision["G02_UNCHANGED"]
    assert not decision["SPLITS_ASSIGNED"]
    assert not decision["PRODUCTION_CHANGE"]
    assert decision["NEXT_STAGE"] == r.NEXT
    for pattern in (
        "*project_contract*",
        "*block_contract*",
        "*target_manifest*",
        "*group_manifest*",
    ):
        assert not list(r.OUT.glob(pattern))


def test_offline_read_only_verifier(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline verifier attempted network, mutation or recomputation")

    class ForbiddenClock:
        now = staticmethod(forbidden)

    monkeypatch.setattr(r, "datetime", ForbiddenClock)

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r.requests, "get", forbidden)
    monkeypatch.setattr(r.requests, "post", forbidden)
    monkeypatch.setattr(r.r17.rasterio, "open", forbidden)
    monkeypatch.setattr(r.r17.subprocess, "run", forbidden)
    for function in (
        "inventory",
        "collect_metadata",
        "fetch_metadata",
        "screen_projects",
        "sentinel_temporal_eligibility",
        "reproduce_r17",
        "freeze_contract",
    ):
        monkeypatch.setattr(r, function, forbidden)
    for method in ("write_bytes", "write_text", "mkdir", "unlink"):
        monkeypatch.setattr(Path, method, forbidden)
    before = {p.name: r.receipt(p) for p in r.OUT.glob("*.json")}
    assert r.verify()["R17_ATTEMPT_UNCHANGED"]
    assert before == {p.name: r.receipt(p) for p in r.OUT.glob("*.json")}


@pytest.mark.parametrize(
    "artifact", ["m3_g03_frozen_sentinel_contract.json", "m3_g03_r18_candidate_inventory.json"]
)
def test_tampered_contract_or_inventory_is_rejected(tmp_path, artifact):
    for name in ("result_manifest.json", "decision.json", *r.ARTIFACTS):
        shutil.copy2(r.OUT / name, tmp_path / name)
    p = tmp_path / artifact
    if artifact == "m3_g03_frozen_sentinel_contract.json":
        changed = r.read(p)
        changed["interval_utc"] = "2025-05-01T00:00:00Z/2025-05-31T23:59:59Z"
        p.write_bytes(r.encode(changed))
    else:
        p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(RuntimeError, match="R18_ARTIFACT_DRIFT"):
        r.verify(tmp_path)
