"""R18: metadata-only temporal reassessment of the frozen USGS 3DEP route."""

from __future__ import annotations

import argparse
import csv
import io
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import requests
from shapely.geometry import shape

import build_sr_m3_g03_usgs3dep_group as r17

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R18")
OUT = ROOT / "outputs/diagnostics/S02-I16A-M3-R18-g03-route-reassessment/run01"
HEAD = "e889daf5e9fee2643dc24a4728221b88cbdb4220"
R17_SHA = "ee553c5bcaad4f62b5df425aa8200dc4be8f319fe6854087ee299e4add4a881e"
RESULT_KEY = "M3_G03_ROUTE_REASSESSMENT_RESULT_SHA256"
STATUS = "NO_3DEP_PROJECT_WITH_FROZEN_SENTINEL_COMPATIBILITY"
NEXT = "S02_I16A_M3_G03_NON_3DEP_SOURCE_ROUTE_SELECTION"
ARTIFACTS = (
    "m3_g01_g02_authentication.json",
    "m3_r17_temporal_failure_reproduction.json",
    "m3_r17_temporal_failure_causal_audit.json",
    "m3_g03_frozen_sentinel_contract.json",
    "m3_g03_r18_candidate_inventory.json",
    "m3_g03_r18_candidate_ranking.json",
)
ALLOWED = {
    "scripts/build_sr_m3_g03_route_reassessment.py",
    "tests/unit/test_sr_m3_g03_route_reassessment.py",
    "docs/V1_1_S02_M3_G03_SOURCE_DIVERSE_ROUTE_REASSESSMENT.md",
}
read, receipt, require, encode, save = r17.read, r17.receipt, r17.require, r17.encode, r17.save
CATALOG = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a"
PROJECT_QUERY = r17.INDEX + "/18/query"
METADATA_URLS = {CATALOG, PROJECT_QUERY, r17.WESM}


def baseline():
    require(r17.r16.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(r17.r16.git("rev-parse", ref) == HEAD, "WRONG_HEAD_OR_ORIGIN")
    status = r17.r16.git("status", "--porcelain", "--untracked-files=all")
    require(all(line[3:] in ALLOWED for line in status.splitlines()), "UNRELATED_WORKTREE_CHANGE")


def authenticate():
    path = OUT / ARTIFACTS[0]
    if path.exists():
        auth = read(path)
        require(
            auth["BASELINE_HEAD"] == HEAD and auth["R17_RESULT_SHA256"] == R17_SHA,
            "AUTHENTICATION_IDENTITY_DRIFT",
        )
        require(receipt(r17.OUT / "result_manifest.json")["sha256"] == R17_SHA, "R17_RESULT_DRIFT")
        old = read(r17.OUT / "result_manifest.json")
        expected = dict(old["inputs"])
        expected.update({(r17.OUT / n).as_posix(): v for n, v in old["artifacts"].items()})
        for name in ("result_manifest.json", "decision.json"):
            expected[(r17.OUT / name).as_posix()] = receipt(r17.OUT / name)
        require(auth["closure"] == expected, "AUTHENTICATION_CLOSURE_DRIFT")
        return auth
    require(receipt(r17.OUT / "result_manifest.json")["sha256"] == R17_SHA, "R17_RESULT_DRIFT")
    decision = r17.verify()
    require(
        decision["M3_R17_STATUS"] == "REJECT_G03_SENTINEL_SUPPORT"
        and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "R17_STATUS_DRIFT",
    )
    manifest = read(r17.OUT / "result_manifest.json")
    closure = dict(manifest["inputs"])
    closure.update({(r17.OUT / n).as_posix(): v for n, v in manifest["artifacts"].items()})
    for name in ("result_manifest.json", "decision.json"):
        closure[(r17.OUT / name).as_posix()] = receipt(r17.OUT / name)
    value = {
        "BASELINE_HEAD": HEAD,
        "R17_RESULT_SHA256": R17_SHA,
        "entry_worktree_clean_observed": True,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "R17_ATTEMPT_UNCHANGED": True,
        "scientific_array_decoding": False,
        "authenticated_file_count": len(closure),
        "closure": closure,
    }
    save(path, value)
    return value


def instant(value):
    result = datetime.fromisoformat(value.replace("/", "-").replace("Z", "+00:00"))
    return result.replace(tzinfo=UTC) if result.tzinfo is None else result.astimezone(UTC)


def sentinel_temporal_eligibility(
    target_acquisition_start,
    target_acquisition_end,
    frozen_sentinel_contract,
    sentinel_catalog_metadata,
):
    """Pure interval arithmetic and optional item metadata; never opens any pixels."""
    c = frozen_sentinel_contract
    start, end = instant(target_acquisition_start), instant(target_acquisition_end)
    require(start <= end, "INVALID_ACQUISITION_INTERVAL")
    reference = start + (end - start) / 2
    offset = timedelta(days=c["maximum_absolute_offset_days"])
    allowed_start, allowed_end = reference - offset, reference + offset
    frozen_start, frozen_end = [instant(x) for x in c["interval_utc"].split("/")]
    lower, upper = max(allowed_start, frozen_start), min(allowed_end, frozen_end)
    extent_start, extent_end = sentinel_catalog_metadata.get("interval", [None, None])
    if extent_start is not None:
        lower = max(lower, instant(extent_start))
    if extent_end is not None:
        upper = min(upper, instant(extent_end))
    window_compatible = lower <= upper
    items = []
    if window_compatible:
        for item in sentinel_catalog_metadata.get("items", []):
            props = item["properties"]
            timestamp = instant(props["datetime"])
            if (
                item.get("collection") != c["collection"]
                or not lower <= timestamp <= upper
                or props.get("eo:cloud_cover", 101) > c["cloud_cover_max_pct"]
                or not all(a in item.get("assets", {}) for a in c["asset_keys"])
            ):
                continue
            footprint = c.get("search_geometry")
            if footprint is not None and not shape(item["geometry"]).covers(shape(footprint)):
                continue
            items.append(item)
    items.sort(
        key=lambda i: (
            abs((instant(i["properties"]["datetime"]) - reference).total_seconds()),
            i["properties"]["eo:cloud_cover"],
            i["id"],
        )
    )
    reason = "PASS_METADATA" if items else "NO_ELIGIBLE_ITEM_METADATA"
    if not window_compatible:
        reason = (
            "FROZEN_OFFSET_WINDOW_NONINTERSECTION"
            if max(allowed_start, frozen_start) > min(allowed_end, frozen_end)
            else "SENTINEL_CATALOG_METADATA_NONINTERSECTION"
        )
    return {
        "reference": reference.isoformat(),
        "allowed_start": allowed_start.isoformat(),
        "allowed_end": allowed_end.isoformat(),
        "frozen_interval": c["interval_utc"],
        "catalog_available_start": extent_start,
        "catalog_available_end": extent_end,
        "catalog_intersection_start": lower.isoformat(),
        "catalog_intersection_end": upper.isoformat(),
        "intersection_days": max(0.0, (upper - lower).total_seconds() / 86400),
        "intersection_empty": not window_compatible,
        "temporal_window_compatible": window_compatible,
        "eligible": bool(items),
        "reason": reason,
        "metadata_candidate_count": len(items),
        "best_item": items[0] if items else None,
    }


def freeze_contract():
    r0 = (
        ROOT
        / "outputs/diagnostics/S02-I16A-M3-R0-retraining-design/run01/m3_data_requirements.json"
    )
    r4 = (
        ROOT
        / "outputs/diagnostics/S02-I16A-M3-R4-base-terrain-migration-design/run01"
        / "m3_base_terrain_migration_contract.json"
    )
    g1 = r17.r16.R14 / "m3_g01_sentinel_manifest.json"
    g2 = r17.r16.R15 / "m3_g02_sentinel_manifest.json"
    spectral = read(r0)["input"]["sentinel"]
    old = read(r17.OUT / "m3_g03_sentinel_manifest.json")["temporal_contract"]
    first, second = read(g1), read(g2)
    require(
        first["selection_rule"] == spectral
        and first["collection"] == spectral["collection"]
        and second["collection"] == spectral["collection"],
        "FROZEN_SENTINEL_INHERITANCE_DRIFT",
    )
    require(
        old["R0_interval"] == spectral["interval_utc"]
        and old["bands"] == spectral["bands"]
        and old["cloud_max_percent"] == spectral["cloud_cover_max_pct"],
        "R17_SENTINEL_DRIFT",
    )
    require(
        read(r4)["sentinel"]["reflectance_multiplier"] == spectral["reflectance_factor_once"],
        "R4_SENTINEL_DRIFT",
    )
    require(
        (instant(old["R17_window"][1]) - instant(old["Sentinel_reference_date"])).days == 365,
        "R17_OFFSET_DRIFT",
    )
    sources = [
        r0,
        r4,
        g1,
        g2,
        r17.OUT / "m3_g03_3dep_project_contract.json",
        r17.OUT / "m3_g03_block_contract.json",
        r17.OUT / "m3_g03_sentinel_manifest.json",
        ROOT / "tests/unit/test_sr_m3_g03_usgs3dep_group.py",
        ROOT / "scripts/build_sr_m3_g03_usgs3dep_group.py",
    ]
    value = {
        **spectral,
        "maximum_absolute_offset_days": 365,
        "reference_rule": "midpoint_of_project_min_start_max_end",
        "asset_keys": ["red", "green", "blue", "nir"],
        "spatial_rule": "single_item_geometry_covers_entire_block",
        "ranking": old["rank"],
        "ranking_precedence": "R17 target-date-specific temporal/cloud/id rule retained by R18",
        "historical_rules": {"R0_R14": spectral["policy"], "R15": second["selection_rule"]},
        "minimum_target_acquisition_year": 2018,
        "source_family": r17.FAMILY,
        "identities": {p.as_posix(): receipt(p) for p in sources},
        "frozen_before_R18_inventory": True,
    }
    save(OUT / "m3_g03_frozen_sentinel_contract.json", value)
    return value


def reproduce_r17(contract):
    project = read(r17.OUT / "m3_g03_3dep_project_contract.json")["project"]
    decision = read(r17.OUT / "decision.json")
    old = read(r17.OUT / "m3_g03_sentinel_manifest.json")
    temporal = sentinel_temporal_eligibility(
        project["acquisition_start"],
        project["acquisition_end"],
        contract,
        {"interval": [None, None], "items": []},
    )
    require(
        temporal["intersection_empty"]
        and old["temporal_contract"]["window_empty"]
        and temporal["reason"] == "FROZEN_OFFSET_WINDOW_NONINTERSECTION"
        and temporal["reference"] == old["temporal_contract"]["Sentinel_reference_date"],
        "TECHNICAL_FAILURE_R17_REPRODUCTION",
    )
    require(
        [temporal["allowed_start"], temporal["allowed_end"]]
        == old["temporal_contract"]["R17_window"],
        "TECHNICAL_FAILURE_R17_INTERVAL_DRIFT",
    )
    value = {
        "R17_PROJECT_ID": decision["G03_PROJECT_ID"],
        "R17_BLOCK_ID": decision["G03_BLOCK_ID"],
        "R17_TARGET_ACQUISITION_START": project["acquisition_start"],
        "R17_TARGET_ACQUISITION_END": project["acquisition_end"],
        "R17_TARGET_ACQUISITION_MIDPOINT": temporal["reference"],
        "R17_PROJECT_QUARANTINED": True,
        "reproduced": True,
        "temporal": temporal,
        "target_elevation_decodes": 0,
        "spectral_pixel_reads": 0,
        "R17_catalog_availability_status": (
            "NOT_QUERIED_IN_R17; endpoints unknown, not substituted with R0 interval"
        ),
    }
    save(OUT / "m3_r17_temporal_failure_reproduction.json", value)
    audit = {
        "class": temporal["reason"],
        "arithmetic": temporal,
        "gap_days": (
            instant(contract["interval_utc"].split("/")[0]) - instant(temporal["allowed_end"])
        ).total_seconds()
        / 86400,
        "cause": "R0 August 2026 starts after the target-midpoint-plus-365-days limit",
        "catalog_items_queried_in_R17": old["catalog_requests"],
        "no_target_or_spectral_pixels_decoded": True,
    }
    save(OUT / "m3_r17_temporal_failure_causal_audit.json", audit)
    return value


def fetch_metadata(url, relative, params=None):
    require(url in METADATA_URLS, "NON_METADATA_DOWNLOAD_FORBIDDEN")
    path = DATA / relative
    rp = path.with_name(path.name + ".receipt.json")
    if rp.exists():
        row = read(rp)
        require(
            row["url"] == url and row["params"] == params and row["file"] == receipt(path),
            "METADATA_CACHE_DRIFT",
        )
        return path
    require(not path.exists(), "UNSEALED_METADATA_FILE")
    response = requests.get(url, params=params, timeout=(30, 180))
    response.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    save(
        rp,
        {
            "url": url,
            "params": params,
            "file": receipt(path),
            "retrieved_utc": datetime.now(UTC).isoformat(),
            "status": response.status_code,
            "last_modified": response.headers.get("Last-Modified"),
            "etag": response.headers.get("ETag"),
        },
    )
    return path


def collect_metadata():
    require(
        read(OUT / "m3_r17_temporal_failure_reproduction.json")["reproduced"],
        "REPRODUCE_R17_BEFORE_SEARCH",
    )
    wesm = fetch_metadata(r17.WESM, "project_inventory/WESM.csv")
    # ArcGIS object-ID enumeration plus bounded pages proves completeness even
    # if the server changes its record limit or advertises multiple geometry parts.
    ids_path = fetch_metadata(
        PROJECT_QUERY,
        "project_inventory/object_ids.json",
        {"where": "1=1", "returnIdsOnly": "true", "f": "json"},
    )
    ids = sorted(read(ids_path)["objectIds"])
    require(ids and len(set(ids)) == len(ids), "INCOMPLETE_PROJECT_OBJECT_IDS")
    features = []
    for i in range(0, len(ids), 200):
        page = fetch_metadata(
            PROJECT_QUERY,
            f"project_inventory/page_{i // 200:03d}.json",
            {
                "objectIds": ",".join(map(str, ids[i : i + 200])),
                "outFields": "*",
                "returnGeometry": "false",
                "f": "json",
            },
        )
        data = read(page)
        require(
            not data.get("exceededTransferLimit") and "error" not in data, "INCOMPLETE_PROJECT_PAGE"
        )
        features.extend(data["features"])
    require(
        sorted(f["attributes"]["OBJECTID"] for f in features) == ids, "PROJECT_PAGINATION_ID_DRIFT"
    )
    collection = read(fetch_metadata(CATALOG, "sentinel_metadata_prefilter/collection.json"))
    require(collection["id"] == "sentinel-2-l2a", "SENTINEL_COLLECTION_DRIFT")
    require(len(collection["extent"]["temporal"]["interval"]) == 1, "COMPLEX_CATALOG_EXTENT")
    units = list(csv.DictReader(io.StringIO(wesm.read_text(encoding="utf-8-sig"))))
    return (
        features,
        units,
        {"interval": collection["extent"]["temporal"]["interval"][0], "items": []},
    )


def source_rejections(work):
    reasons = []
    if not work:
        reasons.append("NO_WESM_LINEAGE")
    if any(u["workunit"].startswith(("AK_", "HI_", "PR_", "VI_", "GU_")) for u in work):
        reasons.append("OUTSIDE_CONUS")
    if any(
        not u["collect_start"] or u["collect_start"] < "2018" or not u["collect_end"] for u in work
    ):
        reasons.append("ACQUISITION_INTERVAL_NOT_ELIGIBLE")
    if any(
        u["vert_crs"] != "5703"
        or not u["horiz_crs"]
        or u["geoid"] not in {"GEOID18", "GEOID12B", "GEOID12A", "GEOID09"}
        for u in work
    ):
        reasons.append("INCOMPLETE_EXPLICIT_VERTICAL_METADATA")
    if any("lidar" not in u["p_method"].lower() or "bathy" in u["p_method"].lower() for u in work):
        reasons.append("NOT_TOPOGRAPHIC_LIDAR")
    return reasons


def screen_projects(features, units, contract, catalog, rejected_project):
    by_project, by_unit = defaultdict(list), defaultdict(list)
    for f in features:
        by_project[str(f["attributes"]["project_id"])].append(f["attributes"])
    for u in units:
        by_unit[u["project_id"]].append(u)
    records = []
    for pid, parts in sorted(by_project.items()):
        names = {p["project"] for p in parts}
        require(len(names) == 1, "AMBIGUOUS_PROJECT_LINEAGE")
        title = next(iter(names))
        work = by_unit.get(pid, [])
        starts, ends = [u["collect_start"] for u in work], [u["collect_end"] for u in work]
        start, end = min(starts, default=""), max(ends, default="")
        temporal = (
            sentinel_temporal_eligibility(start, end, contract, catalog)
            if (work and all(starts) and all(ends))
            else None
        )
        reasons = source_rejections(work)
        quarantined = title == rejected_project
        if quarantined:
            reasons.append("R17_PROJECT_QUARANTINED")
        if temporal is None:
            reasons.append("UNKNOWN_ACQUISITION_INTERVAL")
        elif not temporal["temporal_window_compatible"]:
            reasons.append(temporal["reason"])
        # A project-level empty date set excludes every geometric block, so
        # geometry/source headers, VDatum and asset metadata are not evaluated.
        records.append(
            {
                "project_id": pid,
                "project_title": title,
                "index_parts": parts,
                "workunits": work,
                "acquisition_start": start or None,
                "acquisition_end": end or None,
                "project_footprint": None,
                "footprint_status": "NOT_REQUESTED_AFTER_TEMPORAL_PRUNE",
                "block_id": None,
                "block_bounds": None,
                "source_coverage_status": "NOT_EVALUATED",
                "vertical_metadata_status": "FAIL"
                if "INCOMPLETE_EXPLICIT_VERTICAL_METADATA" in reasons
                else ("PASS" if work else "UNKNOWN"),
                "VDatum_preflight_status": "NOT_EXECUTED_AFTER_PROJECT_PREFILTER",
                "sentinel_temporal": temporal,
                "sentinel_metadata_candidate_count": 0
                if temporal and temporal["intersection_empty"]
                else None,
                "best_sentinel_metadata_item": None,
                "best_sentinel_timestamp": None,
                "temporal_offset_days": None,
                "cloud_metadata": None,
                "spatial_metadata_coverage": "NOT_EVALUATED",
                "FABDEM_geometry_status": "NOT_EVALUATED",
                "R17_PROJECT_QUARANTINED": quarantined,
                "eligible": False,
                "rejection_reasons": reasons,
                "target_elevation_decodes": 0,
                "spectral_pixel_reads": 0,
            }
        )
    return records


def inventory(contract, reproduction):
    features, units, catalog = collect_metadata()
    records = screen_projects(features, units, contract, catalog, reproduction["R17_PROJECT_ID"])
    pending = [p for p in records if not p["rejection_reasons"]]
    temporally_compatible = [
        p
        for p in records
        if p["sentinel_temporal"] and p["sentinel_temporal"]["temporal_window_compatible"]
    ]
    value = {
        "index_record_count": len(features),
        "project_count": len(records),
        "WESM_workunit_count": len(units),
        "projects": records,
        "temporally_compatible_project_count": len(temporally_compatible),
        "metadata_survivor_count": len(pending),
        "blocks_screened": 0,
        "sentinel_item_queries": 0,
        "sentinel_collection_queries": 1,
        "catalog_metadata": catalog,
        "scientific_pixel_decodes": 0,
        "pruning_proof": (
            "A block cannot have a date in an empty project-wide interval; "
            "no geometry can repair it."
        ),
        "source_rejection_counts": dict(
            Counter(reason for p in records for reason in p["rejection_reasons"])
        ),
    }
    save(OUT / "m3_g03_r18_candidate_inventory.json", value)
    print("INVENTORY", len(features), len(records), len(temporally_compatible), flush=True)
    return value


def seal_zero_candidates(auth, contract, reproduction, candidates):
    require(
        candidates["temporally_compatible_project_count"] == 0
        and candidates["metadata_survivor_count"] == 0,
        "LIVE_CANDIDATES_REQUIRE_FULL_BUILD",
    )
    ranking = {
        "eligible_project_block_count": 0,
        "ranked_candidates": [],
        "selected_candidate": None,
        "project_frozen": False,
        "block_frozen": False,
        "sentinel_item_frozen": False,
        "rule": [
            "vertical_metadata_VDatum_preflight",
            "absolute_Sentinel_temporal_offset",
            "Sentinel_cloud_metadata",
            "negative_block_boundary_distance",
            "source_file_count",
            "new_FABDEM_archive_bytes",
            "project_id",
            "block_coordinates",
        ],
        "no_rank_two_after_freeze": True,
        "all_projects_pruned_before_block_enumeration": True,
    }
    save(OUT / "m3_g03_r18_candidate_ranking.json", ranking)
    temporal = reproduction["temporal"]
    decision = {
        "M3_R18_STATUS": STATUS,
        "BASELINE_HEAD": HEAD,
        "R17_RESULT_SHA256": R17_SHA,
        "R17_PROJECT_ID": reproduction["R17_PROJECT_ID"],
        "R17_BLOCK_ID": reproduction["R17_BLOCK_ID"],
        "R17_TEMPORAL_FAILURE_CLASS": temporal["reason"],
        "R17_SENTINEL_ALLOWED_START": temporal["allowed_start"],
        "R17_SENTINEL_ALLOWED_END": temporal["allowed_end"],
        "R17_SENTINEL_CATALOG_AVAILABLE_START": temporal["catalog_available_start"],
        "R17_SENTINEL_CATALOG_AVAILABLE_END": temporal["catalog_available_end"],
        "R17_TEMPORAL_INTERSECTION_DAYS": temporal["intersection_days"],
        "R17_PROJECT_QUARANTINED": True,
        "FROZEN_SENTINEL_CONTRACT_SHA256": receipt(OUT / "m3_g03_frozen_sentinel_contract.json")[
            "sha256"
        ],
        "R18_PROJECTS_SCREENED": candidates["project_count"],
        "R18_BLOCKS_SCREENED": 0,
        "R18_SENTINEL_METADATA_QUERIES": 2,
        "R18_SENTINEL_BUILDER_COLLECTION_QUERIES": 1,
        "R18_SENTINEL_PRELIMINARY_WEB_COLLECTION_READS": 1,
        "R18_SENTINEL_ITEM_QUERIES": 0,
        "R18_TEMPORALLY_COMPATIBLE_PROJECT_COUNT": 0,
        "R18_ELIGIBLE_PROJECT_BLOCK_COUNT": 0,
        **dict.fromkeys(
            (
                "G03_PROJECT_ID",
                "G03_BLOCK_ID",
                "G03_TARGET_ACQUISITION_START",
                "G03_TARGET_ACQUISITION_END",
                "G03_SENTINEL_ITEM_ID",
                "G03_SENTINEL_DATETIME",
                "G03_SENTINEL_TEMPORAL_OFFSET_DAYS",
                "G03_SENTINEL_CLOUD_METADATA",
                "G03_TARGET_VALID_FRACTION",
                "G03_VDATUM_VALID_CELL_COUNT",
                "G03_FABDEM_VALID_FRACTION",
                "G03_SENTINEL_VALID_FRACTION",
                "G03_SOURCE_FAMILY_INDEPENDENT_FROM_G01_G02",
            ),
            None,
        ),
        "G03_GROUP_ELIGIBLE": False,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "SPLITS_ASSIGNED": False,
        "R17_ATTEMPT_UNCHANGED": True,
        **dict.fromkeys(r17.ZERO_KEYS, 0),
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "GEM15_ALLOWED": False,
        "USGS_3DEP_ROUTE_STATUS": "INCOMPATIBLE_WITH_FROZEN_M3_SENTINEL_CONTRACT",
        "R18_TARGET_ELEVATION_DECODES": 0,
        "R18_SENTINEL_PIXEL_READS": 0,
        "NEXT_STAGE": NEXT,
    }
    r17.r16.check_receipts(auth["closure"], "R18_FINAL_G01_G02_R17_PRESERVATION")
    inputs = dict(auth["closure"])
    inputs.update(contract["identities"])
    save(
        DATA / "receipts/metadata_access_audit.json",
        {
            "builder_Sentinel_collection_queries": 1,
            "preliminary_web_collection_reads": 1,
            "preliminary_web_USGS_layer_description_reads": 1,
            "Sentinel_item_queries": 0,
            "preliminary_web_content_used_for_screening": False,
            "Sentinel_collection_url": CATALOG,
            "note": "Screening uses only the exact HTTP bytes and receipts saved by the builder.",
        },
    )
    for p in sorted(DATA.rglob("*")):
        if p.is_file():
            inputs[p.as_posix()] = receipt(p)
    builder = ROOT / "scripts/build_sr_m3_g03_route_reassessment.py"
    inputs[builder.as_posix()] = receipt(builder)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_ROUTE_REASSESSMENT.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(STATUS, digest, flush=True)


def verify(out=OUT):
    """Authenticate saved receipts only; no web, pixels, clock or recomputation."""
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    require(set(manifest["artifacts"]) == set(ARTIFACTS), "ARTIFACT_SET_DRIFT")
    r17.r16.check_receipts(
        {(out / n).as_posix(): v for n, v in manifest["artifacts"].items()}, "R18_ARTIFACT_DRIFT"
    )
    r17.r16.check_receipts(manifest["inputs"], "R18_INPUT_DRIFT")
    auth = read(out / ARTIFACTS[0])
    require(
        all(manifest["inputs"].get(p) == v for p, v in auth["closure"].items()),
        "INHERITED_CLOSURE_DROPPED",
    )
    require(
        decision["BASELINE_HEAD"] == HEAD
        and decision["R17_RESULT_SHA256"] == R17_SHA
        and decision["M3_R18_STATUS"] == STATUS
        and decision["NEXT_STAGE"] == NEXT,
        "DECISION_IDENTITY_DRIFT",
    )
    require(
        decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
        and not decision["G03_GROUP_ELIGIBLE"]
        and decision["R17_PROJECT_QUARANTINED"]
        and decision["G01_UNCHANGED"]
        and decision["G02_UNCHANGED"]
        and decision["R17_ATTEMPT_UNCHANGED"],
        "ELIGIBILITY_DRIFT",
    )
    require(
        not decision["SPLITS_ASSIGNED"]
        and all(decision[f"{g}_SPLIT"] == "UNASSIGNED" for g in ("G01", "G02", "G03")),
        "SPLIT_DRIFT",
    )
    require(
        all(decision[k] == 0 for k in r17.ZERO_KEYS)
        and not decision["EXTERNAL_CONTACT_ALLOWED"]
        and not decision["PRODUCTION_CHANGE"]
        and not decision["GEM15_ALLOWED"],
        "ISOLATION_DRIFT",
    )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--inventory", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_EXISTS_USE_VERIFY")
    baseline()
    auth = authenticate()
    contract = freeze_contract()
    reproduction = reproduce_r17(contract)
    if args.audit:
        return
    candidates = inventory(contract, reproduction)
    if args.inventory:
        return
    seal_zero_candidates(auth, contract, reproduction, candidates)


if __name__ == "__main__":
    main()
