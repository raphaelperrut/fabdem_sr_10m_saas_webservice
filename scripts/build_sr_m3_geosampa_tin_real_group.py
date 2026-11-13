"""R13 deterministic official-terrain TIN remediation on the sealed R11 grid."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import laspy
import numpy as np
import rasterio
from rasterio.transform import Affine
from scipy.spatial import Delaunay

import build_sr_m3_geosampa_laz_real_group as r12

HEAD = "a513a8d9c050aa55cc128156506b6c4644a6e7b6"
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R13")
OUT = (
    r12.r11.ROOT
    / "outputs/diagnostics/S02-I16A-M3-R13-geosampa-tin-rasterization-remediation/run01"
)
RESULT_KEY = "M3_GEOSAMPA_TIN_REAL_GROUP_RESULT_SHA256"
RESULT_SHA = "cd1b4b92e80d9bd12a0d95064aa22d3527d9a8d69e6514f08a4cefb177aa39a8"
MAX_EDGE = 14.142135623730951
CORE = 320
HALO = 30
QHULL = "Qbb Qc Qz Q12"
TOLERANCE = 1e-8
GROUP_ID = r12.GROUP_ID
read, receipt, encode, require, save = r12.read, r12.receipt, r12.encode, r12.require, r12.save


def authenticate(initial=False):
    git = r12.r11.r10.r0.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(git("rev-parse", ref) == HEAD, "WRONG_HEAD_OR_ORIGIN")
    if initial:
        allowed = {
            "docs/V1_1_S02_M3_GEOSAMPA_TIN_RASTERIZATION_REMEDIATION.md",
            "scripts/build_sr_m3_geosampa_tin_real_group.py",
            "tests/unit/test_sr_m3_geosampa_tin_real_group.py",
        }
        require(
            all(
                line.startswith("?? ") and line[3:] in allowed
                for line in git("status", "--porcelain").splitlines()
            ),
            "DIRTY_BASELINE",
        )
    manifest = read(r12.OUT / "result_manifest.json")
    decision = read(r12.OUT / "decision.json")
    require(
        receipt(r12.OUT / "result_manifest.json")["sha256"]
        == decision[r12.RESULT_KEY]
        == r12.RESULT_SHA,
        "R12_RESULT_DRIFT",
    )
    require(
        decision == {**manifest["decision"], r12.RESULT_KEY: r12.RESULT_SHA}
        and decision["M3_R12_STATUS"] == "REJECT_GEOSAMPA_TARGET_COVERAGE",
        "R12_DECISION_DRIFT",
    )
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        path = r12.OUT / name
        require(receipt(path) == expected, f"R12_ARTIFACT_DRIFT: {name}")
        inputs[path.as_posix()] = expected
    for path, expected in manifest["inputs"].items():
        require(receipt(Path(path)) == expected, f"R12_INPUT_DRIFT: {path}")
    for name in ("decision.json", "result_manifest.json"):
        inputs[(r12.OUT / name).as_posix()] = receipt(r12.OUT / name)
    frozen = read(r12.r11.OUT / "m3_g01_geosampa_block_contract.json")
    require(
        frozen["block_id"] == "E326720_N7390300"
        and frozen["affine"] == [10, 0, 326720, 0, -10, 7396700]
        and frozen["shape"] == [640, 640],
        "FROZEN_GRID_DRIFT",
    )
    sources = read(r12.OUT / "m3_g01_geosampa_laz_manifest.json")["sources"]
    require(
        len(sources) == 170
        and [s["articulation_id"] for s in sources] == sorted(frozen["target_articulation_ids"]),
        "SOURCE_SET_DRIFT",
    )
    for row in sources:
        require(
            row["terrain_semantics"]["PASS"]
            and row["terrain_semantics"]["method"] == "A_OFFICIAL_TERRAIN_REDUCED_MDT_PRODUCT",
            "REJECT_GEOSAMPA_LAZ_TARGET_SEMANTICS",
        )
        require(
            receipt(Path(row["path"])) == {k: row[k] for k in ("sha256", "bytes", "mtime_ns")},
            "LAZ_SOURCE_DRIFT",
        )
    return inputs, frozen, sources


def adapter_contract(frozen):
    return {
        "schema": "official_mdt_exact_xy_delaunay_linear_quadrature.v1",
        "HEAD": HEAD,
        "R12_result_sha256": r12.RESULT_SHA,
        "R11_grid_sha256": receipt(r12.r11.OUT / "m3_g01_geosampa_block_contract.json")["sha256"],
        "block_id": frozen["block_id"],
        "grid": {
            k: frozen[k]
            for k in ("crs", "affine", "shape", "xmin", "ymin", "xmax", "ymax", "area_m2")
        },
        "terrain_point_selector": (
            "R12 option A official terrain-reduced MDT; all supplied points; "
            "no class/return/Z-statistics filter"
        ),
        "deduplication": (
            "Identical decoded float64 XY; arithmetic mean of finite Z in source/native order; "
            "lexicographic unique XY before Delaunay"
        ),
        "algorithm": "2D Delaunay; linear barycentric terrain interpolation",
        "qhull_options": QHULL,
        "MAX_TIN_EDGE_M": MAX_EDGE,
        "edge_rule": (
            "maximum of all three triangle edge lengths <= MAX_TIN_EDGE_M; all finite vertex Z"
        ),
        "lattice": (
            "1m centers at each target pixel xmin+0.5..9.5 and ymin+0.5..9.5; "
            "100 evaluations per 10m cell"
        ),
        "local_validity": (
            "at least 95 of 100 valid TIN evaluations; mean of valid evaluations only"
        ),
        "group_required_valid_fraction": 0.95,
        "core_chunk_m": CORE,
        "halo_m": HALO,
        "chunk_order": "south to north; west to east",
        "write_policy": "core only; no blending, feathering or overlap averaging",
        "numerics": (
            "float64 coordinates, sums and interpolation; local XY translation; "
            "find_simplex tolerance 1e-12"
        ),
        "synthetic_single_vs_tiled_atol_m": TOLERANCE,
        "workers": 4,
        "source_reads": (
            "170 frozen LAZ only; existing source points within block+30m support; "
            "no extra source files"
        ),
        "classification": False,
        "Z_cleaning": False,
        "gap_fill": False,
        "extrapolation": False,
        "FABDEM_assistance": False,
        "target_centering": False,
        "fitted_vertical_offset": False,
        "triangle_diagnostics": (
            "counts and maximum-edge percentiles for triangles with centroid owned by chunk core; "
            "all local construction counts separately"
        ),
        "software": {
            m: importlib.metadata.version(m)
            for m in ("laspy", "lazrs", "numpy", "scipy", "rasterio", "pyproj")
        },
    }


def deduplicate(points):
    require(np.isfinite(points).all(), "NONFINITE_OR_STRUCTURALLY_INVALID_POINT")
    xy, inverse, counts = np.unique(points[:, :2], axis=0, return_inverse=True, return_counts=True)
    zsum = np.bincount(inverse, weights=points[:, 2], minlength=len(xy))
    unique = np.column_stack((xy, zsum / counts))
    zmin = np.full(len(xy), np.inf)
    zmax = np.full(len(xy), -np.inf)
    np.minimum.at(zmin, inverse, points[:, 2])
    np.maximum.at(zmax, inverse, points[:, 2])
    duplicates = counts > 1
    spread = zmax[duplicates] - zmin[duplicates]
    return unique, {
        "point_count": len(points),
        "unique_XY_count": len(unique),
        "duplicate_XY_point_excess": int(len(points) - len(unique)),
        "duplicate_XY_location_count": int(duplicates.sum()),
        "maximum_duplicate_multiplicity": int(counts.max(initial=0)),
        "maximum_duplicate_Z_spread_m": float(spread.max(initial=0)),
        "duplicate_Z_spread_percentiles_m": np.percentile(spread, [50, 90, 95, 99]).tolist()
        if len(spread)
        else None,
    }


def partition_sources(sources, frozen):
    checkpoint = DATA / "receipts/point_partition.json"
    if checkpoint.exists():
        return read(checkpoint)
    raw = DATA / "tin/raw_buckets"
    require(not raw.exists(), "INCOMPLETE_PARTITION_PRESERVED")
    raw.mkdir(parents=True)
    west, south = frozen["xmin"], frozen["ymin"]
    count = 0
    for number, row in enumerate(sources, 1):
        with laspy.open(row["path"]) as src:
            for cloud in src.chunk_iterator(250000):
                points = np.column_stack((cloud.x, cloud.y, cloud.z))
                require(np.isfinite(points).all(), "NONFINITE_OR_STRUCTURALLY_INVALID_POINT")
                x, y = points[:, 0], points[:, 1]
                keep = (
                    (x >= west - HALO)
                    & (x < west + 6400 + HALO)
                    & (y >= south - HALO)
                    & (y < south + 6400 + HALO)
                )
                points = points[keep]
                cols = np.floor((points[:, 0] - west) / CORE).astype(int)
                rows = np.floor((points[:, 1] - south) / CORE).astype(int)
                keys = (rows + 1) * 22 + (cols + 1)
                for key in np.unique(keys):
                    with (raw / f"bucket_{key:04d}.bin").open("ab") as stream:
                        points[keys == key].astype("<f8").tofile(stream)
                count += len(points)
        if number % 20 == 0 or number == len(sources):
            print(f"Partitioned read-only LAZ {number}/170", flush=True)
    value = {
        "point_count_block_plus_halo": count,
        "buckets": {p.name: receipt(p) for p in sorted(raw.iterdir())},
    }
    save(checkpoint, value)
    return value


def deduplicate_buckets():
    checkpoint = DATA / "receipts/point_deduplication.json"
    if checkpoint.exists():
        return read(checkpoint)
    dest = DATA / "tin/unique_buckets"
    dest.mkdir(parents=True, exist_ok=True)
    summaries = []
    for path in sorted((DATA / "tin/raw_buckets").glob("*.bin")):
        done = DATA / "receipts/buckets" / (path.stem + ".json")
        output = dest / (path.stem + ".npy")
        if done.exists():
            summary = read(done)
            require(receipt(output) == summary["output"], "UNIQUE_BUCKET_DRIFT")
        else:
            unique, summary = deduplicate(np.fromfile(path, dtype="<f8").reshape(-1, 3))
            require(not output.exists(), "UNIQUE_BUCKET_INCOMPLETE")
            np.save(output, unique, allow_pickle=False)
            summary.update(
                {"bucket": path.stem, "source": receipt(path), "output": receipt(output)}
            )
            save(done, summary)
        summaries.append(summary)
    total = {
        key: sum(s[key] for s in summaries)
        for key in (
            "point_count",
            "unique_XY_count",
            "duplicate_XY_point_excess",
            "duplicate_XY_location_count",
        )
    }
    total.update(
        {
            "maximum_duplicate_multiplicity": max(
                s["maximum_duplicate_multiplicity"] for s in summaries
            ),
            "maximum_duplicate_Z_spread_m": max(
                s["maximum_duplicate_Z_spread_m"] for s in summaries
            ),
            "buckets": summaries,
        }
    )
    save(checkpoint, total)
    print(json.dumps({k: v for k, v in total.items() if k != "buckets"}), flush=True)
    return total


def tin_evaluate(points, nodes, bounds=None):
    """Single fixed TIN; no alternative method, edge threshold or Z-based cleaning."""
    if len(points) < 3:
        return (
            np.full(len(nodes), np.nan),
            {
                "triangle_count": 0,
                "valid_triangle_count": 0,
                "invalid_long_edge_triangle_count": 0,
                "all_local_triangle_count": 0,
            },
            np.array([], dtype=np.float64),
        )
    origin = points[:, :2].min(axis=0)
    xy = points[:, :2] - origin
    tri = Delaunay(xy, qhull_options=QHULL)
    vertices = points[tri.simplices]
    max_edge = np.maximum.reduce(
        [
            np.linalg.norm(vertices[:, a, :2] - vertices[:, b, :2], axis=1)
            for a, b in ((0, 1), (1, 2), (2, 0))
        ]
    )
    valid_tri = (max_edge <= MAX_EDGE) & np.isfinite(vertices[:, :, 2]).all(axis=1)
    simplex = tri.find_simplex(nodes - origin, tol=1e-12)
    inside = simplex >= 0
    usable = inside.copy()
    usable[inside] &= valid_tri[simplex[inside]]
    result = np.full(len(nodes), np.nan)
    selected = simplex[usable]
    b = np.einsum(
        "nij,nj->ni",
        tri.transform[selected, :2],
        nodes[usable] - origin - tri.transform[selected, 2],
    )
    weights = np.column_stack((b, 1 - b.sum(axis=1)))
    result[usable] = (weights * points[tri.simplices[selected], 2]).sum(axis=1)
    owned = np.ones(len(vertices), dtype=bool)
    if bounds is not None:
        centers = vertices[:, :, :2].mean(axis=1)
        w, s, e, n = bounds
        owned = (
            (centers[:, 0] >= w) & (centers[:, 0] < e) & (centers[:, 1] >= s) & (centers[:, 1] < n)
        )
    stats = {
        "triangle_count": int(owned.sum()),
        "valid_triangle_count": int((owned & valid_tri).sum()),
        "invalid_long_edge_triangle_count": int((owned & (max_edge > MAX_EDGE)).sum()),
        "all_local_triangle_count": len(vertices),
        "qhull_coplanar_omitted_points": len(tri.coplanar),
    }
    return result, stats, np.sort(max_edge[owned])


def node_mean_to_target(values, side):
    grid = values.reshape(side, side)
    good = np.isfinite(grid)
    n10 = side // 10
    count = good.reshape(n10, 10, n10, 10).sum(axis=(1, 3))
    sums = np.where(good, grid, 0).reshape(n10, 10, n10, 10).sum(axis=(1, 3))
    mean = np.full((n10, n10), np.nan)
    valid = count >= 95
    np.divide(sums, count, out=mean, where=valid)
    return mean, count


def process_core(job, frozen):
    row, col = job
    done = DATA / "receipts/cores" / f"r{row:02d}_c{col:02d}.json"
    output = DATA / "tin/cores" / f"r{row:02d}_c{col:02d}.npz"
    edges_path = DATA / "tin/edges" / f"r{row:02d}_c{col:02d}.npy"
    if done.exists():
        value = read(done)
        require(
            receipt(output) == value["output"] and receipt(edges_path) == value["edges"],
            "CORE_REUSE_DRIFT",
        )
        return value
    w, s = frozen["xmin"] + col * CORE, frozen["ymin"] + row * CORE
    points = []
    for by in range(row - 1, row + 2):
        for bx in range(col - 1, col + 2):
            key = (by + 1) * 22 + bx + 1
            path = DATA / "tin/unique_buckets" / f"bucket_{key:04d}.npy"
            if path.exists():
                bucket = np.load(path, mmap_mode="r", allow_pickle=False)
                keep = (
                    (bucket[:, 0] >= w - HALO)
                    & (bucket[:, 0] < w + CORE + HALO)
                    & (bucket[:, 1] >= s - HALO)
                    & (bucket[:, 1] < s + CORE + HALO)
                )
                points.append(bucket[keep])
    xyz = np.concatenate(points) if points else np.empty((0, 3), dtype=np.float64)
    xyz = xyz[np.lexsort((xyz[:, 1], xyz[:, 0]))]
    xs, ys = np.meshgrid(w + np.arange(CORE) + 0.5, s + np.arange(CORE) + 0.5)
    nodes = np.column_stack((xs.ravel(), ys.ravel()))
    values, stats, edges = tin_evaluate(xyz, nodes, (w, s, w + CORE, s + CORE))
    mean, count = node_mean_to_target(values, CORE)
    output.parent.mkdir(parents=True, exist_ok=True)
    edges_path.parent.mkdir(parents=True, exist_ok=True)
    require(not output.exists() and not edges_path.exists(), "INCOMPLETE_CORE_PRESERVED")
    np.savez_compressed(output, target=mean, support_count=count.astype(np.uint8))
    np.save(edges_path, edges, allow_pickle=False)
    summary = {
        "row": row,
        "col": col,
        "point_count_with_halo": len(xyz),
        **stats,
        "valid_1m_nodes": int(np.isfinite(values).sum()),
        "valid_T10_cells": int((count >= 95).sum()),
        "output": receipt(output),
        "edges": receipt(edges_path),
    }
    save(done, summary)
    return summary


def exact_edge_quantiles(paths):
    arrays = [np.load(p, mmap_mode="r", allow_pickle=False) for p in paths]
    arrays = [a for a in arrays if len(a)]
    total = sum(len(a) for a in arrays)

    def kth(k):
        low = np.nextafter(min(float(a[0]) for a in arrays), -np.inf)
        high = max(float(a[-1]) for a in arrays)
        for _ in range(80):
            mid = (low + high) / 2
            if mid in (low, high):
                break
            count = sum(int(np.searchsorted(a, mid, side="right")) for a in arrays)
            if count < k:
                low = mid
            else:
                high = mid
        return min(
            float(a[i])
            for a in arrays
            if (i := int(np.searchsorted(a, low, side="right"))) < len(a)
        )

    result = {}
    for p in (50, 90, 95, 99):
        rank = (total - 1) * p / 100
        lo, hi = math.floor(rank), math.ceil(rank)
        a, b = kth(lo + 1), kth(hi + 1)
        result[f"p{p}"] = a + (rank - lo) * (b - a)
    return result


def write_tif(path, array, frozen, units="metre", nodata=None):
    require(not path.exists(), "IMMUTABLE_DERIVED_EXISTS")
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=640,
        height=640,
        count=1,
        dtype=array.dtype,
        crs=frozen["crs"],
        transform=Affine(*frozen["affine"]),
        nodata=nodata,
        tiled=True,
        compress="deflate",
    ) as dst:
        dst.write(array, 1)
        dst.set_band_unit(1, units)
        dst.update_tags(
            block_id=frozen["block_id"],
            adapter_contract_sha256=receipt(DATA / "receipts/m3_g01_tin_adapter_contract.json")[
                "sha256"
            ],
        )


def build_tin(frozen, sources):
    complete = DATA / "receipts/m3_g01_t10_tin_manifest.json"
    if complete.exists():
        value = read(complete)
        for p, expected in value["outputs"].items():
            require(receipt(Path(p)) == expected, "TIN_TARGET_REUSE_DRIFT")
        return value
    partition_sources(sources, frozen)
    duplicate = deduplicate_buckets()
    jobs = [(r, c) for r in range(20) for c in range(20)]
    summaries = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for number, summary in enumerate(pool.map(lambda j: process_core(j, frozen), jobs), 1):
            summaries.append(summary)
            if number % 10 == 0:
                print(f"TIN cores complete {number}/400", flush=True)
    target = np.full((640, 640), np.nan)
    support = np.zeros((640, 640), dtype=np.uint8)
    for s in summaries:
        r, c = s["row"], s["col"]
        with np.load(DATA / "tin/cores" / f"r{r:02d}_c{c:02d}.npz", allow_pickle=False) as value:
            target[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = value["target"]
            support[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = value["support_count"]
    target, support = np.flipud(target).copy(), np.flipud(support).copy()
    valid = support >= 95
    diagnostics = {k: v for k, v in duplicate.items() if k != "buckets"}
    diagnostics.update(
        {
            k: sum(s[k] for s in summaries)
            for k in (
                "triangle_count",
                "valid_triangle_count",
                "invalid_long_edge_triangle_count",
                "all_local_triangle_count",
                "qhull_coplanar_omitted_points",
            )
        }
    )
    diagnostics.update(
        {
            "triangle_max_edge_m_percentiles": exact_edge_quantiles(
                sorted((DATA / "tin/edges").glob("*.npy"))
            ),
            "triangle_ownership": "centroid inside chunk core",
            "1m_lattice_valid_fraction": float(support.astype(np.uint64).sum() / 40960000),
            "TARGET_VALID_CELL_COUNT": int(valid.sum()),
            "TARGET_TOTAL_CELL_COUNT": 409600,
            "TARGET_VALID_FRACTION": float(valid.mean()),
            "core_count": 400,
        }
    )
    save(DATA / "receipts/m3_g01_tin_geometry_diagnostics.json", diagnostics)
    for name, array, units, nodata in (
        ("t10_native_imbituba_tin.tif", target, "metre", np.nan),
        ("t10_tin_validity.tif", valid.astype(np.uint8), "1", None),
        ("t10_tin_support_count.tif", support, "count", None),
    ):
        write_tif(DATA / "target" / name, array, frozen, units, nodata)
    value = {
        "native_physical_units": "metres",
        "vertical_reference": "Imbituba/MAPGEO2015",
        "grid": {
            k: frozen[k]
            for k in ("crs", "affine", "shape", "xmin", "ymin", "xmax", "ymax", "area_m2")
        },
        "all_170_source_LAZ_hashes": {s["path"]: s["sha256"] for s in sources},
        "adapter_contract_sha256": receipt(DATA / "receipts/m3_g01_tin_adapter_contract.json")[
            "sha256"
        ],
        "adapter_contract": read(DATA / "receipts/m3_g01_tin_adapter_contract.json"),
        "diagnostics": diagnostics,
        "outputs": {p.as_posix(): receipt(p) for p in sorted((DATA / "target").glob("*.tif"))},
    }
    save(complete, value)
    print(json.dumps(diagnostics), flush=True)
    return value


def seal_tin_rejection(inputs, frozen, sources, native):
    """Seal the first actual failed gate; never execute a later scientific stage."""
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    diagnostics = native["diagnostics"]
    require(diagnostics["TARGET_VALID_FRACTION"] < 0.95, "TIN_SUPPORT_PASSED_CONTINUE_VERTICAL")
    pending = {"status": "NOT_EXECUTED_EARLIER_TIN_SUPPORT_FAILURE", "assets": []}
    group = {
        **pending,
        "GROUP_ID": GROUP_ID,
        "GROUP_ELIGIBLE": False,
        "grid": native["grid"],
        "R12_result_sha256": r12.RESULT_SHA,
        "TIN_adapter_contract_sha256": native["adapter_contract_sha256"],
        "all_170_source_LAZ_hashes": native["all_170_source_LAZ_hashes"],
        "preserved_native_and_support_outputs": native["outputs"],
        "channel_order": r12.r11.CHANNELS,
        "channel7_rule": "1=B10 valid; 0=B10 invalid; independent of T10 and Sentinel validity",
        "R_target_rule": "T10_EGM2008 - B10_FABDEM on mutually valid cells; metres",
        "arrays_materialized": False,
        "split_assignment": None,
        "target_centering": False,
        "target_scale_fit": False,
        "fitted_vertical_offset": False,
        "gates": {
            "G1_source_provenance": "PASS",
            "G2_terrain_semantics": "PASS",
            "G3_frozen_block_grid": "PASS",
            "G4_TIN_target_validity": "FAIL",
            **dict.fromkeys(
                (
                    "G5_vertical_transform",
                    "G6_FABDEM_provenance",
                    "G7_FABDEM_strict_support",
                    "G8_Sentinel_joint_validity",
                ),
                "NOT_EXECUTED",
            ),
            "G9_completed_assets_authenticated": "PASS",
        },
    }
    artifacts = {
        "m3_g01_r12_input_authentication.json": read(
            DATA / "receipts/m3_g01_r12_input_authentication.json"
        ),
        "m3_g01_tin_adapter_contract.json": read(
            DATA / "receipts/m3_g01_tin_adapter_contract.json"
        ),
        "m3_g01_tin_geometry_diagnostics.json": diagnostics,
        "m3_g01_t10_tin_manifest.json": native,
        "m3_g01_vertical_transform_contract.json": {
            **pending,
            "executed": False,
            "native_lineage": (
                "SIRGAS2000 coordinates / Imbituba physical heights / "
                "MAPGEO2015 source reduction / metres"
            ),
            "required_future_formula": (
                "h_SIRGAS2000=H_IMBITUBA+N_MAPGEO2015; H_EGM2008=h_target-N_EGM2008"
            ),
            "MAPGEO2015_acquired": False,
            "EGM2008_redownloaded": False,
            "approved_operation": None,
            "empirical_datum_correction": False,
        },
        "m3_g01_fabdem_manifest.json": {
            **pending,
            "required_tile_ids": frozen["required_fabdem_tile_ids"],
            "required_release": "FABDEM V1-2",
            "required_units": "metres",
            "required_vertical": "EGM2008",
            "required_resampling": "R4 direct bilinear, strict positive-weight source support",
            "B10_materialized": False,
            "strict_valid_fraction": None,
        },
        "m3_g01_sentinel_manifest.json": {
            **pending,
            "frozen_item_id": frozen["sentinel_item_id"],
            "frozen_rule": frozen["sentinel_rule"],
            "pixels_acquired": False,
            "joint_valid_fraction": None,
        },
        "m3_g01_group_manifest.json": group,
        "m3_g01_group_statistics.json": {
            "TIN_TARGET_VALID_CELL_COUNT": diagnostics["TARGET_VALID_CELL_COUNT"],
            "TARGET_TOTAL_CELL_COUNT": 409600,
            "TIN_TARGET_VALID_FRACTION": diagnostics["TARGET_VALID_FRACTION"],
            "TIN_1m_lattice_valid_fraction": diagnostics["1m_lattice_valid_fraction"],
            "T10_EGM2008": None,
            "B10": None,
            "R_target": None,
            "statistics_do_not_select_block_or_adapter": True,
        },
    }
    reason = (
        f"Fixed Delaunay TIN + max edge {MAX_EDGE}m + >=95/100 1m-center evaluations "
        f"produced {diagnostics['TARGET_VALID_CELL_COUNT']}/409600 valid T10 cells "
        f"({diagnostics['TARGET_VALID_FRACTION']:.12%}), below the unchanged >=95% gate. "
        "No alternate interpolation, threshold tuning, block change or downstream acquisition."
    )
    decision = {
        "M3_R13_STATUS": "REJECT_GEOSAMPA_TIN_SUPPORT",
        "reason": reason,
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN": HEAD,
        "BASELINE_WORKTREE_CLEAN_OBSERVED": True,
        "R12_RESULT_SHA256": r12.RESULT_SHA,
        "R12_HISTORICAL_STATUS": "REJECT_GEOSAMPA_TARGET_COVERAGE",
        "R12_RAW_OCCUPANCY_VALID_FRACTION": 0.19271728515625,
        "R12_INTERPRETATION": (
            "Raw 1m occupancy adapter failure, not geographic terrain-surface coverage"
        ),
        "PRIMARY_BLOCK_ID": frozen["block_id"],
        "GROUP_ID": GROUP_ID,
        "GROUP_ELIGIBLE": False,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 0,
        "TARGET_VALID_CELL_COUNT": diagnostics["TARGET_VALID_CELL_COUNT"],
        "TARGET_TOTAL_CELL_COUNT": 409600,
        "TARGET_VALID_FRACTION": diagnostics["TARGET_VALID_FRACTION"],
        "T10_NATIVE_TIN_MATERIALIZED": True,
        "T10_EGM2008_MATERIALIZED": False,
        "B10_MATERIALIZED": False,
        "FINAL_STACK_MATERIALIZED": False,
        "AUTHENTICATED_LAZ_COUNT": len(sources),
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "GEOBASES_DEFERRED": True,
        "NEXT_STAGE": "S02_I16A_M3_TARGET_SOURCE_STRATEGY_REASSESSMENT",
        **dict.fromkeys(
            (
                "TARGET_SOURCE_REDOWNLOADS",
                "NEW_BLOCK_SELECTIONS",
                "CUSTOM_GROUND_CLASSIFICATION_RUNS",
                "ADDITIONAL_INTERPOLATION_ADAPTERS",
                "REAL_MODEL_FORWARDS",
                "M3_TRAINING_STEPS",
                "OPTIMIZER_STEPS",
                "PEC_REFERENCE_ELEVATION_READS",
                "I15_TARGET_READS",
                "M3_CONFIRM_SCIENTIFIC_READS",
                "EMAILS_SENT",
                "MESSAGES_SENT",
                "PROVIDER_CONTACT_ACTIONS",
                "FABDEM_DOWNLOADS",
                "SENTINEL_PIXEL_DOWNLOADS",
            ),
            0,
        ),
    }
    # Preserve and authenticate all completed R13 work, including resumable TIN cores.
    for path in sorted(DATA.rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    OUT.mkdir(parents=True)
    for name, value in artifacts.items():
        save(OUT / name, value)
    manifest = {
        "schema": "m3_geosampa_tin_real_group_remediation.v1",
        "decision": decision,
        "artifacts": {n: receipt(OUT / n) for n in artifacts},
        "inputs": inputs,
    }
    save(OUT / "result_manifest.json", manifest)
    save(
        OUT / "decision.json",
        {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
    )
    package = DATA / "group" / GROUP_ID
    save(package / "m3_g01_group_manifest.json", group)
    save(package / "decision.json", read(OUT / "decision.json"))
    return read(OUT / "decision.json")


def verify(out=OUT):
    """Strictly offline/read-only: bytes, lineage, grid and array identities only."""
    _, frozen, sources = authenticate()
    manifest = read(out / "result_manifest.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(RESULT_SHA is not None and digest == RESULT_SHA, "RESULT_MANIFEST_DRIFT")
    decision = read(out / "decision.json")
    require((out / "decision.json").read_bytes() == encode(decision), "DECISION_BYTES_DRIFT")
    require(decision == {**manifest["decision"], RESULT_KEY: digest}, "DECISION_DRIFT")
    require(
        {p.name for p in out.iterdir()}
        == set(manifest["artifacts"]) | {"decision.json", "result_manifest.json"},
        "SEALED_FILE_SET_DRIFT",
    )
    for name, expected in manifest["artifacts"].items():
        require(receipt(out / name) == expected, f"ARTIFACT_DRIFT: {name}")
    for path, expected in manifest["inputs"].items():
        require(receipt(Path(path)) == expected, f"INPUT_DRIFT: {path}")
    native = read(out / "m3_g01_t10_tin_manifest.json")
    contract = read(out / "m3_g01_tin_adapter_contract.json")
    diagnostics = read(out / "m3_g01_tin_geometry_diagnostics.json")
    require(
        native["all_170_source_LAZ_hashes"] == {s["path"]: s["sha256"] for s in sources},
        "SOURCE_TARGET_LINEAGE_DRIFT",
    )
    require(
        native["adapter_contract_sha256"]
        == receipt(out / "m3_g01_tin_adapter_contract.json")["sha256"],
        "TIN_CONTRACT_HASH_DRIFT",
    )
    require(
        contract
        == read(DATA / "receipts/m3_g01_tin_adapter_contract.json")
        == native["adapter_contract"],
        "TIN_CONTRACT_DRIFT",
    )
    require(
        contract["MAX_TIN_EDGE_M"] == MAX_EDGE
        and contract["core_chunk_m"] == CORE
        and contract["halo_m"] == HALO
        and contract["group_required_valid_fraction"] == 0.95,
        "FIXED_ADAPTER_DRIFT",
    )
    require(native["diagnostics"] == diagnostics, "DIAGNOSTIC_DRIFT")
    arrays = {}
    for name in ("t10_native_imbituba_tin", "t10_tin_validity", "t10_tin_support_count"):
        path = DATA / "target" / (name + ".tif")
        require(native["outputs"][path.as_posix()] == receipt(path), "NATIVE_TARGET_FILE_DRIFT")
        with rasterio.open(path) as src:
            require(
                src.shape == (640, 640)
                and src.res == (10, 10)
                and list(src.transform)[:6] == frozen["affine"]
                and src.crs.to_epsg() == 31983,
                "GRID_DRIFT",
            )
            require(
                src.tags()["adapter_contract_sha256"] == native["adapter_contract_sha256"],
                "RASTER_CONTRACT_LINK_DRIFT",
            )
            if name == "t10_native_imbituba_tin":
                require(src.units == ("metre",), "NATIVE_UNITS_DRIFT")
            arrays[name] = src.read(1)
    valid, support = arrays["t10_tin_validity"], arrays["t10_tin_support_count"]
    require(
        np.array_equal(valid, support >= 95)
        and np.array_equal(np.isfinite(arrays["t10_native_imbituba_tin"]), valid.astype(bool)),
        "TIN_VALIDITY_IDENTITY_DRIFT",
    )
    require(support.min() >= 0 and support.max() <= 100, "INVALID_SUPPORT_COUNT")
    require(
        int(valid.sum())
        == diagnostics["TARGET_VALID_CELL_COUNT"]
        == decision["TARGET_VALID_CELL_COUNT"],
        "TIN_VALID_COUNT_DRIFT",
    )
    require(
        float(valid.mean())
        == diagnostics["TARGET_VALID_FRACTION"]
        == decision["TARGET_VALID_FRACTION"]
        < 0.95,
        "TIN_SUPPORT_GATE_DRIFT",
    )
    require(
        float(support.astype(np.uint64).sum() / 40960000)
        == diagnostics["1m_lattice_valid_fraction"],
        "TIN_LATTICE_VALID_FRACTION_DRIFT",
    )
    require(
        decision["M3_R13_STATUS"] == "REJECT_GEOSAMPA_TIN_SUPPORT"
        and decision["GROUP_ELIGIBLE"] is False
        and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0,
        "ELIGIBILITY_DRIFT",
    )
    package = DATA / "group" / GROUP_ID
    require(
        read(package / "m3_g01_group_manifest.json") == read(out / "m3_g01_group_manifest.json")
        and read(package / "decision.json") == decision,
        "PARTIAL_PACKAGE_DRIFT",
    )
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "LAZ_DECODES": 0,
        "TIN_RECOMPUTATIONS": 0,
        "RASTER_RECOMPUTATIONS": 0,
        "SOURCE_MUTATIONS": 0,
        "authenticated_LAZ_count": len(sources),
        "authenticated_input_count": len(manifest["inputs"]),
        "FINAL_GROUP_ARRAYS_VERIFIED": False,
        "M3_R13_STATUS": decision["M3_R13_STATUS"],
        RESULT_KEY: digest,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tin", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(encode(verify()).decode())
        return
    inputs, frozen, sources = authenticate(initial=True)
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    save(
        DATA / "receipts/m3_g01_r12_input_authentication.json",
        {
            "HEAD": HEAD,
            "R12_result_sha256": r12.RESULT_SHA,
            "R12_historical_status": "REJECT_GEOSAMPA_TARGET_COVERAGE",
            "source_count": 170,
            "source_LAZ_receipts": {
                s["path"]: {k: s[k] for k in ("sha256", "bytes", "mtime_ns")} for s in sources
            },
            "historical_input_receipt_count": len(inputs),
            "R12_interpretation": (
                "Raw 1m occupancy adapter failed; not a measurement of "
                "terrain-surface geographic coverage"
            ),
            "source_redownloads": 0,
        },
    )
    save(DATA / "receipts/m3_g01_tin_adapter_contract.json", adapter_contract(frozen))
    native = build_tin(frozen, sources)
    if args.tin:
        return
    print(encode(seal_tin_rejection(inputs, frozen, sources, native)).decode())


if __name__ == "__main__":
    main()
