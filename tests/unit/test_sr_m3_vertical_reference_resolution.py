"""Tests for exact provenance and isolation in the M3-R2 datum audit."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
audit = importlib.import_module("resolve_sr_m3_vertical_reference")
LOCAL_SHA = "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"


@pytest.fixture
def product():
    return {
        "family": "FathomDEM",
        "version": "v1.0",
        "authoritative": True,
        "horizontal_crs": "EPSG:4326",
        "vertical_reference": "EGM2008",
        "vertical_crs": "EPSG:3855",
        "stored_unit": "cm",
        "physical_unit": "m",
        "nodata_semantics": "documented mask",
    }


def delivered():
    return {
        "family": "FathomDEM",
        "version": "v1.0",
        "local_horizontal_crs": "EPSG:3857",
        "source_horizontal_crs": "EPSG:4326",
        "local_vertical_reference": "EGM2008",
        "local_vertical_crs": "EPSG:3855",
        "local_stored_unit": "cm",
        "local_physical_unit": "m",
        "local_nodata_semantics": "documented mask",
        "tile_ids": ["tile-a"],
    }


@pytest.fixture
def reconstruction():
    return {
        **delivered(),
        "official_manifest_authenticated": True,
        "historical_process_authenticated": True,
        "vertical_reference_preserved": True,
        "target_local_sha256": LOCAL_SHA,
        "frozen_contract_sha256": "b" * 64,
        "authenticated_tile_sha256": {"tile-a": "a" * 64},
        "same_dimensions": True,
        "same_crs": True,
        "same_transform": True,
        "same_nodata_mask": True,
        "max_abs_valid_raw_difference": 0,
    }


def test_authentication_exact_ancestry_and_local_bytes():
    receipts = audit.authenticate()
    assert audit.HEAD == "d0872a85cb13f43d6ffac65558a6d1ce94c5beef"
    assert receipts["R0_DESIGN"]["sha256"] == (
        "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
    )
    assert receipts["M3_R1_MANIFEST"]["sha256"] == (
        "e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65"
    )
    assert receipts["R2_RESULT"]["sha256"] == (
        "c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7"
    )
    assert receipts["FATHOM"]["sha256"] == LOCAL_SHA


def test_egm2008_and_cm_compatibility_is_p1_only(product):
    result = audit.resolve_lineage(product, LOCAL_SHA, compatible=True)
    assert result == {"grade": "P1_PRODUCT_COMPATIBLE", "resolved": False, "identity": None}
    decision = audit.decide(result, [])
    assert decision["FATHOM_VERTICAL_REFERENCE_STATUS"] == "UNRESOLVED"
    assert decision["M3_R2_STATUS"] == "BLOCKED_VERTICAL_REFERENCE"


@pytest.mark.parametrize("byte_identity", [False, True])
def test_exact_reconstruction_can_establish_p3(product, reconstruction, byte_identity):
    if byte_identity:
        reconstruction["reconstructed_sha256"] = LOCAL_SHA
        reconstruction.pop("same_nodata_mask")
    result = audit.resolve_lineage(product, LOCAL_SHA, reconstruction=reconstruction)
    assert result["grade"] == "P3_REPRODUCIBLE_LINEAGE"
    assert result["identity"]["tile_ids"] == ["tile-a"]
    assert result["identity"]["horizontal_crs"] == "EPSG:3857"
    decision = audit.decide(result, [])
    assert decision["M3_R2_STATUS"] == "PASS_CURRENT_FATHOM_DATUM_RESOLVED"
    assert decision["FATHOM_VERTICAL_REFERENCE_STATUS"] == "RESOLVED"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_abs_valid_raw_difference", 1e-8),
        ("same_transform", False),
        ("same_nodata_mask", False),
        ("official_manifest_authenticated", False),
        ("historical_process_authenticated", False),
        ("vertical_reference_preserved", False),
        ("frozen_contract_sha256", "not-a-hash"),
        ("authenticated_tile_sha256", {"other-tile": "a" * 64}),
        ("local_vertical_crs", "EPSG:3857"),
        ("local_physical_unit", None),
        ("version", "v2.0"),
        ("family", "FABDEM"),
        ("family", "Copernicus DEM"),
    ],
)
def test_reconstruction_requires_exact_identity_and_lineage(product, reconstruction, field, value):
    result = audit.resolve_lineage(
        product,
        LOCAL_SHA,
        partial=True,
        reconstruction={**reconstruction, field: value, "rmse": 1e-15},
    )
    assert result["grade"] == "P2_LOCAL_LINEAGE_PARTIAL"
    assert not result["resolved"]
    assert audit.decide(result, [])["M3_R2_STATUS"] == "BLOCKED_PENDING_SUPPLIER_EVIDENCE"


@pytest.mark.parametrize("direct", [True, False])
def test_supplier_manifest_must_bind_to_local_delivery(product, direct):
    supplier = {**delivered(), "authority_verified": True, "delivery_id": "immutable-delivery-1"}
    if direct:
        supplier["local_sha256"] = LOCAL_SHA
    else:
        supplier.update(custody_local_sha256=LOCAL_SHA, custody_delivery_id="immutable-delivery-1")
    assert audit.resolve_lineage(product, LOCAL_SHA, supplier=supplier)["grade"] == (
        "P3_SUPPLIER_AUTHENTICATED"
    )
    assert not audit.resolve_lineage(
        product,
        LOCAL_SHA,
        supplier={**supplier, "authority_verified": False},
    )["resolved"]
    assert not audit.resolve_lineage(
        product,
        "0" * 64,
        supplier=supplier,
    )["resolved"]


def test_horizontal_web_mercator_cannot_be_a_vertical_datum(product, reconstruction):
    assert audit.HORIZONTAL_WEB_MERCATOR == "EPSG:3857"
    assert audit.VERTICAL_EGM2008 == "EPSG:3855"
    product["vertical_crs"] = audit.HORIZONTAL_WEB_MERCATOR
    reconstruction["local_vertical_crs"] = audit.HORIZONTAL_WEB_MERCATOR
    assert not audit.resolve_lineage(product, LOCAL_SHA, reconstruction=reconstruction)["resolved"]


def test_authenticated_research_replacement_does_not_unlock_current_input(product):
    candidate = {
        **product,
        "id": "AUTHENTICATED_TEST_RELEASE",
        "official_release": True,
        "bare_earth": True,
        "license_allows_proposed_research": True,
        "coverage_and_tile_identity_authenticated": True,
        "resolution_m": 30,
    }
    lineage = audit.resolve_lineage(product, LOCAL_SHA, compatible=True)
    result = audit.decide(lineage, [candidate])
    assert result["M3_R2_STATUS"] == "PASS_AUTHENTICATED_REPLACEMENT_AVAILABLE"
    assert result["AUTHENTICATED_REPLACEMENT_ID"] == candidate["id"]
    assert not result["CURRENT_FATHOM_USABLE_FOR_M3"]
    assert not result["DEPLOYMENT_INPUT_MATCH"]
    assert result["MIGRATION_REQUIRED_FOR_REPLACEMENT"]
    assert not audit.replacement_ready({**candidate, "bare_earth": False})
    assert not audit.replacement_ready({**candidate, "nodata_semantics": None})
    assert not audit.replacement_ready({**candidate, "resolution_m": None})


def test_operational_scale_masks_before_one_conversion():
    import numpy as np

    fathom_values = importlib.import_module("fathom_values")
    values = fathom_values.FathomValues(
        np.array([0, 124, -32768], dtype=np.int32),
        np.array([True, True, True]),
    )
    output = fathom_values.convert_fathom_raw_to_meters(values, nodata=-32768)
    np.testing.assert_allclose(output.values, [0, 1.24, np.nan])
    assert output.application_count == 1
    with pytest.raises(ValueError, match="RAW"):
        fathom_values.convert_fathom_raw_to_meters(output)


@pytest.mark.parametrize(
    "path",
    [
        "referencias/amapa/locked.tif",
        "referencias/rio_grande_do_sul/locked.tif",
        "S02-I15/run01/targets.npy",
        "credentials.json",
        "PowerShell_history.txt",
    ],
)
def test_inventory_excludes_locked_and_private_paths(path):
    assert not audit.eligible_path(audit.DATA / path)


def test_run_verify_is_read_only_and_scientifically_isolated():
    files = [audit.REPORT, *audit.OUT.iterdir(), audit.FATHOM]
    before = [path.stat().st_mtime_ns for path in files]
    result = subprocess.run(
        [
            sys.executable,
            str(audit.ROOT / "scripts/resolve_sr_m3_vertical_reference.py"),
            "--verify",
        ],
        cwd=audit.ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    verify = json.loads(result.stdout)
    assert verify["VERIFY_STATUS"] == "PASS"
    assert verify["READ_ONLY"]
    assert verify["sealed_file_count"] == 9
    assert verify["M3_DATUM_RESOLUTION_RESULT_SHA256"] == audit.RESULT_SHA
    assert all(
        verify[key] == 0
        for key in (
            "WEB_REQUESTS",
            "DOWNLOADS",
            "RECONSTRUCTIONS",
            "MODEL_FORWARDS",
            "MODEL_TRAINING",
            "PEC_READS",
            "I15_TARGET_READS",
        )
    )
    assert [path.stat().st_mtime_ns for path in files] == before
    decision = audit.read(audit.OUT / "decision.json")
    assert {key: decision[key] for key in audit.ISOLATION} == audit.ISOLATION
    assert decision["FATHOM_VERTICAL_REFERENCE"] is None
    assert decision["AUTHENTICATED_REPLACEMENT_ID"] is None
    assert decision["SUPPLIER_CONFIRMATION"] == "PENDING"
    assert decision["GPU_MEMORY_PROBE_STATUS"] == "PENDING_ISOLATED_ENVIRONMENT"


def test_verify_refuses_changed_report(tmp_path):
    report = tmp_path.resolve() / "report.md"
    report.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA_MISMATCH: report.md"):
        audit.verify(audit.OUT, report, audit.RESULT_SHA, audit.REPORT_SHA, {})
