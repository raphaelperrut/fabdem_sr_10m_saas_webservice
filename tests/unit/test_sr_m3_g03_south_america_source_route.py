"""R20 ordering, frozen temporal rules, authenticated bytes and isolation."""

import ast
import importlib
import json
import shutil
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r = importlib.import_module("qualify_sr_m3_g03_south_america_source_route")


def frozen():
    return r.read(r.R19 / "m3_g03_frozen_sentinel_contract.json")["contract"]


def passing(candidate):
    return {
        "candidate": candidate,
        "status": "QUALIFIED",
        "earliest_blocker": None,
        "gates": {g: {"status": "PASS", "blocker": None} for g in r.GATE_ORDER},
        "source_family_independent_of_GeoSampa": True,
        "sentinel": {"compatible": True},
        "vertical": {
            "dataset_vertical_reference_evidence": "official-dataset-report",
            "dataset_realization_evidence": "official-processing-report",
            "height_type": "orthometric",
            "vertical_datum": "EGM2008",
            "effective_realization": "EGM2008",
            "reproducible_route": True,
            "route_steps": ["identity in EGM2008 metres"],
        },
    }


def test_head_r19_and_immutable_groups():
    auth = r.read(r.OUT / "m3_r19_authentication.json")
    assert auth["BASELINE_HEAD"] == r.HEAD == "ef6dbc36c5bc607e9711f83fd299ad92e40710be"
    assert auth["R19_RESULT_SHA256"] == r.R19_SHA
    assert r.receipt(r.R19 / "result_manifest.json")["sha256"] == r.R19_SHA
    assert auth["closure"] == r.inherited_closure()
    assert auth["G01_UNCHANGED"]
    assert auth["G02_UNCHANGED"]
    assert auth["G01_SPLIT"] == auth["G02_SPLIT"] == "UNASSIGNED"
    assert len(auth["closure"]) > 10895


def test_actual_baseline_and_only_authorized_files():
    r.baseline()


def test_wrong_head_rejected(monkeypatch):
    monkeypatch.setattr(
        r, "git", lambda *a: "wrong" if a[0] == "rev-parse" else "feature/hydrology-sr-v1.1"
    )
    with pytest.raises(RuntimeError, match="WRONG_HEAD"):
        r.baseline()


def test_wrong_r19_rejected(monkeypatch):
    monkeypatch.setattr(r, "receipt", lambda p: {"sha256": "wrong"})
    with pytest.raises(RuntimeError, match="R19_RESULT_DRIFT"):
        r.inherited_closure()


def test_contract_preserved_exactly():
    saved = r.read(r.OUT / "m3_g03_frozen_sentinel_contract.json")
    assert saved["contract"] == frozen()
    assert saved["inherited_receipt"] == r.receipt(r.R19 / "m3_g03_frozen_sentinel_contract.json")
    assert saved["rules_changed"] is False
    assert frozen()["interval_utc"] == "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
    assert frozen()["bands"] == ["B04", "B03", "B02", "B08"]
    assert frozen()["cloud_cover_max_pct"] == 30
    assert frozen()["maximum_absolute_offset_days"] == 365


@pytest.mark.parametrize("winner", [0, 1, 2, None])
def test_fixed_order_and_first_pass_stops(winner):
    visited = []

    def evaluate(candidate):
        visited.append(candidate)
        e = passing(candidate)
        if r.ORDER.index(candidate) != winner:
            e["status"] = "REJECTED"
        return e

    selected, _ = r.select_in_order(evaluate)
    assert visited == (r.ORDER if winner is None else r.ORDER[: winner + 1])
    assert selected == ("NONE" if winner is None else r.ORDER[winner])


def test_no_fourth_candidate():
    with pytest.raises(RuntimeError, match="UNAUTHORIZED_CANDIDATE"):
        r.slug("GEM-15")


@pytest.mark.parametrize("status", ["FAIL", "UNKNOWN"])
def test_sentinel_failure_stops_before_every_later_gate(status):
    calls = []

    def evaluate(name):
        calls.append(name)
        return {"status": status, "blocker": "TEMPORAL_BLOCKER"}

    value = r.evaluate_gates(evaluate)
    assert calls == ["Sentinel_metadata"]
    assert value["earliest_blocker"] == "TEMPORAL_BLOCKER"
    assert all(value["gates"][g]["status"] == "NOT_REACHED" for g in r.GATE_ORDER[1:])


def test_every_gate_stops_at_earliest_blocker():
    for index, gate in enumerate(r.GATE_ORDER):
        calls = []

        def evaluate(name, failure=gate, visited=calls):
            visited.append(name)
            return (
                {"status": "UNKNOWN", "blocker": failure}
                if name == failure
                else {
                    "status": "PASS",
                    "blocker": None,
                }
            )

        value = r.evaluate_gates(evaluate)
        assert calls == r.GATE_ORDER[: index + 1]
        assert value["earliest_blocker"] == gate


@pytest.mark.parametrize(
    "interval",
    [
        ["2025-01-01T00:00:00Z", "2025-03-31T23:59:59Z"],
        ["2017-01-01T00:00:00Z", "2018-12-31T23:59:59Z"],
    ],
)
def test_conservative_temporal_nonintersection(interval):
    value = r.temporal_gate(
        {"acquisition_envelope": interval, "official_acquisition_evidence": "official-report"},
        frozen(),
    )
    assert value["status"] == "FAIL"
    assert value["compatible"] is False
    assert value["all_possible_reference_dates_excluded"]
    assert not value["item_query_performed"]
    assert value["items"] == []


def test_catalog_year_is_not_a_flight_interval():
    value = r.temporal_gate({"catalog_year": 2025}, frozen())
    assert value["compatible"] is None
    assert value["blocker"] == "ACQUISITION_INTERVAL_NOT_AUTHENTICATED"


def test_overlapping_envelope_never_manufactures_sentinel_pass():
    value = r.temporal_gate(
        {
            "acquisition_envelope": ["2025-01-01T00:00:00Z", "2025-12-31T23:59:59Z"],
            "official_acquisition_evidence": "hypothetical-survey-envelope",
        },
        frozen(),
    )
    assert value["status"] == "UNKNOWN"
    assert value["compatible"] is None


@pytest.mark.parametrize("crs", ["Datum WGS84 / UTM 18N", "SIRGAS2000", "EPSG:9377"])
def test_horizontal_crs_never_authenticates_vertical(crs):
    assert r.vertical_gate({"horizontal_crs": crs}) == "VERTICAL_REFERENCE_NOT_AUTHENTICATED"


def test_datum_label_alone_does_not_prove_realization_or_route():
    value = {
        "dataset_vertical_reference_evidence": "official-datum-label",
        "vertical_datum": "EGM2008",
    }
    assert r.vertical_gate(value) == "VERTICAL_REALIZATION_AMBIGUOUS"
    value.update(
        {
            "height_type": "orthometric",
            "effective_realization": "EGM2008",
            "dataset_realization_evidence": "official-production-report",
        }
    )
    assert r.vertical_gate(value) == "EGM2008_ROUTE_NOT_PROVEN"


def test_empirical_vertical_fit_forbidden():
    with pytest.raises(RuntimeError, match="EMPIRICAL_VERTICAL_FIT_FORBIDDEN"):
        r.vertical_gate({"empirical_fit": True})


def test_selected_source_independent_of_geosampa():
    def evaluate(candidate):
        value = passing(candidate)
        value["source_family_independent_of_GeoSampa"] = False
        return value

    with pytest.raises(RuntimeError, match="GEOSAMPA_INDEPENDENCE_REQUIRED"):
        r.select_in_order(evaluate)


def test_qualified_claim_requires_every_gate():
    def evaluate(candidate):
        value = passing(candidate)
        value["gates"]["scientific_download"]["status"] = "UNKNOWN"
        return value

    with pytest.raises(RuntimeError, match="QUALIFIED_WITHOUT_ALL_GATES"):
        r.select_in_order(evaluate)


@pytest.mark.parametrize(
    "url",
    [
        "https://ideca.gov.co/target.tif",
        "https://ideca.gov.co/archive.zip",
        "https://ideca.gov.co/wcs?request=GetCoverage",
        "https://ideca.gov.co/exportImage",
        "https://ideca.gov.co/wms?request=GetMap",
        "https://example.com/metadata.json",
    ],
)
def test_only_official_documents_can_be_fetched(url):
    with pytest.raises(RuntimeError):
        r.public_url(r.ORDER[0], url)


def test_no_scientific_read_or_model_imports():
    tree = ast.parse(
        (r.ROOT / "scripts/qualify_sr_m3_g03_south_america_source_route.py").read_text()
    )
    imports = {
        n.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for n in node.names
    }
    assert not imports.intersection({"rasterio", "numpy", "torch", "xarray", "osgeo", "PIL"})
    decision = r.read(r.OUT / "decision.json")
    assert all(decision[k] == 0 for k in r.ZERO_KEYS)
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert not decision["SPLITS_ASSIGNED"]
    assert not decision["PRODUCTION_CHANGE"]


def test_saved_rejections_leave_later_gates_unreached():
    for candidate in r.ORDER:
        e = r.read(r.OUT / f"m3_g03_{r.slug(candidate)}_evidence.json")
        assert e["status"] == "REJECTED"
        assert e["gates"]["Sentinel_metadata"]["status"] != "PASS"
        assert all(e["gates"][g]["status"] == "NOT_REACHED" for g in r.GATE_ORDER[1:])
        assert e["vertical"]["transformations_executed"] == 0


def test_verify_is_read_only_offline_with_no_acquisition(monkeypatch):
    checked = []
    original_open = Path.open

    def guarded_open(path, mode="r", *args, **kwargs):
        assert not any(flag in mode for flag in "wax+")
        return original_open(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network, writing or acquisition during verify")

    # The exact CLI performs the full opaque-byte closure check separately.
    # This unit test checks its orchestration while forbidding side effects.
    monkeypatch.setattr(r, "baseline", lambda: None)
    monkeypatch.setattr(r, "check_receipts", lambda closure: checked.append(closure))
    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(r, "fetch_evidence", forbidden)
    monkeypatch.setattr(r, "authenticate", forbidden)
    monkeypatch.setattr(r, "save", forbidden)
    value = r.verify()
    assert value["SELECTED_SOURCE"] == "NONE"
    assert len(checked) == 2
    assert len(checked[0]) > 10895


def test_seal_tampering_is_rejected(tmp_path, monkeypatch):
    shutil.copy(r.OUT / "result_manifest.json", tmp_path)
    decision = r.read(r.OUT / "decision.json")
    decision["REAL_MODEL_FORWARDS"] = 1
    (tmp_path / "decision.json").write_text(json.dumps(decision))
    monkeypatch.setattr(r, "baseline", lambda: None)
    with pytest.raises(RuntimeError, match="RESULT_SEAL_DRIFT"):
        r.verify(tmp_path)


def test_hash_detects_changed_opaque_bytes(tmp_path):
    path = tmp_path / "opaque.bin"
    path.write_bytes(b"original")
    closure = {path.as_posix(): r.receipt(path)}
    path.write_bytes(b"changed!")
    with pytest.raises(RuntimeError, match="INPUT_DRIFT"):
        r.check_receipts(closure)


def test_sealed_run_refuses_further_research():
    with pytest.raises(RuntimeError, match="SEALED_RUN_USE_VERIFY"):
        r.sequence(r.ORDER[0])
