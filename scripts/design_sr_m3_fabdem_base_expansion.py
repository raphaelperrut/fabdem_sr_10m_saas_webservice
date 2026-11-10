"""Preregister metadata-only FABDEM V1-2 expansion scenarios for M3."""

from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import sys
from collections import Counter
from math import ceil, floor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import resolve_sr_m3_target_source_blockers as r6  # noqa: E402

r5, r4, r3, r1, r0 = r6.r5, r6.r4, r6.r3, r6.r1, r6.r0
require, encode, digest = r6.require, r6.encode, r6.digest
HEAD = "ab5fcfa011fdf700f57b4916f6ac67557f78db52"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R7-fabdem-base-expansion-design/run01"
RESULT_KEY = "M3_FABDEM_BASE_EXPANSION_DESIGN_RESULT_SHA256"
RESULT_SHA = "3d2b74d97277717c6b0b9e41c0a4a49b1a59c8baef9874471055a8beae33513b"
CONTRACT, TILE_PLAN, ARCHIVE_PLAN, BENEFITS = (
    "m3_fabdem_base_expansion_contract.json",
    "m3_fabdem_expansion_tile_plan.json",
    "m3_fabdem_expansion_archive_plan.json",
    "m3_fabdem_expansion_target_benefit_matrix.json",
)
ARTIFACTS = {CONTRACT, TILE_PLAN, ARCHIVE_PLAN, BENEFITS}
BRISTOL = r4.r2.BRISTOL
BLOCK_M = 6400
BUFFER_M = r5.BUFFER_M
BLOCK_KM2 = BLOCK_M**2 / 1e6
CONTROL = "E0_CURRENT_12_TILES"
PE_SERVICE = "https://geoportal.apac.pe.gov.br/server/rest/services/MDTPE3D/ImageServer"
SP_CATALOG = (
    "https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/srv/resources/"
    "datasets/9214d12b-6439-49b5-9e29-e17271b57c78"
)
SP_ATTESTATION = (
    "https://metadados.geosampa.prefeitura.sp.gov.br/geonetwork/intranet/api/records/"
    "892c862e-f564-4b1c-a3d0-9d28052e5d58/attachments/voo2020_ATESTADO-T%C3%89CNICO_PMSP.pdf"
)
ES_NORTH = (
    "https://ide.geobases.es.gov.br/layers/geonode%3Amapes-2012-2015-mdt-es-norte-5m-"
    "epsg_31984/metadata_detail"
)
ES_SPEC = "https://ide.geobases.es.gov.br/documents/1258/download"
SP_LICENSE = (
    "https://prefeitura.sp.gov.br/web/licenciamento/w/licen%C3%A7a-para-uso-de-dados-do-geosampa"
)
SP_DOWNLOAD = (
    "https://prefeitura.sp.gov.br/w/noticia/portal-geosampa-ganha-camadas-"
    "sobre-patrimonio-ambiental-e-melhoramentos-viarios"
)
PE_RECIFE = (
    "https://conselhodacidade.recife.pe.gov.br/sites/default/files/2025-04/"
    "Apresenta%C3%A7%C3%A3o%20ProMorar%20CONSELHO%20DA%20CIDADE.pdf"
)
IBGE_API = "https://servicodados.ibge.gov.br/api/v3/malhas/"
STAC = "https://earth-search.aws.element84.com/v1/search"
DTM_TYPES = {
    "BARE_EARTH_DTM",
    "MUNICIPAL_LIDAR_DTM",
    "CONTOUR_AND_SPOT_HEIGHT_DTM",
    "STATEWIDE_LIDAR_DTM_PROGRAM",
    "BARE_EARTH_LIDAR_GEOTIFF_2020",
}


def authenticate_head():
    git = r0.git
    require(git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    require(not git("diff", "--cached", "--name-only", "HEAD", "--"), "INDEX_CHANGED")


def authenticate():
    authenticate_head()
    receipts = {}

    def seal(path, sha, size=None):
        info = r1.authenticated_file(r3.safe_path(path), sha)
        require(size is None or size == info["bytes"], f"SIZE_DRIFT: {path.name}")
        receipts[path] = info

    def read(path):
        data = r3.safe_path(path).read_bytes()
        require(digest(data) == receipts[path]["sha256"], f"READ_DRIFT: {path.name}")
        return json.loads(data)

    decision_path = r6.OUT / "decision.json"
    decision_info = r1.receipt(r3.safe_path(decision_path))
    receipts[decision_path] = decision_info
    prior = read(decision_path)
    prior_sha = prior[r6.RESULT_KEY]
    require(prior_sha == r6.RESULT_SHA, "R6_DECISION_HASH_DRIFT")
    manifest_path = r6.OUT / "result_manifest.json"
    seal(manifest_path, prior_sha)
    manifest = read(manifest_path)
    require(
        prior == {**manifest["decision"], r6.RESULT_KEY: prior_sha}
        and prior["M3_R6_STATUS"] == "BLOCKED_MULTIPLE_CONSTRAINTS"
        and prior["R6_ELIGIBLE_GROUP_COUNT"] == 0,
        "R6_RESULT_DRIFT",
    )
    require(set(manifest["artifacts"]) == set(r6.ARTIFACTS), "R6_ARTIFACT_SET_DRIFT")
    for name, info in manifest["artifacts"].items():
        seal(r6.OUT / name, info["sha256"], info["bytes"])
    # The exact paths are authenticated by the tracked R6 result hash before opening them.
    for name, info in manifest["inputs"].items():
        path = r0.ROOT / Path(name)
        seal(path, info["sha256"], info["bytes"])
    design = read(r0.OUT / "m3_retraining_design.json")
    require(
        receipts[r0.OUT / "m3_retraining_design.json"]["sha256"] == r1.DESIGN_SHA
        and design["decision"]["M3_R0_STATUS"] == "PASS_DESIGN_ONLY",
        "R0_DESIGN_DRIFT",
    )
    r3_manifest = read(r3.OUT / "result_manifest.json")
    require(
        receipts[r3.OUT / "result_manifest.json"]["sha256"] == r3.RESULT_SHA
        and r3_manifest["decision"]["M3_R3_STATUS"] == "PASS_AUTHENTICATED_RESEARCH_BASE",
        "R3_RESULT_DRIFT",
    )
    r4_decision = read(r4.OUT / "decision.json")
    require(
        r4_decision["M3_R4_STATUS"] == "PASS_DESIGN_ONLY"
        and r4_decision["M3_PRIMARY_BASE_TERRAIN"] == "FABDEM_V1_2"
        and r4_decision["DEPLOYMENT_INPUT_MATCH"] is False,
        "R4_STATE_DRIFT",
    )
    hashes = {name: r4_decision[f"{Path(name).stem.upper()}_SHA256"] for name in r5.R4_HASHES}
    require(
        all(receipts[r4.OUT / name]["sha256"] == sha for name, sha in hashes.items())
        and hashes[r4.MIGRATION] == prior["M3_R4_MIGRATION_CONTRACT_SHA256"],
        "R4_CONTRACT_DRIFT",
    )
    r5_decision = read(r5.OUT / "decision.json")
    require(
        r5_decision[r5.RESULT_KEY]
        == prior["M3_R5_RESULT_SHA256"]
        == receipts[r5.OUT / "result_manifest.json"]["sha256"]
        == r5.RESULT_SHA
        and r5_decision["M3_R5_STATUS"] == "BLOCKED_MULTIPLE_CONSTRAINTS"
        and r5_decision["INDEPENDENT_ELIGIBLE_GROUP_COUNT"] == 0,
        "R5_RESULT_DRIFT",
    )
    for name in (r3.INDEX, "bristol_listing.html"):
        path = r3.OUT / name
        info = r3_manifest["files"][str(path)]
        seal(path, r3.METADATA[name], info["bytes"])
    for name, info in r3_manifest["files"].items():
        path = Path(name)
        if path in receipts:
            require(receipts[path] == info, f"R3_RECEIPT_DRIFT: {path.name}")
    tiles = read(r3.OUT / r4.TILES)
    require(
        len(tiles["tiles"]) == 12
        and r4_decision["FABDEM_VERTICAL_REFERENCE"] == "EGM2008"
        and r4_decision["FABDEM_PHYSICAL_UNIT"] == "meters"
        and r4_decision["FABDEM_PROVENANCE_GRADE"] == "B4_RESEARCH_BASE_FULLY_QUALIFIED",
        "R3_BASE_IDENTITY_DRIFT",
    )
    selection = read(r0.OUT / "m3_selection_contract.json")
    require(selection["evaluation_geometry"]["block_px"] == 640, "R0_BLOCK_DRIFT")
    listing = (r3.OUT / "bristol_listing.html").read_bytes()
    require(digest(listing) == receipts[r3.OUT / "bristol_listing.html"]["sha256"], "LISTING_DRIFT")
    coverage = read(r6.OUT / "authenticated_target_coverage_audit.json")
    sample = coverage["BLUMENAU_MDT_2022_2023"]["tiff"]
    require(receipts[r6.sample_paths()[2]] == sample["file"], "R6_SAMPLE_RECEIPT_DRIFT")
    return {
        "receipts": receipts,
        "r6_sha": prior_sha,
        "r4_hashes": hashes,
        "base_id": r4_decision["M3_PRIMARY_BASE_TERRAIN_ID"],
        "tile_manifest": tiles,
        "tile_manifest_sha": receipts[r3.OUT / r4.TILES]["sha256"],
        "index": read(r3.OUT / r3.INDEX),
        "listing": listing.decode("utf-8"),
        "r1_footprints": read(r1.OUT / "source_footprints.geojson"),
        "splits": read(r0.OUT / "m3_data_requirements.json")["splits"],
        "r6_sample": sample,
    }


def source_json(url, *, payload=None, limit=5_000_000):
    headers = {"User-Agent": "M3-R7 metadata-only audit", "Accept-Encoding": "identity"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, data=encode(payload) if payload is not None else None, headers=headers)
    with urlopen(request, timeout=30) as response:
        data = response.read(limit + 1)
    require(len(data) <= limit, "METADATA_SIZE_LIMIT")
    if data.startswith(bytes((31, 139))):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(limit + 1)
        require(len(data) <= limit, "DECOMPRESSED_METADATA_SIZE_LIMIT")
    return json.loads(data), {"url": url, "sha256": digest(data)}


def ibge_boundary(path):
    from shapely.geometry import shape
    from shapely.ops import unary_union

    query = urlencode({"formato": "application/vnd.geo+json", "qualidade": "maxima"})
    data, receipt = source_json(f"{IBGE_API}{path}?{query}")
    return unary_union([shape(row["geometry"]) for row in data["features"]]), receipt


def municipal_articulation():
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    indexes, sheets = [], []
    for scale, field in ((1000, "mdt"), (5000, "mdt_raster")):
        url = f"{r6.BLUMENAU}/server/rest/services/voo/Articulacao_{scale}_2022/MapServer/0/query?"
        where = f"{field} IS NOT NULL"
        count, _ = source_json(
            url
            + urlencode(
                {
                    "where": where,
                    "returnCountOnly": "true",
                    "f": "json",
                }
            )
        )
        data, receipt = source_json(
            url
            + urlencode(
                {
                    "where": where,
                    "outFields": f"folha,{field}",
                    "orderByFields": "folha ASC",
                    "resultRecordCount": 1000,
                    "returnGeometry": "true",
                    "outSR": 31982,
                    "f": "json",
                }
            )
        )
        require(
            data["spatialReference"]["wkid"] == 31982
            and not data.get("exceededTransferLimit")
            and len(data["features"]) == count["count"],
            "INCOMPLETE_MUNICIPAL_INDEX",
        )
        rows = []
        for feature in data["features"]:
            attrs = feature["attributes"]
            if not (attrs[field] or "").startswith(r6.BLUMENAU + "/voo/"):
                continue
            rings = feature["geometry"]["rings"]
            require(len(rings) == 1, "UNEXPECTED_ARTICULATION_POLYGON")
            rows.append((attrs["folha"], Polygon(rings[0])))
        require(len({key for key, _ in rows}) == len(rows), "DUPLICATE_MUNICIPAL_SHEET_ID")
        sheets.extend(geom for _, geom in rows)
        indexes.append(
            {
                **receipt,
                "scale": scale,
                "catalog_row_count": count["count"],
                "linked_sheet_count": len(rows),
                "sheet_ids": sorted(key for key, _ in rows),
                "nominal_union_km2": unary_union([geom for _, geom in rows]).area / 1e6,
            }
        )
    nominal = unary_union(sheets)
    return r5.project(nominal, "EPSG:31982", "EPSG:4326"), indexes


def catalog_families(inputs):
    from shapely.geometry import box, shape
    from shapely.ops import unary_union

    historical = {
        row["properties"]["source_id"]: shape(row["geometry"])
        for row in inputs["r1_footprints"]["features"]
    }
    blumenau, indexes = municipal_articulation()
    sp, sp_receipt = ibge_boundary("municipios/3550308")
    es, es_receipt = ibge_boundary("estados/32")
    pe, pe_receipt = source_json(PE_SERVICE + "?f=pjson")
    north = r5.project(box(262555, 7825950, 430625, 8021830), "EPSG:31984", "EPSG:4326")
    south = r5.project(box(199335, 7642200, 416010, 7853410), "EPSG:31984", "EPSG:4326")
    sample = inputs["r6_sample"]
    return {
        "SIGSC": {
            "footprint": historical["SIGSC_MDT"],
            "crs": "EPSG:31982",
            "meters": 1.0,
            "terrain": "BARE_EARTH_DTM",
            "footprint_kind": "NOMINAL_SURVEY_FOOTPRINT_ONLY",
            "vertical": "Imbituba family evidence; delivery realization/height type unresolved",
            "license": "L1_FREE_ACCESS_ONLY",
            "delivery": "GOVBR_OR_UDESC_AUTHENTICATION_REQUIRED",
            "documentarily_resolvable": False,
            "sources": [r6.SIGSC_METADATA, r6.MPSC, r6.GEOLAB],
        },
        "BLUMENAU": {
            "footprint": blumenau,
            "crs": "EPSG:31982",
            "meters": 0.5,
            "terrain": "MUNICIPAL_LIDAR_DTM",
            "footprint_kind": "OFFICIAL_LINKED_ARTICULATION",
            "vertical": "V0 for authenticated sheet",
            "license": "L1_FREE_ACCESS_ONLY",
            "delivery": "ONE_AUTHENTICATED_RURAL_SHEET; REMAINING_LINKED_INDEX",
            "documentarily_resolvable": True,
            "sources": [r6.BLUMENAU, r6.MUNICIPAL_INDEX],
            "articulation": indexes,
            "authenticated_sample": {
                "sheet_id": sample["sheet_id"],
                "count": 1,
                "valid_area_km2": sample["valid_area_m2"] / 1e6,
                "largest_valid_component_km2": sample["largest_valid_component_m2"] / 1e6,
                "fabdem_fraction": sample["fabdem"]["strict_valid_fraction"],
                "sentinel_fraction": sample["sentinel"]["joint_valid_fraction"],
            },
        },
        "GEOBASES_ES": {
            "footprint": es.intersection(unary_union([north, south])),
            "planning_areas": {
                "NORTH_EXCLUSIVE_CATALOG_ENVELOPE": es.intersection(north.difference(south)),
                "SOUTH_EXCLUSIVE_CATALOG_ENVELOPE": es.intersection(south.difference(north)),
            },
            "crs": "EPSG:31984",
            "meters": 5.0,
            "terrain": "CONTOUR_AND_SPOT_HEIGHT_DTM",
            "footprint_kind": "OFFICIAL_PRODUCT_EXTENTS_CLIPPED_TO_STATE",
            "vertical": "MAPES legacy Imbituba control/MAPGEO2010; no V3 for 2026 derivatives",
            "license": "PUBLIC_DOMAIN_FOR_NORTH_AND_SOUTH_CATALOG_LAYERS",
            "delivery": "GEOBASES_2026_GEOTIFF_PRODUCTS; EXACT_SHEETS_AND_MASK_PENDING",
            "documentarily_resolvable": True,
            "portal_access": "PUBLIC",
            "training_reuse": "SUPPORTED_BY_CATALOG_PUBLIC_DOMAIN",
            "model_weight_redistribution": "NOT_ASSESSED_FOR_COMBINED_TRAINING_STACK",
            "sources": [ES_NORTH, r6.MAPES_DTM, ES_SPEC],
            "boundary_receipt": es_receipt,
            "product_extents_epsg31984": {
                "north": [262555, 7825950, 430625, 8021830],
                "south": [199335, 7642200, 416010, 7853410],
            },
        },
        "PE3D": {
            "footprint": historical["PE3D_MDT"],
            "crs": "EPSG:31985",
            "meters": None,
            "terrain": "STATEWIDE_LIDAR_DTM_PROGRAM",
            "footprint_kind": "STATEWIDE_PROGRAM_FOOTPRINT_NOT_RASTER_DELIVERY",
            "vertical": "V0 for exact product",
            "license": "L1_FREE_ACCESS_ONLY",
            "delivery": "APAC_METADATA_TOKEN_REQUIRED; 1M DOCUMENTED FOR RECIFE USE",
            "documentarily_resolvable": False,
            "portal_access": "FREE_WITH_REGISTRATION",
            "training_reuse": "UNCONFIRMED",
            "model_weight_redistribution": "UNRESOLVED",
            "sources": [r6.PE3D, PE_SERVICE, PE_RECIFE],
            "apac_service_metadata": {"receipt": pe_receipt, "error": pe.get("error")},
        },
        "GEOSAMPA": {
            "footprint": sp,
            "crs": "EPSG:31983",
            "meters": 0.5,
            "terrain": "BARE_EARTH_LIDAR_GEOTIFF_2020",
            "footprint_kind": "OFFICIAL_MUNICIPAL_DELIVERY_ENVELOPE",
            "vertical": "Imbituba in 2020 technical attestation; realization and V3 pending",
            "license": "CC_BY_SA_4_0_PORTAL_TERMS; CONFIRM_EXACT_FILE_BINDING",
            "delivery": "2020_RASTER_ATTESTED_AND_PORTAL_DOWNLOAD_DOCUMENTED",
            "documentarily_resolvable": True,
            "portal_access": "PUBLIC_DOWNLOAD",
            "training_reuse": "PORTAL_REUSE_WITH_ATTRIBUTION_AND_SHARE_ALIKE",
            "model_weight_redistribution": "UNRESOLVED",
            "sources": [SP_CATALOG, SP_ATTESTATION, SP_LICENSE, SP_DOWNLOAD],
            "boundary_receipt": sp_receipt,
            "survey_note": "2020 raster is distinct from the 2017 LAZ candidate; "
            "no metadata transfer.",
        },
    }


def indexed_tiles(index, listing):
    from shapely.geometry import shape

    sizes = {
        name: int(size)
        for name, size in re.findall(
            r'<a href="([^"]+_FABDEM_V1-2\.zip)">[^<]+</a></td>\s*'
            r"<td>[^<]+</td>\s*<td>([0-9]+)</td>",
            listing,
        )
    }
    tiles = {}
    member_counts = Counter()
    for row in index["features"]:
        props = row["properties"]
        tile_id, name = props["tile_name"], props["file_name"]
        require(name == f"{tile_id}_FABDEM_V1-2.tif", "WRONG_FABDEM_RELEASE")
        alias = props["zipfile_name"]
        archive = re.sub(r"([NS])-([0-9])", r"\1\2", alias)
        member_counts[archive] += 1
        tiles[tile_id] = {
            "tile_id": tile_id,
            "archive": archive,
            "geometry": shape(row["geometry"]),
        }
    require(len(tiles) == 19011 and sizes, "BRISTOL_INDEX_OR_LISTING_DRIFT")
    return tiles, sizes, member_counts


def intersect_tiles(footprint, tiles):
    return sorted(
        key
        for key, tile in tiles.items()
        if tile["geometry"].intersects(footprint)
        and tile["geometry"].intersection(footprint).area > 0
    )


def domain_status(footprint, parent):
    if footprint is None or footprint.is_empty:
        return "UNKNOWN_FOOTPRINT"
    if parent.covers(footprint):
        return "INSIDE_CURRENT_FABDEM_DOMAIN"
    if footprint.intersection(parent).area == 0:
        return "OUTSIDE_CURRENT_FABDEM_DOMAIN"
    return "PARTIALLY_OUTSIDE_CURRENT_FABDEM_DOMAIN"


def blocks(geometry, *, buffer_m=0):
    """Count full disjoint 6.4 km blocks on a fixed local metric lattice."""
    import numpy as np
    import shapely

    if geometry.is_empty:
        return []
    left, bottom, right, top = geometry.bounds
    x, y = np.meshgrid(
        np.arange(ceil(left / BLOCK_M), floor(right / BLOCK_M), dtype="int64"),
        np.arange(ceil(bottom / BLOCK_M), floor(top / BLOCK_M), dtype="int64"),
    )
    x, y = x.ravel(), y.ravel()
    cells = shapely.box(
        x * BLOCK_M - buffer_m,
        y * BLOCK_M - buffer_m,
        (x + 1) * BLOCK_M + buffer_m,
        (y + 1) * BLOCK_M + buffer_m,
    )
    shapely.prepare(geometry)
    contained = shapely.covers(geometry, cells)
    return sorted(zip(x[contained].tolist(), y[contained].tolist(), strict=True))


def costs(ids, tiles, sizes, existing_ids, existing_archives):
    new_ids = sorted(set(ids) - existing_ids)
    relevant = sorted({tiles[tile]["archive"] for tile in ids})
    require(all(name in sizes for name in relevant), "UNLISTED_OFFICIAL_ZIP")
    new_archives = sorted(set(relevant) - existing_archives)
    return {
        "total_required_tile_ids": sorted(ids),
        "already_authenticated_tile_ids": sorted(set(ids) & existing_ids),
        "new_tile_ids": new_ids,
        "new_tile_count": len(new_ids),
        "all_required_archives": relevant,
        "new_archive_ids": new_archives,
        "new_archive_count": len(new_archives),
        "published_zip_bytes": sum(sizes[name] for name in new_archives),
    }


def candidate_window(family, parent, tiles, sizes, existing_ids, existing_archives):
    """Compare one-tile windows first. All footprint costs use the full regional container."""
    from shapely.geometry import box, mapping

    crs = family["crs"]
    candidates = []
    areas = family.get("planning_areas", {"OFFICIAL_SCREENING_FOOTPRINT": family["footprint"]})
    for label, footprint in areas.items():
        outside = footprint.difference(parent)
        metric = r5.project(outside, "EPSG:4326", crs)
        area_ids = intersect_tiles(outside, tiles)
        for key in area_ids:
            if key in existing_ids:
                continue
            tile = r5.project(tiles[key]["geometry"], "EPSG:4326", crs)
            # A nominal edge setback avoids treating unknown native seam support as available.
            domain = metric.intersection(tile.buffer(-60))
            safe_blocks = blocks(domain, buffer_m=BUFFER_M)
            if not safe_blocks:
                continue
            cell_ids = set(safe_blocks)
            # Prefer a contiguous rectangle of eight full blocks when possible.
            rectangles = [(2, 4), (4, 2), (2, 2), (1, 2), (2, 1), (1, 1)]
            windows = []
            for nx, ny in rectangles:
                for i, j in safe_blocks:
                    if not all(
                        (i + dx, j + dy) in cell_ids for dx in range(nx) for dy in range(ny)
                    ):
                        continue
                    core = box(i * BLOCK_M, j * BLOCK_M, (i + nx) * BLOCK_M, (j + ny) * BLOCK_M)
                    window = box(
                        *(
                            (
                                core.bounds[0] - BUFFER_M,
                                core.bounds[1] - BUFFER_M,
                                core.bounds[2] + BUFFER_M,
                                core.bounds[3] + BUFFER_M,
                            )
                        )
                    )
                    if domain.covers(window):
                        windows.append((nx * ny, i, j, window))
                if windows:
                    break
            count, i, j, window = min(windows, key=lambda row: (row[1], row[2]))
            geographic = r5.project(window, crs, "EPSG:4326")
            ids = intersect_tiles(geographic, {item: tiles[item] for item in area_ids})
            require(ids == [key], "ONE_TILE_PLAN_INTERSECTION_DRIFT")
            price = costs(ids, tiles, sizes, existing_ids, existing_archives)
            candidates.append(
                {
                    **price,
                    "planning_area": label,
                    "window_wgs84": mapping(geographic),
                    "window_crs": crs,
                    "window_bounds_m": list(window.bounds),
                    "anchor_block_lattice": [i, j],
                    "potential_blocks": count,
                    "potential_target_area_km2": window.area / 1e6,
                    "potential_source_families": 1,
                    "potential_independent_groups": 1,
                }
            )
    if not candidates:
        return None
    # Require useful geometry before cost. Prefer 8-block windows, then minimize acquisition.
    return min(
        candidates,
        key=lambda row: (
            -int(row["potential_blocks"] >= 8),
            row["new_archive_count"],
            row["published_zip_bytes"],
            row["new_tile_count"],
            -row["potential_blocks"],
            row["new_tile_ids"],
        ),
    )


def sentinel_catalog(candidate):
    from shapely.geometry import box, shape

    domain = shape(candidate["window_wgs84"])
    payload = {
        "bbox": list(domain.bounds),
        "collections": ["sentinel-2-l2a"],
        "datetime": "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z",
        "query": {"eo:cloud_cover": {"lte": 30}},
        "limit": 100,
    }
    items, receipts, tokens = {}, [], set()
    page = payload
    has_more = True
    try:
        for _ in range(10):
            data, receipt = source_json(STAC, payload=page, limit=10_000_000)
            receipts.append(receipt)
            items.update({feature["id"]: feature for feature in data["features"]})
            link = next((row for row in data.get("links", []) if row.get("rel") == "next"), None)
            has_more = link is not None
            if not has_more:
                break
            require(link["href"] == STAC and link["method"] == "POST", "UNEXPECTED_STAC_NEXT")
            token = link["body"]["next"]
            require(token not in tokens, "REPEATED_STAC_NEXT")
            tokens.add(token)
            page = {**payload, "next": token}
    except URLError as exc:
        return {
            "status": "NOT_MEASURED",
            "reason": type(exc).__name__,
            "request": payload,
            "pixel_joint_validity": None,
        }
    choices = [
        feature
        for feature in items.values()
        if feature.get("geometry")
        and {"blue", "green", "red", "nir"} <= set(feature["assets"])
        and feature["properties"].get("eo:cloud_cover", 100) <= 30
    ]
    choices.sort(
        key=lambda item: (
            item["properties"]["eo:cloud_cover"],
            item["properties"]["datetime"],
            item["id"],
        )
    )
    scene_geometries = [(feature["id"], shape(feature["geometry"])) for feature in choices]
    full_window = [key for key, geometry in scene_geometries if geometry.covers(domain)]
    left, bottom, right, top = candidate["window_bounds_m"]
    block_items = []
    for x in range(int(left + BUFFER_M), int(right - BUFFER_M), BLOCK_M):
        for y in range(int(bottom + BUFFER_M), int(top - BUFFER_M), BLOCK_M):
            core = r5.project(
                box(x, y, x + BLOCK_M, y + BLOCK_M),
                candidate["window_crs"],
                "EPSG:4326",
            )
            block_items.append(
                {
                    "origin_m": [x, y],
                    "ordered_full_core_items": [
                        key for key, geometry in scene_geometries if geometry.covers(core)
                    ],
                }
            )
    covered = sum(bool(row["ordered_full_core_items"]) for row in block_items)
    require(len(block_items) == candidate["potential_blocks"], "CATALOG_BLOCK_GRID_DRIFT")
    return {
        "status": (
            "CATALOG_FEASIBLE"
            if covered == len(block_items)
            else ("NOT_MEASURED" if has_more or covered else "FAILED_CATALOG")
        ),
        "catalog_receipts": receipts,
        "request": payload,
        "page_complete": not has_more,
        "ordered_full_window_items": full_window,
        "blocks_with_full_core_item": covered,
        "per_block_catalog": block_items,
        "catalog_scope": "Single-item coverage per core. Future scene selection and halos pending.",
        "pixel_joint_validity": None,
    }


def assess_family(family, parent, tiles):
    from shapely.geometry import mapping

    footprint = family["footprint"]
    inside, outside = footprint.intersection(parent), footprint.difference(parent)
    metric, metric_inside = (
        r5.project(geom, "EPSG:4326", family["crs"]) for geom in (footprint, inside)
    )
    raw_count = len(blocks(metric))
    inside_count = len(blocks(metric_inside))
    buffered_count = len(blocks(metric, buffer_m=BUFFER_M))
    status = domain_status(footprint, parent)
    coverage_causal = raw_count > 0 and inside_count == 0 and outside.area > 0
    metadata_pass = (
        family["meters"] is not None
        and 0 < family["meters"] <= 10
        and family["terrain"] in DTM_TYPES
        and family["license"] != "INCOMPATIBLE"
        and family["documentarily_resolvable"]
        and buffered_count > 0
        and status != "UNKNOWN_FOOTPRINT"
    )
    promising = metadata_pass and coverage_causal
    return {
        **{
            key: value
            for key, value in family.items()
            if key not in {"footprint", "planning_areas"}
        },
        "footprint_wgs84": mapping(footprint),
        "domain_status": status,
        "potential_footprint_area_km2": r6.area_m2(footprint) / 1e6,
        "inside_km2": r6.area_m2(inside) / 1e6,
        "outside_km2": r6.area_m2(outside) / 1e6,
        "raw_block_capacity": raw_count,
        "current_domain_raw_block_capacity": inside_count,
        "geometric_block_capacity_with_edge_clearance": buffered_count,
        "buffered_split_capacity": "PENDING_CORPUS_DESIGN",
        "full_footprint_official_tile_ids": intersect_tiles(footprint, tiles),
        "promising_for_base_expansion": promising,
        "fabdem_domain_blocker": coverage_causal,
        "base_effect": (
            "NECESSARY_GEOMETRIC_ACCESS_PENDING_NONSPATIAL_GATES"
            if promising
            else "NO_JUSTIFIED_INCREMENT"
        ),
        "blockers": {
            "TARGET_IDENTITY_BLOCKER": family["delivery"],
            "TARGET_COVERAGE_BLOCKER": "NATIVE_VALID_FOOTPRINT_UNMEASURED_FOR_GROUP",
            "TARGET_VERTICAL_BLOCKER": family["vertical"],
            "TARGET_LICENSE_BLOCKER": family["license"],
            "TARGET_SEMANTICS_BLOCKER": (
                "PUBLISHED_DTM; EXACT_PRODUCT_AUTHENTICATION_PENDING"
                if metadata_pass
                else "SEE_SOURCE_SPECIFICATION"
            ),
            "FABDEM_DOMAIN_BLOCKER": coverage_causal,
            "SENTINEL_BLOCKER": "GROUP_PIXEL_JOINT_VALIDITY_UNMEASURED",
        },
    }


def select_scenario(scenarios):
    eligible = [row for row in scenarios if row["design_eligible"]]
    return min(
        eligible,
        key=lambda row: (
            -row["potential_source_families"],
            -row["r0_role_capacity_possible"],
            -row["potential_independent_groups"],
            row["new_archive_count"],
            row["published_zip_bytes"],
            row["new_tile_count"],
            row["id"],
        ),
    )


def design(inputs):
    from shapely.geometry import mapping

    parent_tiles = inputs["tile_manifest"]["tiles"]
    parent = r6.base_footprint(parent_tiles)
    existing_ids = {tile["tile_id"] for tile in parent_tiles}
    existing_archives = set(inputs["tile_manifest"]["archives"])
    tiles, sizes, member_counts = indexed_tiles(inputs["index"], inputs["listing"])
    families = catalog_families(inputs)
    benefits = {key: assess_family(row, parent, tiles) for key, row in families.items()}
    require(
        benefits["BLUMENAU"]["authenticated_sample"]["fabdem_fraction"] == 1.0
        and benefits["BLUMENAU"]["authenticated_sample"]["largest_valid_component_km2"] < BLOCK_KM2,
        "BLUMENAU_R6_SAMPLE_DRIFT",
    )
    empty = costs([], tiles, sizes, existing_ids, existing_archives)
    scenarios = [
        {
            **costs(existing_ids, tiles, sizes, existing_ids, existing_archives),
            "id": CONTROL,
            "target_families": [],
            "design_eligible": True,
            "potential_source_families": 0,
            "potential_independent_groups": 0,
            "potential_blocks": 0,
            "potential_target_area_km2": 0,
            "r0_role_capacity_possible": False,
            "nonspatial_blockers_unchanged": {},
            "raw_nominal_blocks_by_family_inside_current_domain": {
                key: row["current_domain_raw_block_capacity"] for key, row in benefits.items()
            },
        }
    ]
    e1 = {
        **empty,
        "id": "E1_SANTA_CATARINA_TARGETED",
        "target_families": ["SIGSC", "BLUMENAU"],
        "design_eligible": False,
        "potential_source_families": 0,
        "potential_independent_groups": 0,
        "potential_blocks": 0,
        "potential_target_area_km2": 0,
        "r0_role_capacity_possible": False,
        "reason": "Current domain already has full-size nominal SC geometry; delivery gates bind.",
    }
    scenarios.append(e1)
    for label, family in (
        ("E2_GEOBASES_ES_TARGETED", "GEOBASES_ES"),
        ("E3_PE3D_TARGETED", "PE3D"),
        ("E4_GEOSAMPA_TARGETED", "GEOSAMPA"),
    ):
        window = candidate_window(
            families[family],
            parent,
            tiles,
            sizes,
            existing_ids,
            existing_archives,
        )
        candidate = {
            **empty,
            "potential_source_families": 0,
            "potential_independent_groups": 0,
            "potential_blocks": 0,
            "potential_target_area_km2": 0,
            **(window or {}),
            "id": label,
            "target_families": [family],
            "r0_role_capacity_possible": False,
        }
        spectral = sentinel_catalog(candidate) if window else {"status": "NOT_MEASURED"}
        candidate["sentinel"] = spectral
        candidate["design_eligible"] = bool(
            window
            and benefits[family]["promising_for_base_expansion"]
            and spectral["status"] != "FAILED_CATALOG"
        )
        candidate["reason"] = (
            "One target-driven geometric window; exact delivery and V3 precede acquisition."
            if candidate["design_eligible"]
            else "Counterfactual only; pre-screen or catalog pending."
        )
        scenarios.append(candidate)
    candidates = [row for row in scenarios if row["design_eligible"] and row["id"] != CONTROL]
    required_roles = {
        role: inputs["splits"][f"min_{role.lower()}_groups"] for role in ("TRAIN", "DEV", "CONFIRM")
    }
    require(required_roles == {"TRAIN": 2, "DEV": 6, "CONFIRM": 2}, "R0_ROLE_REQUIREMENTS_DRIFT")
    combined_groups = sum(row["potential_independent_groups"] for row in candidates)
    combined_families = sorted({key for row in candidates for key in row["target_families"]})
    scenarios.append(
        {
            **costs(
                {key for row in candidates for key in row["total_required_tile_ids"]},
                tiles,
                sizes,
                existing_ids,
                existing_archives,
            ),
            "id": "E5_MINIMUM_MULTI_FAMILY_COMBINATION",
            "target_families": combined_families,
            "potential_source_families": len(combined_families),
            "potential_independent_groups": combined_groups,
            "potential_blocks": sum(row["potential_blocks"] for row in candidates),
            "potential_target_area_km2": sum(
                row["potential_target_area_km2"] for row in candidates
            ),
            "r0_role_capacity_possible": False,
            "design_eligible": False,
            "reason": "No preregistered portfolio supports R0 roles. "
            "Costs show the available portfolio.",
        }
    )
    for row in scenarios:
        row["nonspatial_blockers_unchanged"] = {
            key: {
                name: {"before": benefits[key][name], "after": benefits[key][name]}
                for name in ("vertical", "license", "delivery")
            }
            for key in (row["target_families"] or list(benefits))
        }
        row["fabdem_pixel_validity"] = (
            "UNMEASURED_UNTIL_ACQUISITION" if row["new_tile_count"] else "R3_SCOPE_ONLY"
        )
    selected = select_scenario(scenarios)
    expansion = selected["id"] != CONTROL
    promising = sorted(key for key, row in benefits.items() if row["promising_for_base_expansion"])
    decision = {
        "M3_R7_STATUS": (
            "PASS_CONDITIONAL_EXPANSION_DESIGN" if expansion else "PASS_NO_BASE_EXPANSION_JUSTIFIED"
        ),
        "BASELINE_HEAD": HEAD,
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "M3_R4_MIGRATION_CONTRACT_SHA256": inputs["r4_hashes"][r4.MIGRATION],
        "M3_R5_RESULT_SHA256": r5.RESULT_SHA,
        "M3_R6_RESULT_SHA256": inputs["r6_sha"],
        "CURRENT_FABDEM_BASE_ID": inputs["base_id"],
        "CURRENT_FABDEM_TILE_COUNT": len(existing_ids),
        "CURRENT_FABDEM_TILE_IDS": sorted(existing_ids),
        "CURRENT_FABDEM_DOMAIN_AREA_KM2": r6.area_m2(parent) / 1e6,
        "FABDEM_BASE_EXPANSION_CAUSAL_BLOCKER": bool(promising),
        "FABDEM_BASE_EXPANSION_JUSTIFIED": "CONDITIONALLY_TRUE" if expansion else False,
        "PROMISING_TARGET_FAMILY_COUNT": len(promising),
        "PROMISING_TARGET_FAMILY_IDS": promising,
        **{
            f"TARGET_FAMILIES_{key}_CURRENT_DOMAIN": sorted(
                family
                for family, value in benefits.items()
                if value["domain_status"] == f"{key}_CURRENT_FABDEM_DOMAIN"
            )
            for key in ("INSIDE", "PARTIALLY_OUTSIDE", "OUTSIDE")
        },
        "BLUMENAU_FULL_ARTICULATION_STATUS": "LINKED_SHEET_GEOMETRY_NATIVE_VALIDITY_PENDING",
        "SIGSC_BASE_DOMAIN_STATUS": benefits["SIGSC"]["domain_status"],
        "GEOBASES_ES_STATUS": benefits["GEOBASES_ES"]["base_effect"],
        "PE3D_STATUS": "BLOCKED_EXACT_DELIVERY_METADATA",
        "GEOSAMPA_STATUS": benefits["GEOSAMPA"]["base_effect"],
        "EXPANSION_SCENARIO_COUNT": len(scenarios),
        "SELECTED_EXPANSION_SCENARIO": selected["id"],
        "SELECTED_NEW_TILE_COUNT": selected["new_tile_count"],
        "SELECTED_NEW_TILE_IDS": selected["new_tile_ids"],
        "SELECTED_NEW_ARCHIVE_COUNT": selected["new_archive_count"],
        "SELECTED_NEW_ARCHIVE_IDS": selected["new_archive_ids"],
        "SELECTED_EXPECTED_DOWNLOAD_BYTES": selected["published_zip_bytes"],
        "POTENTIAL_INDEPENDENT_GROUP_COUNT_AFTER_EXPANSION": selected[
            "potential_independent_groups"
        ],
        "POTENTIAL_SOURCE_FAMILY_COUNT_AFTER_EXPANSION": selected["potential_source_families"],
        "R0_BLOCK_AREA_KM2": BLOCK_KM2,
        "ACQUISITION_AUTHORIZED": False,
        "NEW_FABDEM_DOWNLOADS": 0,
        "NEW_FABDEM_EXTRACTIONS": 0,
        **r5.LOCKS,
        "NEXT_STAGE": (
            "S02_I16A_M3_TARGET_VERTICAL_REFERENCE_RESOLUTION"
            if expansion
            else "S02_I16A_M3_TARGET_DELIVERY_AUTHENTICATION"
        ),
    }
    tile_plan, archive_plan = plan_tables(
        scenarios,
        tiles,
        sizes,
        member_counts,
        existing_ids,
        existing_archives,
    )
    contract = {
        "mode": "DESIGN_ONLY",
        "release": "FABDEM V1-2",
        "physical_units": "meters",
        "vertical_reference": "EGM2008",
        "decode_scale": 1.0,
        "round_decimals": None,
        "parent_base_id": inputs["base_id"],
        "parent_tile_ids": sorted(existing_ids),
        "parent_manifest_sha256": inputs["tile_manifest_sha"],
        "current_fabdem_union_footprint": mapping(parent),
        "current_fabdem_bbox": list(parent.bounds),
        "current_fabdem_area_km2": decision["CURRENT_FABDEM_DOMAIN_AREA_KM2"],
        "index": {
            "doi": r3.DOI,
            "dataset": r3.RECORD,
            "sha256": r3.INDEX_SHA,
            "official_zip_listing_sha256": r3.METADATA["bristol_listing.html"],
        },
        "target_family_footprints": {key: row["footprint_wgs84"] for key, row in benefits.items()},
        "required_r0_groups_by_role": required_roles,
        "minimum_r0_blocks_each_dev_and_confirm": inputs["splits"][
            "min_blocks_each_of_dev_and_confirm"
        ],
        "r0_block_area_km2": BLOCK_KM2,
        "split_buffer_m": BUFFER_M,
        "selection_rule": [
            "Maximize independent promising source families unlocked",
            "Maximize exact R0 role feasibility",
            "Maximize prospective full-size contiguous groups",
            "Minimize new regional archive count, bytes, then tile count",
            "Stable ID tie-break",
        ],
        "scenario_design": (
            "One official tile per useful targeted window. Use a fixed local 6400 m lattice, "
            "2240 m footprint clearance, 60 m nominal tile-edge setback, and prefer 8 core blocks."
        ),
        "scenarios": scenarios,
        "selected_scenario": selected["id"],
        "selected_new_tile_ids": selected["new_tile_ids"],
        "selected_required_archives": selected["all_required_archives"],
        "selected_new_archive_ids": selected["new_archive_ids"],
        "selected_expected_download_bytes": selected["published_zip_bytes"],
        "download_prerequisites": [
            "Bind selected target release, exact GeoTIFFs, valid footprint and terrain semantics.",
            "Authenticate V3 EGM2008 path and applicable target research/training reuse terms.",
            "Confirm projected block capacity and prospective independence under R0.",
            "Receive explicit authorization for a separate acquisition/authentication stage.",
        ],
        "future_authentication": [
            "Keep R3 tiles byte-identical and retain original immutable archives.",
            "Authenticate regional archive official URL, published size and SHA-256; preserve it.",
            "Verify member identity and CRC, extracted GeoTIFF SHA-256 and raster metadata.",
            "Verify NoData, native CRS/resolution, EGM2008, metres and research licensing.",
            "Measure strict FABDEM support and Sentinel joint validity for the exact target grid.",
        ],
        "expanded_base_identity_scheme": {
            "base_set_version": "FABDEM_V1_2_M3_BASE_R3_12_PLUS_<AUTHORIZED_STAGE_ID>",
            "parent_manifest_sha256": inputs["tile_manifest_sha"],
            "required": [
                "sorted tile receipts",
                "sorted archive receipts",
                "deterministic set hash",
            ],
            "additive_only": True,
        },
        "stop_conditions": [
            "Missing target prerequisites or changed geometry/archive identity blocks acquisition.",
            "No acquisition or extraction in R7, including from an existing archive.",
            "No corpus, production change, normalization, TARGET_SCALE or model execution.",
        ],
    }
    outputs = {
        CONTRACT: contract,
        TILE_PLAN: tile_plan,
        ARCHIVE_PLAN: archive_plan,
        BENEFITS: {"families": benefits, "threshold": 0.95},
    }
    decision["M3_FABDEM_BASE_EXPANSION_CONTRACT_SHA256"] = digest(encode(contract))
    return outputs, decision


def plan_tables(scenarios, tiles, sizes, member_counts, existing_ids, existing_archives):
    local_members = {}
    for archive in existing_archives:
        with ZipFile(r3.terrain_path(r3.DEST / archive, archive), "r") as container:
            local_members[archive] = set(container.namelist())
    tile_rows, archive_rows = {}, {}
    for scenario in scenarios:
        sid = scenario["id"]
        ids = scenario["total_required_tile_ids"]
        for key in ids:
            archive = tiles[key]["archive"]
            if archive in local_members:
                require(
                    r3.official_filename(key) in local_members[archive], "LOCAL_ZIP_MEMBER_MISSING"
                )
        tile_rows[sid] = [
            {
                "tile_id": key,
                "already_authenticated": key in existing_ids,
                "target_families": scenario["target_families"],
                "official_zip": tiles[key]["archive"],
                "local_central_directory_member": (
                    r3.official_filename(key) if tiles[key]["archive"] in local_members else None
                ),
                "requires_new_zip_download": tiles[key]["archive"] not in existing_archives,
                "reason": "R3 parent control"
                if sid == CONTROL
                else "Positive design-window intersection",
            }
            for key in ids
        ]
        archive_rows[sid] = []
        for name in scenario["all_required_archives"]:
            selected = sum(tiles[key]["archive"] == name for key in ids)
            inventory = member_counts[name]
            archive_rows[sid].append(
                {
                    "archive": name,
                    "official_record": r3.RECORD,
                    "object_url": BRISTOL + name,
                    "published_bytes": sizes[name],
                    "already_local_authenticated": name in existing_archives,
                    "selected_tile_count_within_archive": selected,
                    "indexed_archive_tile_count": inventory,
                    "actual_archive_member_count": (
                        len(local_members[name]) if name in local_members else None
                    ),
                    "indexed_tile_overfetch_ratio": inventory / selected,
                    "target_families": scenario["target_families"],
                    "download_authorized": False,
                }
            )
    return tile_rows, archive_rows


def seal_run(out, receipts, artifacts, decision):
    require(not out.exists() and set(artifacts) == ARTIFACTS, "R7_OUTPUT_STATE")
    files = {name: encode(value) for name, value in artifacts.items()}
    manifest = encode(
        {
            "schema": "m3_fabdem_base_expansion_design.v1",
            "inputs": r5.seal_inputs(receipts),
            "artifacts": {name: r5.file_seal(data) for name, data in files.items()},
            "decision": decision,
        }
    )
    decision = {**decision, RESULT_KEY: digest(manifest)}
    files.update({"result_manifest.json": manifest, "decision.json": encode(decision)})
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as staging:
        pending = Path(staging) / out.name
        pending.mkdir()
        for name, data in files.items():
            (pending / name).write_bytes(data)
        r4.check_preserved(receipts)
        authenticate_head()
        pending.rename(out)
    return decision


def verify_run(out, receipts, *, expected_sha=RESULT_SHA):
    names = ARTIFACTS | {"result_manifest.json", "decision.json"}
    require({path.name for path in out.iterdir()} == names, "R7_OUTPUT_FILE_SET_DRIFT")
    sealed = {out / name: r1.receipt(r3.safe_path(out / name)) for name in names}

    def read(name):
        path = out / name
        data = r3.safe_path(path).read_bytes()
        require(digest(data) == sealed[path]["sha256"], "R7_FILE_CHANGED_DURING_READ")
        return json.loads(data)

    manifest = read("result_manifest.json")
    decision = read("decision.json")
    sha = sealed[out / "result_manifest.json"]["sha256"]
    require(sha == expected_sha, "R7_RESULT_HASH_DRIFT")
    require(
        manifest["schema"] == "m3_fabdem_base_expansion_design.v1"
        and decision == {**manifest["decision"], RESULT_KEY: sha}
        and decision["BASELINE_HEAD"] == HEAD
        and decision["M3_FABDEM_BASE_EXPANSION_CONTRACT_SHA256"]
        == sealed[out / CONTRACT]["sha256"],
        "R7_RESULT_DRIFT",
    )
    require(manifest["inputs"] == r5.seal_inputs(receipts), "R7_INPUT_CLOSURE_DRIFT")
    require(
        manifest["artifacts"]
        == {
            name: {key: sealed[out / name][key] for key in ("bytes", "sha256")}
            for name in ARTIFACTS
        },
        "R7_ARTIFACT_SEAL_DRIFT",
    )
    r4.check_preserved({**receipts, **sealed})
    authenticate_head()
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "NEW_FABDEM_ARCHIVE_DOWNLOADS": 0,
        "NEW_FABDEM_EXTRACTIONS": 0,
        "TARGET_DOWNLOADS": 0,
        "RASTER_REPROCESSING": 0,
        "MODEL_FORWARDS": 0,
        "TRAINING_STEPS": 0,
        "PEC_READS": 0,
        "I15_READS": 0,
        "CONFIRM_SCIENTIFIC_READS": 0,
        "SOURCE_MUTATIONS": 0,
        "sealed_artifact_count": len(sealed),
        "authenticated_entry_count": len(receipts),
        "hash_preserved": True,
        "size_preserved": True,
        "mtime_preserved": True,
        "M3_R7_STATUS": decision["M3_R7_STATUS"],
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Verify existing seals offline.")
    args = parser.parse_args()
    try:
        out = r3.safe_path(OUT)
        require(out.is_dir() if args.verify else not out.exists(), "WRONG_OUTPUT_STATE")
        inputs = authenticate()
        if args.verify:
            result = verify_run(out, inputs["receipts"])
        else:
            artifacts, decision = design(inputs)
            result = seal_run(out, inputs["receipts"], artifacts, decision)
        print(encode(result).decode(), end="")
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(
            json.dumps({"M3_R7_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
