"""R9 public provenance gates, scientific isolation and offline seal verification."""

import copy
import importlib
import shutil
import socket
import sys
from pathlib import Path
from urllib import request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r9 = importlib.import_module("resolve_sr_m3_geobases_public_vertical_lineage")


@pytest.fixture
def preserving():
    return {
        "official": True,
        "public": True,
        "authenticated": True,
        "resource_id": r9.TARGET_ID,
        "evidence_grade": "E3_OFFICIAL_PROCESS_ARTIFACT",
        "published_vertical_statement": True,
        "vertical_reference": "IMBITUBA_MAPGEO2010_LINEAGE",
        "height_type": "orthometric per source terminology",
        "direct_z_interpolation": True,
        "vertical_operation": "NONE",
        "sources": [
            {
                "family": family,
                "dataset_id": f"synthetic-{family}",
                "version": "test-only-v1",
                "z_field": "Cota",
                "vertical_authenticated": True,
                "vertical_reference": "IMBITUBA_MAPGEO2010_LINEAGE",
            }
            for family in ("contour", "spot_height")
        ],
    }


def test_exact_head_and_baseline_authentication():
    assert r9.HEAD == "dd39891e6aaa848dd5438f88ea54c70fa822da25"
    receipts, prior, opaque = r9.authenticate()
    assert prior[r9.r8.RESULT_KEY] == r9.r8.RESULT_SHA
    assert len(receipts) > 40
    assert opaque
    assert all(Path(p).suffix.lower() in {".tif", ".zip", ".rar", ".ckpt"} for p in opaque)


def test_synthetic_public_code_preserving_authenticated_source_z_permits_l3(preserving):
    result = r9.evaluate([preserving])
    assert result["status"] == r9.PASS
    assert result["lineage"] == r9.L3
    assert result["vertical_reference"] == "IMBITUBA_MAPGEO2010_LINEAGE"
    assert result["v3"] is False


@pytest.mark.parametrize("resource", [r9.NORTH_ID, r9.r8.MAPES_ID, None])
def test_north_and_generic_mapes_cannot_replace_south(preserving, resource):
    preserving["resource_id"] = resource
    assert r9.evaluate([preserving])["status"] == r9.BLOCKED


@pytest.mark.parametrize("reference", ["SIRGAS2000", "EPSG:31984", "metres", None, ""])
def test_horizontal_crs_and_metres_do_not_resolve_vertical_datum(preserving, reference):
    preserving["vertical_reference"] = reference
    assert r9.evaluate([preserving])["lineage"] == r9.L2


@pytest.mark.parametrize(
    "key",
    [
        "official",
        "public",
        "authenticated",
        "published_vertical_statement",
        "direct_z_interpolation",
    ],
)
def test_missing_authority_or_preservation_never_passes(preserving, key):
    preserving[key] = False
    assert r9.evaluate([preserving])["status"] == r9.BLOCKED


@pytest.mark.parametrize(
    "change",
    [
        "source_reference",
        "source_identity",
        "source_version",
        "source_field",
        "source_auth",
        "incompatible",
    ],
)
def test_both_exact_source_semantics_required(preserving, change):
    s = preserving["sources"][1]
    if change == "incompatible":
        s["vertical_reference"] = "EGM96"
    else:
        field = {
            "source_reference": "vertical_reference",
            "source_identity": "dataset_id",
            "source_version": "version",
            "source_field": "z_field",
            "source_auth": "vertical_authenticated",
        }[change]
        s[field] = None
    assert r9.evaluate([preserving])["lineage"] == r9.L2


def test_source_link_and_reprojection_description_remain_l2(preserving):
    preserving["evidence_grade"] = "E2_OFFICIAL_PROCESS_DESCRIPTION"
    preserving["description"] = "Derived from contours and spot heights; reprojected to SIRGAS2000"
    assert r9.evaluate([preserving])["lineage"] == r9.L2


def test_exact_public_transformation_records_actual_destination(preserving):
    preserving.update(
        vertical_operation="DOCUMENTED_TRANSFORM",
        vertical_reference="EGM2008",
        direct_z_interpolation=False,
        operation={
            "source": "IMBITUBA_MAPGEO2010_LINEAGE",
            "destination": "EGM2008",
            "model": "synthetic-only model",
            "version": "synthetic-only-v1",
            "workflow": "synthetic-only reproducible operation; no scientific execution",
        },
    )
    result = r9.evaluate([preserving])
    assert result["status"] == r9.PASS
    assert result["vertical_reference"] == "EGM2008"
    assert result["v3"] is False
    preserving["operation"].pop("version")
    assert r9.evaluate([preserving])["status"] == r9.BLOCKED


def test_conflicting_explicit_official_vertical_references_block(preserving):
    other = copy.deepcopy(preserving)
    other["vertical_reference"] = "EGM96"
    assert r9.evaluate([preserving, other])["status"] == r9.CONFLICT
    other["resource_id"] = r9.NORTH_ID
    assert r9.evaluate([preserving, other])["status"] == r9.PASS


def test_numerical_target_base_fitting_hard_fails():
    with pytest.raises(ValueError, match="EMPIRICAL_TARGET_BASE_FIT_FORBIDDEN"):
        r9.evaluate([], empirical_fit=True)


def test_sealed_live_result_never_uses_synthetic_evidence_or_external_contact():
    decision = r9.r3.read(r9.OUT / "decision.json")
    assert decision["M3_R9_STATUS"] == r9.BLOCKED
    assert decision["GEOBASES_5M_VERTICAL_LINEAGE_GRADE"] == r9.L2
    assert decision["GEOBASES_NATIVE_VERTICAL_GRADE"] == "V0_UNRESOLVED"
    assert decision["GEOBASES_EGM2008_COMPATIBILITY"] == "PARTIAL"
    assert decision["NEXT_STAGE"] == r9.STRATEGY
    assert all(decision[k] == v for k, v in r9.LOCKS.items())
    assert all(decision[k] == 0 for k in r9.ZERO_KEYS)
    assert decision["MAPES_CONTOUR_DATASET_ID"] is None
    assert decision["MAPES_SPOT_HEIGHT_DATASET_ID"] is None
    assert decision["NEW_L3_QUALIFYING_EVIDENCE_COUNT"] == 0
    for path in list(r9.OUT.iterdir()) + list(r9.DATA.rglob("*")):
        assert not any(
            word in path.name.lower()
            for word in ("provider", "email", "contact", "response_schema")
        )


def test_source_audit_distinguishes_candidate_ids_from_generator_inputs():
    audit = r9.source_audit()
    assert len(audit["datasets"]) == 6
    assert all(not row["exact_generator_input"] for row in audit["datasets"])
    south = next(row for row in audit["datasets"] if row["layer"] == "Curva_de_Nivel_ES_Parte_03")
    assert south["resource_id"] == "52e7cf6c-8e9b-43bb-ba1a-9143077f0d8f"
    assert south["z_field"] == "Cota"
    spot = next(row for row in audit["datasets"] if row["layer"] == "Pontos_Cotados_ES_Parte_03")
    assert {"name": "cota", "type": "xsd:double"} in spot["fields"]
    assert spot["resource_id"] is None


def test_verify_offline_read_only_and_preserves_input_hash_size_mtime(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden network, mutation or scientific action")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(request, "urlopen", forbidden)
    monkeypatch.setattr(r9.r8, "urlopen", forbidden)
    receipts, _, _ = r9.authenticate()
    before = {p: r9.r1.receipt(p) for p in receipts}
    before.update({p: r9.r1.receipt(p) for p in r9.OUT.iterdir()})
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    monkeypatch.setattr(Path, "rename", forbidden)
    result = r9.verify_run(receipts)
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["READ_ONLY"] is True
    assert result["sealed_artifact_count"] == 6
    assert result["external_contact_count"] == 0
    assert all(result[k] == 0 for k in r9.ZERO_KEYS)
    assert before == {p: r9.r1.receipt(p) for p in before}


def test_verify_rejects_corrupted_artifact(tmp_path):
    for source in r9.OUT.iterdir():
        shutil.copy2(source, tmp_path / source.name)
    (tmp_path / r9.LINEAGE).write_bytes(b"{}")
    with pytest.raises(ValueError, match="R9_ARTIFACT_DRIFT"):
        r9.verify_run({}, out=tmp_path)


@pytest.mark.parametrize("name", ["PEC", "M3_CONFIRM", "S02-I15-closed"])
def test_protected_scientific_paths_remain_locked(name):
    with pytest.raises(ValueError, match="LOCKED_"):
        r9.r3.safe_path(r9.DATA / name / "target.tif")
