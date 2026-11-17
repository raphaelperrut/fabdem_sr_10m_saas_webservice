"""R17: one USGS project-based 1m DEM, exact grids and NOAA VDatum only."""

from __future__ import annotations

import argparse
import csv
import heapq
import io
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import numpy as np
import pyproj
import rasterio
import requests
import shapely
from rasterio.transform import Affine
from rasterio.windows import Window
from scipy.sparse import csr_matrix
from shapely.geometry import LineString, box, mapping, shape
from shapely.ops import transform
from shapely.strtree import STRtree

import build_sr_m3_third_source_diverse_group as r16

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R17")
OUT = ROOT / "outputs/diagnostics/S02-I16A-M3-R17-g03-usgs3dep/run01"
HEAD = "5f2146c6e0a834d88dd4917993cb4b9e54b8b544"
R16_SHA = "8dd34a50ab5e9b33d6b32d207d4b88bab3349cb000a2e338cd7430aca6455292"
RESULT_KEY = "M3_G03_USGS3DEP_RESULT_SHA256"
FAMILY = "USGS_3DEP_PROJECT_BASED_1M_DEM"
INDEX = "https://index.nationalmap.gov/arcgis/rest/services/3DEPElevationIndex/MapServer"
S3 = "https://prd-tnm.s3.amazonaws.com/"
WESM = S3 + "StagedProducts/Elevation/metadata/WESM.csv"
COLLECTION = (
    "https://data.usgs.gov/datacatalog/metadata/USGS.77ae0551-c61e-4979-aedd-d797abdcde0e.xml"
)
VDATUM = "https://vdatum.noaa.gov/download/data/"
VDATUM_EXECUTION_YEAR = 2026
VDATUM_MAX_RECORDS = 65536
CHANNELS = ["B10", "Red", "Green", "Blue", "NIR", "NDVI", "B10 validity mask"]
read, encode, receipt, require = r16.read, r16.encode, r16.receipt, r16.require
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
)
ARTIFACTS = (
    "m3_g01_g02_authentication.json",
    "m3_g03_3dep_public_domain_evidence.json",
    "m3_g03_3dep_project_inventory.json",
    "m3_g03_3dep_project_contract.json",
    "m3_g03_block_contract.json",
    "m3_g03_source_manifest.json",
    "m3_g03_target_aggregation_contract.json",
    "m3_g03_target_manifest.json",
    "m3_g03_vdatum_manifest.json",
    "m3_g03_vertical_transform_contract.json",
    "m3_g03_vertical_probe.json",
    "m3_g03_fabdem_manifest.json",
    "m3_g03_sentinel_manifest.json",
    "m3_g03_group_manifest.json",
    "m3_g01_g02_g03_source_diversity_audit.json",
    "m3_g03_group_statistics.json",
    "m3_g03_offline_vdatum_capability.json",
    "m3_g03_vdatum_clock_contract.json",
)


def save(path, value):
    if path.exists():
        require(path.read_bytes() == encode(value), f"IMMUTABLE_OUTPUT_DRIFT: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode(value))


def fetch(url, relative, *, params=None):
    """Cache exact anonymous HTTP bytes, including failed HTTP responses, with receipts."""
    path = DATA / relative
    rp = path.with_name(path.name + ".receipt.json")
    if rp.exists():
        row = read(rp)
        require(row["url"] == url and row["params"] == params, "CACHE_URL_DRIFT")
        require(receipt(path) == row["file"], f"CACHE_FILE_DRIFT: {path}")
        return path, row
    require(not path.exists(), f"UNSEALED_HTTP_FILE: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix in {".zip", ".tif"}:
        return ranged_download(url, path, params)
    response = requests.get(url, params=params, stream=True, timeout=(20, 90))
    temp = path.with_name(path.name + ".part")
    with temp.open("xb") as stream:
        for chunk in response.iter_content(8 * 1024 * 1024):
            stream.write(chunk)
    temp.replace(path)
    row = {
        "url": url,
        "params": params,
        "resolved_url": response.url,
        "status": response.status_code,
        "file": receipt(path),
        "retrieved_utc": datetime.now(UTC).isoformat(),
        "last_modified": response.headers.get("Last-Modified"),
        "content_type": response.headers.get("Content-Type"),
        "anonymous": True,
    }
    save(rp, row)
    print("HTTP", response.status_code, path.name, row["file"]["bytes"], flush=True)
    return path, row


def ranged_download(url, path, params):
    """Byte-identical transport with pinned ETag and complete range validation."""
    require(params is None, "RANGE_PARAMS_NOT_SUPPORTED")
    response = requests.head(url, allow_redirects=True, timeout=(20, 60))
    require(response.status_code == 200, "BINARY_HEAD_ACCESS_FAILED")
    size, etag = int(response.headers["Content-Length"]), response.headers["ETag"]
    partial = path.with_name(path.name + ".part")
    if partial.exists():
        # An interrupted unsealed stream is never trusted as an authenticated prefix.
        record = DATA / "receipts" / (path.name + ".interrupted_stream.json")
        save(record, {"url": url, "partial": receipt(partial), "used_as_source": False})
        require(partial.resolve().is_relative_to(DATA.resolve()), "PARTIAL_OUTSIDE_R17")
        partial.unlink()
    folder = path.with_name(path.name + ".ranges")
    folder.mkdir(exist_ok=True)
    spans = [
        (start, min(start + 8 * 1024 * 1024, size) - 1) for start in range(0, size, 8 * 1024 * 1024)
    ]

    def obtain(span):
        first, last = span
        chunk = folder / str(first)
        seal = folder / (str(first) + ".json")
        if seal.exists():
            meta = read(seal)
            require(meta["etag"] == etag and meta["file"] == receipt(chunk), "RANGE_CACHE_DRIFT")
            return chunk, meta
        r = requests.get(
            url, headers={"Range": f"bytes={first}-{last}", "If-Match": etag}, timeout=(20, 90)
        )
        require(
            r.status_code == 206
            and r.headers.get("Content-Range") == f"bytes {first}-{last}/{size}"
            and r.headers.get("ETag") == etag
            and len(r.content) == last - first + 1,
            "OFFICIAL_RANGE_IDENTITY_FAILURE",
        )
        chunk.write_bytes(r.content)
        meta = {"first": first, "last": last, "etag": etag, "file": receipt(chunk)}
        save(seal, meta)
        return chunk, meta

    ranges = []
    with ThreadPoolExecutor(max_workers=12) as pool, partial.open("xb") as output:
        for number, (chunk, meta) in enumerate(pool.map(obtain, spans), 1):
            output.write(chunk.read_bytes())
            ranges.append(meta)
            if number % 25 == 0:
                print("RANGES", path.name, number, "/", len(spans), flush=True)
    require(partial.stat().st_size == size, "INCOMPLETE_BINARY")
    partial.replace(path)
    row = {
        "url": url,
        "params": params,
        "resolved_url": response.url,
        "status": 200,
        "file": receipt(path),
        "retrieved_utc": datetime.now(UTC).isoformat(),
        "last_modified": response.headers.get("Last-Modified"),
        "etag": etag,
        "content_type": response.headers.get("Content-Type"),
        "anonymous": True,
        "transport": "Pinned-ETag ordered HTTP ranges",
        "ranges": ranges,
    }
    save(path.with_name(path.name + ".receipt.json"), row)
    require(folder.resolve().is_relative_to(DATA.resolve()), "RANGE_FOLDER_OUTSIDE_R17")
    for chunk in folder.iterdir():
        chunk.unlink()
    folder.rmdir()
    print("HTTP_BINARY", path.name, size, row["file"]["sha256"], flush=True)
    return path, row


def get_json(url, relative, params):
    path, row = fetch(url, relative, params=params)
    require(row["status"] == 200, f"PUBLIC_HTTP_FAILURE: {url}")
    data = read(path)
    require("error" not in data, f"PUBLIC_SERVICE_ERROR: {data.get('error')}")
    return data


def authenticate():
    require(r16.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(r16.git("rev-parse", ref) == HEAD, "WRONG_HEAD_OR_ORIGIN")
    allowed = {
        "scripts/build_sr_m3_g03_usgs3dep_group.py",
        "tests/unit/test_sr_m3_g03_usgs3dep_group.py",
        "docs/V1_1_S02_M3_G03_USGS3DEP_SOURCE_DIVERSE_FALLBACK.md",
    }
    status = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, text=True
    )
    require(all(line[3:] in allowed for line in status.splitlines()), "UNRELATED_WORKTREE_CHANGE")
    manifest = read(r16.OUT / "result_manifest.json")
    decision = read(r16.OUT / "decision.json")
    require(receipt(r16.OUT / "result_manifest.json")["sha256"] == R16_SHA, "R16_RESULT_DRIFT")
    require(decision == {**manifest["decision"], r16.RESULT_KEY: R16_SHA}, "R16_DECISION_DRIFT")
    require(
        decision["M3_R16_STATUS"] == "BLOCKED_G03_LICENSE"
        and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2,
        "R16_STATUS_DRIFT",
    )
    closure = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        closure[(r16.OUT / name).as_posix()] = expected
    for name in ("result_manifest.json", "decision.json"):
        closure[(r16.OUT / name).as_posix()] = receipt(r16.OUT / name)
    r16.check_receipts(closure, "R17_INHERITED_AUTHENTICATION")
    auth = {
        "BASELINE_HEAD": HEAD,
        "R16_RESULT_SHA256": R16_SHA,
        "G01_GROUP_ID": r16.G01,
        "G02_GROUP_ID": r16.G02,
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "entry_worktree_clean_observed": True,
        "scientific_array_decoding": False,
        "authenticated_file_count": len(closure),
        "closure": closure,
    }
    save(OUT / "m3_g01_g02_authentication.json", auth)
    return auth


def public_evidence():
    path, row = fetch(COLLECTION, "usgs_evidence/1m_collection.xml")
    require(row["status"] == 200, "BLOCKED_G03_PUBLIC_ACCESS")
    text = " ".join(ET.parse(path).getroot().itertext()).lower()
    require("all 3dep products are public domain" in text, "BLOCKED_G03_LICENSE")
    require("bare-earth" in text and "lidar" in text, "REJECT_G03_TARGET_SEMANTICS")
    dict_url = "https://www.usgs.gov/ngp-standards-and-specifications/wesm-data-dictionary-general-attributes"
    fetch(dict_url, "usgs_evidence/wesm_dictionary.html")
    save(
        OUT / "m3_g03_3dep_public_domain_evidence.json",
        {
            "status": "PASS",
            "G03_LICENSE_STATUS": "PUBLIC_DOMAIN",
            "official_metadata_url": COLLECTION,
            "metadata_file": {"path": path.as_posix(), **receipt(path)},
            "product": "USGS project-based 1 meter DEM",
            "bare_earth": True,
            "lidar_derived": True,
            "licensing_permission_required": False,
            "scope": (
                "Official 1m collection; selected project and source metadata checked separately."
            ),
        },
    )


def date(value):
    return datetime.fromisoformat(value.replace("/", "-"))


def inventory():
    path, row = fetch(WESM, "project_inventory/WESM.csv")
    require(row["status"] == 200, "BLOCKED_G03_PUBLIC_ACCESS")
    units = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
    projects = get_json(
        INDEX + "/18/query",
        "project_inventory/1m_projects.json",
        {
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "false",
            "f": "json",
            "resultRecordCount": 10000,
        },
    )
    require(not projects.get("exceededTransferLimit"), "INCOMPLETE_PROJECT_INDEX")
    index = {str(f["attributes"]["project_id"]): f["attributes"] for f in projects["features"]}
    grouped = {}
    for unit in units:
        grouped.setdefault(unit["project_id"], []).append(unit)
    rows = []
    for pid, p in index.items():
        work = grouped.get(pid, [])
        reasons = []
        if not work:
            reasons.append("NO_WESM_LINEAGE")
        if any(u["workunit"].startswith(("AK_", "HI_", "PR_", "VI_", "GU_")) for u in work):
            reasons.append("OUTSIDE_CONUS")
        if any(
            not u["collect_start"] or u["collect_start"] < "2018" or not u["collect_end"]
            for u in work
        ):
            reasons.append("ACQUISITION_INTERVAL_NOT_ELIGIBLE")
        if any(
            u["vert_crs"] != "5703"
            or not u["horiz_crs"]
            or u["geoid"] not in {"GEOID18", "GEOID12B", "GEOID12A", "GEOID09"}
            for u in work
        ):
            reasons.append("INCOMPLETE_EXPLICIT_VERTICAL_METADATA")
        if any(
            "lidar" not in u["p_method"].lower() or "bathy" in u["p_method"].lower() for u in work
        ):
            reasons.append("NOT_TOPOGRAPHIC_LIDAR")
        start = min((u["collect_start"] for u in work), default="")
        end = max((u["collect_end"] for u in work), default="")
        midpoint = date(start) + (date(end) - date(start)) / 2 if start and end else None
        rows.append(
            {
                **p,
                "workunits": work,
                "acquisition_start": start,
                "acquisition_end": end,
                "acquisition_midpoint": midpoint.isoformat() if midpoint else None,
                "pre_geometry_rejection_reasons": reasons,
                "geometry_eligibility": "PENDING" if not reasons else "NOT_EVALUATED",
            }
        )
    candidates = sorted(
        (p for p in rows if not p["pre_geometry_rejection_reasons"]),
        key=lambda p: (-date(p["acquisition_midpoint"]).timestamp(), p["project"]),
    )
    require(candidates, "REJECT_G03_PROJECT_METADATA")
    return rows, candidates, len(units)


def project_geometry(project):
    pid = project["project_id"]
    data = get_json(
        INDEX + "/18/query",
        f"project_inventory/project_{pid}.geojson",
        {
            "where": f"project_id={pid}",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": 4326,
            "f": "geojson",
        },
    )
    require(data["features"], "MISSING_PROJECT_COVERAGE")
    geom = shapely.union_all([shape(f["geometry"]) for f in data["features"]])
    require(box(-125, 24, -66, 50).covers(geom), "NON_CONUS_GEOMETRY")
    return geom


def list_s3(prefix, relative):
    result, token, page = [], None, 0
    while True:
        params = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        if token:
            params["continuation-token"] = token
        path, row = fetch(S3, f"{relative}_{page:03d}.xml", params=params)
        require(row["status"] == 200, "S3_LIST_ACCESS_FAILED")
        xml = ET.parse(path).getroot()
        ns = {"s": "http://s3.amazonaws.com/doc/2006-03-01/"}
        for item in xml.findall("s:Contents", ns):
            result.append(
                {
                    "key": item.findtext("s:Key", namespaces=ns),
                    "bytes": int(item.findtext("s:Size", namespaces=ns)),
                    "last_modified": item.findtext("s:LastModified", namespaces=ns),
                }
            )
        if xml.findtext("s:IsTruncated", namespaces=ns) != "true":
            break
        token = xml.findtext("s:NextContinuationToken", namespaces=ns)
        require(token, "S3_PAGINATION_INCOMPLETE")
        page += 1
    return result


def prepare():
    public_evidence()
    rows, candidates, unit_count = inventory()
    top = candidates[0]
    geom = project_geometry(top)
    print("TOP_PROJECT", top["project"], top["acquisition_midpoint"], geom.bounds, flush=True)
    files = list_s3(
        f"StagedProducts/Elevation/1m/Projects/{top['project']}/",
        "project_inventory/selected_files",
    )
    save(
        DATA / "project_inventory/ranking_pre_geometry.json",
        {
            "all_projects": rows,
            "ranked_metadata_candidate_ids": [p["project"] for p in candidates],
            "WESM_workunit_count": unit_count,
            "DEM_project_index_count": len(rows),
            "top_project_geometry": mapping(geom),
            "top_project_files": files,
            "ranking": [
                "explicit_vertical_metadata",
                "single_project_interior_40.96km2",
                "newest_acquisition_midpoint",
                "maximum_block_boundary_distance",
                "minimum_source_file_count",
                "minimum_new_FABDEM_bytes",
                "project_identifier",
            ],
            "scientific_selection_reads": 0,
        },
    )
    print("PROJECT_FILES", len(files), flush=True)
    # Persist only the currently advertised latest package's index at this stage.
    fetch(VDATUM, "vdatum/download_index.html")


def maximum_interior_block(geometry, spacing=10, offset=(0.0, 0.0)):
    """Global branch-and-bound on the metric lattice, using a Lipschitz bound.

    Moving an axis-aligned square by distance r changes its clearance by at most r.
    For an infeasible central square, r is still a safe upper bound on any feasible
    square's clearance. Every pruned rectangle has upper bound below the incumbent.
    """
    require(geometry.is_valid, "INVALID_COVERAGE_GEOMETRY")
    shapely.prepare(geometry)
    chunks = []
    for line in shapely.get_parts(geometry.boundary):
        coordinates = np.asarray(line.coords)
        for first in range(0, len(coordinates) - 1, 256):
            chunks.append(LineString(coordinates[first : first + 257]))
    tree = STRtree(chunks)
    possible = geometry.buffer(-3200)
    if possible.is_empty:
        return None
    ox, oy = offset
    w, s, e, n = geometry.bounds
    w, e, s, n = w - ox, e - ox, s - oy, n - oy
    bounds = (
        math.ceil(w / spacing),
        math.ceil(s / spacing),
        math.floor((e - 6400) / spacing),
        math.floor((n - 6400) / spacing),
    )
    if bounds[0] > bounds[2] or bounds[1] > bounds[3]:
        return None
    best, positions, heap, evaluated = -1.0, [], [], 0

    def enqueue(domain):
        nonlocal best, positions, evaluated
        a, b, c, d = domain
        if not possible.intersects(
            box(
                a * spacing + ox + 3200,
                b * spacing + oy + 3200,
                c * spacing + ox + 3200 + 1e-8,
                d * spacing + oy + 3200 + 1e-8,
            )
        ):
            return
        ix, iy = (a + c) // 2, (b + d) // 2
        x, y = ix * spacing + ox, iy * spacing + oy
        block = box(x, y, x + 6400, y + 6400)
        feasible = geometry.covers(block)
        score = float(tree.query_nearest(block, return_distance=True)[1].min()) if feasible else 0.0
        evaluated += 1
        if feasible and score > best + 1e-8:
            best, positions = score, [(x, y)]
        elif feasible and abs(score - best) <= 1e-8:
            positions.append((x, y))
        radius = spacing * math.hypot(max(ix - a, c - ix), max(iy - b, d - iy))
        upper = score + radius
        if (a != c or b != d) and upper >= best - 1e-8:
            heapq.heappush(heap, (-upper, domain))

    enqueue(bounds)
    while heap:
        negative_upper, domain = heapq.heappop(heap)
        if -negative_upper < best - 1e-8:
            continue
        a, b, c, d = domain
        if c - a >= d - b:
            mid = (a + c) // 2
            enqueue((a, b, mid, d))
            enqueue((mid + 1, b, c, d))
        else:
            mid = (b + d) // 2
            enqueue((a, b, c, mid))
            enqueue((a, mid + 1, c, d))
    if best < 0:
        return None
    return {
        "boundary_clearance_m": best,
        "positions": sorted(set(positions)),
        "evaluations": evaluated,
        "search_lattice_spacing_m": spacing,
        "global_optimum_certified": True,
        "scientific_selection_reads": 0,
    }


def header(url):
    with (
        rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            GDAL_HTTP_TIMEOUT=60,
        ),
        rasterio.open(url) as src,
    ):
        return {
            "crs": src.crs.to_string(),
            "shape": list(src.shape),
            "affine": list(src.transform)[:6],
            "bounds": list(src.bounds),
            "resolution": list(src.res),
            "nodata": src.nodata,
            "dtype": src.dtypes[0],
            "units": list(src.units),
            "wkt": src.crs.to_wkt(),
        }


def select_project_block():
    if (OUT / "m3_g03_block_contract.json").exists():
        return read(OUT / "m3_g03_block_contract.json")
    rows, candidates, unit_count = inventory()
    selected = None
    for project in candidates:
        geom = project_geometry(project)
        files = list_s3(
            f"StagedProducts/Elevation/1m/Projects/{project['project']}/",
            f"project_inventory/files_{project['project_id']}",
        )
        tifs = [f for f in files if f["key"].endswith(".tif")]
        require(tifs, "NO_OFFICIAL_PROJECT_1M_FILES")
        zones = sorted({int(re.search(r"USGS_1M_(\d+)_", f["key"])[1]) for f in tifs})
        finalists = []
        for zone in zones:
            first = next(f for f in tifs if f"USGS_1M_{zone}_" in f["key"])
            meta = header(S3 + first["key"])
            save(
                DATA / f"project_inventory/header_zone{zone}.json",
                {
                    "url": S3 + first["key"],
                    "scientific_values_read": False,
                    **meta,
                },
            )
            require(meta["resolution"] == [1.0, 1.0], "NOT_OFFICIAL_1M_GRID")
            # Official standard tiles are UTM-zone-specific; preserve that source CRS.
            tr = pyproj.Transformer.from_crs(4326, meta["crs"], always_xy=True).transform
            zone_geom = geom.intersection(box(zone * 6 - 186, -90, zone * 6 - 180, 90))
            projected = transform(tr, zone_geom)
            result = maximum_interior_block(
                projected, offset=(meta["affine"][2] % 10, meta["affine"][5] % 10)
            )
            if result:
                print("GEOMETRY_OPTIMUM", project["project"], zone, result, flush=True)
                for x, y in result["positions"]:
                    # Official 10km tile identification; overlap halos cannot change rank.
                    needed = [
                        f
                        for f in tifs
                        if f"USGS_1M_{zone}_" in f["key"]
                        and tile_rectangle(f["key"])
                        .intersection(box(x, y, x + 6400, y + 6400))
                        .area
                        > 0
                    ]
                    finalists.append(
                        (
                            (-result["boundary_clearance_m"], len(needed), meta["crs"], x, y),
                            needed,
                            meta,
                            result,
                        )
                    )
        if finalists:
            finalists.sort(key=lambda f: f[0])
            selected = (project, geom, files, finalists[0])
            project["geometry_eligibility"] = "PASS_CONTIGUOUS_40.96KM2_INTERIOR"
            break
        project["geometry_eligibility"] = "REJECT_NO_CONTIGUOUS_INTERIOR"
    require(selected, "REJECT_G03_AREA_OR_COVERAGE")
    project, geom, files, (rank, needed, meta, result) = selected
    _, _, crs, x, y = rank
    block = box(x, y, x + 6400, y + 6400)
    geographic = transform(pyproj.Transformer.from_crs(crs, 4326, always_xy=True).transform, block)
    pid = project["project"]
    block_id = f"E{x:.6f}_N{y:.6f}".replace(".", "p")
    save(
        OUT / "m3_g03_3dep_project_inventory.json",
        {
            "WESM_workunit_count": unit_count,
            "DEM_project_count": len(rows),
            "projects": rows,
            "metadata_candidate_ids": [p["project"] for p in candidates],
            "ranking": read(DATA / "project_inventory/ranking_pre_geometry.json")["ranking"],
            "lazy_geometry_evaluation": (
                "Older midpoints cannot outrank a geometrically eligible newer project."
            ),
            "scientific_selection_reads": 0,
        },
    )
    save(
        OUT / "m3_g03_3dep_project_contract.json",
        {
            "project": project,
            "authority": "U.S. Geological Survey / 3DEP",
            "country": "United States",
            "source_family": FAMILY,
            "project_footprint": mapping(geom),
            "files": files,
            "public_domain_evidence": receipt(OUT / "m3_g03_3dep_public_domain_evidence.json"),
            "BASELINE_HEAD": HEAD,
            "R16_RESULT_SHA256": R16_SHA,
            "target_elevation_reads_before_freeze": 0,
            "hydro_flattening": "Official DEM retained unchanged",
        },
    )
    # Fetch only metadata for the chosen source files before any Z access.
    for f in needed:
        xmlkey = f["key"].replace("/TIFF/", "/metadata/").replace(".tif", ".xml")
        fetch(S3 + xmlkey, "usgs_evidence/" + Path(xmlkey).name)
    frozen = {
        "project_id": pid,
        "block_id": block_id,
        "group_id": f"M3_G03_USGS3DEP_1M_{pid}_{block_id}",
        "crs": crs,
        "bounds": [x, y, x + 6400, y + 6400],
        "xmin": x,
        "ymin": y,
        "xmax": x + 6400,
        "ymax": y + 6400,
        "affine": [10, 0, x, 0, -10, y + 6400],
        "shape": [640, 640],
        "resolution": [10, 10],
        "area_m2": 40960000,
        "source_files": needed,
        "source_grid_alignment": meta,
        "selection_result": result,
        "selection_rank": list(rank),
        "sentinel_search_geometry": mapping(geographic),
        "G01_GROUP_ID": r16.G01,
        "G02_GROUP_ID": r16.G02,
        "R16_RESULT_SHA256": R16_SHA,
        "BASELINE_HEAD": HEAD,
        "scientific_values_read_before_freeze": 0,
        "single_project_coverage": True,
        "SPLIT": "UNASSIGNED",
    }
    save(OUT / "m3_g03_block_contract.json", frozen)
    return frozen


def tile_rectangle(key):
    match = re.search(r"_x(\d+)y(\d+)_", key)
    require(match, "UNRECOGNIZED_OFFICIAL_TILE_ARTICULATION")
    x, y = int(match[1]) * 10000, int(match[2]) * 10000
    return box(x, y - 10000, x + 10000, y)


def download_vdatum():
    index, row = fetch(VDATUM, "vdatum/download_index.html")
    require(row["status"] == 200, "VDATUM_PUBLIC_INDEX_UNAVAILABLE")
    for name in ("vdatum_v4.8.zip",):
        require(f'href="{name}"' in index.read_text(), "OFFICIAL_VDATUM_PACKAGE_IDENTITY_MISSING")
        path, info = fetch(VDATUM + name, "vdatum/archives/" + name)
        require(info["status"] == 200, "VDATUM_PACKAGE_ACCESS_FAILED")
        print("VDATUM_PACKAGE", path, info["file"], flush=True)
        with ZipFile(path) as archive:
            require(
                "vdatum/core/egm2008/egm2008.gtx" in archive.namelist()
                and "vdatum/core/geoid18/g2018u0.gtx" in archive.namelist(),
                "REQUIRED_VDATUM_GRIDS_NOT_BUNDLED",
            )


def axis_overlap(target_low, target_high, source_low, source_high):
    return csr_matrix(
        np.maximum(
            0.0,
            np.minimum(target_high[:, None], source_high)
            - np.maximum(target_low[:, None], source_low),
        )
    )


def aggregate_aligned(source):
    """Exact 10x10 arithmetic mean and >=95 finite-cell support, float64 accumulation."""
    require(source.ndim == 2 and all(s % 10 == 0 for s in source.shape), "INVALID_ALIGNED_SHAPE")
    nodes = source.reshape(source.shape[0] // 10, 10, source.shape[1] // 10, 10)
    valid = np.isfinite(nodes)
    count = valid.sum(axis=(1, 3))
    result = np.divide(
        np.where(valid, nodes, 0).sum(axis=(1, 3), dtype=np.float64),
        count,
        out=np.full(count.shape, np.nan),
        where=count >= 95,
    )
    return result, count / 100


def write_tif(path, array, frozen, units="metre", nodata=np.nan):
    require(not path.exists(), f"IMMUTABLE_RASTER_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=640,
        width=640,
        count=1,
        dtype=array.dtype,
        crs=frozen["crs"],
        transform=Affine(*frozen["affine"]),
        nodata=nodata,
        compress="deflate",
        tiled=True,
    ) as dst:
        dst.write(array, 1)
        dst.set_band_unit(1, units)
        dst.update_tags(block_id=frozen["block_id"], project_id=frozen["project_id"])


def target():
    frozen = read(OUT / "m3_g03_block_contract.json")
    if (OUT / "m3_g03_target_manifest.json").exists():
        return read(OUT / "m3_g03_target_manifest.json")
    entries, sources = [], []
    for item in frozen["source_files"]:
        key = item["key"]
        xmlpath = DATA / "usgs_evidence" / (Path(key).stem + ".xml")
        text = " ".join(ET.parse(xmlpath).getroot().itertext()).lower()
        require(
            "topographic bare-earth" in text
            and "lidar" in text
            and "navd88" in text
            and "all 3dep products are public domain" in text,
            "REJECT_G03_TARGET_SEMANTICS",
        )
        require(frozen["project_id"].lower() in text, "CROSS_PROJECT_SOURCE")
        path, row = fetch(S3 + key, "project_source/" + Path(key).name)
        require(
            row["status"] == 200 and row["file"]["bytes"] == item["bytes"], "DEM_SOURCE_SIZE_DRIFT"
        )
        with rasterio.open(path) as src:
            require(
                src.crs.to_string() == frozen["crs"]
                and src.res == (1, 1)
                and src.transform.b == src.transform.d == 0,
                "DEM_GRID_DRIFT",
            )
            meta = {
                "crs": src.crs.to_string(),
                "shape": list(src.shape),
                "affine": list(src.transform)[:6],
                "bounds": list(src.bounds),
                "resolution": list(src.res),
                "nodata": src.nodata,
                "dtype": src.dtypes[0],
            }
        sources.append(
            {
                "path": path.as_posix(),
                **row["file"],
                **meta,
                "url": S3 + key,
                "project_id": frozen["project_id"],
                "official_product_id": Path(key).stem,
                "units": "metres",
                "vertical_datum": "NAVD88",
                "metadata": {"path": xmlpath.as_posix(), **receipt(xmlpath)},
            }
        )
        entries.append((path, tile_rectangle(key)))
    validate_target_sources(
        frozen["project_id"],
        [{**s, "product": FAMILY, "bare_earth": True} for s in sources],
        read(OUT / "m3_g03_3dep_public_domain_evidence.json")["G03_LICENSE_STATUS"]
        == "PUBLIC_DOMAIN",
    )
    save(
        OUT / "m3_g03_source_manifest.json",
        {
            "sources": sources,
            "family": FAMILY,
            "single_project": True,
            "source_bytes_unchanged": True,
        },
    )
    contract = {
        "method": "EXACT_AREA_WEIGHTED_MEAN",
        "aligned_integer_case": "10x10 finite arithmetic mean",
        "minimum_valid_area_per_cell": 0.95,
        "global_valid_fraction_minimum": 0.95,
        "accumulation_dtype": "float64",
        "bilinear_target_downsampling": False,
        "source_georeferencing_altered": False,
        "overlap_rule": (
            "Each official nominal 10km tile owns its core rectangle; 6m halos are "
            "excluded. No blending."
        ),
        "grid": frozen,
        "frozen_before_elevation_reads": True,
    }
    save(OUT / "m3_g03_target_aggregation_contract.json", contract)
    total, support = np.zeros((640, 640)), np.zeros((640, 640))
    xlo = frozen["xmin"] + np.arange(640) * 10
    yhi = frozen["ymax"] - np.arange(640) * 10
    windows = []
    for path, core in entries:
        intersection = core.intersection(box(*frozen["bounds"]))
        with rasterio.open(path) as src:
            west, south, east, north = intersection.bounds
            c0, r0 = (~src.transform) * (west, north)
            c1, r1 = (~src.transform) * (east, south)
            c0, r0 = max(0, math.floor(c0)), max(0, math.floor(r0))
            c1, r1 = min(src.width, math.ceil(c1)), min(src.height, math.ceil(r1))
            window = Window(c0, r0, c1 - c0, r1 - r0)
            raw = src.read(1, window=window, masked=True)
            finite = ~np.ma.getmaskarray(raw) & np.isfinite(raw.data)
            sx = src.transform.c + np.arange(c0, c1)
            sy = src.transform.f - np.arange(r0, r1)
            wx = axis_overlap(
                xlo, xlo + 10, np.maximum(sx, core.bounds[0]), np.minimum(sx + 1, core.bounds[2])
            )
            wy = axis_overlap(
                yhi - 10, yhi, np.maximum(sy - 1, core.bounds[1]), np.minimum(sy, core.bounds[3])
            )
            # Multiplication is separable exact rectangular pixel-overlap integration.
            total += (wx @ (wy @ np.where(finite, raw.data, 0).astype(np.float64)).T).T
            support += (wx @ (wy @ finite.astype(np.float64)).T).T
            windows.append(
                {
                    "path": path.as_posix(),
                    "window": [c0, r0, c1, r1],
                    "ownership_core": list(core.bounds),
                }
            )
    require(np.max(support) <= 100 + 1e-6, "OVERLAPPING_TARGET_AREA")
    valid = support >= 95 - 1e-8
    native = np.divide(total, support, out=np.full((640, 640), np.nan), where=valid)
    tpath, spath = DATA / "target/g03_t10_navd88.tif", DATA / "target/g03_t10_source_support.tif"
    write_tif(tpath, native, frozen)
    write_tif(spath, support / 100, frozen, "1")
    result = {
        "status": "PASS" if valid.mean() >= 0.95 else "REJECT_G03_TARGET_SUPPORT",
        "TARGET_VALID_FRACTION": float(valid.mean()),
        "native_vertical_datum": "NAVD88",
        "native_units": "metres",
        "source_file_count": len(sources),
        "source_windows": windows,
        "outputs": {p.as_posix(): receipt(p) for p in (tpath, spath)},
        "grid": frozen,
        "empirical_correction": False,
    }
    save(OUT / "m3_g03_target_manifest.json", result)
    print("TARGET", result["status"], result["TARGET_VALID_FRACTION"], flush=True)
    return result


def validate_target_sources(project_id, sources, public_domain):
    require(public_domain is True, "BLOCKED_G03_LICENSE")
    require(sources and all(s["project_id"] == project_id for s in sources), "CROSS_PROJECT_SOURCE")
    require(
        all(s.get("product") == FAMILY and s.get("bare_earth") is True for s in sources),
        "REJECT_G03_TARGET_SEMANTICS",
    )


def reject_empirical_fit(parameters):
    require(
        parameters.get("empirical_vertical_fit") is False
        and parameters.get("fitted_offset") is None
        and parameters.get("fitted_plane") is None
        and parameters.get("manual_geoid_difference") is None,
        "FORBIDDEN_EMPIRICAL_VERTICAL_METHOD",
    )


def extract_vdatum():
    destination = DATA / "vdatum/runtime"
    destination.mkdir(parents=True, exist_ok=True)
    packages = []
    for name in ("vdatum_v4.8.zip",):
        path = DATA / "vdatum/archives" / name
        row = read(path.with_name(path.name + ".receipt.json"))
        require(receipt(path) == row["file"], "VDATUM_ARCHIVE_DRIFT")
        with ZipFile(path) as archive:
            for info in archive.infolist():
                output = destination / info.filename
                require(
                    output.resolve().is_relative_to(destination.resolve()), "UNSAFE_PACKAGE_MEMBER"
                )
                if info.is_dir():
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                output.parent.mkdir(parents=True, exist_ok=True)
                if not output.exists():
                    with archive.open(info) as src, output.open("xb") as dst:
                        while chunk := src.read(8 * 1024 * 1024):
                            dst.write(chunk)
                if info.filename.replace("\\", "/") == "vdatum/vdatum.inf":
                    config = read(DATA / "vertical/buffer65536_contract.json")
                    require(
                        receipt(output)
                        == {
                            k: config["runtime_config"][k] for k in ("bytes", "mtime_ns", "sha256")
                        },
                        "VDATUM_CONFIG_DRIFT",
                    )
                else:
                    require(output.stat().st_size == info.file_size, "VDATUM_MEMBER_SIZE_DRIFT")
        packages.append({"path": path.as_posix(), **row["file"], "url": row["url"]})
    jars = list(destination.rglob("vdatum.jar"))
    require(len(jars) == 1, "VDATUM_JAR_AMBIGUOUS")
    jar = jars[0]
    manifest = {
        "version": "4.8",
        "authority": "NOAA VDatum",
        "packages": packages,
        "region": "Contiguous United States",
        "region_number": 4,
        "jar": {"path": jar.as_posix(), **receipt(jar)},
        "input_geoid": "GEOID18",
        "output_model": "EGM2008",
        "offline": True,
    }
    save(OUT / "m3_g03_vdatum_manifest.json", manifest)
    return jar


def vdatum_gate(probe):
    return (
        probe.get("returncode") == 0
        and probe.get("point_count") == 9
        and probe.get("all_finite") is True
        and probe.get("source") == "NAVD88"
        and probe.get("target") == "EGM2008"
        and probe.get("geoid") == "GEOID18"
        and probe.get("authority") == "NOAA VDatum"
    )


def vdatum_command(jar, source, destination):
    java = str(jar.parent / "lib/java_home/openjdk-11.0.2/bin/java.exe")
    require(Path(java).is_file(), "JAVA_RUNTIME_MISSING")
    # The published 1m raster is EPSG:26912 / NAD83, distinct from the original
    # project's EPSG:6341. VDatum must consume the delivered CRS without relabeling.
    return [
        java,
        "-Xmx4g",
        "-Duser.language=en",
        "-Duser.country=US",
        "-jar",
        str(jar),
        "ihorz:NAD83_1986:geo:deg",
        "ivert:NAVD88:m:height:GEOID18",
        "ohorz:WGS84_G1674:geo:deg",
        "overt:EGM2008:m:height:EGM2008",
        f"-file:txt:comma,0,1,2,append:{source};{destination}",
        "region:4",
    ]


def execute_vdatum(jar, coordinates, name):
    config_text = (jar.parent / "vdatum.inf").read_text()
    require(
        re.search(r"(?m)^max_records\s*=\s*65536\s*$", config_text) is not None
        and len(coordinates) <= VDATUM_MAX_RECORDS,
        "VDATUM_RECORD_BUFFER_CONTRACT",
    )
    source = DATA / "vertical" / (name + ".csv")
    destination = DATA / "vertical" / (name + "_output")
    source.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir(exist_ok=True)
    execution_path = DATA / "vertical" / (name + ".execution.json")
    if execution_path.exists():
        prior = read(execution_path)
        require(
            receipt(source) == {k: prior["input"][k] for k in ("bytes", "mtime_ns", "sha256")},
            "VDATUM_INPUT_CACHE_DRIFT",
        )
        return prior, sorted(p for p in destination.rglob("*") if p.is_file())
    require(
        datetime.now(UTC).year == VDATUM_EXECUTION_YEAR,
        "VDATUM_REPLAY_REQUIRES_FROZEN_CALENDAR_YEAR_2026",
    )
    if not source.exists():
        np.savetxt(source, coordinates, delimiter=",", fmt="%.12f")
    command = vdatum_command(jar, source, destination)
    if name.startswith("batch_"):
        command[1] = "-Xmx512m"
        command.insert(2, "-XX:ActiveProcessorCount=1")
    completed = subprocess.run(
        command,
        cwd=jar.parent,
        capture_output=True,
        text=True,
        timeout=1800,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    log = {
        "command": command,
        "cwd": jar.parent.as_posix(),
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "input": {"path": source.as_posix(), **receipt(source)},
    }
    save(DATA / "vertical" / (name + ".execution.json"), log)
    print(
        "VDATUM_EXECUTION",
        name,
        completed.returncode,
        completed.stdout[-1600:] if completed.returncode else "",
        completed.stderr[-1200:] if completed.returncode else "",
        flush=True,
    )
    return log, sorted(p for p in destination.rglob("*") if p.is_file())


def vertical_probe(name="probe9_records65536"):
    final = OUT / "m3_g03_vertical_probe.json"
    if final.exists() and read(final).get("status") == "PASS":
        return read(final)
    jar = extract_vdatum()
    frozen = read(OUT / "m3_g03_block_contract.json")
    with rasterio.open(DATA / "target/g03_t10_navd88.tif") as src:
        native = src.read(1)
    corners = [
        (0, 0),
        (0, 1),
        (1, 0),
        (1, 1),
        (0.5, 0.5),
        (0.25, 0.25),
        (0.25, 0.75),
        (0.75, 0.25),
        (0.75, 0.75),
    ]
    xy = np.array([(frozen["xmin"] + 6400 * x, frozen["ymin"] + 6400 * y) for x, y in corners])
    lon, lat = pyproj.Transformer.from_crs(frozen["crs"], 4269, always_xy=True).transform(
        xy[:, 0], xy[:, 1]
    )
    z = [native[min(639, int((1 - y) * 640)), min(639, int(x * 640))] for x, y in corners]
    coordinates = np.column_stack((lon, lat, z))
    log, outputs = execute_vdatum(jar, coordinates, name)
    output_csv = [p for p in outputs if p.suffix == ".csv"]
    require(len(output_csv) == 1, "BLOCKED_G03_EGM2008_TRANSFORM")
    converted = np.loadtxt(output_csv[0], delimiter=",", skiprows=1)
    valid = (
        converted.shape == (9, 6)
        and np.isfinite(converted).all()
        and not (converted == -999999).any()
    )
    result = {
        "status": "PASS" if valid else "BLOCKED_G03_EGM2008_TRANSFORM",
        "source": "NAVD88",
        "target": "EGM2008",
        "geoid": "GEOID18",
        "authority": "NOAA VDatum",
        "version": "4.8",
        "input_coordinates": coordinates.tolist(),
        "block_fractional_positions": corners,
        "corner_height_sampling": "Nearest valid T10 cell; coordinates are exact block corners.",
        "execution": log,
        "outputs": [{"path": p.as_posix(), **receipt(p)} for p in outputs],
        "point_count": 9,
        "returncode": log["returncode"],
        "all_finite": bool(valid),
        "output_coordinates": converted[:, 3:].tolist(),
        "input_output_epoch_argument": [0.0, 0.0],
        "epoch_policy": (
            "Retain the pinned VDatum version's reported 0.0 defaults; no epoch override or fit."
        ),
        "output_horizontal_reference": "WGS84_G1674 required by NOAA for EGM2008",
        "locale": "en_US",
        "output_height_decimal_places": 5,
        "method_shopping": False,
        "empirical_vertical_fit": False,
    }
    require(vdatum_gate(result), "BLOCKED_G03_EGM2008_TRANSFORM")
    if final.exists():
        require(read(final)["status"] == "OUTPUT_INSPECTION_REQUIRED", "SEALED_PROBE_EXISTS")
        archived = DATA / "receipts/initial_probe_draft.json"
        require(not archived.exists(), "PROBE_DRAFT_ARCHIVE_EXISTS")
        archived.write_bytes(final.read_bytes())
        require(archived.read_bytes() == final.read_bytes(), "PROBE_DRAFT_ARCHIVE_DRIFT")
        final.unlink()
    save(final, result)
    return result


def vertical():
    frozen = read(OUT / "m3_g03_block_contract.json")
    result_path = DATA / "vertical/full_transform_manifest.json"
    if result_path.exists():
        return read(result_path)
    probe = vertical_probe()
    jar = Path(read(OUT / "m3_g03_vdatum_manifest.json")["jar"]["path"])
    models = [
        jar.parent / "core/egm2008/egm2008.gtx",
        jar.parent / "core/geoid18/g2018u0.gtx",
        jar.parent / "core/egm2008.inf",
        jar.parent / "core/geoid18.inf",
    ]
    contract = {
        "status": "PASS_REPRODUCIBLE_OFFLINE_VDATUM_PATH",
        "authority": "NOAA VDatum",
        "version": "4.8",
        "source_horizontal": frozen["crs"],
        "original_survey_horizontal": "NAD83(2011) / UTM zone 12N (EPSG:6341)",
        "delivered_standard_DEM_horizontal": (
            "NAD83 / UTM zone 12N (EPSG:26912); not relabeled as 6341"
        ),
        "source_vertical": "NAVD88 orthometric",
        "source_geoid": "GEOID18",
        "target_vertical": "EGM2008",
        "units": "metres",
        "VDatum_output_horizontal": "WGS84_G1674",
        "raster_grid_changed": False,
        "epoch_arguments": [0.0, 0.0],
        "locale": "en_US",
        "command_template": vdatum_command(jar, Path("INPUT.csv"), Path("OUTPUT")),
        "grid_models": [{"path": p.as_posix(), **receipt(p)} for p in models],
        "package": receipt(DATA / "vdatum/archives/vdatum_v4.8.zip"),
        "probe": receipt(OUT / "m3_g03_vertical_probe.json"),
        "sign_convention": (
            "Use VDatum returned EGM2008 heights directly; no manual geoid arithmetic"
        ),
        "empirical_vertical_fit": False,
        "alternate_vertical_methods": [],
        "reported_output_height_precision_m": 0.00001,
        "successful_probe_points": len(probe["input_coordinates"]),
        "max_records": VDATUM_MAX_RECORDS,
        "runtime_config": receipt(jar.parent / "vdatum.inf"),
        "buffer_contract": receipt(DATA / "vertical/buffer65536_contract.json"),
        "independent_batch_check_rows": [0, 1, 1023, 1024, 2047, 2048, "last"],
    }
    save(OUT / "m3_g03_vertical_transform_contract.json", contract)
    reject_empirical_fit(contract)
    with rasterio.open(DATA / "target/g03_t10_navd88.tif") as src:
        native = src.read(1)
    valid = np.isfinite(native)
    x, y = np.meshgrid(
        frozen["xmin"] + (np.arange(640) + 0.5) * 10, frozen["ymax"] - (np.arange(640) + 0.5) * 10
    )
    lon, lat = pyproj.Transformer.from_crs(frozen["crs"], 4269, always_xy=True).transform(
        x[valid], y[valid]
    )
    coordinates = np.column_stack((lon, lat, native[valid]))
    parts = np.array_split(np.arange(len(coordinates)), 48)
    plan = {
        "method": "Same frozen NOAA command, deterministic contiguous row batches",
        "batch_count": 48,
        "workers": 12,
        "resource_options": ["-Xmx512m", "-XX:ActiveProcessorCount=1"],
        "scientific_parameters_changed": False,
        "partition": [[int(p[0]), int(p[-1]) + 1] for p in parts],
        "contract_sha256": receipt(OUT / "m3_g03_vertical_transform_contract.json")["sha256"],
    }
    save(DATA / "vertical/batch_execution_contract_records65536.json", plan)

    def batch(item):
        index, ids = item
        execution, paths = execute_vdatum(jar, coordinates[ids], f"batch_r2_{index:03d}")
        csvs = [p for p in paths if p.suffix == ".csv"]
        require(execution["returncode"] == 0 and len(csvs) == 1, "BLOCKED_G03_EGM2008_TRANSFORM")
        values = np.loadtxt(csvs[0], delimiter=",", skiprows=1)
        require(values.shape == (len(ids), 6), "VDATUM_BATCH_ROW_COUNT_DRIFT")
        checks = np.array([0, 1, 1023, 1024, 2047, 2048, len(ids) - 1])
        check_execution, check_paths = execute_vdatum(
            jar, coordinates[ids[checks]], f"batch_r2_integrity_{index:03d}"
        )
        check_csvs = [p for p in check_paths if p.suffix == ".csv"]
        require(
            check_execution["returncode"] == 0 and len(check_csvs) == 1,
            "BLOCKED_G03_EGM2008_TRANSFORM",
        )
        independent = np.loadtxt(check_csvs[0], delimiter=",", skiprows=1)
        require(
            independent.shape == (len(checks), 6)
            and np.allclose(values[checks, 3:5], independent[:, 3:5], rtol=0, atol=1e-9)
            and np.allclose(values[checks, 5], independent[:, 5], rtol=0, atol=1e-5),
            "BLOCKED_G03_EGM2008_TRANSFORM_BUFFER_INTEGRITY",
        )
        execution = {
            **execution,
            "independent_validation": check_execution,
            "independent_validation_rows": checks.tolist(),
        }
        return execution, values

    with ThreadPoolExecutor(max_workers=12) as pool:
        completed_batches = list(pool.map(batch, enumerate(parts)))
    log = {"batches": [p[0] for p in completed_batches], "plan": plan}
    converted = np.concatenate([p[1] for p in completed_batches])
    require(
        converted.shape == (len(coordinates), 6)
        and np.isfinite(converted).all()
        and not (converted == -999999).any(),
        "BLOCKED_G03_EGM2008_TRANSFORM",
    )
    require(np.allclose(converted[:, :3], coordinates, rtol=0, atol=1e-9), "VDATUM_ROW_ORDER_DRIFT")
    egm = np.full((640, 640), np.nan)
    egm[valid] = converted[:, 5]
    output = DATA / "target/g03_t10_egm2008.tif"
    write_tif(output, egm, frozen)
    delta = (egm - native)[valid]
    result = {
        "status": "PASS",
        "execution": log,
        "valid_transformed_cells": int(valid.sum()),
        "outputs": {output.as_posix(): receipt(output)},
        "EGM2008_MINUS_NAVD88": {
            "mean": float(delta.mean()),
            "median": float(np.median(delta)),
            "std": float(delta.std()),
            "min": float(delta.min()),
            "max": float(delta.max()),
            "p01": float(np.quantile(delta, 0.01)),
            "p50": float(np.quantile(delta, 0.5)),
            "p99": float(np.quantile(delta, 0.99)),
        },
        "diagnostics_used_for_selection": False,
    }
    save(result_path, result)
    return result


def ancillary_contract():
    frozen = read(OUT / "m3_g03_block_contract.json")
    import resolve_sr_m3_external_base_source as r3

    index_path = r3.OUT / r3.INDEX
    require(receipt(index_path)["sha256"] == r3.INDEX_SHA, "FABDEM_INDEX_DRIFT")
    area = shape(frozen["sentinel_search_geometry"]).buffer(0.001)
    tiles = [
        f["properties"]
        for f in read(index_path)["features"]
        if shape(f["geometry"]).intersects(area)
    ]
    project = read(OUT / "m3_g03_3dep_project_contract.json")["project"]
    midpoint = date(project["acquisition_midpoint"]).replace(tzinfo=UTC)
    r0path = (
        ROOT
        / "outputs/diagnostics/S02-I16A-M3-R0-retraining-design/run01/m3_data_requirements.json"
    )
    spectral = read(r0path)["input"]["sentinel"]
    r0_start, r0_end = [
        datetime.fromisoformat(x.replace("Z", "+00:00"))
        for x in spectral["interval_utc"].split("/")
    ]
    start, end = (
        max(midpoint - timedelta(days=365), r0_start),
        min(midpoint + timedelta(days=365), r0_end),
    )
    contract = {
        "block_contract": {
            "path": (OUT / "m3_g03_block_contract.json").as_posix(),
            **receipt(OUT / "m3_g03_block_contract.json"),
        },
        "grid_and_selection_unchanged": True,
        "required_fabdem_tiles": tiles,
        "required_fabdem_archive_names": sorted({t["zipfile_name"] for t in tiles}),
        "FABDEM_index": {"path": index_path.as_posix(), **receipt(index_path)},
        "Sentinel_reference_date": midpoint.isoformat(),
        "R17_window": [
            (midpoint - timedelta(days=365)).isoformat(),
            (midpoint + timedelta(days=365)).isoformat(),
        ],
        "R0_contract": {"path": r0path.as_posix(), **receipt(r0path)},
        "R0_interval": spectral["interval_utc"],
        "effective_window": [start.isoformat(), end.isoformat()] if start <= end else None,
        "window_empty": start > end,
        "cloud_max_percent": 30,
        "bands": ["B04", "B03", "B02", "B08"],
        "rank": [
            "minimum_absolute_temporal_offset",
            "lower_cloud_metadata",
            "lexicographic_item_id",
        ],
        "stricter_frozen_R0_window_retained": True,
        "spectral_pixel_reads": 0,
        "scene_shopping": False,
    }
    save(DATA / "receipts/m3_g03_block_ancillary_contract.json", contract)
    return contract


def strict_bilinear(data, native_valid, columns, rows):
    from build_sr_m3_geosampa_continuous_mdt import strict_bilinear as frozen_r4

    return frozen_r4(data, native_valid, columns, rows)


def sample_direct(path, frozen):
    with rasterio.open(path) as src:
        x, y = np.meshgrid(
            frozen["xmin"] + (np.arange(640) + 0.5) * 10,
            frozen["ymax"] - (np.arange(640) + 0.5) * 10,
        )
        operation = pyproj.Transformer.from_crs(
            frozen["crs"], src.crs, always_xy=True, allow_ballpark=False
        )
        sx, sy = operation.transform(x, y)
        c, r = (~src.transform) * (sx, sy)
        c0, r0 = math.floor(c.min() - 0.5), math.floor(r.min() - 0.5)
        c1, r1 = math.floor(c.max() - 0.5) + 2, math.floor(r.max() - 0.5) + 2
        win = Window(c0, r0, c1 - c0, r1 - r0)
        raw = src.read(1, window=win, masked=True, boundless=True)
        values, valid = strict_bilinear(
            raw.data, ~np.ma.getmaskarray(raw) & np.isfinite(raw.data), c - 0.5 - c0, r - 0.5 - r0
        )
        meta = {
            "native_window": [c0, r0, c1, r1],
            "crs": src.crs.to_string(),
            "resolution": list(src.res),
            "nodata": src.nodata,
            "bounds": list(src.bounds),
            "shape": list(src.shape),
            "horizontal_operation": operation.definition,
            "horizontal_operation_accuracy_m": operation.accuracy,
        }
    return values, valid, meta


def fabdem():
    from resolve_sr_m3_external_base_source import official_filename

    frozen = read(OUT / "m3_g03_block_contract.json")
    require((DATA / "target/g03_t10_egm2008.tif").exists(), "VERTICAL_GATE_NOT_PASSED")
    contract = ancillary_contract()
    archive_rows, tiles = [], []
    base_url = "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/"
    for name in contract["required_fabdem_archive_names"]:
        path, row = fetch(base_url + name, "fabdem/archives/" + name)
        require(row["status"] == 200, "FABDEM_PUBLIC_DOWNLOAD_FAILURE")
        archive_rows.append(
            {
                "path": path.as_posix(),
                **row["file"],
                "url": row["url"],
                "mtime": row["last_modified"],
                "release": "FABDEM V1-2",
            }
        )
        with ZipFile(path) as archive:
            for tile in contract["required_fabdem_tiles"]:
                if tile["zipfile_name"] != name:
                    continue
                member_filename = official_filename(tile["tile_name"])
                members = [n for n in archive.namelist() if Path(n).name == member_filename]
                require(len(members) == 1, "FABDEM_MEMBER_IDENTITY_FAILURE")
                destination = DATA / "fabdem/source" / member_filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists():
                    destination.write_bytes(archive.read(members[0]))
                tiles.append(
                    {
                        **tile,
                        "index_filename": tile["file_name"],
                        "member_filename": member_filename,
                        "path": destination.as_posix(),
                        **receipt(destination),
                        "archive": path.as_posix(),
                        "member": members[0],
                    }
                )
    base = np.full((640, 640), np.nan)
    validity = np.zeros((640, 640), bool)
    for tile in tiles:
        values, valid, meta = sample_direct(Path(tile["path"]), frozen)
        require(meta["crs"] == "EPSG:4326", "FABDEM_CRS_DRIFT")
        require(
            meta["nodata"] == -9999
            and np.allclose(meta["resolution"], [1 / 3600, 1 / 3600], rtol=0, atol=1e-14),
            "FABDEM_RESOLUTION_OR_NODATA_DRIFT",
        )
        require(not (valid & validity).any(), "DUPLICATE_FABDEM_VALID_SUPPORT")
        base[valid], validity[valid] = values[valid], True
        tile.update(meta)
    with rasterio.open(DATA / "target/g03_t10_egm2008.tif") as src:
        target_valid = np.isfinite(src.read(1))
    fraction = float(validity[target_valid].mean())
    outputs = {}
    for name, array, units, nodata in (
        ("g03_b10_fabdem_egm2008.tif", base, "metre", np.nan),
        ("g03_b10_validity.tif", validity.astype(np.uint8), "1", None),
    ):
        path = DATA / "fabdem" / name
        write_tif(path, array, frozen, units, nodata)
        outputs[path.as_posix()] = receipt(path)
    result = {
        "release": "FABDEM V1-2",
        "units": "metres",
        "vertical_reference": "EGM2008",
        "decode_scale": 1.0,
        "round_decimals": None,
        "archives": archive_rows,
        "tiles": tiles,
        "strict_valid_fraction_over_target": fraction,
        "outputs": outputs,
        "resampling": "Frozen R4 strict bilinear directly to exact G03 grid",
    }
    save(OUT / "m3_g03_fabdem_manifest.json", result)
    return result


def assemble(target_height, base, base_valid, spectral):
    require(
        spectral.shape == (4, 640, 640) and target_height.shape == (640, 640), "STACK_SHAPE_DRIFT"
    )
    red, green, blue, nir = spectral
    ndvi = (nir - red) / (nir + red + 1e-6)
    stack = np.stack([base, red, green, blue, nir, ndvi, base_valid.astype(float)])
    truth = np.isfinite(target_height) & base_valid
    residual = np.where(truth, target_height - base, np.nan)
    return stack, np.isfinite(target_height), truth, residual


def select_sentinel(items, footprint, reference, window):
    """Metadata-only deterministic ordering; pixel values cannot affect the choice."""
    if window is None:
        return None
    start, end = (datetime.fromisoformat(t) for t in window)
    eligible = []
    for item in items:
        timestamp = datetime.fromisoformat(item["properties"]["datetime"].replace("Z", "+00:00"))
        if (
            start <= timestamp <= end
            and item["properties"].get("eo:cloud_cover", 101) <= 30
            and all(k in item["assets"] for k in ("red", "green", "blue", "nir"))
            and shape(item["geometry"]).covers(footprint)
        ):
            eligible.append(
                (
                    abs((timestamp - reference).total_seconds()),
                    item["properties"]["eo:cloud_cover"],
                    item["id"],
                    item,
                )
            )
    return min(eligible, key=lambda row: row[:3])[3] if eligible else None


def sentinel():
    contract = ancillary_contract()
    # The selected frozen project's effective interval is mathematically empty.
    # An online search cannot yield an admissible item, so no pixels are accessed.
    require(contract["window_empty"], "NEW_SENTINEL_POLICY_REQUIRES_EXPLICIT_REVIEW")
    result = {
        "status": "REJECT_G03_SENTINEL_SUPPORT",
        "binding_reason": "EMPTY_STRICT_TEMPORAL_INTERSECTION",
        "temporal_contract": contract,
        "collection": "sentinel-2-l2a",
        "catalog": "https://earth-search.aws.element84.com/v1",
        "eligible_item_count": 0,
        "selected_item_ids": [],
        "spectral_pixel_reads": 0,
        "catalog_requests": 0,
        "catalog_query_omitted_reason": "The permitted date set is empty.",
        "joint_valid_fraction": None,
        "reflectance_factor_once": 0.0001,
        "scene_shopping": False,
        "fallback_scene_selected": False,
    }
    save(OUT / "m3_g03_sentinel_manifest.json", result)
    return result


def diversity_audit(frozen):
    records, comparisons = [], []
    new_geo = shape(frozen["sentinel_search_geometry"])
    geod = pyproj.Geod(ellps="WGS84")
    for directory, filename, gid in (
        (r16.R14, "m3_g01_group_manifest.json", r16.G01),
        (r16.R15, "m3_g02_group_manifest.json", r16.G02),
    ):
        grid = read(directory / filename)["grid"]
        native = box(grid["xmin"], grid["ymin"], grid["xmax"], grid["ymax"])
        geo = transform(
            pyproj.Transformer.from_crs(grid["crs"], 4326, always_xy=True).transform, native
        )
        require(geo.disjoint(new_geo), "EXISTING_GROUP_GEOGRAPHIC_OVERLAP")
        a, b = geo.centroid, new_geo.centroid
        distance = geod.inv(a.x, a.y, b.x, b.y)[2]
        comparisons.append(
            {
                "pair": [gid, frozen["group_id"]],
                "target_overlap_m2": 0.0,
                "target_cell_overlap_count": 0,
                "centroid_geodesic_distance_m": distance,
                "distance_method": "WGS84 ellipsoidal geodesic between footprint centroids",
            }
        )
        records.append(
            {
                "group_id": gid,
                "country": "Brazil",
                "custodian": "PMSP / GeoSampa",
                "survey": "GeoSampa MDT 2020",
                "year": 2020,
                "sensor": "LiDAR",
                "source_family": "GEOSAMPA_MDT_2020",
                "horizontal_crs": grid["crs"],
                "native_vertical": "Imbituba / authenticated MAPGEO2015 realization",
                "vertical_transform_lineage": "Sealed R14/R15 MAPGEO2015 and EGM2008 operation",
                "target_adapter": "R14 continuous Delaunay TIN; >=95/100 internal nodes",
                "geographic_footprint": mapping(geo),
                "SPLIT": "UNASSIGNED",
                "eligible": True,
            }
        )
    records.append(
        {
            "group_id": frozen["group_id"],
            "country": "United States",
            "custodian": "USGS / 3DEP",
            "survey": frozen["project_id"],
            "year": 2025,
            "sensor": "LiDAR",
            "source_family": "USGS_3DEP_1M",
            "target_source_type": "Official project-based 1m DEM",
            "original_contractor": "Fugro (official mapping report)",
            "horizontal_crs": frozen["crs"],
            "native_vertical": "NAVD88 / GEOID18",
            "vertical_transform_lineage": "NOAA VDatum 4.8 to EGM2008",
            "target_adapter": "Exact finite-area mean, >=95% support",
            "geographic_footprint": mapping(new_geo),
            "SPLIT": "UNASSIGNED",
            "eligible": False,
        }
    )
    return {
        "groups": records,
        "comparisons": comparisons,
        "G03_SOURCE_FAMILY_INDEPENDENT_FROM_G01_G02": True,
        "independence_basis": [
            "custodian",
            "country",
            "project",
            "processing",
            "vertical_lineage",
            "product",
        ],
        "different_sensor_technology_required": False,
    }


def seal_result(status, detail):
    frozen = read(OUT / "m3_g03_block_contract.json")
    project = read(OUT / "m3_g03_3dep_project_contract.json")["project"]
    audit_path = OUT / "m3_g01_g02_g03_source_diversity_audit.json"
    save(audit_path, diversity_audit(frozen))
    for name in ARTIFACTS:
        if not (OUT / name).exists():
            save(
                OUT / name,
                {
                    "status": "NOT_EXECUTED",
                    "binding_gate": status,
                    "reason": detail,
                    "group_materialized": False,
                },
            )
    target_result = read(OUT / "m3_g03_target_manifest.json")
    vertical_result = read(OUT / "m3_g03_vertical_transform_contract.json")
    base = read(OUT / "m3_g03_fabdem_manifest.json")
    ancillary = ancillary_contract()
    decision = {
        "M3_R17_STATUS": status,
        "BASELINE_HEAD": HEAD,
        "R16_RESULT_SHA256": R16_SHA,
        "G01_GROUP_ID": r16.G01,
        "G02_GROUP_ID": r16.G02,
        "G03_GROUP_ID": frozen["group_id"],
        "G01_UNCHANGED": True,
        "G02_UNCHANGED": True,
        "G01_GROUP_ELIGIBLE": True,
        "G02_GROUP_ELIGIBLE": True,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "G03_SPLIT": "UNASSIGNED",
        "G03_TARGET_SOURCE_FAMILY": FAMILY,
        "G03_SOURCE_FAMILY": "USGS_3DEP_1M",
        "G03_TARGET_AUTHORITY": "U.S. Geological Survey / 3DEP",
        "G03_COUNTRY": "United States",
        "G03_PROJECT_ID": project["project"],
        "G03_PROJECT_TITLE": project["project"],
        "G03_ACQUISITION_START": project["acquisition_start"].replace("/", "-"),
        "G03_ACQUISITION_END": project["acquisition_end"].replace("/", "-"),
        "G03_QUALITY_LEVEL": sorted({u["ql"] for u in project["workunits"]}),
        "G03_LICENSE_STATUS": "PUBLIC_DOMAIN",
        "G03_TARGET_SEMANTICS": "LIDAR_DERIVED_TOPOGRAPHIC_BARE_EARTH",
        "G03_HYDRO_FLATTENED": True,
        "G03_HORIZONTAL_CRS": frozen["crs"],
        "G03_VERTICAL_DATUM": "NAVD88",
        "G03_VERTICAL_GEOID_MODEL": "GEOID18",
        "G03_VDATUM_VERSION": "4.8",
        "G03_EGM2008_TRANSFORM_STATUS": vertical_result.get("status"),
        "G03_BLOCK_ID": frozen["block_id"],
        "G03_BLOCK_AREA_KM2": 40.96,
        "G03_TARGET_FILE_COUNT": len(frozen["source_files"]),
        "G03_TARGET_VALID_FRACTION": target_result.get("TARGET_VALID_FRACTION"),
        "G03_FABDEM_TILE_IDS": [t["tile_name"] for t in ancillary["required_fabdem_tiles"]],
        "G03_FABDEM_VALID_FRACTION": base.get("strict_valid_fraction_over_target"),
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
        "binding_detail": detail,
        "secondary_unresolved": [
            "No G03 stack/residual or eligible package materialized after binding failure"
        ],
        "NEXT_STAGE": "S02_I16A_M3_G03_SOURCE_DIVERSE_ROUTE_REASSESSMENT",
    }
    auth = read(OUT / "m3_g01_g02_authentication.json")
    r16.check_receipts(auth["closure"], "R17_FINAL_G01_G02_PRESERVATION")
    proj_database = Path(pyproj.datadir.get_data_dir()) / "proj.db"
    save(
        DATA / "receipts/runtime_versions.json",
        {
            "python": sys.version,
            "numpy": np.__version__,
            "pyproj": pyproj.__version__,
            "PROJ": pyproj.proj_version_str,
            "GDAL": rasterio.__gdal_version__,
            "PROJ_network_enabled": pyproj.network.is_network_enabled(),
            "EPSG_database_version": pyproj.database.get_database_metadata("EPSG.VERSION"),
            "PROJ_database": {"path": proj_database.as_posix(), **receipt(proj_database)},
        },
    )
    inputs = dict(auth["closure"])
    for path in sorted(DATA.rglob("*")):
        if (
            path.is_file()
            and not path.name.endswith(".part")
            and not any(p.endswith(".ranges") for p in path.parts)
        ):
            inputs[path.as_posix()] = receipt(path)
    script = ROOT / "scripts/build_sr_m3_g03_usgs3dep_group.py"
    inputs[script.as_posix()] = receipt(script)
    for path in sorted((OUT / "offline_file_probe").rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    save(
        OUT / "result_manifest.json",
        {
            "schema": "M3_G03_USGS3DEP.v1",
            "decision": decision,
            "inputs": inputs,
            "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
        },
    )
    digest = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: digest})
    print(status, digest, flush=True)


def verify(out=OUT):
    """Offline and read-only: authenticate saved bytes, never run a scientific adapter."""
    manifest = read(out / "result_manifest.json")
    decision = read(out / "decision.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(
        (out / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: digest}),
        "RESULT_SEAL_DRIFT",
    )
    require(set(manifest["artifacts"]) == set(ARTIFACTS), "ARTIFACT_SET_DRIFT")
    r16.check_receipts(
        {(out / name).as_posix(): row for name, row in manifest["artifacts"].items()},
        "R17_ARTIFACT_DRIFT",
    )
    r16.check_receipts(manifest["inputs"], "R17_INPUT_DRIFT")
    auth = read(out / "m3_g01_g02_authentication.json")
    require(
        all(manifest["inputs"].get(p) == row for p, row in auth["closure"].items()),
        "INHERITED_CLOSURE_DROPPED",
    )
    require(
        decision["BASELINE_HEAD"] == HEAD and decision["R16_RESULT_SHA256"] == R16_SHA,
        "BASELINE_DECISION_DRIFT",
    )
    require(
        decision["G03_TARGET_SOURCE_FAMILY"] == FAMILY
        and decision["G03_LICENSE_STATUS"] == "PUBLIC_DOMAIN"
        and decision["G03_COUNTRY"] == "United States",
        "SOURCE_IDENTITY_DRIFT",
    )
    frozen = read(out / "m3_g03_block_contract.json")
    require(
        frozen["shape"] == [640, 640]
        and frozen["area_m2"] == 40960000
        and frozen["project_id"] == decision["G03_PROJECT_ID"],
        "BLOCK_CONTRACT_DRIFT",
    )
    vertical_contract = read(out / "m3_g03_vertical_transform_contract.json")
    if vertical_contract.get("status") == "PASS_REPRODUCIBLE_OFFLINE_VDATUM_PATH":
        require(
            read(out / "m3_g03_vdatum_clock_contract.json")["execution_year"] == 2026
            and read(out / "m3_g03_offline_vdatum_capability.json")["exact_output_identity"],
            "OFFLINE_VDATUM_REPLAY_DRIFT",
        )
    require(
        decision["G01_UNCHANGED"]
        and decision["G02_UNCHANGED"]
        and decision["G01_GROUP_ELIGIBLE"]
        and decision["G02_GROUP_ELIGIBLE"]
        and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
        and not decision["G03_GROUP_ELIGIBLE"]
        and not decision["SPLITS_ASSIGNED"],
        "ELIGIBILITY_DRIFT",
    )
    require(
        all(decision[k] == 0 for k in ZERO_KEYS)
        and not decision["EXTERNAL_CONTACT_ALLOWED"]
        and not decision["PRODUCTION_CHANGE"],
        "ISOLATION_DRIFT",
    )
    require(
        all(decision[f"{g}_SPLIT"] == "UNASSIGNED" for g in ("G01", "G02", "G03")), "SPLIT_DRIFT"
    )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", digest, flush=True)
    return decision


def run_vertical_gate():
    try:
        vertical()
    except RuntimeError as exc:
        if "BLOCKED_G03_EGM2008_TRANSFORM" not in str(exc):
            raise
        seal_result("BLOCKED_G03_EGM2008_TRANSFORM", str(exc))
        return False
    return True


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--select", action="store_true")
    parser.add_argument("--download-vdatum", action="store_true")
    parser.add_argument("--target", action="store_true")
    parser.add_argument("--vertical-probe", action="store_true")
    parser.add_argument("--vertical", action="store_true")
    parser.add_argument("--fabdem", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    require(not (OUT / "decision.json").exists(), "SEALED_RUN_EXISTS_USE_VERIFY")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(r16.git("rev-parse", ref) == HEAD, "WRONG_HEAD_OR_ORIGIN")
    if not (OUT / "m3_g01_g02_authentication.json").exists():
        authenticate()
    if args.prepare:
        prepare()
        return
    if args.select:
        select_project_block()
        return
    if args.download_vdatum:
        require((OUT / "m3_g03_3dep_project_contract.json").exists(), "PROJECT_NOT_FROZEN")
        download_vdatum()
        return
    if args.target:
        target()
        return
    if args.vertical_probe:
        vertical_probe()
        return
    if args.vertical:
        vertical()
        return
    if args.fabdem:
        fabdem()
        return
    if not (DATA / "project_inventory/ranking_pre_geometry.json").exists():
        prepare()
    select_project_block()
    result = target()
    if result["TARGET_VALID_FRACTION"] < 0.95:
        seal_result("REJECT_G03_TARGET_SUPPORT", "Target finite support below 95%")
        return
    download_vdatum()
    if not run_vertical_gate():
        return
    base = (
        fabdem()
        if not (OUT / "m3_g03_fabdem_manifest.json").exists()
        else read(OUT / "m3_g03_fabdem_manifest.json")
    )
    if base["strict_valid_fraction_over_target"] < 0.95:
        seal_result("REJECT_G03_FABDEM_SUPPORT", "Strict FABDEM support over target below 95%")
        return
    result = sentinel()
    seal_result(result["status"], result["binding_reason"])


if __name__ == "__main__":
    main()
