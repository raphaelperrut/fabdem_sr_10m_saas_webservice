"""R10 metadata-only target strategy selection and strictly offline seal verification."""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import resolve_sr_m3_geobases_public_vertical_lineage as r9  # noqa: E402

r8, r7, r6, r5, r4, r3, r1, r0 = (r9.r8, r9.r7, r9.r6, r9.r5, r9.r4, r9.r3, r9.r1, r9.r0)
require, encode, digest = r9.require, r9.encode, r9.digest
HEAD = "5dc9bbdb000130b0e341349ed90372a05d34aa72"
BASE = r0.DIAGNOSTICS / "S02-I16A-M3-R10-target-source-strategy-decision"
OUT = BASE / "run01"
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R10/public_metadata")
PDF_TEXT = BASE / "inputs/pdf_text.json"
RESULT_KEY = "M3_TARGET_SOURCE_STRATEGY_DECISION_RESULT_SHA256"
RESULT_SHA = "7b1fefff6ef6284537b34e21ab69b55f03ff98f34d526ff5d43fbf8fe4e4e943"
INVENTORY = "m3_target_source_strategy_inventory.json"
MATRIX = "m3_target_source_strategy_matrix.json"
SP = "geosampa_strategy_prescreen.json"
PE = "pe3d_strategy_prescreen.json"
ARTIFACTS = {INVENTORY, MATRIX, SP, PE}
PASS = "PASS_PRIMARY_TARGET_ROUTE_SELECTED"
NEXT_SP = "S02_I16A_M3_GEOSAMPA_TARGET_QUALIFICATION"
DIMENSIONS = (
    "PROVENANCE",
    "TERRAIN_SEMANTICS",
    "RESOLUTION",
    "AREA",
    "ACCESS",
    "LICENSE",
    "VERTICAL_REFERENCE",
    "EGM2008_TRANSFORMABILITY",
    "FABDEM_FEASIBILITY",
    "SENTINEL_FEASIBILITY",
    "INDEPENDENCE_VALUE",
    "EVIDENCE_COMPLETENESS",
)
CLASSES = {"S0", "S1", "S2", "S3", "S4", "S5"}
LOCKS = {
    **r9.LOCKS,
    **dict.fromkeys(
        (
            "TARGET_TERRAIN_DOWNLOADS",
            "NEW_FABDEM_ZIP_DOWNLOADS",
            "SENTINEL_PIXEL_DOWNLOADS",
            "LOGINS",
            "ACCOUNT_CREATIONS",
            "MODEL_FORWARDS",
            "TRAINING_STEPS",
            "PEC_READS",
            "I15_READS",
            "FABDEM_DOWNLOADS",
        ),
        0,
    ),
    "M3_PRIMARY_BASE_TERRAIN": "FABDEM_V1_2",
    "FABDEM_RELEASE": "V1-2",
    "FABDEM_VERTICAL_REFERENCE": "EGM2008",
    "FABDEM_PHYSICAL_UNIT": "meters",
    "DEPLOYMENT_INPUT_MATCH": False,
}


def head(*, initial=False):
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not r0.git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    if initial:
        allowed = {
            "docs/V1_1_S02_M3_TARGET_SOURCE_STRATEGY_DECISION.md",
            "scripts/decide_sr_m3_target_source_strategy.py",
            "tests/unit/test_sr_m3_target_source_strategy_decision.py",
        }
        require(
            all(
                row.startswith("?? ") and row[3:] in allowed
                for row in r0.git("status", "--porcelain").splitlines()
            ),
            "DIRTY_BASELINE",
        )


def authenticate():
    """Read R9's sealed relevant closure; never bypass historical HEAD guards."""
    head()
    receipts = {}

    def seal(path, expected=None):
        path = r3.safe_path(path)
        info = r1.receipt(path)
        if expected:
            require(all(info[k] == expected[k] for k in expected), f"INPUT_DRIFT: {path.name}")
        receipts[path] = info

    seal(r9.OUT / "decision.json")
    prior = r3.read(r9.OUT / "decision.json")
    sha = prior[r9.RESULT_KEY]
    seal(r9.OUT / "result_manifest.json")
    require(
        sha == receipts[r9.OUT / "result_manifest.json"]["sha256"] == r9.RESULT_SHA, "R9_HASH_DRIFT"
    )
    manifest = r3.read(r9.OUT / "result_manifest.json")
    require(prior == {**manifest["decision"], r9.RESULT_KEY: sha}, "R9_DECISION_DRIFT")
    require(set(manifest["artifacts"]) == r9.ARTIFACTS, "R9_FILE_SET_DRIFT")
    for name, info in manifest["artifacts"].items():
        seal(r9.OUT / name, info)
    for name, info in manifest["inputs"].items():
        seal(Path(name), info)
    require(
        prior["M3_R9_STATUS"] == r9.BLOCKED
        and prior["GEOBASES_5M_VERTICAL_LINEAGE_GRADE"] == r9.L2
        and prior["GEOBASES_NATIVE_VERTICAL_GRADE"] == "V0_UNRESOLVED"
        and prior["GEOBASES_EGM2008_COMPATIBILITY"] == "PARTIAL"
        and prior["EXTERNAL_CONTACT_ALLOWED"] is False,
        "R9_STATE_DRIFT",
    )
    for stage in (r8, r7, r6, r5):
        decision = r3.read(stage.OUT / "decision.json")
        result = decision[stage.RESULT_KEY]
        require(
            receipts[stage.OUT / "result_manifest.json"]["sha256"] == result == stage.RESULT_SHA,
            "HISTORICAL_RESULT_DRIFT",
        )
        if stage in (r5, r6):
            require(
                decision[f"M3_R{5 if stage is r5 else 6}_STATUS"] == "BLOCKED_MULTIPLE_CONSTRAINTS"
                and decision["INDEPENDENT_ELIGIBLE_GROUP_COUNT"] == 0,
                "PRIOR_GROUP_DRIFT",
            )
    rd = r3.read(r8.OUT / "decision.json")
    require(
        prior["M3_R8_RESULT_SHA256"] == rd[r8.RESULT_KEY]
        and rd["M3_R8_STATUS"] == "BLOCKED_SOURCE_VERTICAL_LINEAGE"
        and rd["GEOBASES_5M_VERTICAL_LINEAGE_GRADE"] == r9.L2
        and rd["GEOBASES_NATIVE_VERTICAL_GRADE"] == "V0",
        "R8_STATE_DRIFT",
    )
    rd7 = r3.read(r7.OUT / "decision.json")
    require(
        rd7["M3_R7_STATUS"] == "PASS_CONDITIONAL_EXPANSION_DESIGN"
        and rd7["SELECTED_EXPANSION_SCENARIO"] == "E2_GEOBASES_ES_TARGETED"
        and rd["R7_FROZEN_CORE_COUNT"] == 8,
        "R7_STATE_DRIFT",
    )
    dr = r3.read(r0.OUT / "m3_data_requirements.json")
    require(
        receipts[r0.OUT / "m3_retraining_design.json"]["sha256"]
        == r1.DESIGN_SHA
        == "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
        and r3.read(r0.OUT / "m3_retraining_design.json")["decision"]["M3_R0_STATUS"]
        == "PASS_DESIGN_ONLY",
        "R0_DRIFT",
    )
    require(
        receipts[r3.OUT / "result_manifest.json"]["sha256"] == r3.RESULT_SHA
        and r3.read(r3.OUT / "result_manifest.json")["decision"]["M3_R3_STATUS"]
        == "PASS_AUTHENTICATED_RESEARCH_BASE",
        "R3_DRIFT",
    )
    rd4 = r3.read(r4.OUT / "decision.json")
    for key in (
        "M3_PRIMARY_BASE_TERRAIN",
        "FABDEM_VERTICAL_REFERENCE",
        "FABDEM_PHYSICAL_UNIT",
        "DEPLOYMENT_INPUT_MATCH",
    ):
        require(rd4[key] == LOCKS[key], "R4_CONTRACT_DRIFT")
    for name in r5.R4_HASHES:
        require(
            rd4[f"{Path(name).stem.upper()}_SHA256"] == receipts[r4.OUT / name]["sha256"],
            "R4_HASH_DRIFT",
        )
    require(
        dr["splits"]["min_train_groups"] == 2
        and dr["splits"]["min_dev_groups"] == 6
        and dr["splits"]["min_confirm_groups"] == 2,
        "R0_SPLIT_DRIFT",
    )
    r4.check_preserved(receipts)
    return receipts, prior, dr


def normalized(text):
    return " ".join(
        unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().split()
    )


def metadata(receipts):
    receipt_path = DATA / "acquisition_receipt.json"
    receipts[receipt_path] = r1.receipt(r3.safe_path(receipt_path))
    rows = r3.read(receipt_path)
    for name, row in rows.items():
        path = DATA / name
        require(
            path == Path(row["path"]) and path.resolve().is_relative_to(DATA.resolve()),
            "PUBLIC_PATH_DRIFT",
        )
        require(
            "/intranet/" not in row["url"] and "/intranet/" not in row["final_url"],
            "PRIVATE_ENDPOINT_FORBIDDEN",
        )
        info = r1.receipt(r3.safe_path(path))
        require(info == {k: row[k] for k in info}, "PUBLIC_METADATA_DRIFT")
        receipts[path] = info
    receipts[PDF_TEXT] = r1.receipt(PDF_TEXT)
    pdf = r3.read(PDF_TEXT)
    for name, item in pdf.items():
        require(item["source_sha256"] == rows[name]["sha256"], "PDF_EXTRACTION_BINDING_DRIFT")
    pages = pdf["sp2020_attestation.pdf"]["pages"]
    require(
        all(
            term in normalized(pages["4"])
            for term in ("terreno", "ground", "0,50", "geotiff", "imbituba")
        )
        and "mapgeo 2015" in normalized(pages["3"]),
        "SP2020_ATTESTATION_DRIFT",
    )
    require("imbituba" in normalized(pdf["sp2017_terms.pdf"]["pages"]["18"]), "SP2017_SPEC_DRIFT")
    license_text, _ = r9.html(DATA / "sp_license.html")
    require("cc-by-sa-4.0" in normalized(license_text), "SP_DATA_LICENSE_DRIFT")
    return rows, pdf


def terrain_gate(product):
    return product in {"MDT", "DTM", "BARE_EARTH"}


def resolution_gate(*, pixel_m=None, point_spacing_m=None, map_scale=None):
    del map_scale  # A map scale never supplies raster or point spacing.
    value = pixel_m if pixel_m is not None else point_spacing_m
    return "UNRESOLVED" if value is None else "PASS" if 0 < value <= 10 else "HARD_FAIL"


def reuse_gate(evidence):
    if evidence.get("scope") == "DATA" and evidence.get("authenticated") is True:
        if evidence.get("license") in {"CC-BY-SA-4.0", "Public Domain"}:
            return "PASS_WITH_ATTRIBUTION_SHARE_ALIKE" if "BY-SA" in evidence["license"] else "PASS"
        if evidence.get("prohibited"):
            return "HARD_FAIL"
    return "UNRESOLVED"


def systemic_trigger(families):
    strong = {
        f["family"]
        for f in families
        if f.get("terrain")
        == f.get("resolution")
        == f.get("area")
        == f.get("access_license")
        == "PASS"
        and f.get("primarily_vertical_blocked") is True
    }
    return len(strong) >= 3, sorted(strong)


def route_key(row):
    """Lexicographic scientific feasibility; scores are ordinal, never summed."""
    score = row["scores"]
    return tuple(
        -score[k + "_SCORE"]
        for k in (
            "VERTICAL_REFERENCE",
            "PROVENANCE",
            "EGM2008_TRANSFORMABILITY",
            "TERRAIN_SEMANTICS",
            "AREA",
            "LICENSE",
            "FABDEM_FEASIBILITY",
            "SENTINEL_FEASIBILITY",
            "INDEPENDENCE_VALUE",
        )
    ) + (row["expected_new_zip_bytes"], row["id"])


def select(routes, *, systematic=False):
    require(len(routes) == 6 and {r["class"] for r in routes} == CLASSES, "STRATEGY_CLASS_DRIFT")
    for row in routes:
        require(set(row["scores"]) == {k + "_SCORE" for k in DIMENSIONS}, "SCORE_DIMENSIONS_DRIFT")
        require(
            all(type(v) is int and 0 <= v <= 3 for v in row["scores"].values()), "INVALID_SCORE"
        )
        require(row["fabdem_release"] == "V1-2", "FABDEM_RELEASE_DRIFT")
    viable = [
        r
        for r in routes
        if not r["hard_blockers"]
        and r["resolution_status"] == "PASS"
        and r["terrain_status"] == "PASS"
        and r["class"] not in {"S4", "S5"}
        and not (r["class"] == "S0" and not r.get("new_resource_specific_vertical_evidence"))
    ]
    ordered = sorted(viable, key=route_key)
    if ordered:
        return {
            "status": PASS,
            "primary": ordered[0]["id"],
            "contingency": ordered[1]["id"] if len(ordered) > 1 else None,
            "ranked_viable": [r["id"] for r in ordered],
        }
    return {
        "status": "PASS_VERTICAL_INVARIANT_REDESIGN_SELECTED"
        if systematic
        else "BLOCKED_NO_VIABLE_INTERNAL_ROUTE",
        "primary": "VERTICAL_DATUM_INVARIANT_REDESIGN" if systematic else None,
        "contingency": None,
        "ranked_viable": [],
    }


def geometry_plan():
    """Only polygons/index sheets; never inspect raster elevations or model performance."""
    from shapely.geometry import box, mapping, shape
    from shapely.ops import unary_union

    contract = r3.read(r7.OUT / r7.CONTRACT)
    tiles, sizes, _ = r7.indexed_tiles(
        r3.read(r3.OUT / "FABDEM_v1-2_tiles.geojson"),
        (r3.OUT / "bristol_listing.html").read_text(encoding="utf-8"),
    )
    tile_manifest = r3.read(r3.OUT / "fabdem_v1_2_tile_manifest.json")
    existing_ids = set(contract["parent_tile_ids"])
    existing_archives = set(tile_manifest["archives"])
    current = shape(contract["current_fabdem_union_footprint"])
    index = r3.read(DATA / "sp2020_bounded_index.geojson")
    require(len(index["features"]) == index["totalFeatures"] < 1000, "INDEX_TRUNCATED")
    sheets = index["features"]
    require(all(f["properties"]["an_levantamento"] == 2020 for f in sheets), "INDEX_YEAR_DRIFT")
    municipal = r5.project(
        shape(contract["target_family_footprints"]["GEOSAMPA"]), "EPSG:4326", "EPSG:31983"
    )
    # A 1 cm tolerance joins sheet boundary numerical seams; no data mask inferred.
    index_domain = unary_union([shape(f["geometry"]) for f in sheets]).buffer(0.01)
    cells = r7.blocks(municipal.intersection(index_domain), buffer_m=r7.BUFFER_M)
    require(cells, "NO_GEOMETRIC_SP_WINDOW")
    candidates = []
    for i, j in cells:
        core = box(i * 6400, j * 6400, (i + 1) * 6400, (j + 1) * 6400)
        support = box(
            core.bounds[0] - r7.BUFFER_M,
            core.bounds[1] - r7.BUFFER_M,
            core.bounds[2] + r7.BUFFER_M,
            core.bounds[3] + r7.BUFFER_M,
        )
        ids = sorted(
            f["properties"]["cd_quadricula"]
            for f in sheets
            if shape(f["geometry"]).intersection(support).area > 0
        )
        candidates.append((ids, -core.distance(municipal.boundary), i, j, core, support))
    ids, _, i, j, core, support = min(candidates, key=lambda c: (c[0], c[1], c[2], c[3]))
    geographic = r5.project(support, "EPSG:31983", "EPSG:4326")
    required = r7.intersect_tiles(geographic, tiles)
    price = r7.costs(required, tiles, sizes, existing_ids, existing_archives)
    r7sp = next(s for s in contract["scenarios"] if s["id"] == "E4_GEOSAMPA_TARGETED")
    r7es = next(s for s in contract["scenarios"] if s["id"] == "E2_GEOBASES_ES_TARGETED")
    es_overlap = shape(r7es["window_wgs84"]).intersection(geographic)
    sentinel = next(
        p for p in r7sp["sentinel"]["per_block_catalog"] if p["origin_m"] == [i * 6400, j * 6400]
    )
    sp = {
        **price,
        "release": "V1-2",
        "crs": "EPSG:31983",
        "core_origin_m": [i * 6400, j * 6400],
        "core_bounds_m": list(core.bounds),
        "core_area_km2": core.area / 1e6,
        "support_bounds_m": list(support.bounds),
        "buffer_m": r7.BUFFER_M,
        "window_wgs84": mapping(geographic),
        "official_index_sheet_codes": ids,
        "index_records_in_prescreen": len(sheets),
        "index_numeric_tolerance_m": 0.01,
        "selection_rule": (
            "Canonical 6400m cells fully inside municipal/index support; "
            "lexicographic sheet-code list, then boundary setback and XY"
        ),
        "capacity_municipal_full_blocks": len(r7.blocks(municipal)),
        "capacity_municipal_buffered_blocks": len(r7.blocks(municipal, buffer_m=r7.BUFFER_M)),
        "nominal_municipal_area_km2": municipal.area / 1e6,
        "capacity_is": "GEOMETRIC_ONLY_NOT_VALID_TERRAIN_OR_INDEPENDENT_GROUP_COUNT",
        "current_r3_overlap_area_km2": r5.project(
            current.intersection(geographic), "EPSG:4326", "EPSG:31983"
        ).area
        / 1e6,
        "r7_prospective_geobases_overlap": not es_overlap.is_empty,
        "r7_prospective_geobases_overlap_area_km2": r5.project(
            es_overlap, "EPSG:4326", "EPSG:31983"
        ).area
        / 1e6,
        "published_required_archive_bytes": {a: sizes[a] for a in price["all_required_archives"]},
        "sentinel": {
            "status": "CATALOG_FEASIBLE" if sentinel["ordered_full_core_items"] else "UNRESOLVED",
            "origin": "R7 sealed catalog, same physical core",
            "items": sentinel["ordered_full_core_items"],
            "interval": "2026-08-01/2026-08-31",
            "cloud_max_pct": 30,
            "actual_joint_pixel_validity": None,
            "r7_status": r7sp["sentinel"]["status"],
        },
        "potential_geographic_groups": 1,
        "potential_acquisition_families": 1,
        "actual_eligible_groups": 0,
        "programmatic_terrain_file_identity": None,
        "qualification_cost": {
            "new_regional_zip_network_bytes": price["published_zip_bytes"],
            "new_tile_extractions_needed": price["new_tile_count"],
            "target_transfer_bytes": None,
            "effort": "MODERATE: exact files, masks, vertical transform and pixel support remain",
        },
    }
    # Reuse the prior bounded PE3D candidate rather than redesign state-wide coverage.
    pe7 = next(s for s in contract["scenarios"] if s["id"] == "E3_PE3D_TARGETED")
    origin = pe7["sentinel"]["per_block_catalog"][0]["origin_m"]
    pe_core = box(origin[0], origin[1], origin[0] + 6400, origin[1] + 6400)
    pe_support = pe_core.buffer(r7.BUFFER_M, join_style=2)
    pe_geo = r5.project(pe_support, "EPSG:31985", "EPSG:4326")
    pe = {
        **r7.costs(
            r7.intersect_tiles(pe_geo, tiles), tiles, sizes, existing_ids, existing_archives
        ),
        "release": "V1-2",
        "core_origin_m": origin,
        "crs": "EPSG:31985",
        "core_area_km2": 40.96,
        "support_bounds_m": list(pe_support.bounds),
        "footprint_kind": "R7_OFFICIAL_PROGRAM_FOOTPRINT_NOT_DELIVERY",
        "sentinel_status": pe7["sentinel"]["status"],
        "actual_joint_pixel_validity": None,
        "window_wgs84": mapping(pe_geo),
    }
    return sp, pe


def prescreens(rows, pdf, sp_geometry, pe_geometry):
    def source(name, locator=None):
        return {
            "artifact": name,
            "url": rows[name]["url"],
            "sha256": rows[name]["sha256"],
            "locator": locator,
            "classification": "FACT",
        }

    spec = pdf["sp2017_terms.pdf"]["pages"]
    sp = {
        "authority": "Prefeitura Municipal de Sao Paulo / SMUL / Fazenda / GeoSampa",
        "selected_dataset": "GEOSAMPA_MDT_2020",
        "geometry": sp_geometry,
        "2017": {
            "dataset_id": "6f659d23-762a-4e16-9506-e0bd4f535417",
            "title": "Nuvem de pontos MDT 2017",
            "acquisition": "May-July 2017 per official announcement",
            "coverage": "Entire municipality per ISO abstract",
            "density_points_m2": [5, 30],
            "resolution_m_catalog": 0.5,
            "product_format": "LAZ in public download instructions",
            "terrain": "MDT ground-only in abstract; distinct from MDS",
            "accuracy_statement": "PEC-PCD Class A; not a PEC reference-value read",
            "vertical_status": "KNOWN_OTHER_UNRESOLVED",
            "vertical_evidence": (
                "TR p18 requires Imbituba after processing; delivery binding pending"
            ),
            "geoid": (
                "Municipal geoidal-difference model contemplated in TR p24; exact "
                "implementation unbound"
            ),
            "metadata_anomaly": (
                "LI_Lineage describes MDS-minus-MDT object heights despite MDT "
                "title/abstract; do not substitute MDSN for MDT"
            ),
            "tr_reference_verified": "imbituba" in normalized(spec["18"]),
            "sources": [
                source("sp2017_iso.xml", "abstract, LI_Lineage, CRS and linked TR"),
                source("sp2017_terms.pdf", "PDF pages 18,24,29-30"),
                source("sp2017_download.html"),
            ],
        },
        "2020": {
            "dataset_id": "9214d12b-6439-49b5-9e29-e17271b57c78",
            "title": "MDT/MDS 2020 - Articulacao",
            "technical_document_record_id": "892c862e-f564-4b1c-a3d0-9d28052e5d58",
            "product": "MDT GeoTIFF, ground-only, 32 bits, 0.50m; not MDS or MDSN",
            "coverage_document_km2": 1544,
            "resolution_m": 0.5,
            "ground_density_pulses_m2": 4,
            "original_lidar_density_pulses_m2": 10,
            "accuracy_statement": "PEC-PCD Class A",
            "vertical_status": "KNOWN_OTHER_RESOLVABLE",
            "vertical_reference": "Imbituba per delivered MDT attestation",
            "geoid": "MAPGEO2015 for original LiDAR per attestation p3",
            "height_type": (
                "Physical altimetric reference stated; exact type/conventions still to qualify"
            ),
            "egm2008": (
                "Plausible deterministic geoid/frame path; no V3 or operation accepted in R10"
            ),
            "sources": [
                source("sp2020_iso.xml", "Index only; not a raster"),
                source("sp2020_attestation.pdf", "PDF p3 LiDAR and p4 delivered MDT"),
                source("sp2020_download.html", "Distinct MDT 2020 download option"),
            ],
        },
        "license": {
            "scope": "DATA",
            "authenticated": True,
            "license": "CC-BY-SA-4.0",
            "status": "PASS_WITH_ATTRIBUTION_SHARE_ALIKE",
            "source": source("sp_license.html"),
            "obligations": [
                "Attribute PMSP and dataset/version",
                "Preserve license notice",
                "Record share-alike obligations for applicable adapted data",
            ],
            "model_weights_or_combined_stack_rights": "NOT_DECIDED_BY_R10",
        },
        "access": {
            "status": "PUBLIC_DOWNLOAD_DOCUMENTED_EXACT_STATIC_OBJECT_PENDING",
            "mechanism": "Portal search / Download Imagens-MDC / MDT 2020 / map sheet / Download",
            "articulation": "Public WFS geoportal:quadricula_folha_mdt_mds_2020",
            "portal_anonymous_http_probe": "200 JavaScript/security interstitial; not bypassed",
            "login_required_by_official_instructions": False,
            "programmatic_target_download_verified": False,
            "actual_terrain_files_downloaded": 0,
        },
        "unresolved_fields": [
            "exact raster files/version binding and static download identity",
            "native height type/realization/tide/uncertainty and deterministic EGM2008 operation",
            "NoData/masks and actual target support",
            "actual FABDEM support after extraction",
            "actual Sentinel four-band joint validity",
            "independence and leakage qualification",
        ],
        "2017_vs_2020_decision": (
            "2020 has explicit delivered ground GeoTIFF and vertical "
            "statement; 2017 remains distinct with a lineage anomaly"
        ),
    }
    service = r3.read(DATA / "pe_service.json")
    pe = {
        "authority": "Governo de Pernambuco / SRHS / APAC",
        "project": "Pernambuco Tridimensional / PE3D",
        "launch_year": 2016,
        "survey_start": 2014,
        "coverage": "Statewide program; not authenticated delivery extent",
        "acquisition": "Laser profiling and orthophotos",
        "statewide_map_scale": "1:5000",
        "higher_detail": "1:1000 in 17 cities",
        "terrain_product_class": "PE3D MDT; exact deliverable unbound",
        "native_resolution": (
            "UNRESOLVED_FOR_EXACT_PRODUCT; R7 official Recife-use document mentions 1m context"
        ),
        "resolution_status": resolution_gate(map_scale=5000),
        "terrain_semantics_status": "MDT_CONTEXT_NOT_GROUND_CLASSIFICATION_AUTHENTICATED",
        "license_status": "FREE_ACCESS_ONLY_REUSE_UNRESOLVED",
        "license": None,
        "vertical_status": "PUBLIC_METADATA_INSUFFICIENT",
        "height_type": "UNRESOLVED",
        "geoid": "UNRESOLVED",
        "access_status": "PUBLISHED_PORTAL_REQUIRES_REGISTRATION_AND_LOGIN; APAC_TOKEN_REQUIRED",
        "anonymous_delivery_status": "NOT_IDENTIFIED_IN_BOUNDED_PRESCREEN",
        "service_error": service.get("error"),
        "geometry": pe_geometry,
        "public_qualification_paths": [
            "Official public product specifications if published",
            "Anonymous download/index and explicit reuse terms if available",
        ],
        "stop_reason": (
            "Official program/news, landing page and APAC metadata inspected; "
            "no obvious linked public vertical/specification document "
            "resolved remaining fields"
        ),
        "sources": [
            source("pe_program_alternative.html"),
            source("pe_news.html"),
            source("pe_service.json"),
        ],
        "prior_R7_context": "Preserved; FAILED_CATALOG on the previously frozen PE3D window",
        "external_contact_or_login_authorized": False,
    }
    require(service.get("error", {}).get("code") == 499, "PE_SERVICE_STATE_DRIFT")
    return sp, pe


def strategy_rows(sp, pe):
    common = {"fabdem_release": "V1-2", "new_resource_specific_vertical_evidence": False}

    def row(cls, route, scores, **fields):
        require(len(scores) == len(DIMENSIONS), "SCORE_COUNT_DRIFT")
        return {
            **common,
            "class": cls,
            "id": route,
            "scores": {k + "_SCORE": v for k, v in zip(DIMENSIONS, scores, strict=True)},
            **fields,
        }

    return [
        row(
            "S0",
            "GEOBASES_DEFERRED",
            [3, 3, 3, 3, 3, 3, 0, 1, 3, 3, 2, 2],
            authority="IEMA / GeoBases",
            terrain_status="PASS",
            resolution_status="PASS",
            area="Large official 5m product; R7 eight-core design",
            access="PUBLIC",
            license="Public Domain",
            vertical="R9 public evidence exhausted L2/V0; EGM2008 PARTIAL",
            egm2008="Blocked derivative lineage",
            expected_new_zip_bytes=0,
            hard_blockers=[],
            strategy_exclusion="R9_EXHAUSTION_UNCHANGED",
            prior_attempts=["R6", "R7", "R8", "R9"],
            first_group_potential="LOW",
            three_group_value="One prospective family; not eligible",
            cost="R7 S021W041 in existing ZIP",
            sentinel="R7 catalog feasible; actual pixels unmeasured",
        ),
        row(
            "S1",
            "GEOSAMPA_MDT",
            [3, 3, 3, 3, 2, 3, 2, 2, 3, 3, 2, 2],
            authority=sp["authority"],
            terrain_status="PASS",
            resolution_status="PASS",
            area="Municipal coverage; geometry-only capacity",
            access=sp["access"]["status"],
            license=sp["license"]["status"],
            vertical=sp["2020"]["vertical_status"],
            egm2008=sp["2020"]["egm2008"],
            expected_new_zip_bytes=sp["geometry"]["published_zip_bytes"],
            hard_blockers=[],
            strategy_exclusion=None,
            prior_attempts=["R6/R7 metadata screen; no terrain qualification"],
            first_group_potential="HIGH",
            three_group_value=(
                "One acquisition family; multiple geographic areas possible, "
                "independence not established"
            ),
            cost=sp["geometry"],
            sentinel=sp["geometry"]["sentinel"]["status"],
            dataset="GEOSAMPA_MDT_2020",
        ),
        row(
            "S2",
            "PE3D",
            [3, 2, 1, 3, 1, 1, 0, 1, 2, 0, 2, 1],
            authority=pe["authority"],
            terrain_status="UNRESOLVED",
            resolution_status="UNRESOLVED",
            area=pe["coverage"],
            access=pe["access_status"],
            license=pe["license_status"],
            vertical=pe["vertical_status"],
            egm2008="Exact source reference unresolved",
            expected_new_zip_bytes=pe["geometry"]["published_zip_bytes"],
            hard_blockers=[
                (
                    "Current identified delivery requires prohibited "
                    "registration/token; anonymous alternative unproven"
                )
            ],
            strategy_exclusion=None,
            prior_attempts=["R6/R7 metadata and catalog screen"],
            first_group_potential="LOW",
            three_group_value=(
                "Potential independent state acquisition family if public "
                "delivery/license/product resolve"
            ),
            cost=pe["geometry"],
            sentinel=pe["geometry"]["sentinel_status"],
        ),
        row(
            "S3",
            "SIGSC_SANTA_CATARINA",
            [3, 3, 3, 3, 1, 1, 0, 1, 3, 3, 2, 1],
            authority="Governo de Santa Catarina / SIGSC; sealed R6",
            terrain_status="PASS",
            resolution_status="PASS",
            area="Large nominal statewide 1m-class survey; actual delivered coverage unresolved",
            access="Official selectors authenticated; no anonymous delivery qualification",
            license="Reuse unresolved",
            vertical="Imbituba project association; distributed raster realization unresolved",
            egm2008="Delivery semantics unresolved",
            expected_new_zip_bytes=0,
            hard_blockers=["Current official delivery selectors require authentication"],
            strategy_exclusion=None,
            prior_attempts=["R5", "R6", "R7"],
            first_group_potential="LOW",
            three_group_value=(
                "Independent acquisition family remains possible only if public "
                "delivery and license improve"
            ),
            cost="Current R3 tiles available; no acquisition authorized",
            sentinel="Prior probes 100% FABDEM and 100% Sentinel; not all-state validation",
        ),
        row(
            "S4",
            "PUBLIC_SOURCE_S4",
            [0] * 12,
            authority=None,
            terrain_status="UNRESOLVED",
            resolution_status="UNRESOLVED",
            area=None,
            access=None,
            license=None,
            vertical=None,
            egm2008=None,
            expected_new_zip_bytes=0,
            hard_blockers=[],
            strategy_exclusion="NOT_OPENED: neither trigger for an additional family is met",
            prior_attempts=[],
            first_group_potential="LOW",
            three_group_value="Not investigated",
            cost=None,
            sentinel=None,
        ),
        row(
            "S5",
            "VERTICAL_DATUM_INVARIANT_REDESIGN",
            [0] * 12,
            authority="Internal methodological design only",
            terrain_status="NOT_APPLICABLE",
            resolution_status="NOT_APPLICABLE",
            area=None,
            access=None,
            license=None,
            vertical="Systemic trigger required",
            egm2008="Would require a separate scientific design; no target change here",
            expected_new_zip_bytes=0,
            hard_blockers=[],
            strategy_exclusion="SYSTEMIC_TRIGGER_NOT_MET",
            prior_attempts=[],
            first_group_potential="LOW",
            three_group_value="Not a data-source shortcut",
            cost=None,
            sentinel=None,
        ),
    ]


def collect(receipts, prior, dr):
    rows, pdf = metadata(receipts)
    sp_geometry, pe_geometry = geometry_plan()
    sp, pe = prescreens(rows, pdf, sp_geometry, pe_geometry)
    routes = strategy_rows(sp, pe)
    families = [
        {
            "family": "GEOBASES",
            "terrain": "PASS",
            "resolution": "PASS",
            "area": "PASS",
            "access_license": "PASS",
            "primarily_vertical_blocked": True,
        },
        {
            "family": "GEOSAMPA",
            "terrain": "PASS",
            "resolution": "PASS",
            "area": "PASS",
            "access_license": "PASS",
            "primarily_vertical_blocked": False,
        },
        {
            "family": "SIGSC",
            "terrain": "PASS",
            "resolution": "PASS",
            "area": "PASS",
            "access_license": "UNRESOLVED",
            "primarily_vertical_blocked": False,
        },
        {
            "family": "PE3D",
            "terrain": "UNRESOLVED",
            "resolution": "UNRESOLVED",
            "area": "PASS",
            "access_license": "UNRESOLVED",
            "primarily_vertical_blocked": False,
        },
    ]
    trigger, blocked_families = systemic_trigger(families)
    selection = select(routes, systematic=trigger)
    require(
        selection["status"] == PASS and selection["primary"] == "GEOSAMPA_MDT", "UNEXPECTED_ROUTE"
    )
    primary = next(r for r in routes if r["id"] == selection["primary"])
    # Rank only admissible routes; excluded routes have no fictional numeric rank.
    for row in routes:
        row["rank"] = (
            selection["ranked_viable"].index(row["id"]) + 1
            if row["id"] in selection["ranked_viable"]
            else None
        )
        row["score_basis"] = (
            "Ordinal metadata judgments, with limitations in the route fields "
            "and prescreens; not a probability or sum"
        )
    next_gates = [
        (
            "Bind exact 2020 MDT files, articulation and version; reject "
            "MDS/MDSN and normalized object heights"
        ),
        "Authenticate data license binding and retain attribution/share-alike obligations",
        (
            "Authenticate native datum, height type, realization/tide, "
            "uncertainty and reproducible EGM2008 operation before T10"
        ),
        (
            "Freeze the geometry-only R10 core and support; authenticate "
            "files, NoData and actual contiguous target support"
        ),
        (
            "Authenticate/extract only required FABDEM V1-2 tiles from "
            "existing R3 ZIP with zero new archive cost"
        ),
        (
            "Apply frozen August 2026 cloud<=30 deterministic scene order; "
            "actual B04/B03/B02/B08 joint validity >=95%"
        ),
        (
            "Qualify independent elevation lineage and leakage/buffers; one "
            "geographic group remains zero until every gate passes"
        ),
        (
            "Preserve R0 minimum groups 2 TRAIN / 6 DEV / 2 CONFIRM and >=8 "
            "blocks each DEV/CONFIRM; no threshold relaxation"
        ),
        (
            "Fail closed on any mandatory unresolved gate; do not replace the "
            "frozen core using terrain performance"
        ),
    ]
    inventory = {
        "strategies": [r["id"] for r in routes],
        "strategy_classes": sorted(CLASSES),
        "public_metadata": rows,
        "pdf_extraction": PDF_TEXT.relative_to(r0.ROOT).as_posix(),
        "epistemic_policy": (
            "Official document statements are FACT; transfer to exact "
            "uninspected files and future eligibility are UNRESOLVED"
        ),
        "R0_exact_independence": dr["source_qualification"]["independence"],
        "R0_exact_split_unit": dr["splits"]["unit"],
        "R0_exact_leakage_checks": dr["splits"]["leakage_checks"],
        "R0_exact_group_receipts": dr["splits"]["receipts"],
        "R0_split_requirements": {
            k: dr["splits"][k]
            for k in (
                "min_train_groups",
                "min_dev_groups",
                "min_confirm_groups",
                "min_blocks_each_of_dev_and_confirm",
            )
        },
        "roadmap": (
            "First qualify one GeoSampa 2020 geographic/acquisition group. "
            "Future independent PE3D or SIGSC families require improved "
            "public delivery/license/vertical evidence; no automatic "
            "searches. Three split roles do not replace the exact 2/6/2 R0 "
            "counts."
        ),
        "current_eligible_groups": 0,
        "systemic_family_audit": families,
        "systemic_strong_vertical_only_families": blocked_families,
        "next_stage": NEXT_SP,
        "next_stage_pass_fail_gates": next_gates,
        "acquisition_authorized_by_R10": False,
    }
    matrix = {
        "strategies": routes,
        "decision": selection,
        "lexicographic_order": [
            "vertical/provenance resolvability",
            "terrain",
            "area",
            "license",
            "FABDEM",
            "Sentinel",
            "independence",
            "cost",
        ],
        "S5_status": "TRIGGERED" if trigger else "NOT_TRIGGERED",
        "systemic_test": families,
        "why_primary": (
            "Delivered ground MDT GeoTIFF and native vertical statement, "
            "explicit data license, public articulation, R7 Sentinel catalog "
            "and no new FABDEM ZIP"
        ),
        "why_not_2017": sp["2017_vs_2020_decision"],
        "why_not_geobases": "Unchanged resource-specific public evidence exhausted at L2/V0 in R9",
        "contingency_reason": (
            "No second concrete route currently clears prohibited-interaction "
            "and qualification constraints; no default login/contact fallback"
        ),
    }
    decision = {
        **LOCKS,
        "M3_R10_STATUS": selection["status"],
        "BASELINE_HEAD": HEAD,
        "BASELINE_WORKTREE_CLEAN_OBSERVED": True,
        "PUBLIC_METADATA_HTTP_ATTEMPTS": len(rows),
        "PUBLIC_METADATA_HTTP_200_RESPONSES": sum(
            row["http_status"] == 200 for row in rows.values()
        ),
        "M3_R9_RESULT_SHA256": prior[r9.RESULT_KEY],
        "M3_R8_RESULT_SHA256": prior["M3_R8_RESULT_SHA256"],
        "M3_R7_RESULT_SHA256": prior["M3_R7_RESULT_SHA256"],
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "CURRENT_ELIGIBLE_TARGET_GROUP_COUNT": 0,
        "STRATEGY_COUNT": 6,
        "PRIMARY_ROUTE": selection["primary"],
        "PRIMARY_TARGET_FAMILY": "GEOSAMPA_MDT_2020",
        "PRIMARY_ROUTE_RANK": 1,
        "PRIMARY_ROUTE_FIRST_GROUP_POTENTIAL": primary["first_group_potential"],
        "PRIMARY_ROUTE_THREE_GROUP_VALUE": primary["three_group_value"],
        "PRIMARY_ROUTE_HARD_BLOCKER_COUNT": 0,
        "PRIMARY_ROUTE_UNRESOLVED_FIELD_COUNT": len(sp["unresolved_fields"]),
        "PRIMARY_ROUTE_REQUIRED_FABDEM_TILE_COUNT": len(sp_geometry["total_required_tile_ids"]),
        "PRIMARY_ROUTE_REQUIRED_FABDEM_TILE_IDS": sp_geometry["total_required_tile_ids"],
        "PRIMARY_ROUTE_NEW_FABDEM_ARCHIVE_COUNT": sp_geometry["new_archive_count"],
        "PRIMARY_ROUTE_EXPECTED_FABDEM_DOWNLOAD_BYTES": sp_geometry["published_zip_bytes"],
        "PRIMARY_ROUTE_VERTICAL_STATUS": sp["2020"]["vertical_status"],
        "PRIMARY_ROUTE_LICENSE_STATUS": sp["license"]["status"],
        "PRIMARY_ROUTE_TERRAIN_SEMANTICS_STATUS": "PASS",
        "PRIMARY_ROUTE_RESOLUTION_STATUS": "PASS",
        "PRIMARY_ROUTE_ACCESS_STATUS": sp["access"]["status"],
        "PRIMARY_ROUTE_SENTINEL_CATALOG_STATUS": sp_geometry["sentinel"]["status"],
        "CONTINGENCY_ROUTE": selection["contingency"],
        "GEOBASES_ROUTE_STATUS": "DEFERRED_BLOCKED_VERTICAL_LINEAGE",
        "GEOBASES_RESELECTED": False,
        "GEOSAMPA_ROUTE_STATUS": "PRIMARY_MDT_2020_QUALIFICATION_PENDING",
        "PE3D_ROUTE_STATUS": "NOT_SELECTED_PUBLIC_DELIVERY_PRODUCT_LICENSE_VERTICAL_UNRESOLVED",
        "SIGSC_ROUTE_STATUS": "DEFERRED_R6_DELIVERY_LICENSE_VERTICAL_BLOCKERS_PRESERVED",
        "VERTICAL_DATUM_SYSTEMIC_BLOCKER_STATUS": "NOT_TRIGGERED",
        "VERTICAL_DATUM_INVARIANT_REDESIGN_TRIGGER": trigger,
        "R0_BLOCK_AREA_KM2": 40.96,
        "R0_REQUIRED_GROUPS_BY_ROLE": {"TRAIN": 2, "DEV": 6, "M3_CONFIRM": 2},
        "NEXT_STAGE": NEXT_SP,
    }
    return {INVENTORY: inventory, MATRIX: matrix, SP: sp, PE: pe}, decision


def seal_run(receipts, artifacts, decision):
    require(not OUT.exists(), "OUTPUT_ALREADY_EXISTS")
    files = {n: encode(v) for n, v in artifacts.items()}
    manifest = encode(
        {
            "schema": "m3_target_source_strategy_decision.v1",
            "decision": decision,
            "inputs": {p.as_posix(): info for p, info in receipts.items()},
            "artifacts": {n: r5.file_seal(b) for n, b in files.items()},
        }
    )
    decision = {**decision, RESULT_KEY: digest(manifest)}
    files.update({"result_manifest.json": manifest, "decision.json": encode(decision)})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT.parent) as temporary:
        staged = Path(temporary) / "run01"
        staged.mkdir()
        for name, data in files.items():
            (staged / name).write_bytes(data)
        r4.check_preserved(receipts)
        head()
        staged.rename(OUT)
    return decision


def verify_run(receipts, prior, dr, *, out=OUT, expected_sha=RESULT_SHA):
    names = ARTIFACTS | {"decision.json", "result_manifest.json"}
    require({p.name for p in out.iterdir()} == names, "R10_FILE_SET_DRIFT")
    sealed = {out / n: r1.receipt(r3.safe_path(out / n)) for n in names}
    sha = sealed[out / "result_manifest.json"]["sha256"]
    require(sha == expected_sha, "R10_HASH_DRIFT")
    manifest, decision = r3.read(out / "result_manifest.json"), r3.read(out / "decision.json")
    require(decision == {**manifest["decision"], RESULT_KEY: sha}, "R10_DECISION_DRIFT")
    require(manifest["schema"] == "m3_target_source_strategy_decision.v1", "R10_SCHEMA_DRIFT")
    require(set(manifest["artifacts"]) == ARTIFACTS, "R10_ARTIFACT_SET_DRIFT")
    for name, info in manifest["artifacts"].items():
        require(
            all(info[k] == sealed[out / name][k] for k in ("bytes", "sha256")), "R10_ARTIFACT_DRIFT"
        )
    for name, info in manifest["inputs"].items():
        path = r3.safe_path(Path(name))
        current = r1.receipt(path)
        require(current == info, "R10_INPUT_DRIFT")
        if path in receipts:
            require(receipts[path] == info, "R10_CLOSURE_DRIFT")
        receipts[path] = current
    artifacts, fresh = collect(receipts, prior, dr)
    require(fresh == manifest["decision"], "R10_RECOMPUTED_DECISION_DRIFT")
    require(
        all(encode(v) == (out / n).read_bytes() for n, v in artifacts.items()),
        "R10_RECOMPUTED_ARTIFACT_DRIFT",
    )
    require(all(decision[k] == v for k, v in LOCKS.items()), "R10_SCOPE_DRIFT")
    require(
        manifest["inputs"] == {p.as_posix(): info for p, info in receipts.items()},
        "R10_INPUT_SET_DRIFT",
    )
    r4.check_preserved({**receipts, **sealed})
    head()
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "sealed_artifact_count": len(sealed),
        "authenticated_entry_count": len(receipts),
        "hash_preservation": True,
        "size_preservation": True,
        "mtime_preservation": True,
        **{k: v for k, v in LOCKS.items() if type(v) is int},
        "M3_R10_STATUS": decision["M3_R10_STATUS"],
        "PRIMARY_ROUTE": decision["PRIMARY_ROUTE"],
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Offline and strictly read-only.")
    args = parser.parse_args()
    try:
        head(initial=not args.verify)
        receipts, prior, dr = authenticate()
        if args.verify:
            result = verify_run(receipts, prior, dr)
        else:
            artifacts, decision = collect(receipts, prior, dr)
            result = seal_run(receipts, artifacts, decision)
        print(encode(result).decode(), end="")
    except (OSError, KeyError, ValueError, RuntimeError, ET.ParseError) as exc:
        print(
            json.dumps({"M3_R10_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
