"""Medellín pragmatic G03 attempt; preserve Bogotá and the complete G01/G02 closure."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import build_sr_m3_g03_pragmatic as bogota

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-PRAGMATIC-G03-MEDELLIN")
HEAD = "30cb15ed45dad5e89d65e89529715d9076987811"
BOGOTA_SHA = "10965be4151bd470502aca399bd5f0a7e61db96fd894ef9ccc14616590607f06"
SOURCE = "MEDELLIN_DTM_2025"
RESULT_KEY = "M3_G03_PRAGMATIC_SECOND_RESULT_SHA256"
ALLOWED = {
    "docs/V1_1_S02_M3_G03_PRAGMATIC_SECOND_CANDIDATE.md",
    "scripts/build_sr_m3_g03_pragmatic_second_candidate.py",
    "tests/unit/test_sr_m3_g03_pragmatic_second_candidate.py",
}
ARTIFACTS = (
    "g03_medellin_authentication.json",
    "g03_medellin_source_evidence.json",
    "g03_medellin_block_contract.json",
    "g03_medellin_vertical_decision.json",
    "g03_medellin_sentinel_selection.json",
    "g03_medellin_build_manifest.json",
    "g03_medellin_empirical_validation.json",
)
read, encode, receipt, require, save = (
    bogota.read,
    bogota.encode,
    bogota.receipt,
    bogota.require,
    bogota.save,
)
CHANNELS = bogota.CHANNELS
classify_issue = bogota.classify_issue
select_sentinel = bogota.select_sentinel
target_reference = bogota.target_reference
freeze_vertical = bogota.freeze_vertical
aggregate_aligned_1m = bogota.aggregate_aligned_1m
assemble = bogota.assemble
empirical_validation = bogota.empirical_validation
PROBES = (
    "official_dtm_catalog.html",
    "official_arcgis_directory.json",
    "official_metadata_search.json",
    "official_csw_records.xml",
    "official_cityurban2025_service.json",
    "official_geoportal.html",
    "official_canonical_host.html",
    "official_image_bank_directory.json",
    "official_image_services_directory.json",
    "official_portal_item_search.json",
)


def choose_block(domain, crs, *, availability=None):
    value = bogota.choose_block(domain, crs, availability=availability)
    value["BLOCK_ID"] = value["BLOCK_ID"].replace("BOGOTA_MDT2025", "MEDELLIN_DTM2025")
    return value


def baseline():
    git = bogota.r20.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(
        all(
            line[3:] in ALLOWED
            for line in git("status", "--porcelain", "--untracked-files=all").splitlines()
        ),
        "UNRELATED_WORKTREE_CHANGE",
    )


def inherited_closure():
    path = bogota.OUT / "result_manifest.json"
    require(receipt(path)["sha256"] == BOGOTA_SHA, "BOGOTA_RESULT_DRIFT")
    manifest = read(path)
    old = read(bogota.OUT / "decision.json")
    require(old == {**manifest["decision"], bogota.RESULT_KEY: BOGOTA_SHA}, "BOGOTA_DECISION_DRIFT")
    require(
        old["M3_G03_PRAGMATIC_STATUS"] == "REJECT_BOGOTA_TARGET"
        and old["EARLIEST_HARD_FAIL"] == "SCIENTIFIC_RASTER_INACCESSIBLE"
        and old["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "BOGOTA_HISTORY_REINTERPRETED",
    )
    closure = dict(manifest["inputs"])
    closure.update({(bogota.OUT / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    # Include every Bogotá work-directory file, including its validation report.
    for path in sorted(bogota.OUT.rglob("*")):
        if path.is_file():
            expected = receipt(path)
            require(
                path.as_posix() not in closure or closure[path.as_posix()] == expected,
                "BOGOTA_FILE_DRIFT",
            )
            closure[path.as_posix()] = expected
    return closure


def authenticate():
    baseline()
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")
    closure = inherited_closure()
    path = OUT / "g03_medellin_authentication.json"
    if path.exists():
        value = read(path)
        require(value["closure"] == closure and value["BASELINE_HEAD"] == HEAD, "AUTH_DRIFT")
        return value
    old_guard = bogota.baseline
    try:
        bogota.baseline = baseline
        bogota.verify()
    finally:
        bogota.baseline = old_guard
    value = {
        "BASELINE_HEAD": HEAD,
        "BOGOTA_RESULT_SHA256": BOGOTA_SHA,
        "BOGOTA_STATUS_PRESERVED": "REJECT_BOGOTA_TARGET",
        "BOGOTA_EARLIEST_HARD_FAIL_PRESERVED": "SCIENTIFIC_RASTER_INACCESSIBLE",
        "BOGOTA_FAILURE_IS_NOT_A_MDT_QUALITY_FINDING": True,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "PRODUCTION_CHANGE": False,
        "closure": closure,
    }
    save(path, value)
    return value


def research_guard():
    baseline()
    require((OUT / "g03_medellin_authentication.json").exists(), "AUTHENTICATE_BEFORE_RESEARCH")
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_USE_VERIFY")


def official_url(url):
    parsed = urlparse(url)
    host = parsed.hostname or ""
    require(
        parsed.scheme == "https"
        and (host == "medellin.gov.co" or host.endswith(".medellin.gov.co")),
        "OFFICIAL_ALCALDIA_SOURCE_REQUIRED",
    )


def probe_access(url, label, *, control=False):
    """Capture official HTTP bytes or transport failures; control never becomes a source."""
    import requests

    research_guard()
    if control:
        require(url == "https://earth-search.aws.element84.com/v1/", "UNAUTHORIZED_CONTROL")
    else:
        official_url(url)
    require(Path(label).name == label and label not in ("", ".", ".."), "UNSAFE_LABEL")
    path = OUT / "evidence" / label
    rp = path.with_name(path.name + ".receipt.json")
    require(not path.exists() and not rp.exists(), "EVIDENCE_ALREADY_EXISTS")
    row = {
        "url": url,
        "method": "GET",
        "retrieved_utc": datetime.now(UTC).isoformat(),
        "control_only": control,
        "status": None,
        "error_type": None,
        "error": None,
        "file": None,
        "timeout_seconds": [10, 40],
        "purpose": "official_metadata_or_service_access",
    }
    try:
        with requests.get(url, stream=True, timeout=(10, 40), allow_redirects=False) as response:
            row.update(
                {
                    "status": response.status_code,
                    "headers": dict(response.headers),
                    "resolved_url": response.url,
                }
            )
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                require(len(body) <= 32 * 1024 * 1024, "METADATA_LIMIT_USE_SCIENTIFIC_ACQUISITION")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            row["file"] = receipt(path)
    except requests.RequestException as error:
        row.update({"error_type": type(error).__name__, "error": str(error)})
    save(rp, row)
    print("ACCESS", label, row["status"], row["error_type"], flush=True)
    return row


def capture_observation(label, url, observation):
    research_guard()
    official_url(url)
    require(Path(label).name == label, "UNSAFE_LABEL")
    path = OUT / "evidence" / label
    save(
        path,
        {
            "url": url,
            "representation": "PUBLIC_WEB_TOOL_EXTRACT_NOT_ORIGINAL_HTTP_BYTES",
            "original_document_sha256": None,
            "retrieved_utc": datetime.now(UTC).isoformat(),
            "observation": observation,
        },
    )
    return path


def acquisition_failure(out=OUT):
    """A transport/access failure is distinct from missing dates or vertical metadata."""
    control = read(out / "evidence/network_control.json.receipt.json")
    require(
        control["control_only"] and control["status"] == 200 and control["file"],
        "CONNECTIVITY_CONTROL_REQUIRED",
    )
    rows = [read(out / "evidence" / (n + ".receipt.json")) for n in PROBES]
    for row in rows:
        official_url(row["url"])
    require(
        all(
            row["status"] is None
            and row["error_type"] == "ConnectTimeout"
            and row["file"] is None
            and not row["control_only"]
            for row in rows
        ),
        "ACTUAL_OFFICIAL_ACCESS_FAILURE_REQUIRED",
    )
    return {
        "code": "SCIENTIFIC_RASTER_INACCESSIBLE",
        "classification": "HARD_FAIL",
        "scope": "TECHNICAL_ACQUISITION_FAILURE_THROUGH_ENCOUNTERED_OFFICIAL_ROUTES_THIS_RUN",
        "control_http_status": 200,
        "failed_requests": len(rows),
        "failed_urls": [r["url"] for r in rows],
        "scientific_bytes_obtained": 0,
        "physical_MDT_quality_finding": False,
        "documentary_gap_used_as_hard_fail": False,
        "detail": (
            "Every direct official route encountered in catalog, metadata and service discovery "
            "timed out from this execution host, while Earth Search returned HTTP 200. Public "
            "web-tool metadata did not supply scientific DTM samples; the imagery bank redirected "
            "to sign-in and the other imagery directory returned HTTP 503. No raw raster URL or "
            "authenticated usable scientific coverage service was obtained. This is a bounded "
            "acquisition failure, not proof of global unavailability or poor terrain quality."
        ),
    }


def decision_for_access_failure(source):
    hard = [i for i in source["issues"] if i["classification"] == "HARD_FAIL"]
    soft = [i for i in source["issues"] if i["classification"] == "SOFT_UNCERTAINTY"]
    require(
        len(hard) == 1
        and hard[0] == source["access_failure"]
        and hard[0]["code"] == "SCIENTIFIC_RASTER_INACCESSIBLE",
        "DOCUMENTARY_REJECTION_FORBIDDEN",
    )
    return {
        "M3_G03_PRAGMATIC_STATUS": "REJECT_MEDELLIN_TARGET",
        "BASELINE_HEAD": HEAD,
        "BOGOTA_RESULT_SHA256": BOGOTA_SHA,
        "SOURCE_ID": SOURCE,
        "G03_ID": None,
        "BLOCK_ID": None,
        "TARGET_DATE_OR_INTERVAL": source["TARGET_DATE_OR_INTERVAL"],
        "TARGET_DATE_STATUS": "SOFT_UNCERTAINTY_YEAR_ONLY",
        "LICENSE_STATUS": source["license"]["status"],
        "VERTICAL_STATUS": "NOT_REACHED",
        "VERTICAL_METHOD": None,
        "SENTINEL_ITEM_ID": None,
        "SENTINEL_DATETIME": None,
        "SENTINEL_DELTA_DAYS": None,
        "TARGET_VALID_FRACTION": None,
        "FABDEM_VALID_FRACTION": None,
        "SENTINEL_VALID_FRACTION": None,
        **dict.fromkeys(
            (
                "RESIDUAL_MEAN_M",
                "RESIDUAL_MEDIAN_M",
                "RESIDUAL_MAE_M",
                "RESIDUAL_RMSE_M",
                "RESIDUAL_P01_M",
                "RESIDUAL_P05_M",
                "RESIDUAL_P50_M",
                "RESIDUAL_P95_M",
                "RESIDUAL_P99_M",
            ),
            None,
        ),
        "HARD_FAIL_COUNT": len(hard),
        "SOFT_UNCERTAINTY_COUNT": len(soft),
        "EARLIEST_HARD_FAIL": hard[0]["code"],
        "FAILURE_SCOPE": hard[0]["scope"],
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "SPLITS_ASSIGNED": False,
        "PRODUCTION_CHANGE": False,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "BOGOTA_UNCHANGED": True,
        "G03_BUILT": False,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "REAL_MODEL_FORWARDS": 0,
        "M3_TRAINING_STEPS": 0,
        "OPTIMIZER_STEPS": 0,
        "TARGET_ELEVATION_PIXEL_READS": 0,
        "FABDEM_ELEVATION_PIXEL_READS": 0,
        "SENTINEL_SPECTRAL_PIXEL_READS": 0,
        "SCIENTIFIC_TARGET_DOWNLOAD_BYTES": 0,
        "EMAILS_SENT": 0,
        "MESSAGES_SENT": 0,
        "PROVIDER_CONTACT_ACTIONS": 0,
        "EXTERNAL_CONTACT_ALLOWED": False,
        "NEXT_STAGE": "S02_I16A_M3_G03_PRAGMATIC_THIRD_CANDIDATE",
    }


def stopped_artifacts():
    """Explicitly unreached stages; requirements must never masquerade as actual arrays."""
    reference = target_reference(year=2025)
    return {
        "g03_medellin_block_contract.json": {
            "status": "NOT_FROZEN_SCIENTIFIC_RASTER_NOT_OBTAINED",
            "BLOCK_ID": None,
            "bounds": None,
            "crs": None,
            "required_side_m": 6400,
            "required_shape": [640, 640],
            "required_resolution_m": 10,
            "elevation_or_model_metrics_used": False,
            "policy": ["coverage", "boundary_distance", "data_availability", "coordinate_order"],
        },
        "g03_medellin_vertical_decision.json": {
            "status": "NOT_REACHED_SOURCE_ACCESS_FAILURE",
            "height_type": None,
            "datum": None,
            "realization": None,
            "method": None,
            "frozen": False,
            "transformation_executions": 0,
            "FABDEM_comparisons": 0,
            "FABDEM_fitting": False,
            "horizontal_label_does_not_define_Z": "WGS84 / UTM 18N",
            "incomplete_realization_alone_is_soft": True,
        },
        "g03_medellin_sentinel_selection.json": {
            "status": "NOT_REACHED_SOURCE_ACCESS_FAILURE",
            "selected_item_id": None,
            "datetime": None,
            "delta_days": None,
            "cloud_cover": None,
            "TARGET_DATE_STATUS": "SOFT_UNCERTAINTY_YEAR_ONLY",
            "reference": reference.isoformat(),
            "policy_window": [
                bogota.calendar_year(reference, -3).isoformat(),
                bogota.calendar_year(reference, 3).isoformat(),
            ],
            "collection": "sentinel-2-l2a",
            "product": "L2A",
            "bands": ["B04", "B03", "B02", "B08"],
            "asset_keys": ["red", "green", "blue", "nir"],
            "cloud_preference_max_pct": 30,
            "cloud_fallback_requires_valid_pixels": True,
            "minimum_joint_support_preference": 0.95,
            "reflectance_factor_once": 0.0001,
            "reflectance_offset": 0,
            "ndvi": "(NIR - Red) / (NIR + Red + 1e-6)",
            "channel7": "B10 validity only",
            "alignment": "frozen M3 bilinear direct to target grid",
            "old_temporal_hard_gate_applied": False,
            "scene_catalog_queries": 0,
            "spectral_pixel_reads": 0,
            "connectivity_control_is_not_scene_selection": True,
        },
        "g03_medellin_build_manifest.json": {
            "status": "NOT_BUILT_SOURCE_ACCESS_FAILURE",
            "G03_BUILT": False,
            "expected_input_shape": [7, 640, 640],
            "actual_input_shape": None,
            "channels": CHANNELS,
            "target_outputs": {},
            "FABDEM_outputs": {},
            "Sentinel_outputs": {},
            "tensor_outputs": {},
            "target_required_local_support": 0.95,
            "target_required_global_valid_fraction": 0.95,
            "gap_filling": False,
            "residual_rule": "R_target = T10 - B10 in metres",
            "FABDEM_contract": {
                "release": "V1-2",
                "vertical": "EGM2008 metres",
                "sampling": "M3/R4 strict bilinear directly to T10",
                "decode_scale": 1,
                "round_decimals": None,
                "required_valid_fraction": 0.95,
            },
            "scientific_pixel_reads": 0,
            "model_forwards": 0,
            "training_steps": 0,
            "real_source_deterministic_rebuild": "NOT_REACHED_NO_RASTER",
        },
        "g03_medellin_empirical_validation.json": {
            "status": "NOT_RUN_NO_SCIENTIFIC_OUTPUTS",
            "target_valid_fraction": None,
            "FABDEM_valid_fraction": None,
            "Sentinel_valid_fraction": None,
            "T10": None,
            "B10": None,
            "residual": None,
            "gradient_diagnostics": None,
            "discontinuity_diagnostics": None,
            "nodata_topology": None,
            "visual_inspection": "NOT_RUN",
            "FABDEM_comparisons": 0,
            "physical_MDT_quality": "NOT_EVALUATED",
            "fabricated_scientific_results": False,
        },
    }


def seal_access_rejection():
    research_guard()
    source = read(OUT / "g03_medellin_source_evidence.json")
    require(
        source["SOURCE_ID"] == SOURCE and source["access_failure"] == acquisition_failure(),
        "SOURCE_OR_ACCESS_EVIDENCE_DRIFT",
    )
    for name, value in stopped_artifacts().items():
        save(OUT / name, value)
    decision = decision_for_access_failure(source)
    auth = read(OUT / "g03_medellin_authentication.json")
    inputs = dict(auth["closure"])
    for path in sorted((OUT / "evidence").rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    for name in sorted(ALLOWED):
        inputs[(ROOT / name).as_posix()] = receipt(ROOT / name)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_PRAGMATIC_SECOND.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(decision["M3_G03_PRAGMATIC_STATUS"], digest, flush=True)


def verify(out=OUT):
    """Offline read-only exact-byte authentication, with no source or scientific work."""
    baseline()
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    closure = inherited_closure()
    auth = read(out / "g03_medellin_authentication.json")
    require(
        auth["BASELINE_HEAD"] == HEAD
        and auth["BOGOTA_RESULT_SHA256"] == BOGOTA_SHA
        and auth["closure"] == closure
        and all(manifest["inputs"].get(p) == v for p, v in closure.items()),
        "INHERITED_CLOSURE_DRIFT",
    )
    require(set(manifest["artifacts"]) == set(ARTIFACTS), "ARTIFACT_SET_DRIFT")
    bogota.r20.check_receipts(manifest["inputs"])
    bogota.r20.check_receipts({(out / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    source = read(out / "g03_medellin_source_evidence.json")
    require(
        source["SOURCE_ID"] == SOURCE and source["access_failure"] == acquisition_failure(out),
        "SOURCE_ACCESS_EVIDENCE_DRIFT",
    )
    require(
        decision == {**decision_for_access_failure(source), RESULT_KEY: digest},
        "DECISION_STATE_DRIFT",
    )
    for name, expected in stopped_artifacts().items():
        require(read(out / name) == expected, f"UNREACHED_STAGE_DRIFT: {name}")
    for path in (out / "evidence").glob("*.receipt.json"):
        row = read(path)
        if not row["control_only"]:
            official_url(row["url"])
        if row["file"]:
            data = path.with_name(path.name.removesuffix(".receipt.json"))
            require(
                manifest["inputs"].get(data.as_posix()) == row["file"], "HTTP_BODY_RECEIPT_DRIFT"
            )
    for entry in source["public_observations"]:
        observation = read(Path(entry["path"]))
        official_url(observation["url"])
        require(
            manifest["inputs"].get(entry["path"])
            == {k: entry[k] for k in ("sha256", "bytes", "mtime_ns")},
            "PUBLIC_OBSERVATION_RECEIPT_DRIFT",
        )
        require(observation["original_document_sha256"] is None, "MISLABELED_ORIGINAL_SOURCE_HASH")
    require(
        source["FILE_NAME"] is None and source["FILE_SIZE"] is None and source["SHA256"] is None,
        "FABRICATED_SCIENTIFIC_SOURCE",
    )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--authenticate", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--seal-access-rejection", action="store_true")
    args = parser.parse_args()
    if args.verify:
        require(not (args.authenticate or args.seal_access_rejection), "VERIFY_MUST_BE_EXCLUSIVE")
        verify()
    elif args.authenticate:
        authenticate()
    elif args.seal_access_rejection:
        seal_access_rejection()
    else:
        parser.error("Choose an action")


if __name__ == "__main__":
    main()
