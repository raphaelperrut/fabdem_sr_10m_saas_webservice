"""R16 BHGEO MDT2015 qualification, stopping at the earliest binding gate.

This run cannot authorize scientific acquisition: the exact XYZ delivery has no
authenticated applicable research license. No downstream builder is reachable.
Verification hashes saved bytes only and never acquires or reconstructs data.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R16")
OUT = ROOT / "outputs/diagnostics/S02-I16A-M3-R16-third-source-diverse-real-group/run01"
R15 = ROOT / "outputs/diagnostics/S02-I16A-M3-R15-second-real-target-group/run01"
R14 = ROOT / "outputs/diagnostics/S02-I16A-M3-R14-geosampa-gap-causal-continuous-mdt/run01"
HEAD = "1c7a0a215d758ce5f0447caf7345c2f5bb6da36b"
R15_SHA = "67651b0b6d3b36b7b6f842a9a24404c3397f5bd789042ddc1ffa382a468074de"
R14_SHA = "594cd17471d0eb98c649ddef3058030516ef4e51f7eb0b978eb1247f0f5ce22e"
RESULT_KEY = "M3_THIRD_SOURCE_DIVERSE_GROUP_RESULT_SHA256"
G01 = "M3_G01_GEOSAMPA_MDT2020_E326720_N7390300"
G02 = "M3_G02_GEOSAMPA_MDT2020_E321480_N7346470"
FAMILY = "BHGEO_MDT_2015"
AUTHORITY = "Prefeitura de Belo Horizonte / PRODABEL / BHGEO"
ACERVO = "https://prefeitura.pbh.gov.br/bhgeo/acervo-cartografico"
FOLDER_2015 = "https://drive.google.com/drive/folders/1Z3k1Y-myviV5anT8at83VT9uqMVUFLkv"
FOLDER_MDT = "https://drive.google.com/drive/folders/1lCNzaPZjPoSdYhwUyZ5ABKvs381ExpHn"
CATALOG = "https://ckan.pbh.gov.br/fr/dataset/mapa-altimetrico-2015"
STATUS = "BLOCKED_G03_LICENSE"
ALLOWED = {
    "scripts/build_sr_m3_third_source_diverse_group.py",
    "tests/unit/test_sr_m3_third_source_diverse_group.py",
    "docs/V1_1_S02_M3_THIRD_SOURCE_DIVERSE_REAL_GROUP.md",
}
ZERO_KEYS = (
    "REAL_MODEL_FORWARDS",
    "M3_TRAINING_STEPS",
    "OPTIMIZER_STEPS",
    "PEC_REFERENCE_ELEVATION_READS",
    "I15_TARGET_READS",
    "M3_CONFIRM_SCIENTIFIC_READS",
    "EMAILS_SENT",
    "MESSAGES_SENT",
    "PROVIDER_CONTACT_ACTIONS",
    "G03_TARGET_ELEVATION_READS",
    "G03_TARGET_DOWNLOAD_BYTES",
)
DOWNSTREAM = (
    "m3_g03_source_probe.json",
    "m3_g03_vertical_reference.json",
    "m3_g03_candidate_inventory.json",
    "m3_g03_block_contract.json",
    "m3_g03_source_manifest.json",
    "m3_g03_target_manifest.json",
    "m3_g03_vertical_transform_contract.json",
    "m3_g03_fabdem_manifest.json",
    "m3_g03_sentinel_manifest.json",
    "m3_g03_group_manifest.json",
    "m3_g03_group_statistics.json",
)
ARTIFACTS = (
    "m3_g01_g02_authentication.json",
    "m3_g03_bhgeo_public_evidence.json",
    "m3_g03_license_audit.json",
    "m3_g01_g02_g03_source_diversity_audit.json",
    *DOWNSTREAM,
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def receipt(path):
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat()
    require(
        (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
        f"FILE_CHANGED_DURING_HASH: {path}",
    )
    return {"sha256": digest.hexdigest(), "bytes": after.st_size, "mtime_ns": after.st_mtime_ns}


def save(path, value):
    require(not path.exists(), f"IMMUTABLE_OUTPUT_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode(value))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def baseline():
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(git("rev-parse", ref) == HEAD, f"BASELINE_DRIFT: {ref}")
    # Entry was independently observed clean before creating these three R16 files.
    changes = git("status", "--porcelain", "--untracked-files=all")
    require(all(line[3:] in ALLOWED for line in changes.splitlines()), "UNRELATED_WORKTREE_CHANGE")


def inherited_closure():
    """Authenticate both result graphs and unassigned groups, without array decoding."""
    closure = {}
    for directory, digest, key in (
        (R15, R15_SHA, "M3_SECOND_REAL_GROUP_RESULT_SHA256"),
        (R14, R14_SHA, "M3_GEOSAMPA_CONTINUOUS_MDT_RESULT_SHA256"),
    ):
        manifest_path = directory / "result_manifest.json"
        require(receipt(manifest_path)["sha256"] == digest, "PREREQUISITE_RESULT_DRIFT")
        manifest = read(manifest_path)
        require(
            read(directory / "decision.json") == {**manifest["decision"], key: digest},
            "PREREQUISITE_DECISION_DRIFT",
        )
        for path, expected in manifest["inputs"].items():
            if path in closure:
                require(closure[path] == expected, "CONFLICTING_INHERITED_RECEIPTS")
            closure[path] = expected
        for name, expected in manifest["artifacts"].items():
            closure[(directory / name).as_posix()] = expected
        for name in ("result_manifest.json", "decision.json"):
            closure[(directory / name).as_posix()] = receipt(directory / name)
    decision = read(R15 / "decision.json")
    require(
        decision["M3_R15_STATUS"] == "PASS_SECOND_REAL_GROUP_BUILT"
        and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "R15_NOT_ELIGIBLE",
    )
    for directory, name, identity in (
        (R14, "m3_g01_group_manifest.json", G01),
        (R15, "m3_g02_group_manifest.json", G02),
    ):
        group = read(directory / name)
        if identity == G01:
            require(group["split_assignment"] is None, "G01_SPLIT_ASSIGNMENT_DRIFT")
        require(
            group["GROUP_ID"] == identity
            and group["GROUP_ELIGIBLE"] is True
            and decision["G01_SPLIT" if identity == G01 else "G02_SPLIT"] == "UNASSIGNED"
            and ("SPLIT" not in group or group["SPLIT"] == "UNASSIGNED"),
            "IMMUTABLE_GROUP_IDENTITY_DRIFT",
        )
    check_receipts(closure, "G01_G02_INPUT_DRIFT")
    return closure


def check_receipts(closure, label):
    for number, (path, expected) in enumerate(closure.items(), 1):
        require(receipt(Path(path)) == expected, f"{label}: {path}")
        if number % 2000 == 0:
            print(f"{label}: authenticated {number}/{len(closure)}", flush=True)


def fetch_public(url, filename):
    """Persist anonymous public HTTP bytes and status; never use a connected account."""
    import requests

    response = requests.get(url, timeout=(20, 60))
    path = DATA / "public_evidence" / filename
    require(not path.exists(), f"IMMUTABLE_OUTPUT_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    row = {
        "requested_url": url,
        "resolved_url": response.url,
        "http_status": response.status_code,
        "retrieved_utc": datetime.now(UTC).isoformat(),
        "path": path.as_posix(),
        **receipt(path),
        "content_type": response.headers.get("Content-Type"),
        "anonymous": True,
        "login": False,
    }
    save(path.with_suffix(path.suffix + ".receipt.json"), row)
    return row


def folder_rows(raw):
    """Inventory only the public HTML listing; do not claim pagination completeness."""
    rows = []
    for row in re.findall(r"<tr\b.*?</tr>", raw, re.S):
        ids = re.findall(r'data-id="([^"]+)"', row)
        labels = re.findall(r'aria-label="([^"]+)"', row)
        if ids and labels:
            rows.append({"file_id": ids[0], "listing_label": html.unescape(labels[0])})
    return rows


def license_gate(evidence):
    """Public access and another product's CC BY cannot grant this dataset's rights."""
    rights = ("scientific_analysis", "transformation", "internal_ml_training")
    return (
        evidence.get("exact_dataset") == FAMILY
        and bool(evidence.get("applicable_terms_url"))
        and bool(evidence.get("applicable_terms_sha256"))
        and evidence.get("scope_authenticated") is True
        and all(evidence.get(right) is True for right in rights)
    )


def acquire_evidence():
    rows = [
        fetch_public(FOLDER_2015, "bhgeo_2015_folder.html"),
        fetch_public(FOLDER_MDT, "bhgeo_2015_mdt_folder.html"),
        fetch_public(ACERVO, "pbh_acervo_http.html"),
        fetch_public(CATALOG, "pbh_altimetrico_http.html"),
        fetch_public("https://dados.pbh.gov.br/termo-de-uso.html", "pbh_terms_http.html"),
        fetch_public(
            "https://dados.pbh.gov.br/api/3/action/package_search?q=MDT",
            "pbh_catalog_mdt_http.html",
        ),
    ]
    require(all(row["http_status"] == 200 for row in rows[:2]), "PUBLIC_FOLDER_ACCESS_FAILED")
    parent = Path(rows[0]["path"]).read_text(encoding="utf-8")
    require(
        "1lCNzaPZjPoSdYhwUyZ5ABKvs381ExpHn" in parent and "MDT" in parent and "MDS" in parent,
        "PUBLIC_DELIVERY_IDENTITY_DRIFT",
    )
    listing = folder_rows(Path(rows[1]["path"]).read_text(encoding="utf-8"))
    require(
        listing and all(row["listing_label"].startswith("MDT_") for row in listing),
        "AMBIGUOUS_TARGET_LISTING",
    )
    # Captures are web-tool extracts/search-index responses, never raw live HTML.
    captures = []
    for path in sorted((OUT / "public_evidence").glob("web_*.json")):
        destination = DATA / "public_evidence" / path.name
        require(not destination.exists(), "IMMUTABLE_EVIDENCE_EXISTS")
        destination.write_bytes(path.read_bytes())
        captures.append({"path": destination.as_posix(), **receipt(destination)})
    require(len(captures) == 4, "MISSING_WEB_EVIDENCE_CAPTURES")
    captured_text = "\n".join(Path(row["path"]).read_text(encoding="utf-8") for row in captures)
    require(
        "Aucune licence fournie" in captured_text and "31983" in captured_text,
        "MISSING_CATALOG_LICENSE_EVIDENCE",
    )
    save(
        OUT / "m3_g03_bhgeo_public_evidence.json",
        {
            "source_family": FAMILY,
            "authority": AUTHORITY,
            "year": 2015,
            "official_landing_page": ACERVO,
            "official_download_resource": FOLDER_2015,
            "selected_product_folder": FOLDER_MDT,
            "MDS_folder_used": False,
            "public_access": "PASS_ANONYMOUS_FOLDER_LISTING",
            "http_receipts": rows,
            "web_tool_captures": captures,
            "evidence_kind_warning": (
                "Web-tool extracts include search-index snapshots; live PBH HTTP 403 retained."
            ),
            "terrain_evidence": "PBH identifies separate MDT/MDS laser-survey products for 2015.",
            "municipal_mapping_evidence": (
                "PBH describes municipal products; actual MDT coverage not established."
            ),
            "horizontal_evidence": (
                "Official 2015 altimetric catalog specifies EPSG:31983; XYZ header not inspected."
            ),
            "format_from_listing_only": "XYZ",
            "listing_rows": listing,
            "listing_complete": False,
            "point_artifact_downloaded": False,
        },
    )
    audit = {
        "exact_dataset": FAMILY,
        "catalog_title": "Mapa Altimetrico 2015",
        "catalog_url": CATALOG,
        "catalog_license_label": "Aucune licence fournie",
        "catalog_relationship": (
            "2015 LiDAR-derived terrain catalog directs users to the MDT/MDS archive."
        ),
        "catalog_is_exact_xyz_license": False,
        "general_policy": (
            "PBH open-data terms discuss reuse and dataset-specific additional terms."
        ),
        "general_policy_proves_exact_xyz_scope": False,
        "applicable_terms_url": None,
        "applicable_terms_sha256": None,
        "scope_authenticated": False,
        "scientific_analysis": None,
        "transformation": None,
        "internal_ml_training": None,
        "public_access_substitutes_for_license": False,
        "other_layer_cc_by_inherited": False,
        "commercial_deployment_rights_inferred": False,
        "status": "NOT_AUTHENTICATED_FOR_EXACT_XYZ_DELIVERY",
        "reason": (
            "No authenticated terms covering the exact 2015 MDT XYZ delivery and all "
            "required research uses."
        ),
        "evidence_limits": (
            "Indexed official catalog explicitly has no supplied license; live "
            "catalog/terms return 403. No claim of legal prohibition."
        ),
    }
    require(not license_gate(audit), "REQUIRES_NEW_STAGE_IF_LICENSE_EVIDENCE_CHANGES")
    save(OUT / "m3_g03_license_audit.json", audit)
    return audit


def seal(auth, audit):
    for name in DOWNSTREAM:
        save(
            OUT / name,
            {
                "status": "NOT_EXECUTED",
                "binding_gate": STATUS,
                "reason": (
                    "Stopped before source probe or scientific reads by exact-delivery license "
                    "gate."
                ),
                "scientific_reads": 0,
            },
        )
    groups = []
    for directory, filename, identity in (
        (R14, "m3_g01_group_manifest.json", G01),
        (R15, "m3_g02_group_manifest.json", G02),
    ):
        group = read(directory / filename)
        groups.append(
            {
                "group_id": identity,
                "custodian": "PMSP / GeoSampa",
                "source_family": "GEOSAMPA_MDT_2020",
                "survey_year": 2020,
                "survey_project": "GeoSampa MDT2020",
                "contractor": None,
                "horizontal_reference": "EPSG:31983",
                "vertical_lineage": (
                    "Imbituba / MAPGEO2015 to ellipsoidal intermediate to EGM2008; inherited "
                    "sealed R14/R15 contracts"
                ),
                "target_construction_method": (
                    "R14 continuous Delaunay TIN, mean of >=95/100 internal nodes"
                ),
                "geographic_footprint": group["grid"],
                "split": "UNASSIGNED",
                "eligible": True,
            }
        )
    groups.append(
        {
            "group_id": None,
            "custodian": AUTHORITY,
            "source_family": FAMILY,
            "survey_year": 2015,
            "survey_project": "PBH laser aerolevantamento 2015",
            "contractor": None,
            "horizontal_reference": "EPSG:31983 (catalog only)",
            "vertical_lineage": None,
            "target_construction_method": None,
            "geographic_footprint": None,
            "split": "UNASSIGNED",
            "eligible": False,
        }
    )
    save(
        OUT / "m3_g01_g02_g03_source_diversity_audit.json",
        {
            "groups": groups,
            "G03_SOURCE_FAMILY_INDEPENDENT_FROM_G01_G02": True,
            "scope": (
                "Distinct custodians, products and survey years; G03 block not selected or "
                "eligible."
            ),
            "G01_G03_target_overlap_m2": None,
            "G02_G03_target_overlap_m2": None,
            "G01_G03_geographic_distance_m": None,
            "G02_G03_geographic_distance_m": None,
            "geographic_audit_status": "NOT_EXECUTED_NO_G03_FOOTPRINT",
            "contractor_independence_proven": False,
        },
    )
    decision = {
        "M3_R16_STATUS": STATUS,
        "BASELINE_HEAD": HEAD,
        "R15_RESULT_SHA256": R15_SHA,
        "G01_GROUP_ID": G01,
        "G02_GROUP_ID": G02,
        "G03_GROUP_ID": None,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "G03_TARGET_SOURCE_FAMILY": FAMILY,
        "G03_TARGET_SOURCE_AUTHORITY": AUTHORITY,
        "G03_TARGET_YEAR": 2015,
        "G03_SOURCE_REPRESENTATION": "XYZ_LISTING_ONLY_UNPROBED",
        "G03_LICENSE": None,
        "G03_RESEARCH_USE_STATUS": audit["status"],
        "G03_HORIZONTAL_CRS": "EPSG:31983_CATALOG_ONLY",
        "G03_VERTICAL_REFERENCE": None,
        "G03_HEIGHT_TYPE": None,
        "G03_VERTICAL_MODEL": None,
        "G03_EGM2008_TRANSFORM_STATUS": "NOT_EXECUTED",
        "G03_BLOCK_ID": None,
        "G03_BLOCK_AREA_KM2": None,
        "G03_TARGET_FILE_COUNT": 0,
        "G03_TARGET_VALID_FRACTION": None,
        "G03_FABDEM_TILE_IDS": [],
        "G03_FABDEM_VALID_FRACTION": None,
        "G03_SENTINEL_ITEM_IDS": [],
        "G03_SENTINEL_TEMPORAL_OFFSET_DAYS": None,
        "G03_SENTINEL_VALID_FRACTION": None,
        "G03_GROUP_ELIGIBLE": False,
        "G03_SOURCE_FAMILY_INDEPENDENT_FROM_G01_G02": True,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        **dict.fromkeys(ZERO_KEYS, 0),
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "binding_detail": audit["reason"],
        "secondary_unresolved": [
            "Exact 2015 vertical lineage and reproducible EGM2008 operation",
            "XYZ source probe, actual footprint and contiguous 40.96 km2 block",
            "Target, FABDEM and temporal Sentinel support",
        ],
        "NEXT_STAGE": "S02_I16A_M3_G03_SOURCE_DIVERSE_ROUTE_FALLBACK",
    }
    # Rehash the immutable closure after all R16 evidence writes.
    check_receipts(auth["closure"], "G01_G02_FINAL_PRESERVATION")
    inputs = dict(auth["closure"])
    for path in sorted(DATA.rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    script = ROOT / "scripts/build_sr_m3_third_source_diverse_group.py"
    inputs[script.as_posix()] = receipt(script)
    for path in sorted((OUT / "public_evidence").glob("*.json")):
        inputs[path.as_posix()] = receipt(path)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_THIRD_SOURCE_DIVERSE_GROUP.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(STATUS, digest, flush=True)


def verify(out=OUT):
    """Offline, read-only: inspect seals and bytes, never decode scientific inputs."""
    manifest = read(out / "result_manifest.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    decision = read(out / "decision.json")
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    require(manifest["schema"] == "M3_THIRD_SOURCE_DIVERSE_GROUP.v1", "SCHEMA_DRIFT")
    require(set(manifest["artifacts"]) == set(ARTIFACTS), "ARTIFACT_SET_DRIFT")
    check_receipts(
        {(out / name).as_posix(): row for name, row in manifest["artifacts"].items()},
        "ARTIFACT_DRIFT",
    )
    check_receipts(manifest["inputs"], "INPUT_DRIFT")
    require(
        decision["M3_R16_STATUS"] == STATUS
        and decision["BASELINE_HEAD"] == HEAD
        and decision["R15_RESULT_SHA256"] == R15_SHA,
        "DECISION_IDENTITY_DRIFT",
    )
    auth = read(out / "m3_g01_g02_authentication.json")
    require(
        auth["closure"]
        and all(manifest["inputs"].get(p) == row for p, row in auth["closure"].items()),
        "INHERITED_CLOSURE_DROPPED",
    )
    require(not license_gate(read(out / "m3_g03_license_audit.json")), "LICENSE_GATE_DRIFT")
    for name in DOWNSTREAM:
        require(read(out / name)["status"] == "NOT_EXECUTED", f"GATE_BYPASS: {name}")
    for key in ZERO_KEYS:
        require(decision[key] == 0, f"ISOLATION_FAILURE: {key}")
    require(
        decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
        and decision["G01_GROUP_ELIGIBLE"]
        and decision["G02_GROUP_ELIGIBLE"]
        and decision["G01_UNCHANGED"]
        and decision["G02_UNCHANGED"]
        and not decision["G03_GROUP_ELIGIBLE"]
        and not decision["SPLITS_ASSIGNED"]
        and not decision["EXTERNAL_CONTACT_ALLOWED"]
        and not decision["PRODUCTION_CHANGE"],
        "ELIGIBILITY_OR_ISOLATION_DRIFT",
    )
    require(
        all(decision[f"{g}_SPLIT"] == "UNASSIGNED" for g in ("G01", "G02", "G03")), "SPLIT_DRIFT"
    )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_EXISTS_USE_VERIFY")
    baseline()
    closure = inherited_closure()
    auth = {
        "BASELINE_HEAD": HEAD,
        "R15_RESULT_SHA256": R15_SHA,
        "R14_RESULT_SHA256": R14_SHA,
        "entry_worktree_clean_observed": True,
        "allowed_R16_changes_only": True,
        "G01_GROUP_ID": G01,
        "G02_GROUP_ID": G02,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "closure": closure,
        "authenticated_file_count": len(closure),
        "scientific_array_decoding": False,
    }
    save(OUT / "m3_g01_g02_authentication.json", auth)
    audit = acquire_evidence()
    seal(auth, audit)


if __name__ == "__main__":
    main()
