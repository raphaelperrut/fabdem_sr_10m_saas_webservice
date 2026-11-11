"""R10 strategy gates, frozen geometry, public-only access and offline integrity."""

import copy
import importlib
import shutil
import socket
import sys
from pathlib import Path
from urllib import request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r10 = importlib.import_module("decide_sr_m3_target_source_strategy")


@pytest.fixture
def routes():
    sp = r10.r3.read(r10.OUT / r10.SP)
    pe = r10.r3.read(r10.OUT / r10.PE)
    return r10.strategy_rows(sp, pe)


def test_exact_baseline_and_sealed_historical_closure():
    assert r10.HEAD == "5dc9bbdb000130b0e341349ed90372a05d34aa72"
    receipts, prior, requirements = r10.authenticate()
    assert len(receipts) >= 90
    assert prior[r10.r9.RESULT_KEY] == r10.r9.RESULT_SHA
    assert requirements["splits"]["min_train_groups"] == 2
    assert requirements["splits"]["min_dev_groups"] == 6
    assert requirements["splits"]["min_confirm_groups"] == 2
    assert requirements["splits"]["min_blocks_each_of_dev_and_confirm"] == 8


def test_exactly_one_primary_at_most_one_distinct_contingency(routes):
    selected = r10.select(routes)
    assert selected["status"] == r10.PASS
    assert selected["primary"] == "GEOSAMPA_MDT"
    assert selected["contingency"] is None
    assert selected["ranked_viable"] == ["GEOSAMPA_MDT"]


def test_unchanged_geobases_cannot_win_even_with_maximum_scores(routes):
    routes[0]["scores"] = dict.fromkeys(routes[0]["scores"], 3)
    routes[1]["hard_blockers"] = ["Synthetic hard failure"]
    result = r10.select(routes)
    assert result["primary"] is None
    assert result["status"] == "BLOCKED_NO_VIABLE_INTERNAL_ROUTE"


def test_proven_hard_failure_cannot_win_by_score(routes):
    routes[1]["hard_blockers"] = ["Synthetic incompatible research license"]
    assert r10.select(routes)["primary"] is None


def test_lexicographic_selection_is_not_hardcoded_to_geosampa_or_score_sum(routes):
    pe = routes[2]
    pe.update(hard_blockers=[], terrain_status="PASS", resolution_status="PASS")
    pe["scores"]["VERTICAL_REFERENCE_SCORE"] = 3
    pe["scores"]["PROVENANCE_SCORE"] = 3
    # Lower arithmetic sum still wins on preregistered vertical resolvability.
    assert sum(pe["scores"].values()) < sum(routes[1]["scores"].values())
    result = r10.select(routes)
    assert result["primary"] == "PE3D"
    assert result["contingency"] == "GEOSAMPA_MDT"


@pytest.mark.parametrize("product", ["MDS", "MDSN", "DSM", "NORMALIZED_OBJECT_HEIGHT"])
def test_mds_and_normalized_surfaces_are_not_terrain_targets(product):
    assert not r10.terrain_gate(product)


@pytest.mark.parametrize("product", ["MDT", "DTM", "BARE_EARTH"])
def test_explicit_terrain_product_semantics_may_pass(product):
    assert r10.terrain_gate(product)


def test_map_scale_never_substitutes_for_resolution():
    assert r10.resolution_gate(map_scale=5000) == "UNRESOLVED"
    assert r10.resolution_gate(pixel_m=0.5, map_scale=5000) == "PASS"
    assert r10.resolution_gate(pixel_m=30) == "HARD_FAIL"


@pytest.mark.parametrize(
    "evidence",
    [
        {"free_access": True},
        {"authenticated": True, "license": "CC-BY-SA-4.0", "scope": "SOFTWARE"},
        {"authenticated": False, "license": "CC-BY-SA-4.0", "scope": "DATA"},
    ],
)
def test_free_access_or_software_license_cannot_authorize_training_reuse(evidence):
    assert r10.reuse_gate(evidence) == "UNRESOLVED"


def test_authenticated_cc_by_sa_data_statement_preserves_obligations():
    assert (
        r10.reuse_gate({"authenticated": True, "scope": "DATA", "license": "CC-BY-SA-4.0"})
        == "PASS_WITH_ATTRIBUTION_SHARE_ALIKE"
    )
    sp = r10.r3.read(r10.OUT / r10.SP)
    assert len(sp["license"]["obligations"]) == 3
    assert sp["license"]["model_weights_or_combined_stack_rights"] == "NOT_DECIDED_BY_R10"


@pytest.mark.parametrize("count", [0, 1, 2, 3])
def test_systemic_redesign_requires_three_strong_independent_families(count):
    rows = [
        {
            "family": str(i),
            "terrain": "PASS",
            "resolution": "PASS",
            "area": "PASS",
            "access_license": "PASS",
            "primarily_vertical_blocked": True,
        }
        for i in range(count)
    ]
    triggered, families = r10.systemic_trigger(rows)
    assert triggered == (count >= 3)
    assert len(families) == count


def test_duplicate_or_weak_families_do_not_trigger_s5():
    strong = {
        "family": "one",
        "terrain": "PASS",
        "resolution": "PASS",
        "area": "PASS",
        "access_license": "PASS",
        "primarily_vertical_blocked": True,
    }
    weak = {**strong, "family": "weak", "resolution": "UNRESOLVED"}
    assert r10.systemic_trigger([strong, strong, weak])[0] is False


def test_wrong_fabdem_release_is_rejected(routes):
    routes[1]["fabdem_release"] = "FABDEM+"
    with pytest.raises(ValueError, match="FABDEM_RELEASE_DRIFT"):
        r10.select(routes)


def test_score_scale_and_exact_six_strategy_classes_are_enforced(routes):
    invalid = copy.deepcopy(routes)
    invalid[1]["scores"]["PROVENANCE_SCORE"] = 2.5
    with pytest.raises(ValueError, match="INVALID_SCORE"):
        r10.select(invalid)
    with pytest.raises(ValueError, match="STRATEGY_CLASS_DRIFT"):
        r10.select(routes[:-1])


def test_deterministic_index_window_archive_cost_and_catalog_reuse():
    sp, pe = r10.geometry_plan()
    assert sp["core_area_km2"] == 40.96
    assert sp["buffer_m"] == 2240
    assert sp["total_required_tile_ids"] == ["S024W047"]
    assert sp["new_tile_count"] == 1
    assert sp["new_archive_count"] == sp["published_zip_bytes"] == 0
    assert sp["published_required_archive_bytes"] == {"S30W050-S20W040_FABDEM_V1-2.zip": 1097127704}
    assert sp["current_r3_overlap_area_km2"] == 0
    assert sp["r7_prospective_geobases_overlap"] is False
    assert sp["capacity_municipal_full_blocks"] == 15
    assert sp["capacity_municipal_buffered_blocks"] == 4
    assert sp["sentinel"]["items"]
    assert sp["sentinel"]["actual_joint_pixel_validity"] is None
    assert sp["potential_geographic_groups"] == sp["potential_acquisition_families"] == 1
    assert pe["core_area_km2"] == 40.96
    assert pe["total_required_tile_ids"] == ["S008W036"]
    assert pe["published_zip_bytes"] == 692517452
    assert pe["new_archive_count"] == 1
    assert pe["sentinel_status"] == "FAILED_CATALOG"


def test_prescreen_does_not_mix_2017_2020_or_assign_v3():
    sp = r10.r3.read(r10.OUT / r10.SP)
    assert sp["selected_dataset"] == "GEOSAMPA_MDT_2020"
    assert sp["2017"]["dataset_id"] != sp["2020"]["dataset_id"]
    assert sp["2017"]["vertical_status"] == "KNOWN_OTHER_UNRESOLVED"
    assert sp["2020"]["vertical_status"] == "KNOWN_OTHER_RESOLVABLE"
    assert sp["geometry"]["actual_eligible_groups"] == 0
    assert not sp["access"]["programmatic_target_download_verified"]
    assert sp["access"]["actual_terrain_files_downloaded"] == 0


def test_pe3d_retains_registration_and_token_limits_without_contact_fallback():
    pe = r10.r3.read(r10.OUT / r10.PE)
    assert pe["service_error"]["code"] == 499
    assert pe["license"] is None
    assert pe["resolution_status"] == "UNRESOLVED"
    assert pe["external_contact_or_login_authorized"] is False


def test_sealed_decision_has_no_scientific_acquisition_or_production_change():
    decision = r10.r3.read(r10.OUT / "decision.json")
    assert decision["M3_R10_STATUS"] == r10.PASS
    assert decision["PRIMARY_TARGET_FAMILY"] == "GEOSAMPA_MDT_2020"
    assert decision["NEXT_STAGE"] == r10.NEXT_SP
    assert decision["CURRENT_ELIGIBLE_TARGET_GROUP_COUNT"] == 0
    assert decision["PRIMARY_ROUTE_HARD_BLOCKER_COUNT"] == 0
    assert decision["PRIMARY_ROUTE_UNRESOLVED_FIELD_COUNT"] == 6
    assert decision["GEOBASES_RESELECTED"] is False
    assert decision["VERTICAL_DATUM_INVARIANT_REDESIGN_TRIGGER"] is False
    assert all(decision[k] == v for k, v in r10.LOCKS.items())
    assert decision["PUBLIC_METADATA_HTTP_ATTEMPTS"] > 0


def test_verify_offline_and_read_only_preserves_hash_size_mtime(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden network or mutation")

    receipts, prior, dr = r10.authenticate()
    before = {p: r10.r1.receipt(p) for p in receipts}
    before.update({p: r10.r1.receipt(p) for p in r10.OUT.iterdir()})
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(request, "urlopen", forbidden)
    monkeypatch.setattr(r10.r7, "urlopen", forbidden)
    monkeypatch.setattr(r10.r8, "urlopen", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    monkeypatch.setattr(Path, "rename", forbidden)
    result = r10.verify_run(receipts, prior, dr)
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["READ_ONLY"] is True
    assert result["sealed_artifact_count"] == 6
    assert result["WEB_REQUESTS"] == result["DOWNLOADS"] == 0
    assert before == {p: r10.r1.receipt(p) for p in before}


def test_verify_rejects_corrupted_sealed_artifact(tmp_path):
    for source in r10.OUT.iterdir():
        shutil.copy2(source, tmp_path / source.name)
    (tmp_path / r10.SP).write_bytes(b"{}")
    with pytest.raises(ValueError, match="R10_ARTIFACT_DRIFT"):
        r10.verify_run({}, {}, {}, out=tmp_path)


def test_generation_refuses_existing_seal():
    with pytest.raises(ValueError, match="OUTPUT_ALREADY_EXISTS"):
        r10.seal_run({}, {}, {})


@pytest.mark.parametrize("name", ["PEC", "M3_CONFIRM", "S02-I15-closed"])
def test_scientific_reference_paths_remain_locked(name):
    with pytest.raises(ValueError, match="LOCKED_"):
        r10.r3.safe_path(r10.DATA / name / "target.tif")
