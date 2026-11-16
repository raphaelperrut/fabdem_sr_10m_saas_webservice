"""R16 exact-delivery license stop, inherited seals and offline verification."""

import importlib
import inspect
import json
import shutil
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r16 = importlib.import_module("build_sr_m3_third_source_diverse_group")


@pytest.fixture(scope="module")
def decision():
    return r16.read(r16.OUT / "decision.json")


@pytest.fixture
def complete_terms():
    return {
        "exact_dataset": r16.FAMILY,
        "applicable_terms_url": "https://example.invalid/fixture-terms",
        "applicable_terms_sha256": "a" * 64,
        "scope_authenticated": True,
        "scientific_analysis": True,
        "transformation": True,
        "internal_ml_training": True,
    }


def test_exact_baseline_and_r15_result(decision):
    assert decision["BASELINE_HEAD"] == r16.HEAD
    assert decision["R15_RESULT_SHA256"] == r16.R15_SHA
    assert r16.receipt(r16.R15 / "result_manifest.json")["sha256"] == r16.R15_SHA
    assert r16.receipt(r16.R14 / "result_manifest.json")["sha256"] == r16.R14_SHA


def test_license_gate_requires_all_research_uses(complete_terms):
    assert r16.license_gate(complete_terms)
    assert not r16.license_gate({"public_access": True, "general_policy": "open"})
    for key in complete_terms:
        assert not r16.license_gate({k: v for k, v in complete_terms.items() if k != key})


@pytest.mark.parametrize("family", ["GEOSAMPA_MDT_2020", "BHGEO_MDS_2015", "BHGEO_MDT_2007"])
def test_other_families_products_and_years_cannot_grant_g03_license(complete_terms, family):
    assert not r16.license_gate({**complete_terms, "exact_dataset": family})


@pytest.mark.parametrize("right", ["scientific_analysis", "transformation", "internal_ml_training"])
def test_restrictive_or_unknown_terms_cannot_pass(complete_terms, right):
    for value in (False, None, "unknown"):
        assert not r16.license_gate({**complete_terms, right: value})


def test_real_public_route_and_exact_license_evidence(decision):
    evidence = r16.read(r16.OUT / "m3_g03_bhgeo_public_evidence.json")
    audit = r16.read(r16.OUT / "m3_g03_license_audit.json")
    assert all(row["http_status"] == 200 for row in evidence["http_receipts"][:2])
    assert evidence["selected_product_folder"] == r16.FOLDER_MDT
    assert not evidence["MDS_folder_used"]
    assert evidence["listing_rows"]
    assert all(row["listing_label"].startswith("MDT_") for row in evidence["listing_rows"])
    assert not evidence["listing_complete"]  # The HTML listing is paginated.
    assert audit["catalog_license_label"] == "Aucune licence fournie"
    assert not audit["catalog_is_exact_xyz_license"]
    assert not audit["general_policy_proves_exact_xyz_scope"]
    assert not audit["other_layer_cc_by_inherited"]
    assert not audit["commercial_deployment_rights_inferred"]
    assert not r16.license_gate(audit)
    assert decision["M3_R16_STATUS"] == "BLOCKED_G03_LICENSE"


def test_earliest_gate_stops_before_probe_and_science(decision):
    for name in r16.DOWNSTREAM:
        row = r16.read(r16.OUT / name)
        assert row["status"] == "NOT_EXECUTED"
        assert row["binding_gate"] == "BLOCKED_G03_LICENSE"
        assert row["scientific_reads"] == 0
    assert decision["G03_BLOCK_ID"] is None
    assert decision["G03_BLOCK_AREA_KM2"] is None
    assert decision["G03_TARGET_VALID_FRACTION"] is None
    assert decision["G03_FABDEM_VALID_FRACTION"] is None
    assert decision["G03_SENTINEL_VALID_FRACTION"] is None
    assert decision["G03_TARGET_FILE_COUNT"] == 0
    assert not list((r16.DATA / "group").glob("**/*.npz"))


def test_horizontal_catalog_cannot_pass_vertical_gate(decision):
    assert decision["G03_HORIZONTAL_CRS"] == "EPSG:31983_CATALOG_ONLY"
    assert decision["G03_VERTICAL_REFERENCE"] is None
    assert decision["G03_HEIGHT_TYPE"] is None
    assert decision["G03_VERTICAL_MODEL"] is None
    assert decision["G03_EGM2008_TRANSFORM_STATUS"] == "NOT_EXECUTED"


def test_family_diversity_does_not_invent_geographic_audit(decision):
    audit = r16.read(r16.OUT / "m3_g01_g02_g03_source_diversity_audit.json")
    assert audit["G03_SOURCE_FAMILY_INDEPENDENT_FROM_G01_G02"]
    assert [row["source_family"] for row in audit["groups"]] == [
        "GEOSAMPA_MDT_2020",
        "GEOSAMPA_MDT_2020",
        "BHGEO_MDT_2015",
    ]
    for pair in ("G01_G03", "G02_G03"):
        assert audit[f"{pair}_target_overlap_m2"] is None
        assert audit[f"{pair}_geographic_distance_m"] is None
    assert audit["groups"][2]["geographic_footprint"] is None
    assert not decision["G03_GROUP_ELIGIBLE"]


def test_g01_g02_preserved_and_all_splits_unassigned(decision):
    auth = r16.read(r16.OUT / "m3_g01_g02_authentication.json")
    previous = r16.read(r16.R15 / "result_manifest.json")
    assert auth["authenticated_file_count"] >= len(previous["inputs"])
    assert all(auth["closure"][p] == row for p, row in previous["inputs"].items())
    assert decision["G01_UNCHANGED"]
    assert decision["G02_UNCHANGED"]
    assert decision["G01_GROUP_ELIGIBLE"]
    assert decision["G02_GROUP_ELIGIBLE"]
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert not decision["SPLITS_ASSIGNED"]
    assert all(decision[f"{g}_SPLIT"] == "UNASSIGNED" for g in ("G01", "G02", "G03"))


def test_no_scientific_builder_or_empirical_datum_route():
    # This license-blocked stage must not expose a route around the mandatory stop.
    source = inspect.getsource(r16)
    for forbidden in ("import torch", "import rasterio", "import laspy", "import numpy"):
        assert forbidden not in source
    assert "seal(auth, audit)" in inspect.getsource(r16.main)
    assert "fetch_public" not in inspect.getsource(r16.verify)


def test_isolation_and_fallback(decision):
    assert all(decision[k] == 0 for k in r16.ZERO_KEYS)
    assert not decision["PRODUCTION_CHANGE"]
    assert not decision["EXTERNAL_CONTACT_ALLOWED"]
    assert decision["NEXT_STAGE"] == "S02_I16A_M3_G03_SOURCE_DIVERSE_ROUTE_FALLBACK"


def test_offline_read_only_verify(monkeypatch):
    import requests

    def forbidden(*args, **kwargs):
        raise AssertionError("Verification attempted network, mutation or acquisition")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(requests, "get", forbidden)
    monkeypatch.setattr(r16, "fetch_public", forbidden)
    monkeypatch.setattr(r16, "acquire_evidence", forbidden)
    monkeypatch.setattr(r16, "inherited_closure", forbidden)
    monkeypatch.setattr(r16, "save", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    before = {p.name: r16.receipt(p) for p in r16.OUT.glob("*.json")}
    assert r16.verify()["M3_R16_STATUS"] == "BLOCKED_G03_LICENSE"
    assert before == {p.name: r16.receipt(p) for p in r16.OUT.glob("*.json")}


def test_verifier_rejects_decision_tampering(tmp_path):
    for name in ("result_manifest.json", "decision.json"):
        (tmp_path / name).write_bytes((r16.OUT / name).read_bytes())
    path = tmp_path / "decision.json"
    data = json.loads(path.read_bytes())
    data["G03_GROUP_ELIGIBLE"] = True
    path.write_bytes(r16.encode(data))
    with pytest.raises(RuntimeError, match="RESULT_SEAL_DRIFT"):
        r16.verify(tmp_path)


def test_verifier_rejects_artifact_tampering(tmp_path):
    for name in ("result_manifest.json", "decision.json", *r16.ARTIFACTS):
        shutil.copy2(r16.OUT / name, tmp_path / name)
    for name in r16.ARTIFACTS:
        assert r16.receipt(tmp_path / name) == r16.receipt(r16.OUT / name)
    (tmp_path / "m3_g03_license_audit.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="ARTIFACT_DRIFT"):
        r16.verify(tmp_path)
