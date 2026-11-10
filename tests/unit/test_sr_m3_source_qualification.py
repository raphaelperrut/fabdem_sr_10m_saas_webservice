"""R1 authentication, fail-closed source qualification, and synthetic state-machine tests."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
qualification = importlib.import_module("qualify_sr_m3_sources")


def test_authenticates_exact_current_baseline_and_frozen_r0():
    q = qualification
    design, a1, receipts = q.authenticate()
    assert (
        q.HEAD
        == q.r0.git("rev-parse", "HEAD")
        == q.r0.git("rev-parse", "refs/remotes/origin/feature/hydrology-sr-v1.1")
        == "36d8e94c12a29a5947722325c8974ea002c9296f"
    )
    assert receipts["R0_DESIGN"]["sha256"] == (
        "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
    )
    assert receipts["R2_RESULT"]["sha256"] == (
        "c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7"
    )
    assert receipts["M2_CHECKPOINT"]["sha256"] == (
        "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
    )
    assert receipts["FATHOM"]["sha256"] == (
        "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"
    )
    assert design["decision"]["M3_R0_STATUS"] == "PASS_DESIGN_ONLY"
    assert (a1["width"], a1["blocks"], a1["trainable_parameters"]) == (264, 20, 25_120_393)


@pytest.mark.parametrize("region", ["amapa", "rio_grande_do_sul"])
def test_reserved_pec_roots_cannot_be_opened_even_for_metadata(region, monkeypatch):
    def forbidden_open(*_args, **_kwargs):
        pytest.fail("Locked source reached the file opener")

    monkeypatch.setattr(Path, "open", forbidden_open)
    path = Path("D:/teste_fathom_SR/referencias") / region / "locked.tif"
    with pytest.raises(ValueError, match="LOCKED_PEC_OR_I15_PATH"):
        qualification.receipt(path)


def test_i15_paths_are_not_receipt_inputs():
    with pytest.raises(ValueError, match="LOCKED_PEC_OR_I15_PATH"):
        qualification.receipt(qualification.r0.DIAGNOSTICS / "S02-I15-holdout/target.tif")


@pytest.fixture
def good_source():
    return {
        "native_resolution_m": 5,
        "product_type": "DTM",
        "horizontal_crs": "EPSG:31982",
        "horizontal_units": "m",
        "vertical_units": "m",
        "vertical_datum_status": "AUTHENTICATED",
        "nodata_verified": True,
        "fathom_intersection_km2": 120,
        "sentinel_feasible": True,
        "lineage_independent_of_fathom": True,
        "research_license_confirmed": True,
        "vertical_compatibility_verified": True,
    }


def test_qualified_five_meter_dtm(good_source):
    assert qualification.source_blockers(good_source) == []
    assert qualification.resolution_class(2.5) == "EXCELLENT"
    assert qualification.resolution_class(5) == "GOOD"
    assert qualification.resolution_class(10) == "ACCEPTABLE"
    assert qualification.resolution_class(12) == "INELIGIBLE"


@pytest.mark.parametrize(
    ("key", "value", "blocker"),
    [
        ("native_resolution_m", 12, "NATIVE_RASTER_RESOLUTION"),
        ("vertical_datum_status", "UNRESOLVED", "SOURCE_VERTICAL_DATUM"),
        ("vertical_datum_status", "CONTRADICTORY", "SOURCE_VERTICAL_DATUM"),
        ("vertical_compatibility_verified", False, "FATHOM_VERTICAL_COMPATIBILITY"),
        ("fathom_intersection_km2", 0, "REAL_FATHOM_OVERLAP"),
        ("sentinel_feasible", False, "SENTINEL"),
        ("sentinel_feasible", None, "SENTINEL"),
        ("vertical_units", None, "VERTICAL_UNITS"),
        ("nodata_verified", False, "NODATA"),
        ("product_type", "DSM", "BARE_EARTH_TERRAIN"),
    ],
)
def test_hard_source_gate(good_source, key, value, blocker):
    assert qualification.source_blockers({**good_source, key: value}) == [blocker]


def test_resolvable_datum_can_pass_if_conversion_is_verified(good_source):
    assert (
        qualification.source_blockers({**good_source, "vertical_datum_status": "RESOLVABLE"}) == []
    )


def groups(count):
    return [
        {
            "group_id": str(index),
            "geographically_isolated": True,
            "possible_roles": ["TRAIN", "DEV", "CONFIRM"],
            "dev_blocks": 4,
            "confirm_blocks": 4,
        }
        for index in range(count)
    ]


def test_three_group_r1_floor_does_not_relax_r0_role_requirements():
    q = qualification
    two, three, ten = (q.split_feasibility(groups(count)) for count in (2, 3, 10))
    assert not two["R1_THREE_GROUP_FLOOR_MET"]
    assert three["R1_THREE_GROUP_FLOOR_MET"]
    assert not three["SIMULTANEOUS_R0_SPLIT_FEASIBLE"]
    assert ten["SIMULTANEOUS_R0_SPLIT_FEASIBLE"]
    assert ten["required_groups_by_role"] == {"TRAIN": 2, "DEV": 6, "CONFIRM": 2}
    assert ten["final_assignment"] is None
    memory = {"A1_MEMORY_STATUS": "PASS", "cpu_batch1_functional": False}
    assert q.decision_status("AUTHENTICATED", 2, 2, two, memory)[0] == (
        "PASS_PARTIAL_BLOCKED_SPLIT_DIVERSITY"
    )
    assert q.decision_status("AUTHENTICATED", 10, 10, ten, memory)[0] == "PASS_QUALIFIED"
    assert q.decision_status("UNRESOLVED", 10, 10, ten, memory)[0] == "BLOCKED_VERTICAL_REFERENCE"


def test_rejects_random_patches_duplicate_groups_and_incompatible_roles():
    q = qualification
    with pytest.raises(ValueError, match="RANDOM_PATCH_SPLIT_FORBIDDEN"):
        q.split_feasibility(groups(10), method="RANDOM_PATCH")
    with pytest.raises(ValueError, match="DUPLICATE_SOURCE_GROUP"):
        q.split_feasibility(groups(3) + groups(2))
    roles = groups(10)
    for row in roles[6:]:
        row["possible_roles"] = ["TRAIN"]
    result = q.split_feasibility(roles)
    assert result["TRAIN_FEASIBLE"]
    assert result["DEV_FEASIBLE"]
    assert result["CONFIRM_FEASIBLE"]
    assert not result["SIMULTANEOUS_R0_SPLIT_FEASIBLE"]


@pytest.mark.parametrize(
    ("batches", "cuda", "expected"),
    [
        ([(1, "PASS", False)], True, ("PASS", 1, False)),
        ([(1, "FAIL", True)], True, ("FAIL", 0, False)),
        ([(1, "PASS", False), (2, "FAIL", True)], True, ("PASS", 1, False)),
        ([(1, "PASS", False)], False, ("GPU_NOT_AVAILABLE", 1, True)),
        ([(1, "FAIL", False)], False, ("TECHNICAL_FAILURE", 0, False)),
    ],
)
def test_memory_status_state_machine(batches, cuda, expected):
    rows = [
        {"batch": batch, "optimizer_allocation": state, "oom": oom} for batch, state, oom in batches
    ]
    assert qualification.memory_status(rows, cuda) == expected


def test_frozen_a1_instantiation_has_expected_counts_and_support():
    import torch

    q = qualification
    spec = q.r0.architecture_contract()[q.r0.A1]
    with torch.device("meta"), torch.no_grad():
        model = q.a1_model(spec)
        assert len(model.blocks) == 20
        assert model.stem.out_channels == 264
        assert sum(p.numel() for p in model.parameters()) == 25_120_393
        assert model(torch.empty(2, 7, 160, 160)).shape == (2, 1, 160, 160)


def test_real_receipt_and_cli_verify_are_read_only():
    q = qualification
    paths = sorted(q.OUT.iterdir())
    before = {path: path.stat().st_mtime_ns for path in paths}
    result = subprocess.run(
        [sys.executable, str(q.ROOT / "scripts/qualify_sr_m3_sources.py"), "--verify"],
        cwd=q.ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    audit = json.loads(result.stdout)
    assert audit["VERIFY_STATUS"] == "PASS"
    assert audit["READ_ONLY"]
    assert audit["sealed_file_count"] == 8
    assert audit["authenticated_input_file_count"] == 12
    assert audit["M3_SOURCE_QUALIFICATION_RESULT_SHA256"] == q.EXPECTED_RESULT_SHA
    assert all(
        audit[k] == 0
        for k in (
            "DOWNLOADS",
            "WEB_DISCOVERY",
            "MEMORY_PROBES",
            "REAL_MODEL_FORWARDS",
            "REFERENCE_ELEVATION_READS",
            "I15_TARGET_READS",
            "SCIENTIFIC_RECOMPUTATIONS",
        )
    )
    assert before == {path: path.stat().st_mtime_ns for path in paths}
    decision = q.read(q.OUT / "decision.json")
    assert {key: decision[key] for key in q.ISOLATION} == q.ISOLATION
    assert decision["M3_R1_STATUS"] == "BLOCKED_VERTICAL_REFERENCE"
    assert decision["SOURCE_ELIGIBLE_COUNT"] == 0
    assert decision["QUALIFIED_SOURCE_IDS"] == []
    assert decision["A1_MEMORY_STATUS"] == "GPU_NOT_AVAILABLE"
    assert decision["A1_MAX_TESTED_BATCH_PASS"] == 1
    assert decision["NEXT_STAGE"] == q.SOURCE_NEXT


def test_seal_detects_tampering_and_refuses_overwrite(tmp_path):
    q = qualification
    artifacts = dict.fromkeys(q.ARTIFACT_NAMES, {"elevation_download_receipts": []})
    out = tmp_path.resolve() / "run01"
    decision = q.seal(out, artifacts, {"M3_R1_STATUS": "BLOCKED_VERTICAL_REFERENCE"}, {})
    sha = decision["M3_SOURCE_QUALIFICATION_RESULT_SHA256"]
    assert q.verify(out, sha, {})["VERIFY_STATUS"] == "PASS"
    with pytest.raises(ValueError, match="REFUSE_EXISTING_OR_REDIRECTED_RUN"):
        q.seal(out, artifacts, {}, {})
    (out / "qualified_sources.json").write_text('{"eligible":true}', encoding="utf-8")
    with pytest.raises(ValueError, match="OUTPUT_RECEIPT_MISMATCH"):
        q.verify(out, sha, {})


def test_catalog_geometry_does_not_certify_band_validity():
    q = qualification
    audit = q.read(q.OUT / "fathom_sentinel_overlap_audit.json")
    assert audit["catalog"]["status"] == "CATALOG_QUERY_COMPLETE"
    assert len(audit["catalog"]["pages"]) == 2
    assert len(audit["catalog"]["items"]) == 37
    sigsc = audit["coverage"]["SIGSC_MDT"]
    assert sigsc["fathom_intersection_km2"] > 50_000
    assert sigsc["sentinel"]["selected_catalog_id"]
    assert sigsc["sentinel"]["probe_footprint_covered_fraction"] == pytest.approx(1)
    assert sigsc["sentinel"]["actual_joint_valid_fraction"] is None
    assert sigsc["sentinel"]["feasible"] is None
    assert audit["coverage"]["PE3D_MDT"]["fathom_intersection_km2"] == 0
