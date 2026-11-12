"""R11 real GeoSampa acquisition, geometry freeze and offline sealed verification."""

from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import struct
import sys
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import requests
import shapely
from pyproj import Transformer
from shapely.geometry import Polygon, box, mapping, shape
from shapely.ops import transform

import decide_sr_m3_target_source_strategy as r10

HEAD = "96c9e6652770f9319d78ce9c74ffd0d4b3b9b7e9"
ROOT = Path(__file__).resolve().parents[1]
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R11")
OUT = ROOT / "outputs/diagnostics/S02-I16A-M3-R11-geosampa-real-group-build/run01"
RESULT_KEY = "M3_GEOSAMPA_REAL_GROUP_BUILD_RESULT_SHA256"
RESULT_SHA = "a6bf45096683c2b051b37a5409f2969784c0cd9c0fcd76280668f4c9553ad8de"
HOST = "https://download.geosampa.prefeitura.sp.gov.br"
CHANNELS = ["B10", "Red", "Green", "Blue", "NIR", "NDVI", "B10 validity mask"]
require = r10.require


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def receipt(path):
    stat = path.stat()
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    require(
        (stat.st_size, stat.st_mtime_ns) == (path.stat().st_size, path.stat().st_mtime_ns),
        "SOURCE_CHANGED_DURING_HASH",
    )
    return {"bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns, "sha256": h.hexdigest()}


def save(path, value):
    require(not path.exists(), f"IMMUTABLE_OUTPUT_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode(value))


def authenticate(initial=False):
    git = r10.r0.git
    require(git("branch", "--show-current") == r10.r0.BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"origin/{r10.r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    if initial:
        allowed = {
            "scripts/build_sr_m3_geosampa_real_group.py",
            "tests/unit/test_sr_m3_geosampa_real_group_build.py",
            "docs/V1_1_S02_M3_GEOSAMPA_REAL_GROUP_BUILD.md",
        }
        require(
            all(
                x.startswith("?? ") and x[3:] in allowed
                for x in git("status", "--porcelain").splitlines()
            ),
            "DIRTY_BASELINE",
        )
    manifest = read(r10.OUT / "result_manifest.json")
    sha = read(r10.OUT / "decision.json")[r10.RESULT_KEY]
    require(
        sha == receipt(r10.OUT / "result_manifest.json")["sha256"] == r10.RESULT_SHA,
        "R10_HASH_DRIFT",
    )
    decision = read(r10.OUT / "decision.json")
    require(decision == {**manifest["decision"], r10.RESULT_KEY: sha}, "R10_DECISION_DRIFT")
    require(
        decision["M3_R10_STATUS"] == r10.PASS
        and decision["PRIMARY_ROUTE"] == "GEOSAMPA_MDT"
        and decision["PRIMARY_TARGET_FAMILY"] == "GEOSAMPA_MDT_2020"
        and decision["CONTINGENCY_ROUTE"] is None
        and decision["NEXT_STAGE"] == r10.NEXT_SP,
        "R10_ROUTE_DRIFT",
    )
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        path = r10.OUT / name
        require(all(receipt(path)[k] == v for k, v in expected.items()), "R10_ARTIFACT_DRIFT")
        inputs[path.as_posix()] = receipt(path)
    for path, expected in manifest["inputs"].items():
        require(
            receipt(r10.r3.safe_path(Path(path))) == expected, f"HISTORICAL_INPUT_DRIFT: {path}"
        )
    for name in ("result_manifest.json", "decision.json"):
        inputs[(r10.OUT / name).as_posix()] = receipt(r10.OUT / name)
    require(
        inputs[(r10.r0.OUT / "m3_retraining_design.json").as_posix()]["sha256"]
        == r10.r1.DESIGN_SHA,
        "R0_DRIFT",
    )
    rd4 = read(r10.r4.OUT / "decision.json")
    require(rd4["M3_PRIMARY_BASE_TERRAIN"] == "FABDEM_V1_2", "R4_BASE_DRIFT")
    require(
        rd4["FABDEM_PHYSICAL_UNIT"] == "meters" and rd4["FABDEM_VERTICAL_REFERENCE"] == "EGM2008",
        "R4_UNITS_DRIFT",
    )
    return inputs, sha, read(r10.r0.OUT / "m3_data_requirements.json")


def product_evidence():
    pages = read(r10.PDF_TEXT)["sp2020_attestation.pdf"]["pages"]
    p3, p4 = r10.normalized(pages["3"]), r10.normalized(pages["4"])
    for term in ("10,0", "1.544", "mapgeo 2015", "sirgas2000", "imbituba"):
        require(term in p3, f"CERTIFICATE_CONTRADICTION_OR_MISSING: {term}")
    for term in ("ground", "4,0", "0,50", "32 bits", "geotiff", "imbituba", "utm"):
        require(term in p4, f"CERTIFICATE_CONTRADICTION_OR_MISSING: {term}")
    return {
        "certificate": "Official PMSP technical attestation for the 2020 aerolevantamento",
        "source": read(r10.DATA / "acquisition_receipt.json")["sp2020_attestation.pdf"],
        "pages": [3, 4],
        "survey_year": 2020,
        "coverage_km2_approximately": 1544,
        "original_density_pulses_m2": 10,
        "ground_density_pulses_m2_approximately": 4,
        "semantics": "bare earth; Ground-classified points",
        "representation": "raster",
        "format": "GeoTIFF",
        "radiometric_bits": 32,
        "resolution_m": 0.5,
        "horizontal_datum": "SIRGAS2000",
        "projection": "UTM",
        "vertical_reference": "Imbituba",
        "reduction_model": "MAPGEO2015",
        "PEC_PCD": "Class A",
        "license": "R10 authenticated municipal GeoSampa CC BY-SA 4.0; attribution/share-alike",
        "license_scope": (
            "Official municipal MDT 2020 download option id=21; same municipal data scope"
        ),
    }


def load_index(path):
    data = read(path)
    require(
        data["numberMatched"] == data["numberReturned"] == len(data["features"]), "INCOMPLETE_INDEX"
    )
    require(data["crs"]["properties"]["name"].endswith("31983"), "INDEX_CRS")
    features = data["features"]
    require(
        all(
            f["properties"]["an_levantamento"] == 2020 and f["properties"]["cd_levantamento"] == 36
            for f in features
        ),
        "INDEX_YEAR",
    )
    geometries = [shape(f["geometry"]) for f in features]
    # WFS coordinates are millimetric. R10 already documented 1 cm topology precision.
    footprint = shapely.union_all(geometries, grid_size=0.01)
    require(footprint.is_valid and footprint.geom_type == "Polygon", "INVALID_INDEX_FOOTPRINT")
    return features, geometries, footprint


def select_block(footprint, geometries, features, catalog=None):
    """Exact branch-and-bound over every 10 m-aligned origin; no terrain reads.

    Distance-to-outer-boundary clearance is 1-Lipschitz under translation.
    Node upper bound is center clearance plus maximum translation to a corner.
    Holes are retained in the full containment test, but not the outer-boundary score.
    """
    shell = Polygon(footprint.exterior)
    shapely.prepare(shell)
    shapely.prepare(footprint)
    boundary = shell.boundary
    tree = shapely.STRtree(geometries)
    west, south, east, north = footprint.bounds
    bounds = (
        math.ceil(west / 10),
        math.ceil(south / 10),
        math.floor((east - 6400) / 10),
        math.floor((north - 6400) / 10),
    )
    heap = []
    best = None
    evaluations = 0
    to_geo = Transformer.from_crs(31983, 4326, always_xy=True)

    def enqueue(x0, y0, x1, y1):
        if x0 > x1 or y0 > y1:
            return
        x, y = (x0 + x1) // 2, (y0 + y1) // 2
        block = box(x * 10, y * 10, x * 10 + 6400, y * 10 + 6400)
        distance = block.distance(boundary) if shell.covers(block) else 0.0
        radius = 10 * math.hypot(max(x - x0, x1 - x), max(y - y0, y1 - y))
        heapq.heappush(heap, (-(distance + radius), x0, y0, x1, y1, x, y, distance))

    enqueue(*bounds)
    while heap:
        neg_upper, x0, y0, x1, y1, x, y, distance = heapq.heappop(heap)
        if best and -neg_upper < -best[0] - 1e-7:
            continue
        evaluations += 1
        block = box(x * 10, y * 10, x * 10 + 6400, y * 10 + 6400)
        geo_block = transform(to_geo.transform, block)
        covered = catalog is None or any(
            shape(item["geometry"]).covers(geo_block) for item in catalog
        )
        if footprint.covers(block) and covered:
            selected = sorted(
                int(i)
                for i in tree.query(block, predicate="intersects")
                if geometries[i].intersection(block).area > 0
            )
            # All candidate coordinates lie inside the same 1-degree FABDEM tile domain;
            # tile count is explicitly evaluated, including a 1-arcsecond support halo.
            geo = to_geo.transform_bounds(*block.bounds, densify_pts=21)
            tile_ids = fabdem_tiles(geo)
            rank = (-distance, len(selected), len(tile_ids), x, y)
            if best is None or rank < best:
                best, chosen, selected_ids, chosen_tiles = rank, block, selected, tile_ids
        if x0 == x1 and y0 == y1:
            continue
        if x1 - x0 >= y1 - y0:
            mid = (x0 + x1) // 2
            enqueue(x0, y0, mid, y1)
            enqueue(mid + 1, y0, x1, y1)
        else:
            mid = (y0 + y1) // 2
            enqueue(x0, y0, x1, mid)
            enqueue(x0, mid + 1, x1, y1)
    require(best is not None, "NO_FULL_BLOCK")
    return (
        chosen,
        [features[i]["properties"]["cd_quadricula"] for i in selected_ids],
        chosen_tiles,
        -best[0],
        evaluations,
    )


def fabdem_tiles(bounds):
    w, s, e, n = bounds
    halo = 1 / 3600
    return sorted(
        f"{'N' if y >= 0 else 'S'}{abs(y):03d}{'E' if x >= 0 else 'W'}{abs(x):03d}"
        for x in range(math.floor(w - halo), math.floor(e + halo) + 1)
        for y in range(math.floor(s - halo), math.floor(n + halo) + 1)
    )


def download_url(code):
    return (
        HOST
        + "/PaginasPublicas/downloadIfr.aspx?"
        + urlencode(
            {
                "orig": "DownloadMapaArticulacao",
                "arq": f"MDT_2020\\{code}.zip",
                "arqTipo": "MAPA_ARTICULACAO",
            }
        )
    )


def inspect_source_package(path):
    """Authenticate compressed members and LAS metadata, never decode point records."""
    members = []
    with ZipFile(path) as archive:
        for member in archive.infolist():
            h = hashlib.sha256()
            with archive.open(member) as stream:
                for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    h.update(chunk)
            info = {
                "member_path": member.filename,
                "bytes": member.file_size,
                "sha256": h.hexdigest(),
                "parent_archive_sha256": receipt(path)["sha256"],
                "zip_member_datetime": list(member.date_time),
            }
            if member.filename.lower().endswith(".laz"):
                with archive.open(member) as stream:
                    header = stream.read(227)
                    require(header[:4] == b"LASF", "INVALID_LAS_HEADER")
                    header_size = struct.unpack_from("<H", header, 94)[0]
                    stream.read(header_size - 227)
                    vlrs = []
                    epsg = None
                    for _ in range(struct.unpack_from("<I", header, 100)[0]):
                        record = stream.read(54)
                        user = record[2:18].rstrip(b"\0").decode("ascii")
                        record_id, size = struct.unpack_from("<HH", record, 18)
                        payload = stream.read(size)
                        vlrs.append({"user_id": user, "record_id": record_id, "bytes": size})
                        if record_id == 34735:
                            keys = struct.unpack("<" + "H" * (size // 2), payload)
                            for index in range(4, len(keys), 4):
                                if keys[index] == 3072 and keys[index + 1] == 0:
                                    epsg = keys[index + 3]
                    require(epsg == 31983, "LAZ_HORIZONTAL_CRS_UNEXPECTED")
                    maxx, minx, maxy, miny, maxz, minz = struct.unpack_from("<6d", header, 179)
                    info.update(
                        {
                            "format": "LAZ point cloud; not raster",
                            "crs": f"EPSG:{epsg}",
                            "bounds": [minx, miny, maxx, maxy],
                            "z_bounds_header_only": [minz, maxz],
                            "point_count_header_only": struct.unpack_from("<I", header, 107)[0],
                            "pixel_size": None,
                            "dtype": None,
                            "NoData": None,
                            "dimensions": None,
                            "vlrs": vlrs,
                            "elevation_samples_decoded": 0,
                        }
                    )
            members.append(info)
    return members


def acquire(url, path, receipt_path=None):
    """Anonymous public GET, immutable preservation and authenticated reuse."""
    receipt_path = receipt_path or path.with_suffix(".receipt.json")
    if path.exists():
        row = read(receipt_path)
        require(
            row["url"] == url
            and receipt(path) == {k: row[k] for k in ("bytes", "mtime_ns", "sha256")},
            "ACQUISITION_REUSE_DRIFT",
        )
        return row
    require(
        url.startswith(
            (
                HOST + "/",
                "https://wfs.geosampa.prefeitura.sp.gov.br/",
                "https://earth-search.aws.element84.com/",
            )
        ),
        "NONPUBLIC_SOURCE",
    )
    require("/intranet/" not in url.lower(), "PRIVATE_SOURCE")
    response = requests.get(url, timeout=60, allow_redirects=False)
    require(response.status_code == 200, f"PUBLIC_HTTP_{response.status_code}: {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(response.content)
    row = {
        "path": path.as_posix(),
        "url": url,
        "final_url": response.url,
        "status": response.status_code,
        **receipt(path),
    }
    save(receipt_path, row)
    return row


def build():
    """Execute until the first actual delivery gate, preserving all completed work."""
    authenticate(initial=True)
    product_evidence()
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    index = DATA / "receipts/articulation_2020.geojson"
    url = "https://wfs.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wfs?" + urlencode(
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": "geoportal:quadricula_folha_mdt_mds_2020",
            "outputFormat": "application/json",
            "srsName": "EPSG:31983",
            "count": 10000,
        }
    )
    acquire(url, index, index.with_name(index.name + ".receipt.json"))
    load_index(index)
    frozen = DATA / "receipts/m3_g01_geosampa_block_contract.json"
    require(frozen.exists(), "RUN_SELECT_GEOMETRY_AFTER_PAGINATED_SENTINEL_CATALOG_ACQUISITION")
    contract = read(frozen)
    first = contract["required_source_files"][0]
    acquire(
        first["url"].replace("downloadIfr.aspx", "downloadArquivo.aspx"),
        DATA / "geosampa/source" / first["filename"],
        DATA / "receipts/first_mdt_source.receipt.json",
    )
    return seal_download_blocker()


def seal_download_blocker():
    inputs, sha, _ = authenticate(initial=True)
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS")
    evidence = product_evidence()
    contract = read(DATA / "receipts/m3_g01_geosampa_block_contract.json")
    require(
        contract["HEAD"] == HEAD and contract["R10_result_sha256"] == sha, "BLOCK_CONTRACT_DRIFT"
    )
    require(contract["status"] == "FROZEN_BEFORE_TARGET_ELEVATION_READS", "BLOCK_NOT_FROZEN")
    source = read(DATA / "receipts/first_mdt_source.receipt.json")
    path = Path(source["path"])
    require(
        receipt(path) == {k: source[k] for k in ("bytes", "sha256", "mtime_ns")},
        "SOURCE_DOWNLOAD_DRIFT",
    )
    require(contract["required_source_files"][0]["filename"] == path.name, "WRONG_SOURCE_FILE")
    require(
        (DATA / "receipts/m3_g01_geosampa_block_contract.json").stat().st_mtime_ns
        < source["mtime_ns"],
        "SOURCE_ACQUIRED_BEFORE_FREEZE",
    )
    members = inspect_source_package(path)
    require(
        len(members) > 0 and all(m["member_path"].lower().endswith(".laz") for m in members),
        "REASSESS_DELIVERED_PRODUCT",
    )
    reason = (
        "The documented public MDT 2020 option (id=21, levantamento=36) serves "
        "3311-433.zip containing only MDT_3311-433_1000.laz. No GeoTIFF member or "
        "official GeoTIFF identity is exposed by this selected download. Required official "
        "0.50m MDT GeoTIFF for this frozen block is missing; LAZ-to-raster substitution is "
        "not authorized. This is a delivery-format blocker, not a contradiction of the "
        "original-delivery certificate or proof that GeoTIFFs do not exist elsewhere."
    )
    pending = {
        "status": "NOT_EXECUTED_EARLIER_PUBLIC_DOWNLOAD_BLOCKER",
        "binding_blocker": "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD",
        "assets": [],
    }
    artifacts = {
        "geosampa_2020_authoritative_product_evidence.json": evidence,
        "m3_g01_geosampa_block_contract.json": contract,
        "m3_g01_geosampa_source_manifest.json": {
            "status": "BLOCKED_PUBLIC_DELIVERY_FORMAT",
            "expected": "Official MDT 2020 GeoTIFF 0.50m, 32bit",
            "archives": [{**source, "articulation_id": "3311-433", "members": members}],
            "required_source_count": len(contract["required_source_files"]),
            "downloaded_package_count": 1,
            "GeoTIFF_count": 0,
            "source_coverage_valid_fraction": None,
            "reason": reason,
        },
        "m3_g01_vertical_transform_contract.json": {
            **pending,
            "executed": False,
            "formula_required": "h=H_native+N_MAPGEO2015; H_EGM2008=h_target-N_EGM2008",
            "MAPGEO2015_authenticated": False,
            "EPSG_15894_evaluated": False,
            "fitted_vertical_offset": False,
            "R8_EGM2008_redownloaded": False,
        },
        "m3_g01_fabdem_manifest.json": dict(pending),
        "m3_g01_sentinel_manifest.json": {
            **pending,
            "catalog_gate": "PASS",
            "selected_item_id": contract["sentinel_item_id"],
            "temporal_rule": contract["sentinel_rule"],
            "pixels_acquired": False,
            "joint_valid_fraction": None,
        },
        "m3_g01_group_manifest.json": {
            **pending,
            "group_id": "M3_G01_GEOSAMPA_MDT2020_" + contract["block_id"],
            "group_eligible": False,
            "grid": {k: contract[k] for k in ("crs", "shape", "affine", "area_m2", "grid_id")},
            "channel_order": CHANNELS,
            "physical_units": {"T10": "metres", "B10": "metres", "R_target": "metres"},
            "arrays_materialized": False,
            "target_centering": False,
            "target_scaling": False,
            "fitted_vertical_offset": False,
            "split_assignment": None,
        },
        "m3_g01_group_statistics.json": {
            **pending,
            "statistics": None,
            "reason": "No target/base elevation arrays; statistics must not be fabricated",
        },
    }
    for asset in (DATA / "receipts").iterdir():
        require(asset.is_file(), "UNEXPECTED_RECEIPT_DIRECTORY")
        inputs[asset.as_posix()] = receipt(asset)
    inputs[path.as_posix()] = receipt(path)
    decision = {
        "M3_R11_STATUS": "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD",
        "reason": reason,
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN": HEAD,
        "BASELINE_WORKTREE_CLEAN_OBSERVED": True,
        "R10_RESULT_SHA256": sha,
        "PRIMARY_ROUTE": "GEOSAMPA_MDT_2020",
        "CONTINGENCY_ROUTE": "NONE",
        "GROUP_ID": artifacts["m3_g01_group_manifest.json"]["group_id"],
        "GROUP_ELIGIBLE": False,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 0,
        "NEXT_STAGE": "STOP_RESOLVE_OFFICIAL_MDT2020_GEOTIFF_DELIVERY_IDENTITY",
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "GEOBASES_DEFERRED": True,
        "TARGET_SOURCE_VALID_FRACTION": None,
        "FABDEM_STRICT_VALID_FRACTION": None,
        "SENTINEL_4BAND_JOINT_VALID_FRACTION": None,
        "DOWNLOADED_MDT_PACKAGES": 1,
        "DOWNLOADED_MDT_GEOTIFFS": 0,
        "TARGET_ELEVATION_READS": 0,
        **dict.fromkeys(
            (
                "EMAILS_SENT",
                "MESSAGES_SENT",
                "PROVIDER_CONTACT_ACTIONS",
                "REAL_MODEL_FORWARDS",
                "M3_TRAINING_STEPS",
                "OPTIMIZER_STEPS",
                "PEC_REFERENCE_ELEVATION_READS",
                "I15_TARGET_READS",
                "M3_CONFIRM_SCIENTIFIC_READS",
                "FABDEM_DOWNLOADS",
                "SENTINEL_PIXEL_DOWNLOADS",
            ),
            0,
        ),
    }
    OUT.mkdir(parents=True)
    for name, value in artifacts.items():
        save(OUT / name, value)
    manifest = {
        "schema": "m3_geosampa_real_group_build.v1",
        "decision": decision,
        "artifacts": {name: receipt(OUT / name) for name in artifacts},
        "inputs": inputs,
    }
    save(OUT / "result_manifest.json", manifest)
    save(
        OUT / "decision.json",
        {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
    )
    return read(OUT / "decision.json")


def verify(out=OUT):
    """No network, writes, touching, historical HEAD monkeypatches or pixel acquisition."""
    authenticate()
    manifest = read(out / "result_manifest.json")
    sha = receipt(out / "result_manifest.json")["sha256"]
    require(sha == RESULT_SHA, "RESULT_MANIFEST_DRIFT")
    decision = read(out / "decision.json")
    require((out / "decision.json").read_bytes() == encode(decision), "DECISION_BYTES_DRIFT")
    require(decision == {**manifest["decision"], RESULT_KEY: sha}, "DECISION_DRIFT")
    require(
        {p.name for p in out.iterdir()}
        == set(manifest["artifacts"]) | {"decision.json", "result_manifest.json"},
        "OUTPUT_SET_DRIFT",
    )
    for name, expected in manifest["artifacts"].items():
        require(receipt(out / name) == expected, f"ARTIFACT_DRIFT: {name}")
    for path, expected in manifest["inputs"].items():
        require(receipt(Path(path)) == expected, f"INPUT_DRIFT: {path}")
    contract = read(out / "m3_g01_geosampa_block_contract.json")
    require(
        contract == read(DATA / "receipts/m3_g01_geosampa_block_contract.json"),
        "FROZEN_BLOCK_DRIFT",
    )
    require(
        contract["shape"] == [640, 640]
        and contract["area_m2"] == 40960000
        and contract["affine"] == [10, 0, contract["xmin"], 0, -10, contract["ymax"]],
        "GRID_DRIFT",
    )
    require(
        product_evidence() == read(out / "geosampa_2020_authoritative_product_evidence.json"),
        "CERTIFICATE_DRIFT",
    )
    source = read(out / "m3_g01_geosampa_source_manifest.json")
    require(
        source["GeoTIFF_count"] == 0 and source["source_coverage_valid_fraction"] is None,
        "SOURCE_STATUS_DRIFT",
    )
    require(
        inspect_source_package(Path(source["archives"][0]["path"]))
        == source["archives"][0]["members"],
        "PACKAGE_CONTENT_DRIFT",
    )
    require(decision["M3_R11_STATUS"] == "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD", "BLOCKER_DRIFT")
    require(
        decision["GROUP_ELIGIBLE"] is False and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0,
        "UNBUILT_GROUP_ELIGIBILITY",
    )
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "GROUP_ARRAYS_VERIFIED": False,
        "reason": "Group not materialized; binding blocker preserved",
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--select-geometry", action="store_true")
    parser.add_argument("--seal-download-blocker", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(encode(verify()).decode())
        return
    if args.seal_download_blocker:
        print(encode(seal_download_blocker()).decode())
        return
    inputs, sha, requirements = authenticate(initial=True)
    evidence = product_evidence()
    if args.select_geometry:
        features, geometries, footprint = load_index(DATA / "receipts/articulation_2020.geojson")
        catalog = []
        for page in sorted((DATA / "receipts").glob("sentinel_catalog_page[0-9][0-9].json")):
            catalog.extend(read(page)["features"])
        catalog = [
            item
            for item in catalog
            if item["properties"].get("eo:cloud_cover", 100) <= 30
            and {"red", "green", "blue", "nir"}.issubset(item["assets"])
        ]
        require(bool(catalog), "NO_SENTINEL_CATALOG_CANDIDATES")
        block, codes, tiles, distance, evaluations = select_block(
            footprint, geometries, features, catalog
        )
        w, s, e, n = block.bounds
        geo = transform(Transformer.from_crs(31983, 4326, always_xy=True).transform, block)
        contract = {
            "block_id": f"E{int(w)}_N{int(s)}",
            "crs": "EPSG:31983",
            "xmin": w,
            "ymin": s,
            "xmax": e,
            "ymax": n,
            "area_m2": block.area,
            "grid_id": "M3_G01_T10_GRID",
            "shape": [640, 640],
            "pixel_size_m": 10,
            "affine": [10, 0, w, 0, -10, n],
            "target_articulation_ids": sorted(codes),
            "required_source_files": [
                {"articulation_id": c, "filename": c + ".zip", "url": download_url(c)}
                for c in sorted(codes)
            ],
            "required_fabdem_tile_ids": tiles,
            "sentinel_geometry": mapping(geo),
            "selection_algorithm": (
                "Exhaustive 10m-origin lattice via exact Lipschitz branch-and-bound; "
                "maximize outer boundary clearance; minimize intersecting files; "
                "minimize FABDEM support tiles; require complete Sentinel catalog "
                "scene coverage; XY ascending."
            ),
            "outer_boundary_clearance_m": distance,
            "evaluated_nodes": evaluations,
            "topology_precision_m": 0.01,
            "footprint_interior_holes_retained": True,
            "HEAD": HEAD,
            "R10_result_sha256": sha,
            "target_elevation_reads_before_freeze": 0,
            "T10_downsampling": requirements["grid"]["T10"],
            "T10_required_valid_fraction_per_cell": 1.0,
            "sentinel_rule": requirements["input"]["sentinel"],
            "status": "FROZEN_BEFORE_TARGET_ELEVATION_READS",
            "sentinel_item_id": sorted(
                (i for i in catalog if shape(i["geometry"]).covers(geo)),
                key=lambda i: (
                    i["properties"]["eo:cloud_cover"],
                    i["properties"]["datetime"],
                    i["id"],
                ),
            )[0]["id"],
        }
        save(DATA / "receipts/geometry_selection.json", contract)
        save(DATA / "receipts/coverage_footprint.geojson", mapping(footprint))
        save(DATA / "receipts/authoritative_product_evidence.json", evidence)
        print(
            json.dumps(
                {
                    "block": contract["block_id"],
                    "files": len(codes),
                    "distance": distance,
                    "nodes": evaluations,
                }
            )
        )
        return
    print(encode(build()).decode())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        print(
            json.dumps({"M3_R11_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        raise SystemExit(1) from exc
