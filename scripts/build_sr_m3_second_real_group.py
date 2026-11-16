"""R15: geometry-frozen G02 acquisition with the immutable R14 scientific adapter."""

from __future__ import annotations

import argparse
import importlib.util
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import numpy as np
import pyproj
import shapely
from shapely.geometry import box, mapping, shape
from shapely.ops import transform

import build_sr_m3_geosampa_continuous_mdt as r14

HEAD = "9d3621ed9d4098d0f9e8fc15b2d5d00dc6b2399b"
ROOT = r14.r13.r12.r11.ROOT
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R15")
OUT = ROOT / "outputs/diagnostics/S02-I16A-M3-R15-second-real-target-group/run01"
RESULT_KEY = "M3_SECOND_REAL_GROUP_RESULT_SHA256"
G01_ID = "M3_G01_GEOSAMPA_MDT2020_E326720_N7390300"
G01_BOUNDS = [326720, 7390300, 333120, 7396700]
MIN_DISTANCE = 2240
read, save, receipt, require, encode = (r14.read, r14.save, r14.receipt, r14.require, r14.encode)
ARTIFACTS = (
    "m3_g01_authentication.json",
    "m3_g02_candidate_inventory.json",
    "m3_g02_block_contract.json",
    "m3_g02_source_manifest.json",
    "m3_g02_target_manifest.json",
    "m3_g02_vertical_transform_contract.json",
    "m3_g02_fabdem_manifest.json",
    "m3_g02_sentinel_manifest.json",
    "m3_g02_group_manifest.json",
    "m3_g01_g02_independence_audit.json",
    "m3_g02_group_statistics.json",
)


def authenticate(initial=False):
    """Hash G01's complete closed provenance graph without consuming its statistics."""
    git = r14.r13.r12.r11.r10.r0.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(git("rev-parse", ref) == HEAD, "BASELINE_DRIFT")
    if initial:
        allowed = {
            "scripts/build_sr_m3_second_real_group.py",
            "docs/V1_1_S02_M3_SECOND_REAL_TARGET_GROUP.md",
            "tests/unit/test_sr_m3_second_real_group.py",
        }
        require(
            all(x[3:] in allowed for x in git("status", "--porcelain").splitlines()),
            "UNRELATED_WORKTREE_CHANGES",
        )
    m = read(r14.OUT / "result_manifest.json")
    d = read(r14.OUT / "decision.json")
    require(
        receipt(r14.OUT / "result_manifest.json")["sha256"] == r14.RESULT_SHA == d[r14.RESULT_KEY],
        "G01_RESULT_DRIFT",
    )
    require(
        d == {**m["decision"], r14.RESULT_KEY: r14.RESULT_SHA}
        and d["M3_R14_STATUS"] == "PASS_FIRST_REAL_GROUP_BUILT"
        and d["GROUP_ID"] == G01_ID
        and d["GROUP_ELIGIBLE"] is True
        and d["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 1,
        "G01_NOT_ELIGIBLE",
    )
    inputs = dict(m["inputs"])
    for name, expected in m["artifacts"].items():
        p = r14.OUT / name
        require(receipt(p) == expected, f"G01_ARTIFACT_DRIFT: {p}")
        inputs[p.as_posix()] = expected
    for p, expected in m["inputs"].items():
        require(receipt(Path(p)) == expected, f"G01_INPUT_DRIFT: {p}")
    for name in ("decision.json", "result_manifest.json"):
        p = r14.OUT / name
        inputs[p.as_posix()] = receipt(p)
    group_path = r14.OUT / "m3_g01_group_manifest.json"
    requirements = r14.r13.r12.r11.r10.r0.OUT / "m3_data_requirements.json"
    r0 = read(requirements)
    # This is an explicit R0 buffer; the R15 fallback 10000 m does not apply.
    leakage = r0["splits"]["leakage_checks"]
    require("2.24 km" in str(leakage), "R0_BUFFER_CONTRACT_DRIFT")
    return {
        "BASELINE_HEAD": HEAD,
        "R14_RESULT_SHA256": r14.RESULT_SHA,
        "G01_GROUP_ID": G01_ID,
        "G01_GROUP_HASH": receipt(group_path)["sha256"],
        "G01_GROUP_ELIGIBLE": True,
        "G01_SPLIT": "UNASSIGNED",
        "authenticated_G01_input_count": len(m["inputs"]),
        "r0_requirements": {"path": requirements.as_posix(), **receipt(requirements)},
        "r0_independence_rules": r0["splits"],
        "MIN_G01_G02_EDGE_DISTANCE_M": MIN_DISTANCE,
        "buffer_waiver": False,
        "G01_unchanged": True,
        "closure": inputs,
    }


def geographic_inputs():
    r11 = r14.r13.r12.r11
    index_path = r11.DATA / "receipts/articulation_2020.geojson"
    require(
        receipt(index_path)["sha256"]
        == "eb9787f29f31a1ac1d66ac9e13afda1aa717150bf75730f9379aeda1dc55d7d1",
        "INDEX_DRIFT",
    )
    features = read(index_path)["features"]
    require(len(features) == 5401, "INDEX_COUNT_DRIFT")
    sheets = {f["properties"]["cd_quadricula"]: shape(f["geometry"]) for f in features}
    articulation = shapely.union_all(list(sheets.values()), grid_size=0.01)
    r7path = r11.r10.r7.OUT / "m3_fabdem_base_expansion_contract.json"
    municipality = shape(read(r7path)["target_family_footprints"]["GEOSAMPA"])
    projected = transform(
        pyproj.Transformer.from_crs(4326, 31983, always_xy=True).transform, municipality
    )
    footprint = articulation.intersection(projected)
    catalog_paths = sorted(
        p
        for p in (r11.DATA / "receipts").glob("sentinel_catalog_page*.json")
        if not p.name.endswith(".receipt.json")
    )
    pages = [read(p) for p in catalog_paths]
    require(pages and not pages[-1]["features"], "CATALOG_NOT_COMPLETE")
    items = [
        i
        for page in pages
        for i in page["features"]
        if i["properties"].get("eo:cloud_cover", 101) <= 30
        and all(k in i["assets"] for k in ("red", "green", "blue", "nir"))
    ]
    items.sort(
        key=lambda i: (i["properties"]["eo:cloud_cover"], i["properties"]["datetime"], i["id"])
    )
    tr = pyproj.Transformer.from_crs(4326, 31983, always_xy=True).transform
    # Densify geographic scene edges before projection for exact geometric tests.
    item_geometries = [
        transform(tr, shapely.segmentize(shape(i["geometry"]), 0.001)) for i in items
    ]
    paths = [index_path, r7path, *catalog_paths]
    return sheets, articulation, footprint, items, item_geometries, paths


def edge_distances(xs, y):
    dx = np.maximum(np.maximum(G01_BOUNDS[0] - (xs + 6400), xs - G01_BOUNDS[2]), 0)
    dy = max(G01_BOUNDS[1] - (y + 6400), y - G01_BOUNDS[3], 0)
    return np.hypot(dx, dy)


def select_block(auth):
    """Enumerate the entire feasible 10 m lattice, with no scientific raster access."""
    destination = OUT / "m3_g02_block_contract.json"
    if destination.exists():
        return read(destination)
    sheets, articulation, footprint, items, item_geoms, paths = geographic_inputs()
    for g in (footprint, *item_geoms):
        shapely.prepare(g)
    w, s, e, n = footprint.bounds
    xs = np.arange(math.ceil(w / 10) * 10, math.floor((e - 6400) / 10) * 10 + 1, 10)
    ys = range(math.ceil(s / 10) * 10, math.floor((n - 6400) / 10) * 10 + 1, 10)
    save(
        DATA / "block_selection/independence_preregistration.json",
        {
            "HEAD": HEAD,
            "R14_result_sha256": r14.RESULT_SHA,
            "minimum_edge_distance_m": MIN_DISTANCE,
            "source": auth["r0_requirements"],
            "rank": [
                "complete_public_delivery",
                "max_edge_distance",
                "max_boundary_clearance",
                "min_LAZ_count",
                "min_new_FABDEM_cost",
                "ascending_x_y",
            ],
            "scientific_values_read": False,
            "known_missing_sheet_ids": [],
            "public_route": "Official MDT_2020/<articulation>.zip anonymous route proven by G01",
            "source_family_and_survey_independent_confirmation": False,
        },
    )
    best_distance, finalists, runs, count = -1.0, [], [], 0
    for number, y in enumerate(ys, 1):
        candidates = shapely.box(xs, y, xs + 6400, y + 6400)
        mask = shapely.covers(footprint, candidates)
        mask &= edge_distances(xs, y) >= MIN_DISTANCE
        covered = np.zeros(len(xs), dtype=bool)
        for scene in item_geoms:
            covered |= shapely.covers(scene, candidates)
        mask &= covered
        valid = np.flatnonzero(mask)
        if len(valid):
            # Lossless run-length encoding enumerates every feasible lattice origin.
            groups = np.split(valid, np.where(np.diff(valid) != 1)[0] + 1)
            runs.append(
                {
                    "y": y,
                    "x_runs_inclusive_step10": [[int(xs[g[0]]), int(xs[g[-1]])] for g in groups],
                }
            )
            count += len(valid)
            distances = edge_distances(xs[valid], y)
            local_max = float(distances.max())
            if local_max > best_distance:
                best_distance, finalists = local_max, []
            if local_max == best_distance:
                finalists.extend((int(xs[v]), y) for v in valid[distances == local_max])
        if number % 500 == 0:
            print(f"Geometry-only lattice rows {number}/{len(ys)}; feasible {count}", flush=True)
    require(count > 0, "REJECT_G02_INDEPENDENCE: no eligible geometry")
    ranked = []
    for x, y in finalists:
        block = box(x, y, x + 6400, y + 6400)
        ids = sorted(k for k, g in sheets.items() if g.intersection(block).area > 0)
        clearance = block.distance(articulation.boundary)
        ranked.append(((-clearance, len(ids), 0, x, y), ids))
    ranked.sort()
    rank, ids = ranked[0]
    x, y = rank[-2:]
    block = box(x, y, x + 6400, y + 6400)
    selected = next(i for i, g in zip(items, item_geoms, strict=True) if g.covers(block))
    to_ll = pyproj.Transformer.from_crs(31983, 4326, always_xy=True)
    ll = transform(to_ll.transform, shapely.segmentize(block, 10))
    lon0, lat0, lon1, lat1 = ll.bounds
    # One source-cell halo conservatively includes every positive-weight stencil.
    tiles = sorted(
        f"S{abs(lat):03d}W{abs(lon):03d}"
        for lat in range(math.floor(lat0 - 1 / 3600), math.floor(lat1 + 1 / 3600) + 1)
        for lon in range(math.floor(lon0 - 1 / 3600), math.floor(lon1 + 1 / 3600) + 1)
    )
    inventory = {
        "HEAD": HEAD,
        "algorithm": "Exhaustive 10m-aligned southwest-origin lattice",
        "product_domain": (
            "Authenticated 5401-sheet union intersected with R7 IBGE municipal footprint"
        ),
        "inputs": {p.as_posix(): receipt(p) for p in paths},
        "candidate_count": count,
        "enumeration": runs,
        "complete_public_delivery_feasible": True,
        "known_missing_sheet_ids": [],
        "scientific_selection_reads": 0,
        "maximum_edge_distance_m": best_distance,
        "distance_tie_finalists": [{"rank": list(r), "sheet_ids": ids} for r, ids in ranked],
        "public_delivery_test": (
            "Proven official MDT2020 anonymous sheet route; actual bytes gated after freeze"
        ),
        "new_FABDEM_archive_bytes": 0,
        "Sentinel_policy": read(r14.r13.r12.r11.r10.r0.OUT / "m3_data_requirements.json")["input"],
    }
    save(OUT / "m3_g02_candidate_inventory.json", inventory)
    r11 = r14.r13.r12.r11
    frozen = {
        "HEAD": HEAD,
        "block_id": f"E{x}_N{y}",
        "group_id": f"M3_G02_GEOSAMPA_MDT2020_E{x}_N{y}",
        "crs": "EPSG:31983",
        "xmin": x,
        "ymin": y,
        "xmax": x + 6400,
        "ymax": y + 6400,
        "area_m2": 40960000,
        "shape": [640, 640],
        "resolution_m": 10,
        "affine": [10, 0, x, 0, -10, y + 6400],
        "SPLIT": "UNASSIGNED",
        "G01_hash": auth["G01_GROUP_HASH"],
        "R14_result_sha256": r14.RESULT_SHA,
        "G01_bounds": G01_BOUNDS,
        "G01_edge_distance_m": best_distance,
        "MIN_G01_G02_EDGE_DISTANCE_M": MIN_DISTANCE,
        "target_articulation_ids": ids,
        "required_LAZ_ids": ids,
        "required_source_files": [
            {"articulation_id": c, "filename": c + ".zip", "url": r11.download_url(c)} for c in ids
        ],
        "required_fabdem_tile_ids": tiles,
        "Sentinel_search_geometry": mapping(ll),
        "Sentinel_selected_item": selected,
        "Sentinel_selection": (
            "Complete R11 catalog; cloud<=30; full coverage; cloud/datetime/id ascending"
        ),
        "selection_algorithm": inventory["algorithm"],
        "candidate_inventory_sha256": receipt(OUT / "m3_g02_candidate_inventory.json")["sha256"],
        "target_elevation_reads_before_freeze": 0,
    }
    save(destination, frozen)
    print(f"FROZEN {frozen['group_id']}; distance {best_distance}; {len(ids)} LAZ", flush=True)
    return frozen


def local_module(path, name):
    """Isolate output globals without modifying any G01 module or artifact."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.DATA = DATA
    return module


def acquire(frozen):
    r12 = local_module(Path(r14.r13.r12.__file__), "r15_source_adapter")
    previous = read(r14.r13.r12.OUT / "m3_g01_geosampa_laz_manifest.json")["sources"]
    existing = {r["articulation_id"]: r for r in previous}
    entries = []
    for f in frozen["required_source_files"]:
        c = f["articulation_id"]
        entries.append(
            {
                "articulation_id": c,
                "filename": f"MDT_{c}_1000.laz",
                "parent_filename": f["filename"],
                "official_url": f["url"].replace("downloadIfr.aspx", "downloadArquivo.aspx"),
            }
        )

    def one(entry):
        c = entry["articulation_id"]
        if c in existing:
            row = existing[c]
            require(
                receipt(Path(row["path"])) == {k: row[k] for k in ("sha256", "bytes", "mtime_ns")},
                "REUSED_SOURCE_DRIFT",
            )
            return row
        return r12.acquire_one(entry, frozen)

    sources = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, row in enumerate(pool.map(one, entries), 1):
            sources.append(row)
            if i % 10 == 0 or i == len(entries):
                print(f"G02 authenticated LAZ {i}/{len(entries)}", flush=True)
    value = {
        "status": "PASS_AUTHENTICATED_OFFICIAL_MDT_LAZ",
        "sources": sources,
        "point_count": sum(r["point_count"] for r in sources),
        "download_bytes": sum(
            receipt(Path(r["parent_archive"]))["bytes"]
            for r in sources
            if r["articulation_id"] not in existing
        ),
    }
    save(OUT / "m3_g02_source_manifest.json", value)
    return sources


def delivery_audit(frozen, sources):
    """Use R14's exact XY footprint/hull definitions with G02's dynamic source set."""
    import laspy
    from scipy.spatial import ConvexHull

    done = DATA / "receipts/g02_source_delivery.json"
    if done.exists():
        return read(done)
    sheets, _, _, _, _, _ = geographic_inputs()
    geometries, vertices, rows = [], [], []
    for i, row in enumerate(sources, 1):
        path = DATA / "receipts/source_audit" / (row["articulation_id"] + ".json")
        if path.exists():
            info = read(path)
        else:
            require(
                receipt(Path(row["path"])) == {k: row[k] for k in ("sha256", "bytes", "mtime_ns")},
                "SOURCE_DRIFT",
            )
            with laspy.open(row["path"]) as reader:
                xy = np.concatenate(
                    [np.column_stack((p.x, p.y)) for p in reader.chunk_iterator(250000)]
                )
            bounds = [
                float(xy[:, 0].min()),
                float(xy[:, 1].min()),
                float(xy[:, 0].max()),
                float(xy[:, 1].max()),
            ]
            require(np.allclose(bounds, row["bounds"], rtol=0, atol=1e-8), "XY_BOUNDS_DRIFT")
            info = {
                "articulation_id": row["articulation_id"],
                "bounds": bounds,
                "point_count": len(xy),
                "source": {"path": row["path"], **receipt(Path(row["path"]))},
                "footprint": mapping(sheets[row["articulation_id"]].intersection(box(*bounds))),
                "hull_vertices": xy[ConvexHull(xy).vertices].tolist(),
            }
            save(path, info)
        rows.append(info)
        geometries.append(shape(info["footprint"]))
        vertices.extend(info["hull_vertices"])
        if i % 20 == 0:
            print(f"G02 delivery XY audit {i}/{len(sources)}", flush=True)
    union = shapely.union_all(geometries, grid_size=0.01)
    xy = np.asarray(vertices)
    hull = shapely.Polygon(xy[ConvexHull(xy).vertices])
    block = box(frozen["xmin"], frozen["ymin"], frozen["xmax"], frozen["ymax"])
    fraction = union.intersection(block).area / block.area
    value = {
        "SOURCE_DELIVERY_COMPLETE": len(rows) == len(frozen["target_articulation_ids"])
        and fraction >= 0.999999,
        "SOURCE_FOOTPRINT_COVERAGE_FRACTION": fraction,
        "missing_source_area_m2": block.difference(union).area,
        "source_footprint_union": mapping(union),
        "global_Delaunay_domain": mapping(hull),
        "block_inside_global_Delaunay_domain": hull.covers(block),
        "files": rows,
        "definition": (
            "R14: union(sheet intersect decoded XY bbox), grid_size=0.01; full-point convex hull"
        ),
    }
    save(done, value)
    return value


def full_point_index(frozen, sources):
    """Partition ALL delivered points; retain R14's exact XY deduplication rule."""
    import laspy

    done = DATA / "receipts/g02_full_point_index.json"
    if done.exists():
        return read(done)
    raw = DATA / "continuous_tin/raw"
    checkpoint = DATA / "receipts/full_partition_complete.json"
    if not checkpoint.exists():
        require(not raw.exists(), "INCOMPLETE_POINT_PARTITION_PRESERVED")
        raw.mkdir(parents=True)
        total = 0
        for i, source in enumerate(sources, 1):
            with laspy.open(source["path"]) as reader:
                for p in reader.chunk_iterator(250000):
                    xyz = np.column_stack((p.x, p.y, p.z))
                    require(np.isfinite(xyz).all(), "NONFINITE_SOURCE_XYZ")
                    cols = np.floor((xyz[:, 0] - frozen["xmin"]) / 320).astype(int)
                    rows = np.floor((xyz[:, 1] - frozen["ymin"]) / 320).astype(int)
                    for row, col in np.unique(np.column_stack((rows, cols)), axis=0):
                        with (raw / f"r{row}_c{col}.bin").open("ab") as stream:
                            xyz[(rows == row) & (cols == col)].astype("<f8").tofile(stream)
                    total += len(xyz)
            if i % 20 == 0:
                print(f"Full G02 point partition {i}/{len(sources)}", flush=True)
        save(checkpoint, {"source_points": total, "clipped_to_block": False})
    unique_dir = DATA / "continuous_tin/unique"
    unique_dir.mkdir(parents=True, exist_ok=True)
    buckets = []
    for path in sorted(raw.glob("*.bin")):
        dest = unique_dir / (path.stem + ".npy")
        audit = DATA / "receipts/unique" / (path.stem + ".json")
        if not audit.exists():
            unique, stats = r14.r13.deduplicate(np.fromfile(path, dtype="<f8").reshape(-1, 3))
            require(not dest.exists(), "INCOMPLETE_UNIQUE_BUCKET_PRESERVED")
            np.save(dest, unique, allow_pickle=False)
            save(audit, {"output": receipt(dest), "deduplication": stats})
        require(receipt(dest) == read(audit)["output"], "UNIQUE_BUCKET_DRIFT")
        row, col = path.stem.split("_")
        buckets.append({"row": int(row[1:]), "col": int(col[1:]), "path": dest.as_posix()})
    value = {
        "buckets": buckets,
        "all_full_source_points": True,
        "source_points": read(checkpoint)["source_points"],
        "deduplication": "R14/R13 exact decoded XY; mean finite Z",
    }
    save(done, value)
    return value


def native_target(frozen, sources, delivery):

    done = OUT / "m3_g02_target_manifest.json"
    if done.exists():
        return read(done)
    adapter = local_module(Path(r14.__file__), "r15_continuous_adapter")
    contract = r14.continuous_contract(frozen)
    contract.update(
        {
            "HEAD": HEAD,
            "R14_result_sha256": r14.RESULT_SHA,
            "workers": 4,
            "prior_valid_delta_diagnostics": False,
            "deduplication": "Exact decoded XY; arithmetic mean finite Z over all full G02 sources",
            "adapter_implementation": {"path": r14.__file__, **receipt(Path(r14.__file__))},
        }
    )
    save(DATA / "receipts/g02_continuous_adapter_contract.json", contract)
    index = full_point_index(frozen, sources)
    target = np.full((640, 640), np.nan)
    support = np.zeros((640, 640), dtype=np.uint8)
    jobs = [(r, c) for r in range(20) for c in range(20)]
    summaries = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, info in enumerate(
            pool.map(lambda j: adapter.continuous_core(j, frozen, delivery, index), jobs), 1
        ):
            summaries.append(info)
            r, c = info["row"], info["col"]
            with np.load(
                DATA / "continuous_tin/cores" / f"r{r:02d}_c{c:02d}.npz", allow_pickle=False
            ) as data:
                target[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = data["target"]
                support[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = data["support_count"]
            if i % 20 == 0:
                print(f"G02 certified continuous TIN {i}/400", flush=True)
    target, support = np.flipud(target).copy(), np.flipud(support).copy()
    outputs = {}
    for name, array, units, nodata in (
        ("g02_t10_native_imbituba.tif", target, "metre", np.nan),
        ("g02_t10_support_count.tif", support, "count", None),
        ("g02_t10_validity.tif", (support >= 95).astype(np.uint8), "1", None),
        ("g02_t10_valid_source_fraction.tif", support.astype(float) / 100, "1", np.nan),
    ):
        path = DATA / "target" / name
        r14.write_derived_tif(path, array, frozen, units, nodata)
        outputs[path.as_posix()] = receipt(path)
    value = {
        "physical_unit": "metres",
        "vertical_reference": "Imbituba/MAPGEO2015",
        "grid": contract["grid"],
        "adapter_contract": {
            "path": (DATA / "receipts/g02_continuous_adapter_contract.json").as_posix(),
            **receipt(DATA / "receipts/g02_continuous_adapter_contract.json"),
        },
        "source_hashes": {s["path"]: s["sha256"] for s in sources},
        "support": {
            "TARGET_VALID_FRACTION": float(np.isfinite(target).mean()),
            "TARGET_VALID_CELL_COUNT": int(np.isfinite(target).sum()),
        },
        "maximum_compute_halo_m": max(s["rounds"][-1]["compute_halo_m"] for s in summaries),
        "outputs": outputs,
    }
    save(done, value)
    # Compatibility inputs for the unmodified R14 vertical function, in R15 only.
    save(DATA / "receipts/m3_g01_t10_continuous_manifest.json", value)
    compatibility = DATA / "continuous_tin/t10_native_imbituba_continuous_tin.tif"
    copy_authenticated(DATA / "target/g02_t10_native_imbituba.tif", compatibility)
    return value


def copy_authenticated(source, destination):
    import shutil

    expected = receipt(source)
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    require(receipt(destination) == expected, "COPY_IDENTITY_FAILURE")


def vertical_target(frozen):
    done = OUT / "m3_g02_vertical_transform_contract.json"
    if done.exists():
        return read(done)
    adapter = local_module(Path(r14.__file__), "r15_vertical_adapter")

    def reuse_models():
        for name, digest in (
            (
                "vertical/mapgeo2015_extracted/app/Grid/MAPGEO2015_SIRGAS2000.txt",
                "31eabc15db52cf8e03fa192f477b74964c5e9e10e515465baf76d37f72898d6d",
            ),
            (
                "vertical/source/setup_mapgeo2015_v1.exe",
                "607f638c52ba6fab2738e11b6c468cde9f7b2b73d28ab2c6104e70d92798b9ee",
            ),
        ):
            source = r14.DATA / name
            require(receipt(source)["sha256"] == digest, "G01_VERTICAL_MODEL_DRIFT")
            copy_authenticated(source, DATA / name)

    adapter.acquire_mapgeo2015_package = reuse_models
    value = adapter.build_vertical(frozen)
    copy_authenticated(DATA / "vertical/t10_egm2008.tif", DATA / "target/g02_t10_egm2008.tif")
    value = {
        **value,
        "R14_result_sha256": r14.RESULT_SHA,
        "model_substitution": False,
        "models_reused_from_G01": True,
        "g02_target": {
            "path": (DATA / "target/g02_t10_egm2008.tif").as_posix(),
            **receipt(DATA / "target/g02_t10_egm2008.tif"),
        },
    }
    save(done, value)
    return value


def load_tif(path):
    import rasterio

    with rasterio.open(path) as src:
        return src.read(1)


def centers(frozen):
    cols, rows = np.meshgrid(np.arange(640) + 0.5, np.arange(640) + 0.5)
    return frozen["xmin"] + cols * 10, frozen["ymax"] - rows * 10


def fabdem_target(frozen):
    import shutil
    from zipfile import ZipFile

    import rasterio

    done = OUT / "m3_g02_fabdem_manifest.json"
    if done.exists():
        return read(done)
    r3 = r14.r13.r12.r11.r10.r3
    manifest = read(r3.OUT / "fabdem_v1_2_tile_manifest.json")
    tiles = []
    datasets = []
    g01 = read(r14.OUT / "m3_g01_fabdem_manifest.json")
    for tile in frozen["required_fabdem_tile_ids"]:
        name = r3.official_filename(tile)
        authenticated = next((t for t in manifest["tiles"] if t["tile_id"] == tile), None)
        archive = manifest["archives"]["S30W050-S20W040_FABDEM_V1-2.zip"]
        parent = Path(archive["source"]["destination"])
        require(receipt(parent) == archive["file"], "FABDEM_ARCHIVE_DRIFT")
        if tile == g01["tile_id"]:
            entry = g01["source_tile"]
            source = Path(entry["path"])
            require(
                receipt(source) == {k: entry[k] for k in ("sha256", "bytes", "mtime_ns")},
                "G01_FABDEM_DRIFT",
            )
        elif authenticated:
            source = Path(authenticated["destination"])
            require(receipt(source) == authenticated["file"], "R3_TILE_DRIFT")
        else:
            source = DATA / "fabdem/source" / name
            if not source.exists():
                source.parent.mkdir(parents=True, exist_ok=True)
                with ZipFile(parent) as z, z.open(name) as src, source.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        src = rasterio.open(source)
        require(
            src.crs.to_epsg() == 4326
            and src.scales == (1.0,)
            and src.offsets == (0.0,)
            and src.nodata == -9999.0
            and np.allclose(src.res, (1 / 3600, 1 / 3600)),
            "FABDEM_METADATA_DRIFT",
        )
        datasets.append(src)
        tiles.append(
            {
                "tile_id": tile,
                "source": {
                    "path": source.as_posix(),
                    **receipt(source),
                    "bounds": list(src.bounds),
                    "crs": src.crs.to_string(),
                    "resolution": list(src.res),
                    "NoData": src.nodata,
                    "units": "metres",
                },
                "parent_archive": {"path": parent.as_posix(), **receipt(parent)},
                "member_path": name,
            }
        )
    try:
        # Copy only native cells required by the stencils. No intermediary resampling.
        xx, yy = centers(frozen)
        lon, lat = pyproj.Transformer.from_crs(
            frozen["crs"], 4326, always_xy=True, allow_ballpark=False
        ).transform(xx, yy)
        transform0 = datasets[0].transform
        cc, rr = (~transform0) * (lon, lat)
        c0, r0 = int(np.floor(cc.min() - 0.5)), int(np.floor(rr.min() - 0.5))
        c1, r1 = int(np.floor(cc.max() - 0.5)) + 2, int(np.floor(rr.max() - 0.5)) + 2
        data = np.full((r1 - r0, c1 - c0), np.nan)
        mask = np.zeros(data.shape, dtype=bool)
        from rasterio.windows import Window

        for src in datasets:
            offset_c, offset_r = (~transform0) * (src.transform.c, src.transform.f)
            require(
                np.allclose([offset_c, offset_r], np.rint([offset_c, offset_r]), atol=1e-6),
                "FABDEM_NATIVE_GRID_ALIGNMENT_FAILURE",
            )
            oc, orow = int(round(offset_c)), int(round(offset_r))
            left, top = max(c0, oc), max(r0, orow)
            right, bottom = min(c1, oc + src.width), min(r1, orow + src.height)
            if right <= left or bottom <= top:
                continue
            window = Window(left - oc, top - orow, right - left, bottom - top)
            values = src.read(1, window=window)
            valid = (src.read_masks(1, window=window) > 0) & (values != -9999) & np.isfinite(values)
            dst = np.s_[top - r0 : bottom - r0, left - c0 : right - c0]
            require(not mask[dst].any(), "OVERLAPPING_FABDEM_NATIVE_TILES")
            data[dst], mask[dst] = values, valid
        base, valid = r14.strict_bilinear(data, mask, cc - 0.5 - c0, rr - 0.5 - r0)
        contributing_windows = []
        for tile, src in zip(tiles, datasets, strict=True):
            tc, tr = (~src.transform) * (lon, lat)
            contributing_windows.append(
                {
                    "tile_id": tile["tile_id"],
                    "pixel_window": [
                        max(0, int(np.floor(tc.min() - 0.5))),
                        max(0, int(np.floor(tr.min() - 0.5))),
                        min(src.width, int(np.floor(tc.max() - 0.5)) + 2),
                        min(src.height, int(np.floor(tr.max() - 0.5)) + 2),
                    ],
                }
            )
    finally:
        for src in datasets:
            src.close()
    target_valid = np.isfinite(load_tif(DATA / "target/g02_t10_egm2008.tif"))
    outputs = {}
    for name, array, units, nodata in (
        ("g02_b10_fabdem_egm2008.tif", base, "metre", np.nan),
        ("g02_b10_validity.tif", valid.astype(np.uint8), "1", None),
    ):
        path = DATA / "fabdem" / name
        r14.write_derived_tif(path, array, frozen, units, nodata)
        outputs[path.as_posix()] = receipt(path)
    value = {
        "release": "FABDEM V1-2",
        "physical_unit": "metres",
        "vertical_reference": "EGM2008",
        "tiles": tiles,
        "decode_scale": 1.0,
        "round_decimals": None,
        "resampling": "R4 direct bilinear; strict positive-weight support",
        "contributing_native_windows": contributing_windows,
        "FABDEM_STRICT_VALID_FRACTION": float(valid[target_valid].mean()),
        "outputs": outputs,
    }
    save(done, value)
    return value


def sentinel_target(frozen):
    import rasterio

    done = OUT / "m3_g02_sentinel_manifest.json"
    if done.exists():
        return read(done)
    item = frozen["Sentinel_selected_item"]
    require(
        item["properties"].get("earthsearch:boa_offset_applied") is True,
        "SENTINEL_HARMONIZATION_METADATA_NOT_CONFIRMED",
    )
    save(DATA / "sentinel/frozen_item.json", item)
    prior = read(r14.OUT / "m3_g01_sentinel_manifest.json")
    xx, yy = centers(frozen)
    arrays, validities, records, outputs = {}, {}, [], {}
    adapter = local_module(Path(r14.__file__), "r15_sentinel_transport")
    for key, band in (("red", "B04"), ("green", "B03"), ("blue", "B02"), ("nir", "B08")):
        asset = item["assets"][key]
        require(asset["raster:bands"][0]["scale"] == 0.0001, "SENTINEL_SCALE_DRIFT")
        existing = next(
            (r for r in prior["sources"] if r["source_identity"] == asset["href"]), None
        )
        if existing:
            entry = existing["source_file"]
            source = Path(entry["path"])
            require(
                receipt(source) == {k: entry[k] for k in ("sha256", "bytes", "mtime_ns")},
                "G01_SENTINEL_DRIFT",
            )
        else:
            source = adapter.public_get(asset["href"], DATA / "sentinel/source" / (band + ".tif"))
        with rasterio.open(source) as src:
            operation = pyproj.Transformer.from_crs(
                frozen["crs"], src.crs, always_xy=True, allow_ballpark=False
            )
            sx, sy = operation.transform(xx, yy)
            cc, rr = (~src.transform) * (sx, sy)
            from rasterio.windows import Window

            c0, r0 = int(np.floor(cc.min() - 0.5)), int(np.floor(rr.min() - 0.5))
            c1, r1 = int(np.floor(cc.max() - 0.5)) + 2, int(np.floor(rr.max() - 0.5)) + 2
            window = Window(c0, r0, c1 - c0, r1 - r0)
            dn = src.read(1, window=window, boundless=True, fill_value=0)
            native_valid = (
                (src.read_masks(1, window=window, boundless=True) > 0) & (dn != 0) & np.isfinite(dn)
            )
            sampled, valid = r14.strict_bilinear(dn, native_valid, cc - 0.5 - c0, rr - 0.5 - r0)
            arrays[key], validities[key] = sampled * 0.0001, valid
            metadata = {
                "crs": src.crs.to_string(),
                "bounds": list(src.bounds),
                "shape": list(src.shape),
                "resolution": list(src.res),
                "dtype": src.dtypes[0],
                "nodata": src.nodata,
                "contributing_native_window": [c0, r0, c1, r1],
                "horizontal_operation": operation.definition,
            }
        output = DATA / "sentinel/aligned" / (band + "_reflectance.tif")
        r14.write_derived_tif(output, arrays[key], frozen, "1")
        outputs[output.as_posix()] = receipt(output)
        records.append(
            {
                "band": band,
                "channel": key,
                "source_identity": asset["href"],
                "source_item_id": item["id"],
                "source_file": {"path": source.as_posix(), **receipt(source), **metadata},
                "STAC_raster_band_metadata": asset["raster:bands"],
                "reflectance_multiplier_once": 0.0001,
                "additional_offset_applied": 0.0,
                "output": {"path": output.as_posix(), **receipt(output)},
            }
        )
        print("G02 Sentinel aligned " + band, flush=True)
    joint = np.logical_and.reduce(list(validities.values()))
    ndvi = (arrays["nir"] - arrays["red"]) / (arrays["nir"] + arrays["red"] + 1e-6)
    ndvi[~(validities["nir"] & validities["red"])] = np.nan
    for name, array, nodata in (
        ("ndvi.tif", ndvi, np.nan),
        ("joint_validity.tif", joint.astype(np.uint8), None),
    ):
        path = DATA / "sentinel/aligned" / name
        r14.write_derived_tif(path, array, frozen, "1", nodata)
        outputs[path.as_posix()] = receipt(path)
    value = {
        "item_id": item["id"],
        "collection": item["collection"],
        "sources": records,
        "selection_rule": frozen["Sentinel_selection"],
        "scene_shopping": False,
        "BOA_offset_applied_by_provider": True,
        "offset_policy": prior["offset_policy"],
        "provider_explanation": prior["provider_explanation"],
        "SENTINEL_4BAND_JOINT_VALID_FRACTION": float(joint.mean()),
        "NDVI_formula": "(nir-red)/(nir+red+1e-6)",
        "clipping": False,
        "resampling": "R14 direct bilinear to exact grid, strict native support",
        "outputs": outputs,
    }
    save(done, value)
    return value


def independence_audit(frozen, sources=None):
    block = box(frozen["xmin"], frozen["ymin"], frozen["xmax"], frozen["ymax"])
    g01 = box(*G01_BOUNDS)
    old_sources = read(r14.r13.r12.OUT / "m3_g01_geosampa_laz_manifest.json")["sources"]
    old_ids = {s["articulation_id"] for s in old_sources}
    new_ids = set(frozen["target_articulation_ids"])
    sheets, _, _, _, _, _ = geographic_inputs()
    source_union = shapely.union_all([sheets[k] for k in new_ids], grid_size=0.01)
    prior_source = shapely.union_all([sheets[k] for k in old_ids], grid_size=0.01)
    # Conservative R0 source-space support envelope includes all 2240m context/phase
    # halos on BOTH groups, in addition to each target's bilinear source-cell halo.
    support_gap = g01.buffer(MIN_DISTANCE + 60).distance(block.buffer(MIN_DISTANCE + 60))
    overlap = g01.intersection(block).area
    value = {
        "G01_bounds": G01_BOUNDS,
        "G02_bounds": [frozen[k] for k in ("xmin", "ymin", "xmax", "ymax")],
        "edge_distance_m": g01.distance(block),
        "minimum_required_m": MIN_DISTANCE,
        "target_overlap_m2": overlap,
        "target_cell_overlap_count": int(overlap / 100),
        "identical_target_patch_membership_count": 0 if overlap == 0 else None,
        "source_file_overlap_ids": sorted(old_ids & new_ids),
        "source_file_overlap_count": len(old_ids & new_ids),
        "source_footprint_overlap_m2": source_union.intersection(prior_source).area,
        "conservative_source_window_envelopes_overlap": support_gap == 0,
        "conservative_source_window_envelopes_distance_m": support_gap,
        "support_envelope_each_group_m": MIN_DISTANCE + 60,
        "FABDEM_tile_overlap_ids": sorted(set(frozen["required_fabdem_tile_ids"]) & {"S024W047"}),
        "Sentinel_item_overlap_ids": [frozen["Sentinel_selected_item"]["id"]]
        if frozen["Sentinel_selected_item"]["id"]
        == read(r14.OUT / "m3_g01_sentinel_manifest.json")["item_id"]
        else [],
        "G01_G02_SAME_TARGET_SOURCE_FAMILY": True,
        "same_survey": True,
        "source_family_independent_confirmation": False,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "SPLITS_ASSIGNED": 0,
        "note": (
            "Shared source tile/item is allowed with disjoint contributing windows; "
            "this pair does not establish source-family-independent CONFIRM"
        ),
    }
    value["PASS"] = (
        overlap == 0
        and g01.distance(block) >= MIN_DISTANCE
        and not old_ids & new_ids
        and value["source_footprint_overlap_m2"] == 0
        and support_gap > 0
    )
    fabdem_path = OUT / "m3_g02_fabdem_manifest.json"
    sentinel_path = OUT / "m3_g02_sentinel_manifest.json"
    if fabdem_path.exists():
        value["G02_FABDEM_contributing_native_windows"] = read(fabdem_path)[
            "contributing_native_windows"
        ]
    if sentinel_path.exists():
        value["G02_Sentinel_contributing_native_windows"] = [
            {"band": r["band"], "window": r["source_file"]["contributing_native_window"]}
            for r in read(sentinel_path)["sources"]
        ]
    return value


def package(frozen):
    import types

    adapter = local_module(Path(r14.__file__), "r15_group_adapter")
    adapter.r13 = types.SimpleNamespace(**{**vars(r14.r13), "GROUP_ID": frozen["group_id"]})
    # Compatibility names exist exclusively in R15; math and array identities are R14.
    for source, dest in (
        ("fabdem/g02_b10_fabdem_egm2008.tif", "fabdem/b10_fabdem_egm2008.tif"),
        ("fabdem/g02_b10_validity.tif", "fabdem/b10_validity.tif"),
    ):
        copy_authenticated(DATA / source, DATA / dest)
    group = adapter.package_group(frozen)
    group_dir = DATA / "group" / frozen["group_id"]
    files = {}
    for name, record in group["files"].items():
        dest = group_dir / name.replace("m3_g01_", "m3_g02_")
        copy_authenticated(Path(record["path"]), dest)
        files[dest.name] = {"path": dest.as_posix(), **receipt(dest)}
    group.update(
        {
            "files": files,
            "GROUP_ID": frozen["group_id"],
            "SPLIT": "UNASSIGNED",
            "R14_result_sha256": r14.RESULT_SHA,
            "R14_adapter_reused": True,
            "G01_G02_SAME_TARGET_SOURCE_FAMILY": True,
        }
    )
    statistics = group.pop("statistics")
    save(OUT / "m3_g02_group_statistics.json", statistics)
    group["provenance_manifests"] = {name: receipt(OUT / name) for name in ARTIFACTS[:8]}
    save(OUT / "m3_g02_group_manifest.json", group)
    save(group_dir / "group_manifest.json", group)
    return group


def build_group(auth, frozen, sources, delivery):
    native = native_target(frozen, sources, delivery)
    if native["support"]["TARGET_VALID_FRACTION"] < 0.95:
        seal_result(auth, frozen, "REJECT_G02_TARGET_SUPPORT", native)
        return
    try:
        vertical_target(frozen)
    except (ValueError, OSError) as exc:
        seal_result(auth, frozen, "BLOCKED_G02_EGM2008_TRANSFORM", {"error": str(exc)})
        return
    base = fabdem_target(frozen)
    if base["FABDEM_STRICT_VALID_FRACTION"] < 0.95:
        seal_result(auth, frozen, "REJECT_G02_FABDEM_SUPPORT", base)
        return
    sentinel = sentinel_target(frozen)
    if sentinel["SENTINEL_4BAND_JOINT_VALID_FRACTION"] < 0.95:
        seal_result(auth, frozen, "REJECT_G02_SENTINEL_SUPPORT", sentinel)
        return
    audit = independence_audit(frozen, sources)
    if not audit["PASS"]:
        seal_result(auth, frozen, "REJECT_G02_INDEPENDENCE", audit)
        return
    package(frozen)
    seal_result(auth, frozen, "PASS_SECOND_REAL_GROUP_BUILT", {"all_mandatory_gates": "PASS"})


def seal_result(auth, frozen, status, detail):
    """Preserve every completed asset and mark unexecuted gates honestly."""
    audit = independence_audit(frozen)
    save(OUT / "m3_g01_g02_independence_audit.json", audit)
    for name in ARTIFACTS:
        path = OUT / name
        if not path.exists():
            save(
                path,
                {
                    "status": "NOT_EXECUTED",
                    "binding_status": status,
                    "reason": (
                        "Stopped at earliest gate; no downstream acquisition or scientific reads"
                    ),
                },
            )
    target = read(OUT / "m3_g02_target_manifest.json")
    fabdem = read(OUT / "m3_g02_fabdem_manifest.json")
    sentinel = read(OUT / "m3_g02_sentinel_manifest.json")
    source = read(OUT / "m3_g02_source_manifest.json")
    tf = target.get("support", {}).get("TARGET_VALID_FRACTION")
    bf = fabdem.get("FABDEM_STRICT_VALID_FRACTION")
    sf = sentinel.get("SENTINEL_4BAND_JOINT_VALID_FRACTION")
    success = status == "PASS_SECOND_REAL_GROUP_BUILT"
    decision = {
        "M3_R15_STATUS": status,
        "binding_detail": detail,
        "BASELINE_HEAD": HEAD,
        "R14_RESULT_SHA256": r14.RESULT_SHA,
        "G01_GROUP_ID": G01_ID,
        "G01_GROUP_HASH": auth["G01_GROUP_HASH"],
        "G01_GROUP_ELIGIBLE": True,
        "G01_UNCHANGED": True,
        "G02_GROUP_ID": frozen["group_id"],
        "G02_BLOCK_ID": frozen["block_id"],
        "G02_BLOCK_CRS": frozen["crs"],
        "G02_BLOCK_AREA_KM2": 40.96,
        "G01_G02_EDGE_DISTANCE_M": audit["edge_distance_m"],
        "G01_G02_TARGET_OVERLAP_M2": audit["target_overlap_m2"],
        "G01_G02_SOURCE_FILE_OVERLAP_COUNT": audit["source_file_overlap_count"],
        "G01_G02_SAME_TARGET_SOURCE_FAMILY": True,
        "G01_G02_SAME_SURVEY": True,
        "G02_TARGET_SOURCE": "GEOSAMPA_MDT_2020",
        "G02_TARGET_FILE_COUNT": len(source.get("sources", [])),
        "G02_TARGET_DOWNLOAD_BYTES": source.get("download_bytes", 0),
        "G02_SOURCE_DELIVERY_GATE": "FAIL" if status == "REJECT_G02_SOURCE_DELIVERY" else "PASS",
        "G02_TARGET_VALID_FRACTION": tf,
        "G02_TARGET_GATE": gate(tf),
        "G02_VERTICAL_REFERENCE": "EGM2008" if bf is not None else "NOT_YET_TRANSFORMED",
        "G02_VERTICAL_TRANSFORM": read(OUT / "m3_g02_vertical_transform_contract.json").get(
            "status"
        ),
        "G02_FABDEM_TILE_IDS": frozen["required_fabdem_tile_ids"],
        "G02_FABDEM_VALID_FRACTION": bf,
        "G02_FABDEM_GATE": gate(bf),
        "G02_SENTINEL_ITEM_IDS": [frozen["Sentinel_selected_item"]["id"]],
        "G02_SENTINEL_VALID_FRACTION": sf,
        "G02_SENTINEL_GATE": gate(sf),
        "G02_GROUP_ELIGIBLE": success,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 2 if success else 1,
        "G01_SPLIT": "UNASSIGNED",
        "G02_SPLIT": "UNASSIGNED",
        "SPLITS_ASSIGNED": 0,
        "REAL_MODEL_FORWARDS": 0,
        "M3_TRAINING_STEPS": 0,
        "OPTIMIZER_STEPS": 0,
        "PEC_REFERENCE_ELEVATION_READS": 0,
        "I15_TARGET_READS": 0,
        "M3_CONFIRM_SCIENTIFIC_READS": 0,
        "EXTERNAL_CONTACT_ALLOWED": False,
        "EMAILS_SENT": 0,
        "MESSAGES_SENT": 0,
        "PROVIDER_CONTACT_ACTIONS": 0,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "S02_I16A_M3_THIRD_SOURCE_DIVERSE_REAL_TARGET_GROUP_ACQUISITION"
        if success
        else "STOP_BINDING_G02_GATE_REQUIRES_EXPLICIT_LATER_STAGE",
    }
    # Reauthenticate the entire immutable G01 closure after all G02 writes.
    for p, expected in auth["closure"].items():
        require(receipt(Path(p)) == expected, f"G01_MUTATION: {p}")
    inputs = dict(auth["closure"])
    for directory in (DATA,):
        for p in sorted(directory.rglob("*")):
            if p.is_file():
                inputs[p.as_posix()] = receipt(p)
    for name in ("scripts/build_sr_m3_second_real_group.py",):
        p = ROOT / name
        inputs[p.as_posix()] = receipt(p)
    manifest = {
        "schema": "M3_SECOND_REAL_GROUP.v1",
        "decision": decision,
        "inputs": inputs,
        "artifacts": {name: receipt(OUT / name) for name in ARTIFACTS},
    }
    save(OUT / "result_manifest.json", manifest)
    result = receipt(OUT / "result_manifest.json")["sha256"]
    save(OUT / "decision.json", {**decision, RESULT_KEY: result})
    print(status, result, flush=True)


def gate(value):
    return "NOT_EXECUTED" if value is None else ("PASS" if value >= 0.95 else "FAIL")


def verify():
    """Offline, read-only receipt and physical identity verification, never rebuild."""
    import rasterio

    manifest = read(OUT / "result_manifest.json")
    decision = read(OUT / "decision.json")
    result = receipt(OUT / "result_manifest.json")["sha256"]
    require(
        (OUT / "decision.json").read_bytes()
        == encode({**manifest["decision"], RESULT_KEY: result}),
        "RESULT_SEAL_DRIFT",
    )
    for name, expected in manifest["artifacts"].items():
        require(receipt(OUT / name) == expected, f"ARTIFACT_DRIFT: {name}")
    for p, expected in manifest["inputs"].items():
        require(receipt(Path(p)) == expected, f"INPUT_DRIFT: {p}")
    sources = read(OUT / "m3_g02_source_manifest.json")
    for row in sources.get("sources", []):
        require(
            receipt(Path(row["path"])) == {k: row[k] for k in ("sha256", "bytes", "mtime_ns")},
            "SCIENTIFIC_SOURCE_RECEIPT_DRIFT",
        )
        require(
            receipt(Path(row["parent_archive"]))["sha256"] == row["parent_archive_sha256"],
            "PARENT_ARCHIVE_RECEIPT_DRIFT",
        )
    frozen = read(OUT / "m3_g02_block_contract.json")
    require(
        frozen["shape"] == [640, 640]
        and frozen["area_m2"] == 40960000
        and frozen["affine"] == [10, 0, frozen["xmin"], 0, -10, frozen["ymax"]],
        "GRID_DRIFT",
    )
    require(read(OUT / "m3_g01_g02_independence_audit.json")["PASS"], "INDEPENDENCE_FAILURE")
    target = read(OUT / "m3_g02_target_manifest.json")
    for p in target.get("outputs", {}):
        with rasterio.open(p) as src:
            require(
                src.shape == (640, 640)
                and src.crs.to_string() == frozen["crs"]
                and list(src.transform)[:6] == frozen["affine"],
                "RASTER_GRID_DRIFT",
            )
    if decision["G02_GROUP_ELIGIBLE"]:
        group = DATA / "group" / frozen["group_id"]
        with np.load(group / "m3_g02_input_7ch.npz", allow_pickle=False) as data:
            stack = data["input"]
            require(list(data["channel_order"]) == r14.r13.r12.r11.CHANNELS, "CHANNEL_ORDER_DRIFT")
            require(str(data["physical_height_unit"]) == "metres", "BASE_UNIT_DRIFT")
        with np.load(group / "m3_g02_target_t10_egm2008.npz", allow_pickle=False) as data:
            t10 = data["target"]
            require(str(data["physical_unit"]) == "metres", "TARGET_UNIT_DRIFT")
        with np.load(group / "m3_g02_target_validity.npz", allow_pickle=False) as data:
            tv = data["validity"].astype(bool)
        with np.load(group / "m3_g02_rtarget.npz", allow_pickle=False) as data:
            residual, truth = data["r_target"], data["validity"].astype(bool)
            require(str(data["physical_unit"]) == "metres", "RESIDUAL_UNIT_DRIFT")
        require(stack.shape == (7, 640, 640) and t10.shape == (640, 640), "ARRAY_SHAPE_DRIFT")
        bv = load_tif(DATA / "fabdem/g02_b10_validity.tif").astype(bool)
        require(
            np.array_equal(stack[6], bv) and set(np.unique(stack[6])) <= {0, 1}, "CHANNEL7_DRIFT"
        )
        require(
            np.array_equal(tv, np.isfinite(t10)) and np.array_equal(truth, tv & bv),
            "TRUTH_MASK_DRIFT",
        )
        require(
            np.array_equal(residual[truth], (t10 - stack[0])[truth])
            and np.isnan(residual[~truth]).all(),
            "RESIDUAL_PHYSICAL_IDENTITY_DRIFT",
        )
        require(
            np.array_equal(
                stack[0], load_tif(DATA / "fabdem/g02_b10_fabdem_egm2008.tif"), equal_nan=True
            ),
            "BASE_PHYSICAL_IDENTITY_DRIFT",
        )
        require(
            np.array_equal(t10, load_tif(DATA / "target/g02_t10_egm2008.tif"), equal_nan=True),
            "TARGET_PHYSICAL_IDENTITY_DRIFT",
        )
        for channel, name in enumerate(
            (
                "B04_reflectance.tif",
                "B03_reflectance.tif",
                "B02_reflectance.tif",
                "B08_reflectance.tif",
                "ndvi.tif",
            ),
            1,
        ):
            require(
                np.array_equal(
                    stack[channel], load_tif(DATA / "sentinel/aligned" / name), equal_nan=True
                ),
                "SPECTRAL_CHANNEL_DRIFT",
            )
        require(
            np.array_equal(
                stack[5], (stack[4] - stack[1]) / (stack[4] + stack[1] + 1e-6), equal_nan=True
            ),
            "NDVI_FORMULA_DRIFT",
        )
    for key in (
        "REAL_MODEL_FORWARDS",
        "M3_TRAINING_STEPS",
        "OPTIMIZER_STEPS",
        "SPLITS_ASSIGNED",
        "PEC_REFERENCE_ELEVATION_READS",
        "I15_TARGET_READS",
        "M3_CONFIRM_SCIENTIFIC_READS",
        "EMAILS_SENT",
        "MESSAGES_SENT",
        "PROVIDER_CONTACT_ACTIONS",
    ):
        require(decision[key] == 0, f"ISOLATION_FAILURE: {key}")
    require(
        decision["G01_GROUP_ELIGIBLE"] and not decision["PRODUCTION_CHANGE"],
        "G01_OR_PRODUCTION_DRIFT",
    )
    print("PASS_OFFLINE_READ_ONLY_VERIFY", result, flush=True)
    return decision


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--select-only", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    auth = authenticate(initial=True)
    save(OUT / "m3_g01_authentication.json", auth)
    frozen = select_block(auth)
    if args.select_only:
        return
    audit = independence_audit(frozen)
    if not audit["PASS"]:
        seal_result(auth, frozen, "REJECT_G02_INDEPENDENCE", audit)
        return
    try:
        sources = acquire(frozen)
    except Exception as exc:
        seal_result(auth, frozen, "REJECT_G02_SOURCE_DELIVERY", {"error": str(exc)})
        return
    delivery = delivery_audit(frozen, sources)
    print(
        "G02 source footprint coverage", delivery["SOURCE_FOOTPRINT_COVERAGE_FRACTION"], flush=True
    )
    if not delivery["SOURCE_DELIVERY_COMPLETE"]:
        seal_result(auth, frozen, "REJECT_G02_SOURCE_DELIVERY", delivery)
        return
    build_group(auth, frozen, sources, delivery)


if __name__ == "__main__":
    main()
