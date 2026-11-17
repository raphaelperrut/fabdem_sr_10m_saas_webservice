"""R19 fixed ordering, vertical realization, metadata-only access and immutable seals."""

import importlib
import shutil
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r = importlib.import_module("qualify_sr_m3_g03_brazil_source_route")


def gates():
    return {name: {"status": "PASS", "blocker": None} for name in r.GATE_ORDER}


def test_authenticated_head_parent_and_group_preservation():
    auth = r.read(r.OUT / "m3_r18_authentication.json")
    assert auth["BASELINE_HEAD"] == "48cd184b6e3a2e7ec7902f20e7581a571ef381e0"
    assert auth["R18_RESULT_SHA256"] == r.R18_SHA
    assert r.receipt(r.r18.OUT / "result_manifest.json")["sha256"] == r.R18_SHA
    assert auth["entry_worktree_clean_observed"]
    assert auth["G01_UNCHANGED"]
    assert auth["G02_UNCHANGED"]
    assert auth["G01_GROUP_ELIGIBLE"]
    assert auth["G02_GROUP_ELIGIBLE"]
    assert auth["G01_SPLIT"] == auth["G02_SPLIT"] == "UNASSIGNED"
    assert len(auth["closure"]) >= 10829


def test_baseline_refuses_a_wrong_head(monkeypatch):
    def git(*args):
        return "wrong" if args[0] == "rev-parse" else "feature/hydrology-sr-v1.1"

    monkeypatch.setattr(r.r18.r17.r16, "git", git)
    with pytest.raises(RuntimeError, match="WRONG_HEAD_OR_ORIGIN"):
        r.baseline()


def test_exact_frozen_sentinel_contract_is_preserved():
    frozen = r.read(r.OUT / "m3_g03_frozen_sentinel_contract.json")
    original = r.r18.OUT / "m3_g03_frozen_sentinel_contract.json"
    assert frozen["contract"] == r.read(original)
    assert frozen["inherited_receipt"] == r.receipt(original)
    assert not frozen["rules_changed"]
    c = frozen["contract"]
    assert c["collection"] == "sentinel-2-l2a"
    assert c["interval_utc"] == "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
    assert c["maximum_absolute_offset_days"] == 365
    assert c["cloud_cover_max_pct"] == 30
    assert c["bands"] == ["B04", "B03", "B02", "B08"]
    assert c["ranking"] == [
        "minimum_absolute_temporal_offset",
        "lower_cloud_metadata",
        "lexicographic_item_id",
    ]


@pytest.mark.parametrize("first_pass", [0, 1, 2, None])
def test_fixed_order_and_no_later_replacement(first_pass):
    visited = []

    def evaluate(candidate):
        visited.append(candidate)
        i = r.ORDER.index(candidate)
        return {
            "candidate": candidate,
            "status": "QUALIFIED" if i == first_pass else "REJECTED",
            "gates": gates(),
        }

    selected, records = r.select_in_order(evaluate)
    expected = r.ORDER if first_pass is None else r.ORDER[: first_pass + 1]
    assert visited == expected
    assert len(records) == len(expected)
    assert selected == ("NONE" if first_pass is None else r.ORDER[first_pass])


def test_no_fourth_candidate():
    with pytest.raises(RuntimeError, match="UNAUTHORIZED_CANDIDATE"):
        r.candidate_slug("FOURTH_SOURCE")


def test_earliest_blocker_follows_gate_order_and_unknown_cannot_pass():
    g = gates()
    g["vertical_realization"] = {"status": "UNKNOWN", "blocker": "AMBIGUOUS"}
    g["dataset_license"] = {"status": "UNKNOWN", "blocker": "LICENSE_UNKNOWN"}
    result = r.evaluate_gates(g)
    assert result["status"] == "REJECTED"
    assert result["earliest_blocker"] == "LICENSE_UNKNOWN"


def test_selected_source_must_be_independent_of_geosampa():
    def evaluate(candidate):
        g = gates()
        g["source_independence"]["status"] = "FAIL"
        return {"candidate": candidate, "status": "QUALIFIED", "gates": g}

    with pytest.raises(RuntimeError, match="QUALIFIED_WITHOUT_ALL_GATES"):
        r.select_in_order(evaluate)


def test_imbituba_label_does_not_prove_realization():
    assert (
        r.vertical_gate(
            {"datum_label": "Imbituba", "dataset_vertical_reference_evidence": "official-dataset"}
        )
        == "VERTICAL_REALIZATION_AMBIGUOUS"
    )


def test_horizontal_crs_does_not_prove_vertical_reference():
    assert (
        r.vertical_gate({"horizontal_crs": "EPSG:31984"}) == "VERTICAL_REFERENCE_NOT_AUTHENTICATED"
    )


def test_named_realization_still_needs_dataset_evidence_and_route():
    value = {
        "datum_label": "Imbituba",
        "effective_realization": "REALT-2018",
        "dataset_vertical_reference_evidence": "official-dataset",
        "height_type": "normal",
    }
    assert r.vertical_gate(value) == "VERTICAL_REALIZATION_AMBIGUOUS"
    value["dataset_realization_evidence"] = "official-processing-report"
    assert r.vertical_gate(value) == "EGM2008_ROUTE_NOT_PROVEN"


def test_empirical_fit_is_forbidden():
    with pytest.raises(RuntimeError, match="EMPIRICAL_VERTICAL_FIT_FORBIDDEN"):
        r.vertical_gate({"empirical_fit": True})


def test_empty_temporal_intersection_fails_without_any_pixel_access(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Scientific or network access during pure metadata eligibility")

    monkeypatch.setattr(r.r18.r17.rasterio, "open", forbidden)
    monkeypatch.setattr(r.requests, "request", forbidden)
    contract = r.read(r.OUT / "m3_g03_frozen_sentinel_contract.json")["contract"]
    result = r.r18.sentinel_temporal_eligibility("2023-12-01", "2023-12-31", contract, {})
    assert result["intersection_empty"]
    assert not result["eligible"]
    assert result["intersection_days"] == 0


@pytest.mark.parametrize("extension", ["tif", "tiff", "zip", "las", "laz", "jp2"])
def test_binary_scientific_download_is_forbidden_before_request(monkeypatch, extension):
    monkeypatch.setattr(r, "research_sequence", lambda c: None)

    def forbidden(*args, **kwargs):
        raise AssertionError("Attempted binary body request")

    monkeypatch.setattr(r.requests, "request", forbidden)
    with pytest.raises(RuntimeError, match="SCIENTIFIC_BINARY_DOWNLOAD_FORBIDDEN"):
        r.fetch_evidence(r.ORDER[0], f"https://example.com/source.{extension}", "unused")


def test_opaque_download_url_cannot_evade_content_type_guard(monkeypatch):
    class Response:
        headers = {"Content-Type": "application/zip"}

        def iter_content(self, size):
            raise AssertionError("Read forbidden binary body")

    monkeypatch.setattr(r, "research_sequence", lambda c: None)
    monkeypatch.setattr(r.requests, "request", lambda *a, **k: Response())
    with pytest.raises(RuntimeError, match="SCIENTIFIC_BINARY_CONTENT_FORBIDDEN"):
        r.fetch_evidence(r.ORDER[0], "https://example.com/download/123", "unused")


def test_head_only_proves_access_without_reading_binary_body(monkeypatch, tmp_path):
    class Response:
        headers = {"Content-Type": "image/tiff", "Content-Length": "4000000000"}
        status_code = 200
        url = "https://example.com/target.tif"

        def iter_content(self, size):
            raise AssertionError("Read body of HEAD request")

        def close(self):
            pass

    def request(method, *args, **kwargs):
        assert method == "HEAD"
        return Response()

    monkeypatch.setattr(r, "research_sequence", lambda c: None)
    monkeypatch.setattr(r, "DATA", tmp_path)
    monkeypatch.setattr(r.requests, "request", request)
    path = r.fetch_evidence(r.ORDER[0], Response.url, "headers.json", head=True)
    assert r.read(path)["Content-Length"] == "4000000000"
    assert path.stat().st_size < 1000


def test_actual_candidates_and_source_evidence_are_metadata_only():
    for candidate in r.ORDER:
        e = r.read(r.OUT / f"m3_g03_{r.candidate_slug(candidate)}_evidence.json")
        assert e["status"] == "REJECTED"
        assert e["TARGET_ELEVATION_PIXEL_READS"] == 0
        assert e["FABDEM_ELEVATION_PIXEL_READS"] == 0
        assert e["SENTINEL_SPECTRAL_PIXEL_READS"] == 0
        assert all(
            a["assets_present"] == ["red", "green", "blue", "nir"] for a in e["sentinel"]["items"]
        )
    f = r.read(r.OUT / "m3_g03_fortaleza_evidence.json")
    assert f["facts"]["raster_pixel_size_m"] == [0.5, 0.5]
    assert f["facts"]["public_raster_content_length"] == 4341691978
    assert not f["sentinel"]["compatible"]
    i = r.read(r.OUT / "m3_g03_indaiatuba_evidence.json")
    assert i["sentinel"]["compatible"] is None
    assert i["facts"]["acquisition_interval"] is None


def test_real_final_decision_and_no_build():
    d = r.read(r.OUT / "decision.json")
    assert d["M3_R19_STATUS"] == "NO_QUALIFIED_BRAZIL_G03_SOURCE"
    assert d["SELECTED_SOURCE"] == "NONE"
    assert d["SELECTED_SOURCE_CONTRACT_SHA256"] is None
    assert d["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert not d["SPLITS_ASSIGNED"]
    assert not d["G03_GROUP_ELIGIBLE"]
    assert d["NEXT_STAGE"] == "S02_I16A_M3_G03_BRAZIL_SOURCE_ROUTE_REASSESSMENT"
    assert all(d[k] == 0 for k in r.r18.r17.ZERO_KEYS)
    assert not (r.OUT / "m3_g03_selected_brazil_source_contract.json").exists()


def test_postseal_research_is_forbidden():
    with pytest.raises(RuntimeError, match="SEALED_RUN_EXISTS_USE_VERIFY"):
        r.research_sequence(r.ORDER[0])


def test_offline_read_only_verifier_and_complete_immutability(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError(
            "Verifier attempted network, mutation, model or scientific recomputation"
        )

    class ForbiddenClock:
        now = staticmethod(forbidden)

    monkeypatch.setattr(r, "datetime", ForbiddenClock)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r.requests, "request", forbidden)
    monkeypatch.setattr(r.requests, "get", forbidden)
    monkeypatch.setattr(r.r18.r17.rasterio, "open", forbidden)
    monkeypatch.setattr(r.r18.r17.subprocess, "run", forbidden)
    for name in (
        "fetch_evidence",
        "seal_result",
        "sentinel_summary",
        "vertical_gate",
        "select_in_order",
        "authenticate",
        "baseline",
    ):
        monkeypatch.setattr(r, name, forbidden)
    for name in ("write_bytes", "write_text", "mkdir", "unlink"):
        monkeypatch.setattr(Path, name, forbidden)
    before = {p.name: r.receipt(p) for p in r.OUT.glob("*.json")}
    d = r.verify()
    assert d["G01_UNCHANGED"]
    assert d["G02_UNCHANGED"]
    assert before == {p.name: r.receipt(p) for p in r.OUT.glob("*.json")}


@pytest.mark.parametrize(
    "artifact", ["m3_g03_frozen_sentinel_contract.json", "m3_g03_fortaleza_vertical_audit.json"]
)
def test_tampered_evidence_or_frozen_window_is_rejected(tmp_path, artifact):
    for name in (*r.ARTIFACTS, "decision.json", "result_manifest.json"):
        shutil.copy2(r.OUT / name, tmp_path / name)
    path = tmp_path / artifact
    value = r.read(path)
    if "sentinel_contract" in artifact:
        value["contract"]["interval_utc"] = "2023-12-01T00:00:00Z/2023-12-31T23:59:59Z"
    else:
        value["effective_realization"] = "UNAUTHENTICATED_ASSUMPTION"
    path.write_bytes(r.encode(value))
    with pytest.raises(RuntimeError, match="R19_ARTIFACT_DRIFT"):
        r.verify(tmp_path)
