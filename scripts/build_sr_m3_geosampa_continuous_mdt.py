"R14 XY-only source/gap audit, then continuous official MDT within proven domain."

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import laspy
import numpy as np
import rasterio
import requests
import shapely
from rasterio.features import shapes
from scipy.ndimage import label
from scipy.spatial import ConvexHull, Delaunay
from shapely.geometry import Polygon, box, mapping, shape

import build_sr_m3_geosampa_tin_real_group as r13

HEAD = "6d4c25f27e3e790c39c685909b61481d0e0d1c56"
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R14")
OUT = (
    r13.r12.r11.ROOT
    / "outputs/diagnostics/S02-I16A-M3-R14-geosampa-gap-causal-continuous-mdt/run01"
)
RESULT_KEY = "M3_GEOSAMPA_CONTINUOUS_MDT_RESULT_SHA256"
RESULT_SHA = "594cd17471d0eb98c649ddef3058030516ef4e51f7eb0b978eb1247f0f5ce22e"
read, receipt, encode, require, save = r13.read, r13.receipt, r13.encode, r13.require, r13.save
CLASSES = (
    "MISSING_SOURCE_GAP",
    "SOURCE_BOUNDARY_GAP",
    "OUTSIDE_POINT_DOMAIN",
    "INTERIOR_LONG_EDGE_GAP",
    "MIXED_GAP",
)
AMENDMENT = {
    "source": "Explicit user clarification in this R14 chat",
    "instruction": (
        "Recalcular a média de todos os nós contínuos, registrando as "
        "diferenças e dispensando a igualdade com R13."
    ),
    "effect": (
        "Use mean of all now-valid continuous-TIN evaluations; report prior-"
        "valid-cell deltas; exact R13 T10 equality waived; same interpolation "
        "kernel and 95% gates retained"
    ),
}


def authenticate(initial=False):
    git = r13.r12.r11.r10.r0.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(git("rev-parse", ref) == HEAD, "WRONG_HEAD_OR_ORIGIN")
    if initial:
        allowed = {
            "docs/V1_1_S02_M3_GEOSAMPA_GAP_CAUSAL_CONTINUOUS_MDT.md",
            "scripts/build_sr_m3_geosampa_continuous_mdt.py",
            "tests/unit/test_sr_m3_geosampa_continuous_mdt.py",
        }
        require(
            all(
                x.startswith("?? ") and x[3:] in allowed
                for x in git("status", "--porcelain").splitlines()
            ),
            "DIRTY_BASELINE",
        )
    manifest = read(r13.OUT / "result_manifest.json")
    decision = read(r13.OUT / "decision.json")
    require(
        receipt(r13.OUT / "result_manifest.json")["sha256"]
        == decision[r13.RESULT_KEY]
        == r13.RESULT_SHA,
        "R13_RESULT_DRIFT",
    )
    require(
        decision == {**manifest["decision"], r13.RESULT_KEY: r13.RESULT_SHA}
        and decision["M3_R13_STATUS"] == "REJECT_GEOSAMPA_TIN_SUPPORT",
        "R13_DECISION_DRIFT",
    )
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        path = r13.OUT / name
        require(receipt(path) == expected, f"R13_ARTIFACT_DRIFT: {name}")
        inputs[path.as_posix()] = expected
    for path, expected in manifest["inputs"].items():
        require(receipt(Path(path)) == expected, f"R13_INPUT_DRIFT: {path}")
    for name in ("decision.json", "result_manifest.json"):
        inputs[(r13.OUT / name).as_posix()] = receipt(r13.OUT / name)
    frozen = read(r13.r12.r11.OUT / "m3_g01_geosampa_block_contract.json")
    sources = read(r13.r12.OUT / "m3_g01_geosampa_laz_manifest.json")["sources"]
    require(
        len(sources) == 170
        and [s["articulation_id"] for s in sources] == sorted(frozen["target_articulation_ids"]),
        "SOURCE_SET_DRIFT",
    )
    require(
        frozen["affine"] == [10, 0, 326720, 0, -10, 7396700] and frozen["shape"] == [640, 640],
        "FROZEN_GRID_DRIFT",
    )
    return inputs, frozen, sources


def source_completeness(frozen, sources):
    complete = DATA / "receipts/m3_g01_source_delivery_completeness.json"
    if complete.exists():
        return read(complete)
    index = read(r13.r12.r11.DATA / "receipts/articulation_2020.geojson")["features"]
    sheets = {f["properties"]["cd_quadricula"]: shape(f["geometry"]) for f in index}
    rows, footprint_geometries, hull_vertices = [], [], []
    for number, row in enumerate(sources, 1):
        done = DATA / "receipts/source_audit" / (row["articulation_id"] + ".json")
        if done.exists():
            info = read(done)
        else:
            path = Path(row["path"])
            expected = {k: row[k] for k in ("sha256", "bytes", "mtime_ns")}
            matches = path.exists() and receipt(path) == expected
            require(matches, "SOURCE_DELIVERY_FILE_MISSING_OR_HASH_INVALID")
            chunks = []
            with laspy.open(path) as reader:
                require(
                    reader.header.point_count == row["point_count"] > 0,
                    "SOURCE_POINT_COUNT_MISMATCH",
                )
                for points in reader.chunk_iterator(250000):
                    # Causal analysis never accesses Z, classifications, FABDEM or imagery.
                    chunks.append(np.column_stack((points.x, points.y)))
            xy = np.concatenate(chunks)
            require(
                np.isfinite(xy).all() and len(xy) == row["point_count"],
                "UNREADABLE_OR_INVALID_SOURCE_XY",
            )
            bounds = [
                float(xy[:, 0].min()),
                float(xy[:, 1].min()),
                float(xy[:, 0].max()),
                float(xy[:, 1].max()),
            ]
            require(
                np.allclose(bounds, row["bounds"], rtol=0, atol=1e-8), "DECODED_XY_BOUNDS_DRIFT"
            )
            hull = ConvexHull(xy)
            footprint = sheets[row["articulation_id"]].intersection(box(*bounds))
            require(not footprint.is_empty, "SOURCE_SHEET_FOOTPRINT_MISMATCH")
            info = {
                "articulation_id": row["articulation_id"],
                "filename": row["filename"],
                "path": row["path"],
                "file_present": True,
                "file_hash_valid": True,
                "file_readable": True,
                "point_count": len(xy),
                "decoded_XY_bounds": bounds,
                "source_receipt": expected,
                "expected_sheet_intersection_area_m2": footprint.area,
                "authenticated_file_footprint": mapping(footprint),
                "XY_convex_hull_vertices": xy[hull.vertices].tolist(),
                "Z_accessed_for_causal_analysis": False,
            }
            save(done, info)
        rows.append(info)
        footprint_geometries.append(shape(info["authenticated_file_footprint"]))
        hull_vertices.extend(info["XY_convex_hull_vertices"])
        if number % 20 == 0 or number == len(sources):
            print(f"XY source audit {number}/170", flush=True)
    union = shapely.union_all(footprint_geometries, grid_size=0.01)
    points = np.array(hull_vertices, dtype=np.float64)
    hull = Polygon(points[ConvexHull(points).vertices])
    block = box(frozen["xmin"], frozen["ymin"], frozen["xmax"], frozen["ymax"])
    intersection = block.intersection(union).area
    missing = block.difference(union)
    fraction = intersection / block.area
    value = {
        "HEAD": HEAD,
        "R13_result_sha256": r13.RESULT_SHA,
        "required_file_count": 170,
        "authenticated_readable_nonzero_file_count": len(rows),
        "SOURCE_DELIVERY_COMPLETE": len(rows) == 170
        and fraction >= 0.999999
        and missing.area <= 1e-6,
        "BLOCK_AREA": block.area,
        "SOURCE_FOOTPRINT_INTERSECTION_AREA": intersection,
        "SOURCE_FOOTPRINT_COVERAGE_FRACTION": fraction,
        "missing_source_area_m2": missing.area,
        "footprint_definition": (
            "Union of required official articulation polygons intersected with each"
            " authenticated file's actual decoded XY bounding extent; inherited "
            "0.01m topology precision"
        ),
        "global_point_domain_definition": (
            "Exact convex hull of per-file convex hull vertices from all decoded XY"
            " in all 170 full LAZ; no block clipping before domain construction"
        ),
        "source_footprint_union": mapping(union),
        "missing_source_geometry": mapping(missing),
        "global_Delaunay_domain": mapping(hull),
        "block_inside_global_Delaunay_domain": hull.covers(block),
        "global_domain_block_area_fraction": hull.intersection(block).area / block.area,
        "files": rows,
        "classification_inputs": (
            "XY geometry, source presence/hash/readability, articulation only; never Z"
        ),
    }
    save(complete, value)
    return value


def xy_core_cause(job, frozen, delivery):
    row, col = job
    path = DATA / "gap_analysis/cores" / f"r{row:02d}_c{col:02d}.npz"
    done = path.with_suffix(".json")
    if done.exists():
        info = read(done)
        require(receipt(path) == info["output"], "CAUSAL_CORE_DRIFT")
        return info
    w, s = frozen["xmin"] + col * 320, frozen["ymin"] + row * 320
    subsets = []
    for by in range(row - 1, row + 2):
        for bx in range(col - 1, col + 2):
            key = (by + 1) * 22 + bx + 1
            bucket_path = r13.DATA / "tin/unique_buckets" / f"bucket_{key:04d}.npy"
            if bucket_path.exists():
                bucket = np.load(bucket_path, mmap_mode="r", allow_pickle=False)[:, :2]
                keep = (
                    (bucket[:, 0] >= w - 30)
                    & (bucket[:, 0] < w + 350)
                    & (bucket[:, 1] >= s - 30)
                    & (bucket[:, 1] < s + 350)
                )
                subsets.append(bucket[keep])
    xy = np.concatenate(subsets)
    xy = xy[np.lexsort((xy[:, 1], xy[:, 0]))]
    origin = xy.min(axis=0)
    tri = Delaunay(xy - origin, qhull_options=r13.QHULL)
    xs, ys = np.meshgrid(w + np.arange(320) + 0.5, s + np.arange(320) + 0.5)
    nodes = np.column_stack((xs.ravel(), ys.ravel()))
    simplex = tri.find_simplex(nodes - origin, tol=1e-12)
    vertices = xy[tri.simplices]
    edges = np.maximum.reduce(
        [
            np.linalg.norm(vertices[:, a] - vertices[:, b], axis=1)
            for a, b in ((0, 1), (1, 2), (2, 0))
        ]
    )
    present = simplex >= 0
    long_edge = np.zeros(len(nodes), dtype=bool)
    long_edge[present] = edges[simplex[present]] > r13.MAX_EDGE

    def counts(mask):
        return mask.reshape(32, 10, 32, 10).sum(axis=(1, 3)).astype(np.uint8)

    existing = np.load(r13.DATA / "tin/cores" / f"r{row:02d}_c{col:02d}.npz", allow_pickle=False)
    strict_count = counts(present & ~long_edge)
    require(
        np.array_equal(strict_count, existing["support_count"]),
        "R13_XY_SUPPORT_RECONSTRUCTION_MISMATCH",
    )
    domain = shape(delivery["global_Delaunay_domain"])
    footprint = shape(delivery["source_footprint_union"])
    domain_count = counts(shapely.intersects_xy(domain, nodes[:, 0], nodes[:, 1]))
    source_count = counts(shapely.intersects_xy(footprint, nodes[:, 0], nodes[:, 1]))
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.exists(), "INCOMPLETE_CAUSAL_CORE_PRESERVED")
    np.savez_compressed(
        path,
        triangle_present_count=counts(present),
        triangle_absent_count=counts(~present),
        long_edge_count=counts(long_edge),
        domain_count=domain_count,
        source_count=source_count,
        R13_strict_count=strict_count,
    )
    info = {"row": row, "col": col, "output": receipt(path), "Z_accessed": False}
    save(done, info)
    return info


def component_class(missing, source_boundary, outside, interior):
    """Mutually exclusive topology/causal classes; never component size or Z."""
    if missing:
        return "MISSING_SOURCE_GAP"
    if source_boundary:
        return "SOURCE_BOUNDARY_GAP"
    if outside:
        return "OUTSIDE_POINT_DOMAIN"
    if interior:
        return "INTERIOR_LONG_EDGE_GAP"
    return "MIXED_GAP"


def build_causal(frozen, delivery):
    complete = DATA / "receipts/m3_g01_r13_gap_causal_analysis.json"
    if complete.exists():
        return read(complete)
    jobs = [(r, c) for r in range(20) for c in range(20)]
    fields = (
        "triangle_present_count",
        "triangle_absent_count",
        "long_edge_count",
        "domain_count",
        "source_count",
        "R13_strict_count",
    )
    arrays = {name: np.zeros((640, 640), dtype=np.uint8) for name in fields}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for number, info in enumerate(
            pool.map(lambda j: xy_core_cause(j, frozen, delivery), jobs), 1
        ):
            r, c = info["row"], info["col"]
            with np.load(
                DATA / "gap_analysis/cores" / f"r{r:02d}_c{c:02d}.npz", allow_pickle=False
            ) as value:
                for name in fields:
                    arrays[name][r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = value[name]
            if number % 20 == 0:
                print(f"XY-only causal TIN cores {number}/400", flush=True)
    arrays = {k: np.flipud(v).copy() for k, v in arrays.items()}
    invalid = arrays["R13_strict_count"] < 95
    require(int(invalid.sum()) == 113847, "R13_INVALID_CELL_COUNT_DRIFT")
    labeled, count = label(invalid, structure=np.ones((3, 3), dtype=np.uint8))
    affine = rasterio.Affine(*frozen["affine"])
    footprint, domain = (
        shape(delivery["source_footprint_union"]),
        shape(delivery["global_Delaunay_domain"]),
    )
    missing = shape(delivery["missing_source_geometry"])
    block = box(frozen["xmin"], frozen["ymin"], frozen["xmax"], frozen["ymax"])
    components = []
    counts_by_class = dict.fromkeys(CLASSES, 0)
    component_count = dict.fromkeys(CLASSES, 0)
    for geometry, component_id in shapes(
        labeled.astype(np.int32), mask=invalid, connectivity=8, transform=affine
    ):
        component_id = int(component_id)
        polygon = shapely.make_valid(shape(geometry))
        selected = labeled == component_id
        cells = int(selected.sum())
        footprint_fraction = polygon.intersection(footprint).area / polygon.area
        domain_fraction = polygon.intersection(domain).area / polygon.area
        triangle_absent = int(arrays["triangle_absent_count"][selected].astype(np.uint64).sum())
        long_nodes = int(arrays["long_edge_count"][selected].astype(np.uint64).sum())
        all_source = bool(np.all(arrays["source_count"][selected] == 100))
        all_domain = bool(np.all(arrays["domain_count"][selected] == 100))
        intersects_missing = not missing.is_empty and polygon.intersection(missing).area > 1e-6
        interior = (
            all_source
            and all_domain
            and triangle_absent == 0
            and long_nodes > 0
            and delivery["SOURCE_DELIVERY_COMPLETE"]
        )
        category = component_class(
            intersects_missing, footprint_fraction < 1 - 1e-9, domain_fraction < 1 - 1e-9, interior
        )
        counts_by_class[category] += cells
        component_count[category] += 1
        components.append(
            {
                "component_id": component_id,
                "class": category,
                "cell_count": cells,
                "area_m2": cells * 100,
                "bbox": list(polygon.bounds),
                "perimeter_m": polygon.length,
                "distance_to_block_boundary_m": polygon.distance(block.boundary),
                "distance_to_source_footprint_boundary_m": polygon.distance(footprint.boundary),
                "intersects_missing_source_mask": intersects_missing,
                "inside_global_Delaunay_domain": all_domain,
                "fraction_inside_global_Delaunay_domain": domain_fraction,
                "fraction_covered_by_authenticated_source_sheets": footprint_fraction,
                "R13_absent_triangle_node_count": triangle_absent,
                "R13_long_edge_rejected_node_count": long_nodes,
                "size_used_for_classification": False,
            }
        )
    require(
        len(components) == count and sum(counts_by_class.values()) == 113847,
        "COMPONENT_ACCOUNTING_FAILURE",
    )
    path = DATA / "gap_analysis/r13_causal_masks.npz"
    np.savez_compressed(
        path,
        **arrays,
        R13_invalid_components=labeled.astype(np.uint32),
        missing_source_mask=(arrays["source_count"] < 100).astype(np.uint8),
        outside_global_domain_mask=(arrays["domain_count"] < 100).astype(np.uint8),
    )
    value = {
        "classification_uses_XY_only": True,
        "R13_invalid_cell_count": 113847,
        "R13_valid_fraction": 0.72205322265625,
        "source_delivery_complete": delivery["SOURCE_DELIVERY_COMPLETE"],
        "SOURCE_FOOTPRINT_COVERAGE_FRACTION": delivery["SOURCE_FOOTPRINT_COVERAGE_FRACTION"],
        "component_connectivity": 8,
        "component_count": len(components),
        "class_cell_counts": counts_by_class,
        "class_cell_fractions_of_R13_invalid": {k: v / 113847 for k, v in counts_by_class.items()},
        "class_component_counts": component_count,
        "components": components,
        "triangle_absent_node_count_over_invalid_cells": int(
            arrays["triangle_absent_count"][invalid].astype(np.uint64).sum()
        ),
        "long_edge_rejected_node_count_over_invalid_cells": int(
            arrays["long_edge_count"][invalid].astype(np.uint64).sum()
        ),
        "cell_cause_counts": {
            "all_nodes_have_R13_triangle_long_edge_only": int(
                (invalid & (arrays["triangle_absent_count"] == 0)).sum()
            ),
            "R13_local_triangle_absence_in_some_nodes": int(
                (invalid & (arrays["triangle_absent_count"] > 0)).sum()
            ),
        },
        "global_domain_vs_R13_local_domain": (
            "Global hull uses all source XY. Any local R13 triangle absence is "
            "recorded separately; it is not silently called missing acquisition."
        ),
        "mask_file": {"path": path.as_posix(), **receipt(path)},
    }
    save(complete, value)
    print(json.dumps({k: v for k, v in value.items() if k not in ("components",)}), flush=True)
    return value


def continuous_contract(frozen):
    return {
        "schema": "complete_source_global_domain_continuous_delaunay.v1",
        "HEAD": HEAD,
        "R13_result_sha256": r13.RESULT_SHA,
        "grid": {
            k: frozen[k]
            for k in ("crs", "affine", "shape", "xmin", "ymin", "xmax", "ymax", "area_m2")
        },
        "required_source_footprint_fraction": 0.999999,
        "algorithm": (
            "2D Delaunay + barycentric linear interpolation, same SciPy/Qhull options as R13"
        ),
        "qhull_options": r13.QHULL,
        "max_edge_threshold": None,
        "point_selector": (
            "R12/R13 option A official terrain-reduced MDT; no new classification or Z cleaning"
        ),
        "deduplication": (
            "R13 exact decoded XY / arithmetic mean finite Z; reuse inner buckets "
            "read-only, deduplicate all full-source outer points with same rule"
        ),
        "lattice": "R13 fixed 100 1m-center locations per exact 10m cell",
        "cell_required_nodes": 95,
        "group_required_valid_fraction": 0.95,
        "node_rule": (
            "Inside authenticated source footprint and global source Delaunay "
            "domain; finite containing terrain triangle; no missing-source region; "
            "no max-edge restriction"
        ),
        "core_chunk_m": 320,
        "initial_compute_halo_m": 30,
        "compute_window_rule": (
            "Double XY processing halo only until every queried containing triangle"
            " has its circumcircle within the loaded source window, or all source "
            "points are loaded; outside-local-hull nodes inside global hull force "
            "expansion. This is an exact global Delaunay certificate, never an "
            "edge/support threshold."
        ),
        "window_certificate_tolerance_m": 1e-8,
        "workers": 2,
        "write_policy": "Core only, no blending or overlap averaging",
        "T10_mean_rule": (
            "Arithmetic mean of all valid continuous-TIN evaluations, >=95/100; no "
            "raw point-density weighting"
        ),
        "user_amendment": AMENDMENT,
        "prior_valid_delta_diagnostics": True,
        "extrapolation": False,
        "new_interpolation_kernel": False,
        "Z_based_gap_classification": False,
        "target_centering": False,
        "fitted_vertical_correction": False,
        "software": read(r13.DATA / "receipts/m3_g01_tin_adapter_contract.json")["software"],
    }


def prepare_full_source_index(frozen, sources):
    checkpoint = DATA / "receipts/full_point_index.json"
    if checkpoint.exists():
        return read(checkpoint)
    west, south = frozen["xmin"], frozen["ymin"]
    raw = DATA / "continuous_tin/outer_raw"
    completed = DATA / "receipts/outer_partition_complete.json"
    if not completed.exists():
        require(not raw.exists(), "INCOMPLETE_OUTER_PARTITION_PRESERVED")
        raw.mkdir(parents=True)
        count = 0
        for number, row in enumerate(sources, 1):
            with laspy.open(row["path"]) as reader:
                for points in reader.chunk_iterator(250000):
                    xyz = np.column_stack((points.x, points.y, points.z))
                    require(np.isfinite(xyz).all(), "INVALID_SOURCE_POINT")
                    outer = (
                        (xyz[:, 0] < west)
                        | (xyz[:, 0] >= west + 6400)
                        | (xyz[:, 1] < south)
                        | (xyz[:, 1] >= south + 6400)
                    )
                    xyz = xyz[outer]
                    cols = np.floor((xyz[:, 0] - west) / 320).astype(int)
                    rows = np.floor((xyz[:, 1] - south) / 320).astype(int)
                    pairs = np.column_stack((rows, cols))
                    for by, bx in np.unique(pairs, axis=0):
                        with (raw / f"r{by}_c{bx}.bin").open("ab") as stream:
                            xyz[(rows == by) & (cols == bx)].astype("<f8").tofile(stream)
                    count += len(xyz)
            if number % 40 == 0 or number == 170:
                print(f"Full-source outer-point index {number}/170", flush=True)
        save(completed, {"outer_raw_point_count": count, "sources_read_only": True})
    buckets = []
    for row in range(20):
        for col in range(20):
            key = (row + 1) * 22 + col + 1
            path = r13.DATA / "tin/unique_buckets" / f"bucket_{key:04d}.npy"
            buckets.append(
                {
                    "row": row,
                    "col": col,
                    "path": path.as_posix(),
                    "source": "R13 unchanged complete inner bucket",
                }
            )
    unique_dir = DATA / "continuous_tin/outer_unique"
    unique_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(raw.glob("*.bin")):
        dest = unique_dir / (path.stem + ".npy")
        done = DATA / "receipts/outer_unique" / (path.stem + ".json")
        if not done.exists():
            unique, stats = r13.deduplicate(np.fromfile(path, dtype="<f8").reshape(-1, 3))
            require(not dest.exists(), "INCOMPLETE_OUTER_UNIQUE_PRESERVED")
            np.save(dest, unique, allow_pickle=False)
            save(done, {"output": receipt(dest), "deduplication": stats})
        parts = path.stem.split("_")
        buckets.append(
            {
                "row": int(parts[0][1:]),
                "col": int(parts[1][1:]),
                "path": dest.as_posix(),
                "source": "all full-source outer points, R13 dedup rule",
            }
        )
    value = {
        "buckets": buckets,
        "full_170_source_points_not_clipped_to_block": True,
        "outer_raw_point_count": read(completed)["outer_raw_point_count"],
        "inner_buckets_reused": 400,
    }
    save(checkpoint, value)
    return value


def certified_global_evaluate(xyz, nodes, source_inside, global_inside, window, all_loaded):
    "Same Delaunay/barycentric kernel; certify local triangles against full point set."
    origin = xyz[:, :2].min(axis=0)
    xy = xyz[:, :2] - origin
    tri = Delaunay(xy, qhull_options=r13.QHULL)
    simplex = tri.find_simplex(nodes - origin, tol=1e-12)
    wanted = source_inside & global_inside
    if np.any(wanted & (simplex < 0)) and not all_loaded:
        return None, {"expand": "global-domain node outside local triangulation"}
    chosen = np.unique(simplex[wanted & (simplex >= 0)])
    vertices = xy[tri.simplices[chosen]]
    # Empty circumcircle fully within loaded XY window proves global Delaunay validity.
    a = vertices[:, 1] - vertices[:, 0]
    b = vertices[:, 2] - vertices[:, 0]
    determinant = 2 * (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    aa, bb = (a * a).sum(axis=1), (b * b).sum(axis=1)
    centers = (
        vertices[:, 0]
        + np.column_stack(
            (
                (aa * b[:, 1] - bb * a[:, 1]) / determinant,
                (a[:, 0] * bb - b[:, 0] * aa) / determinant,
            )
        )
        + origin
    )
    radii = np.linalg.norm(centers - (vertices[:, 0] + origin), axis=1)
    w, s, e, n = window
    certified = (
        (centers[:, 0] - radii >= w - 1e-8)
        & (centers[:, 0] + radii <= e + 1e-8)
        & (centers[:, 1] - radii >= s - 1e-8)
        & (centers[:, 1] + radii <= n + 1e-8)
    )
    if not all_loaded and not certified.all():
        return None, {
            "expand": "queried triangle circumcircle reaches outside loaded source window",
            "uncertified_triangles": int((~certified).sum()),
        }
    usable = wanted & (simplex >= 0)
    ids = simplex[usable]
    bary2 = np.einsum(
        "nij,nj->ni", tri.transform[ids, :2], nodes[usable] - origin - tri.transform[ids, 2]
    )
    weights = np.column_stack((bary2, 1 - bary2.sum(axis=1)))
    result = np.full(len(nodes), np.nan)
    result[usable] = (weights * xyz[tri.simplices[ids], 2]).sum(axis=1)
    return result, {
        "queried_triangles": len(chosen),
        "global_certificate": "all points loaded"
        if all_loaded
        else "all queried empty circumcircles inside loaded window",
        "outside_domain_nodes": int((~global_inside).sum()),
    }


def continuous_core(job, frozen, delivery, index):
    row, col = job
    path = DATA / "continuous_tin/cores" / f"r{row:02d}_c{col:02d}.npz"
    done = path.with_suffix(".json")
    if done.exists():
        info = read(done)
        require(receipt(path) == info["output"], "CONTINUOUS_CORE_DRIFT")
        return info
    w, s = frozen["xmin"] + col * 320, frozen["ymin"] + row * 320
    xs, ys = np.meshgrid(w + np.arange(320) + 0.5, s + np.arange(320) + 0.5)
    nodes = np.column_stack((xs.ravel(), ys.ravel()))
    source_inside = shapely.intersects_xy(
        shape(delivery["source_footprint_union"]), nodes[:, 0], nodes[:, 1]
    )
    global_inside = shapely.intersects_xy(
        shape(delivery["global_Delaunay_domain"]), nodes[:, 0], nodes[:, 1]
    )
    halo = 30
    rounds = []
    while True:
        window = (w - halo, s - halo, w + 320 + halo, s + 320 + halo)
        all_loaded = True
        points = []
        for item in index["buckets"]:
            bw, bs = frozen["xmin"] + item["col"] * 320, frozen["ymin"] + item["row"] * 320
            if bw >= window[2] or bw + 320 <= window[0] or bs >= window[3] or bs + 320 <= window[1]:
                all_loaded = False
                continue
            bucket = np.load(item["path"], mmap_mode="r", allow_pickle=False)
            keep = (
                (bucket[:, 0] >= window[0])
                & (bucket[:, 0] < window[2])
                & (bucket[:, 1] >= window[1])
                & (bucket[:, 1] < window[3])
            )
            if not keep.all():
                all_loaded = False
            points.append(bucket[keep])
        xyz = np.concatenate(points)
        xyz = xyz[np.lexsort((xyz[:, 1], xyz[:, 0]))]
        values, proof = certified_global_evaluate(
            xyz, nodes, source_inside, global_inside, window, all_loaded
        )
        rounds.append({"compute_halo_m": halo, "point_count": len(xyz), **proof})
        if values is not None:
            break
        halo *= 2
        require(halo <= 20480, "GLOBAL_TIN_CERTIFICATION_TECHNICAL_FAILURE")
    target, count = r13.node_mean_to_target(values, 320)
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.exists(), "INCOMPLETE_CONTINUOUS_CORE_PRESERVED")
    np.savez_compressed(path, target=target, support_count=count.astype(np.uint8))
    info = {
        "row": row,
        "col": col,
        "output": receipt(path),
        "rounds": rounds,
        "valid_T10_cells": int((count >= 95).sum()),
    }
    save(done, info)
    return info


def build_continuous(frozen, sources, delivery, workers=2):
    complete = DATA / "receipts/m3_g01_t10_continuous_manifest.json"
    require(
        delivery["SOURCE_DELIVERY_COMPLETE"]
        and delivery["SOURCE_FOOTPRINT_COVERAGE_FRACTION"] >= 0.999999,
        "REJECT_GEOSAMPA_ACQUISITION_GAPS",
    )
    if complete.exists():
        value = read(complete)
        for path, expected in value["outputs"].items():
            require(receipt(Path(path)) == expected, "CONTINUOUS_TARGET_REUSE_DRIFT")
        return value
    require(
        delivery["SOURCE_DELIVERY_COMPLETE"]
        and delivery["SOURCE_FOOTPRINT_COVERAGE_FRACTION"] >= 0.999999,
        "REJECT_GEOSAMPA_ACQUISITION_GAPS",
    )
    save(DATA / "receipts/m3_g01_continuous_tin_contract.json", continuous_contract(frozen))
    index = prepare_full_source_index(frozen, sources)
    target = np.full((640, 640), np.nan)
    support = np.zeros((640, 640), dtype=np.uint8)
    jobs = [(r, c) for r in range(20) for c in range(20)]
    summaries = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for number, info in enumerate(
            pool.map(lambda j: continuous_core(j, frozen, delivery, index), jobs), 1
        ):
            summaries.append(info)
            r, c = info["row"], info["col"]
            with np.load(
                DATA / "continuous_tin/cores" / f"r{r:02d}_c{c:02d}.npz", allow_pickle=False
            ) as core:
                target[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = core["target"]
                support[r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32] = core["support_count"]
            if number % 10 == 0:
                print(f"Certified continuous TIN cores {number}/400", flush=True)
    target, support = np.flipud(target).copy(), np.flipud(support).copy()
    with rasterio.open(r13.DATA / "target/t10_native_imbituba_tin.tif") as src:
        old = src.read(1)
    old_valid = np.isfinite(old)
    valid = support >= 95
    compare = old_valid & valid
    delta = target[compare] - old[compare]
    consistency = {
        "user_amendment": AMENDMENT,
        "R13_VALID_AND_R14_VALID": int(compare.sum()),
        "R13_VALID_R14_INVALID": int((old_valid & ~valid).sum()),
        "R13_INVALID_R14_VALID": int((~old_valid & valid).sum()),
        "R13_INVALID_R14_INVALID": int((~old_valid & ~valid).sum()),
        "prior_valid_absolute_delta_max_m": float(np.abs(delta).max()),
        "prior_valid_delta_mean_m": float(delta.mean()),
        "prior_valid_delta_rmse_m": float(np.sqrt((delta * delta).mean())),
        "prior_valid_cells_delta_above_1e_8_m": int((np.abs(delta) > 1e-8).sum()),
        "note": (
            "No adjustment fitted; differences report newly admitted quadrature "
            "nodes and globally certified Delaunay context"
        ),
    }
    for name, array, units, nodata in (
        ("t10_native_imbituba_continuous_tin.tif", target, "metre", np.nan),
        ("t10_continuous_validity.tif", valid.astype(np.uint8), "1", None),
        ("t10_continuous_support_count.tif", support, "count", None),
    ):
        path = DATA / "continuous_tin" / name
        require(not path.exists(), "DERIVED_ALREADY_EXISTS")
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=640,
            height=640,
            count=1,
            dtype=array.dtype,
            crs=frozen["crs"],
            transform=rasterio.Affine(*frozen["affine"]),
            nodata=nodata,
            tiled=True,
            compress="deflate",
        ) as dst:
            dst.write(array, 1)
            dst.set_band_unit(1, units)
            dst.update_tags(
                block_id=frozen["block_id"],
                continuous_contract_sha256=receipt(
                    DATA / "receipts/m3_g01_continuous_tin_contract.json"
                )["sha256"],
            )
    support_info = {
        "TARGET_VALID_CELL_COUNT": int(valid.sum()),
        "TARGET_TOTAL_CELL_COUNT": 409600,
        "TARGET_VALID_FRACTION": float(valid.mean()),
        "1m_valid_fraction": float(support.astype(np.uint64).sum() / 40960000),
        **consistency,
    }
    save(DATA / "receipts/m3_g01_continuous_tin_support.json", support_info)
    value = {
        "physical_unit": "metres",
        "vertical_reference": "Imbituba / MAPGEO2015 native",
        "grid": continuous_contract(frozen)["grid"],
        "all_170_source_LAZ_hashes": {s["path"]: s["sha256"] for s in sources},
        "continuous_contract_sha256": receipt(
            DATA / "receipts/m3_g01_continuous_tin_contract.json"
        )["sha256"],
        "support": support_info,
        "core_count": 400,
        "maximum_compute_halo_m": max(x["rounds"][-1]["compute_halo_m"] for x in summaries),
        "global_certified_core_count": len(summaries),
        "outputs": {
            p.as_posix(): receipt(p) for p in sorted((DATA / "continuous_tin").glob("*.tif"))
        },
    }
    save(complete, value)
    print(json.dumps(support_info), flush=True)
    return value


def public_get(url, path):
    """Anonymous immutable artifact acquisition with authenticated reuse."""
    sidecar = DATA / "receipts/http" / (path.name + ".json")
    if path.exists():
        info = read(sidecar)
        require(info["url"] == url and receipt(path) == info["file"], "PUBLIC_ARTIFACT_REUSE_DRIFT")
        return path
    require(
        url.startswith(
            (
                "https://geoftp.ibge.gov.br/",
                "https://constexpr.org/",
                "https://sentinel-cogs.s3.us-west-2.amazonaws.com/",
            )
        ),
        "UNAPPROVED_PUBLIC_ARTIFACT_HOST",
    )
    response = requests.get(url, timeout=(20, 90))
    require(response.status_code == 200, f"PUBLIC_ARTIFACT_HTTP_{response.status_code}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(response.content)
    save(
        sidecar,
        {
            "url": url,
            "final_url": response.url,
            "status": response.status_code,
            "file": receipt(path),
        },
    )
    return path


def require_target_support(fraction):
    require(fraction >= 0.95, "REJECT_GEOSAMPA_CONTINUOUS_MDT_SUPPORT")


def strict_bilinear(data, native_valid, columns, rows):
    """R4 positive-weight support, float64 accumulation, no renormalization/fill."""
    c0, r0 = np.floor(columns).astype(np.int64), np.floor(rows).astype(np.int64)
    dx, dy = columns - c0, rows - r0
    output = np.zeros(columns.shape, dtype=np.float64)
    valid = np.isfinite(columns) & np.isfinite(rows)
    height, width = data.shape
    for j, wy in ((0, 1 - dy), (1, dy)):
        for i, wx in ((0, 1 - dx), (1, dx)):
            weight = wy * wx
            needed = weight > 0
            rr, cc = r0 + j, c0 + i
            inside = (rr >= 0) & (rr < height) & (cc >= 0) & (cc < width)
            sr, sc = np.clip(rr, 0, height - 1), np.clip(cc, 0, width - 1)
            support = inside & native_valid[sr, sc] & np.isfinite(data[sr, sc])
            valid &= ~needed | support
            usable = needed & support
            output[usable] += data[sr[usable], sc[usable]].astype(np.float64) * weight[usable]
    output[~valid] = np.nan
    return output, valid


def write_derived_tif(path, array, frozen, units="metre", nodata=np.nan):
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
        transform=rasterio.Affine(*frozen["affine"]),
        nodata=nodata,
        tiled=True,
        compress="deflate",
    ) as dst:
        dst.write(array, 1)
        dst.set_band_unit(1, units)
        dst.update_tags(block_id=frozen["block_id"])


def build_fabdem(frozen):
    from pyproj import Transformer

    native = read(DATA / "receipts/m3_g01_t10_continuous_manifest.json")
    require_target_support(native["support"]["TARGET_VALID_FRACTION"])
    require((DATA / "vertical/t10_egm2008.tif").exists(), "VERTICAL_STAGE_NOT_PASSED")
    done = DATA / "receipts/m3_g01_fabdem_manifest.json"
    if done.exists():
        value = read(done)
        require(value["FABDEM_STRICT_VALID_FRACTION"] >= 0.95, "REJECT_GEOSAMPA_FABDEM_SUPPORT")
        for path, expected in value["outputs"].items():
            require(receipt(Path(path)) == expected, "FABDEM_OUTPUT_REUSE_DRIFT")
        return value
    r3 = r13.r12.r11.r10.r3
    r3_manifest = read(r3.OUT / "fabdem_v1_2_tile_manifest.json")
    require(frozen["required_fabdem_tile_ids"] == ["S024W047"], "REVIEW_FROZEN_TILE_SET")
    name = r3.official_filename("S024W047")
    authenticated = next((t for t in r3_manifest["tiles"] if t["tile_id"] == "S024W047"), None)
    if authenticated:
        source = Path(authenticated["destination"])
        require(receipt(source) == authenticated["file"], "FABDEM_AUTHENTICATED_TILE_DRIFT")
        parent = Path(r3_manifest["archives"][authenticated["archive"]]["source"]["destination"])
    else:
        entry = r3_manifest["archives"]["S30W050-S20W040_FABDEM_V1-2.zip"]
        parent = Path(entry["source"]["destination"])
        require(receipt(parent) == entry["file"], "FABDEM_ARCHIVE_DRIFT")
        source = DATA / "fabdem/source" / name
        source.parent.mkdir(parents=True, exist_ok=True)
        require(not source.exists(), "UNAUTHENTICATED_EXTRACTED_TILE_EXISTS")
        with ZipFile(parent) as archive, archive.open(name) as src, source.open("xb") as dst:
            import shutil

            shutil.copyfileobj(src, dst)
    with rasterio.open(source) as src:
        require(
            src.crs.to_epsg() == 4326
            and src.scales == (1.0,)
            and src.offsets == (0.0,)
            and src.nodata == -9999.0,
            "FABDEM_RASTER_SEMANTICS_DRIFT",
        )
        values = src.read(1)
        mask = (src.read_masks(1) > 0) & (values != -9999.0) & np.isfinite(values)
        cols, rows = np.meshgrid(np.arange(640) + 0.5, np.arange(640) + 0.5)
        xx = frozen["xmin"] + 10 * cols
        yy = frozen["ymax"] - 10 * rows
        operation = Transformer.from_crs(
            frozen["crs"], src.crs, always_xy=True, allow_ballpark=False
        )
        lon, lat = operation.transform(xx, yy)
        cc, rr = (~src.transform) * (lon, lat)
        base, valid = strict_bilinear(values, mask, cc - 0.5, rr - 0.5)
        metadata = {
            "crs": src.crs.to_string(),
            "resolution": list(src.res),
            "bounds": list(src.bounds),
            "shape": list(src.shape),
            "dtype": src.dtypes[0],
            "nodata": src.nodata,
            "scale": 1.0,
            "offset": 0.0,
            "horizontal_operation": operation.definition,
        }
    with rasterio.open(DATA / "vertical/t10_egm2008.tif") as target_source:
        target_valid = np.isfinite(target_source.read(1))
    fraction = float(valid[target_valid].mean())
    output = DATA / "fabdem/b10_fabdem_egm2008.tif"
    write_derived_tif(output, base, frozen)
    valid_path = DATA / "fabdem/b10_validity.tif"
    write_derived_tif(valid_path, valid.astype(np.uint8), frozen, "1", None)
    value = {
        "release": "FABDEM V1-2",
        "physical_unit": "metres",
        "vertical_reference": "EGM2008",
        "tile_id": "S024W047",
        "parent_archive": {"path": parent.as_posix(), **receipt(parent)},
        "source_tile": {"path": source.as_posix(), **receipt(source), **metadata},
        "member_path": name,
        "R3_manifest_sha256": receipt(r3.OUT / "fabdem_v1_2_tile_manifest.json")["sha256"],
        "resampling": "R4 direct bilinear; strict positive-weight support",
        "decode_scale": 1.0,
        "round_decimals": None,
        "FABDEM_STRICT_VALID_FRACTION": fraction,
        "outputs": {p.as_posix(): receipt(p) for p in (output, valid_path)},
    }
    save(done, value)
    require(fraction >= 0.95, "REJECT_GEOSAMPA_FABDEM_SUPPORT")
    return value


def build_sentinel(frozen):
    from pyproj import Transformer

    fabdem = read(DATA / "receipts/m3_g01_fabdem_manifest.json")
    require(fabdem["FABDEM_STRICT_VALID_FRACTION"] >= 0.95, "FABDEM_STAGE_NOT_PASSED")
    done = DATA / "receipts/m3_g01_sentinel_manifest.json"
    if done.exists():
        value = read(done)
        require(
            value["SENTINEL_4BAND_JOINT_VALID_FRACTION"] >= 0.95, "REJECT_GEOSAMPA_SENTINEL_SUPPORT"
        )
        require(value["item_id"] == frozen["sentinel_item_id"], "SENTINEL_SCENE_REUSE_DRIFT")
        for path, expected in value["outputs"].items():
            require(receipt(Path(path)) == expected, "SENTINEL_OUTPUT_REUSE_DRIFT")
        return value
    catalog = read(r13.r12.r11.DATA / "receipts/sentinel_catalog_page01.json")
    item = next(i for i in catalog["features"] if i["id"] == frozen["sentinel_item_id"])
    require(item["id"] == "S2B_23KLP_20260818_0_L2A", "SENTINEL_FROZEN_ITEM_DRIFT")
    require(
        item["properties"].get("earthsearch:boa_offset_applied") is True,
        "SENTINEL_HARMONIZATION_METADATA_NOT_CONFIRMED",
    )
    save(DATA / "sentinel/frozen_item.json", item)
    cols, rows = np.meshgrid(np.arange(640) + 0.5, np.arange(640) + 0.5)
    xx = frozen["xmin"] + 10 * cols
    yy = frozen["ymax"] - 10 * rows
    arrays = {}
    validities = {}
    records = []
    for key, band in (("red", "B04"), ("green", "B03"), ("blue", "B02"), ("nir", "B08")):
        asset = item["assets"][key]
        require(asset["raster:bands"][0]["scale"] == 0.0001, "SENTINEL_SCALE_METADATA_DRIFT")
        source = public_get(asset["href"], DATA / "sentinel/source" / (band + ".tif"))
        with rasterio.open(source) as src:
            dn = src.read(1)
            native_valid = (src.read_masks(1) > 0) & (dn != 0) & np.isfinite(dn)
            transform = Transformer.from_crs(
                frozen["crs"], src.crs, always_xy=True, allow_ballpark=False
            )
            sx, sy = transform.transform(xx, yy)
            cc, rr = (~src.transform) * (sx, sy)
            sampled, valid = strict_bilinear(dn, native_valid, cc - 0.5, rr - 0.5)
            reflectance = sampled * 0.0001
            metadata = {
                "crs": src.crs.to_string(),
                "bounds": list(src.bounds),
                "shape": list(src.shape),
                "resolution": list(src.res),
                "dtype": src.dtypes[0],
                "nodata": src.nodata,
                "horizontal_operation": transform.definition,
                "native_GDAL_scale": src.scales[0],
                "native_GDAL_offset": src.offsets[0],
            }
        arrays[key] = reflectance
        validities[key] = valid
        output = DATA / "sentinel/aligned" / (band + "_reflectance.tif")
        write_derived_tif(output, reflectance, frozen, "1")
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
        print("Sentinel authenticated/aligned " + band, flush=True)
    joint = np.logical_and.reduce(list(validities.values()))
    fraction = float(joint.mean())
    ndvi = (arrays["nir"] - arrays["red"]) / (arrays["nir"] + arrays["red"] + 1e-6)
    ndvi[~(validities["nir"] & validities["red"])] = np.nan
    write_derived_tif(DATA / "sentinel/aligned/ndvi.tif", ndvi, frozen, "1")
    write_derived_tif(
        DATA / "sentinel/aligned/joint_validity.tif", joint.astype(np.uint8), frozen, "1", None
    )
    value = {
        "item_id": item["id"],
        "collection": item["collection"],
        "selection_frozen_by": "R0/R11/R12/R13",
        "selection_rule": frozen["sentinel_rule"],
        "scene_shopping": False,
        "BOA_offset_applied_by_provider": True,
        "offset_policy": (
            "Follow frozen project 0.0001 multiplier only; provider item flag declares BOA "
            "offset already applied; inherited per-asset offset metadata retained but "
            "never applied twice"
        ),
        "provider_explanation": "https://github.com/Element84/earth-search/issues/23",
        "sources": records,
        "SENTINEL_4BAND_JOINT_VALID_FRACTION": fraction,
        "resampling": "direct bilinear to exact frozen target grid, strict native support",
        "NDVI_formula": "(nir-red)/(nir+red+1e-6)",
        "clipping": False,
        "outputs": {
            p.as_posix(): receipt(p) for p in sorted((DATA / "sentinel/aligned").glob("*.tif"))
        },
    }
    save(done, value)
    require(fraction >= 0.95, "REJECT_GEOSAMPA_SENTINEL_SUPPORT")
    return value


def assemble_supervision(target, base, base_valid, red, green, blue, nir, ndvi):
    target_valid = np.isfinite(target)
    truth_valid = target_valid & base_valid
    stack = np.stack([base, red, green, blue, nir, ndvi, base_valid.astype(np.float64)])
    residual = np.full(target.shape, np.nan)
    residual[truth_valid] = target[truth_valid] - base[truth_valid]
    return stack, target_valid, truth_valid, residual


def package_group(frozen):
    group_dir = DATA / "group" / r13.GROUP_ID
    group_dir.mkdir(parents=True, exist_ok=True)

    def load(path):
        with rasterio.open(path) as src:
            return src.read(1)

    target = load(DATA / "vertical/t10_egm2008.tif")
    base = load(DATA / "fabdem/b10_fabdem_egm2008.tif")
    base_valid = load(DATA / "fabdem/b10_validity.tif").astype(bool)
    stack, target_valid, truth_valid, residual = assemble_supervision(
        target,
        base,
        base_valid,
        load(DATA / "sentinel/aligned/B04_reflectance.tif"),
        load(DATA / "sentinel/aligned/B03_reflectance.tif"),
        load(DATA / "sentinel/aligned/B02_reflectance.tif"),
        load(DATA / "sentinel/aligned/B08_reflectance.tif"),
        load(DATA / "sentinel/aligned/ndvi.tif"),
    )
    for name, payload in (
        (
            "m3_g01_input_7ch.npz",
            {
                "input": stack,
                "channel_order": np.array(r13.r12.r11.CHANNELS),
                "physical_height_unit": np.array("metres"),
            },
        ),
        ("m3_g01_target_t10_egm2008.npz", {"target": target, "physical_unit": np.array("metres")}),
        ("m3_g01_target_validity.npz", {"validity": target_valid.astype(np.uint8)}),
        (
            "m3_g01_rtarget.npz",
            {
                "r_target": residual,
                "validity": truth_valid.astype(np.uint8),
                "physical_unit": np.array("metres"),
            },
        ),
    ):
        path = group_dir / name
        require(not path.exists(), "GROUP_ARRAY_ALREADY_EXISTS")
        np.savez_compressed(path, **payload)
    require(
        stack.shape == (7, 640, 640) and target.shape == residual.shape == (640, 640),
        "GROUP_ARRAY_SHAPE_FAILURE",
    )
    require(
        np.array_equal(stack[6], base_valid) and set(np.unique(stack[6])).issubset({0.0, 1.0}),
        "CHANNEL7_SOURCE_FAILURE",
    )
    require(
        np.array_equal(residual[truth_valid], (target - base)[truth_valid]),
        "R_TARGET_PHYSICAL_IDENTITY_FAILURE",
    )
    for name, key, expected in (
        ("m3_g01_input_7ch.npz", "input", stack),
        ("m3_g01_target_t10_egm2008.npz", "target", target),
        ("m3_g01_target_validity.npz", "validity", target_valid.astype(np.uint8)),
        ("m3_g01_rtarget.npz", "r_target", residual),
    ):
        with np.load(group_dir / name, allow_pickle=False) as saved:
            require(
                np.array_equal(saved[key], expected, equal_nan=True),
                "SAVED_GROUP_ARRAY_IDENTITY_FAILURE",
            )

    def stats(a):
        a = a[np.isfinite(a)]
        return {
            "min": float(a.min()),
            "max": float(a.max()),
            "mean": float(a.mean()),
            "std": float(a.std()),
        }

    values = residual[truth_valid]
    statistics = {
        "T10_EGM2008": stats(target),
        "B10_FABDEM_EGM2008": stats(base),
        "R_target": {
            **stats(values),
            "median": float(np.median(values)),
            "MAE_vs_zero": float(np.mean(np.abs(values))),
            "percentiles": dict(
                zip(
                    ("p01", "p05", "p50", "p95", "p99"),
                    np.percentile(values, [1, 5, 50, 95, 99]).tolist(),
                    strict=True,
                )
            ),
        },
        "descriptive_only_no_selection": True,
    }
    save(DATA / "receipts/final_group_descriptive_statistics.json", statistics)
    return {
        "GROUP_ID": r13.GROUP_ID,
        "GROUP_ELIGIBLE": True,
        "grid": continuous_contract(frozen)["grid"],
        "channel_order": r13.r12.r11.CHANNELS,
        "raw_physical_arrays_no_normalization_fit": True,
        "invalid_raw_channel_values": (
            "NaN, with preserved per-source masks; no TRAIN normalization fit in R14"
        ),
        "channel7_source": "B10 validity only",
        "R_target_formula": "T10_EGM2008 - B10 on mutually valid cells",
        "physical_height_units": "metres",
        "target_centering": False,
        "fitted_vertical_offset": False,
        "split_assignment": None,
        "files": {
            p.name: {"path": p.as_posix(), **receipt(p)} for p in sorted(group_dir.glob("*.npz"))
        },
        "statistics": statistics,
    }


def acquire_mapgeo2015_package():
    """Acquire official IBGE distribution; extract data, never run its installer."""
    native = read(DATA / "receipts/m3_g01_t10_continuous_manifest.json")
    require(native["support"]["TARGET_VALID_FRACTION"] >= 0.95, "TARGET_GATE_NOT_PASSED")
    base = (
        "https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_de_on"
        "dulacao_geoidal/aplicativo_desktop_MAPGEO2015/"
    )
    installer = public_get(
        base + "setup_mapgeo2015_v1.exe", DATA / "vertical/source/setup_mapgeo2015_v1.exe"
    )
    public_get(base + "leia%20me_MAPGEO.txt", DATA / "vertical/source/leia_me_MAPGEO.txt")
    archive = public_get(
        "https://constexpr.org/innoextract/files/innoextract-1.9-windows.zip",
        DATA / "vertical/tools/innoextract-1.9-windows.zip",
    )
    require(
        hashlib.md5(archive.read_bytes()).hexdigest() == "72d0d0dd874b6236eaa44411f4470ee1",
        "INNOEXTRACT_AUTHOR_DIGEST_DRIFT",
    )
    tool_dir = DATA / "vertical/tools/innoextract"
    if not tool_dir.exists():
        tool_dir.mkdir()
        with ZipFile(archive) as zipfile:
            for member in zipfile.infolist():
                target = (tool_dir / member.filename).resolve()
                require(target.is_relative_to(tool_dir.resolve()), "UNSAFE_TOOL_ARCHIVE_MEMBER")
            zipfile.extractall(tool_dir)
    tool = next(tool_dir.rglob("innoextract.exe"))
    extract = DATA / "vertical/mapgeo2015_extracted"
    done = DATA / "receipts/mapgeo2015_extraction.json"
    if not done.exists():
        result = subprocess.run(
            [str(tool), "--extract", "--output-dir", str(extract), str(installer)],
            capture_output=True,
            text=True,
        )
        require(result.returncode == 0, f"MAPGEO2015_EXTRACTION_FAILED: {result.stderr}")
        save(
            done,
            {
                "source_installer": receipt(installer),
                "extractor": receipt(tool),
                "stdout": result.stdout,
                "installer_executed": False,
                "files": {
                    p.as_posix(): receipt(p) for p in sorted(extract.rglob("*")) if p.is_file()
                },
            },
        )
    extraction = read(done)
    for path, expected in extraction["files"].items():
        require(receipt(Path(path)) == expected, "OFFICIAL_MAPGEO2015_EXTRACTED_ARTIFACT_DRIFT")
    return extraction


def build_vertical(frozen):
    import pyproj
    from pyproj import CRS, Transformer
    from pyproj.transformer import AreaOfInterest, TransformerGroup
    from rasterio.windows import Window

    native = read(DATA / "receipts/m3_g01_t10_continuous_manifest.json")
    require_target_support(native["support"]["TARGET_VALID_FRACTION"])
    done = DATA / "receipts/m3_g01_vertical_transform_contract.json"
    if done.exists():
        value = read(done)
        require(
            value["status"] == "PASS_REPRODUCIBLE_MODEL_AND_REFERENCE_FRAME_TRANSFORM",
            "VERTICAL_STATUS_REUSE_DRIFT",
        )
        for path, expected in value["outputs"].items():
            require(receipt(Path(path)) == expected, "VERTICAL_OUTPUT_REUSE_DRIFT")
        return value
    acquire_mapgeo2015_package()
    source_grid = DATA / "vertical/mapgeo2015_extracted/app/Grid/MAPGEO2015_SIRGAS2000.txt"
    nodes = np.loadtxt(source_grid).reshape(492, 540, 3)
    step = 1 / 12
    require(
        np.allclose(nodes[:, :, 0], 285 + (np.arange(540) + 0.5) * step, rtol=0, atol=5e-8)
        and np.allclose(
            nodes[:, :, 1], 6 - (np.arange(492)[:, None] + 0.5) * step, rtol=0, atol=5e-8
        ),
        "MAPGEO2015_GRID_COORDINATE_IDENTITY_FAILURE",
    )
    mapgeo = nodes[:, :, 2]
    map_affine = rasterio.Affine(step, 0, -75, 0, -step, 6)
    r8 = r13.r12.r11.r10.r8
    inventory = read(r8.OUT / "vertical_geodetic_model_inventory.json")
    egm_entry = inventory["artifacts"]["egm2008"]
    egm = Path(egm_entry["destination"])
    require(
        receipt(egm) == egm_entry["receipt"]
        and egm_entry["receipt"]["sha256"]
        == "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a",
        "R8_EGM2008_IDENTITY_DRIFT",
    )
    pyproj.network.set_network_enabled(False)
    unproject = Transformer.from_crs(frozen["crs"], 4674, always_xy=True, allow_ballpark=False)
    aoi = unproject.transform_bounds(
        frozen["xmin"], frozen["ymin"], frozen["xmax"], frozen["ymax"], densify_pts=21
    )
    source_3d = CRS(frozen["crs"]).geodetic_crs.to_3d()
    group = TransformerGroup(
        source_3d,
        CRS(4979),
        always_xy=True,
        allow_ballpark=False,
        area_of_interest=AreaOfInterest(*aoi),
    )
    require(
        group.best_available and len(group.transformers) == 1,
        "BLOCKED_GEOSAMPA_EGM2008_TRANSFORM: authoritative frame operation requires review",
    )
    frame = group.transformers[0]
    operations = [op.to_json_dict() for op in frame.operations]
    require(
        not any(op.has_ballpark_transformation for op in frame.operations),
        "BLOCKED_GEOSAMPA_EGM2008_TRANSFORM: ballpark frame operation forbidden",
    )
    proj_db = Path(pyproj.datadir.get_data_dir()) / "proj.db"
    plan = {
        "native_lineage": "SIRGAS2000 / Imbituba physical metres / MAPGEO2015 source reduction",
        "native_manifest_sha256": receipt(DATA / "receipts/m3_g01_t10_continuous_manifest.json")[
            "sha256"
        ],
        "MAPGEO2015": {
            "version": "MAPGEO2015 v1.0, official IBGE desktop distribution",
            "source": {"path": source_grid.as_posix(), **receipt(source_grid)},
            "installer": receipt(DATA / "vertical/source/setup_mapgeo2015_v1.exe"),
            "node_shape": [492, 540],
            "node_spacing_degrees": step,
            "node_affine": list(map_affine)[:6],
            "model_reference": "SIRGAS2000 / GRS80",
            "units": "metres",
            "interpolation": (
                "R14 preregistered bilinear evaluation of official nodal grid, "
                "float64, strict valid stencil, no rounding"
            ),
            "coordinate_text_rounding_tolerance_degrees": 5e-8,
            "original_installer_executed": False,
        },
        "EGM2008": {
            "path": egm.as_posix(),
            **receipt(egm),
            "provenance": egm_entry,
            "redownloaded": False,
            "interpolation": "bilinear at point-grid node centers, strict valid stencil",
        },
        "source_geodetic_3D_CRS": source_3d.to_json_dict(),
        "target_geodetic_3D_CRS": CRS(4979).to_json_dict(),
        "frame_operation": {
            "description": frame.description,
            "pipeline": frame.definition,
            "documented_accuracy_m": frame.accuracy,
            "area_of_interest": list(aoi),
            "operations": operations,
            "allow_ballpark": False,
            "selection_rule": (
                "Unique best available non-ballpark operation returned by "
                "installed EPSG/PROJ for authenticated source CRS and exact block "
                "area; no terrain/FABDEM ranking"
            ),
        },
        "reference_frame_accuracy_interpretation": (
            "Use the published EPSG/PROJ approximation and its scope; "
            "source/target realization-specific epochs are not specified. No "
            "new Helmert parameters are invented. Documented operation "
            "accuracy is not assigned directly as vertical elevation error."
        ),
        "formula": (
            "h_SIRGAS2000=H_IMBITUBA+N_MAPGEO2015; apply frame operation to "
            "lon/lat/h; H_EGM2008=h_target-N_EGM2008"
        ),
        "PROJ": pyproj.proj_version_str,
        "pyproj": pyproj.__version__,
        "EPSG_database_version": pyproj.database.get_database_metadata("EPSG.VERSION"),
        "PROJ_database": {"path": proj_db.as_posix(), **receipt(proj_db)},
        "empirical_vertical_correction": False,
        "target_centering": False,
        "physical_unit": "metres",
    }
    save(DATA / "receipts/vertical_transform_preregistration.json", plan)
    cols, rows = np.meshgrid(np.arange(640) + 0.5, np.arange(640) + 0.5)
    xx = frozen["xmin"] + 10 * cols
    yy = frozen["ymax"] - 10 * rows
    lon, lat = unproject.transform(xx, yy)

    def map_sample(lons, lats):
        cc, rr = (~map_affine) * (lons, lats)
        values, valid = strict_bilinear(mapgeo, np.isfinite(mapgeo), cc - 0.5, rr - 0.5)
        require(valid.all(), "BLOCKED_GEOSAMPA_EGM2008_TRANSFORM: outside MAPGEO2015 support")
        return values

    with rasterio.open(egm) as src:
        require(
            src.units == ("metre",)
            and src.tags()["TYPE"] == "VERTICAL_OFFSET_GEOGRAPHIC_TO_VERTICAL"
            and np.allclose(src.res, (1 / 24, 1 / 24)),
            "EGM2008_GRID_METADATA_DRIFT",
        )

        def egm_sample(lons, lats):
            cc, rr = (~src.transform) * (lons, lats)
            c0, r0 = int(np.floor(cc.min() - 0.5)), int(np.floor(rr.min() - 0.5))
            c1, r1 = int(np.floor(cc.max() - 0.5)) + 2, int(np.floor(rr.max() - 0.5)) + 2
            require(
                0 <= c0 < c1 <= src.width and 0 <= r0 < r1 <= src.height, "OUTSIDE_EGM2008_SUPPORT"
            )
            window = Window(c0, r0, c1 - c0, r1 - r0)
            data = src.read(1, window=window)
            valid = (src.read_masks(1, window=window) > 0) & np.isfinite(data)
            values, ok = strict_bilinear(data, valid, cc - 0.5 - c0, rr - 0.5 - r0)
            require(ok.all(), "BLOCKED_GEOSAMPA_EGM2008_TRANSFORM: EGM2008 nodata")
            return values

        n_map = map_sample(lon, lat)
        with rasterio.open(
            DATA / "continuous_tin/t10_native_imbituba_continuous_tin.tif"
        ) as source:
            height = source.read(1)
        h_sirgas = height + n_map
        target_lon, target_lat, h_target = frame.transform(lon, lat, h_sirgas)
        n_egm = egm_sample(target_lon, target_lat)
        converted = h_target - n_egm
        validation_pipeline = (
            "+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad "
            f"+step +proj=vgridshift +grids={egm.as_posix()} +multiplier=-1 "
            "+step +proj=unitconvert +xy_in=rad +xy_out=deg"
        )
        validation = Transformer.from_pipeline(validation_pipeline)
        sample_indices = (np.array([0, 127, 319, 511, 639]), np.array([0, 511, 319, 127, 639]))
        _, _, sample_h = validation.transform(
            np.asarray(target_lon)[sample_indices],
            np.asarray(target_lat)[sample_indices],
            np.zeros(5),
        )
        max_difference = float(np.max(np.abs(sample_h + n_egm[sample_indices])))
        require(max_difference <= 1e-5, "EGM2008_PROJ_SIGN_OR_INTERPOLATION_MISMATCH")

        def correction_at(x, y):
            a, b = unproject.transform(x, y)
            n = map_sample(a, b)
            ta, tb, _ = frame.transform(a, b, np.zeros_like(a))
            return n - egm_sample(ta, tb)

        gx = (correction_at(xx + 1, yy) - correction_at(xx - 1, yy)) / 2
        gy = (correction_at(xx, yy + 1) - correction_at(xx, yy - 1)) / 2
        gradient_max = float(np.hypot(gx, gy).max())
    outputs = {}
    for name, array in (
        ("n_mapgeo2015.tif", n_map),
        ("ellipsoidal_sirgas2000.tif", h_sirgas),
        ("ellipsoidal_wgs84.tif", np.asarray(h_target)),
        ("n_egm2008.tif", n_egm),
        ("t10_egm2008.tif", converted),
    ):
        path = DATA / "vertical" / name
        write_derived_tif(path, array, frozen)
        outputs[path.as_posix()] = receipt(path)
    value = {
        **plan,
        "status": "PASS_REPRODUCIBLE_MODEL_AND_REFERENCE_FRAME_TRANSFORM",
        "executed": True,
        "preregistration_sha256": receipt(
            DATA / "receipts/vertical_transform_preregistration.json"
        )["sha256"],
        "EGM2008_manual_vs_PROJ_max_abs_difference_m": max_difference,
        "local_geoid_difference_gradient_max_m_per_m": gradient_max,
        "vertical_sensitivity_to_1m_horizontal_position_m": gradient_max,
        "frame_vertical_accuracy_m": None,
        "outputs": outputs,
    }
    save(done, value)
    print(
        json.dumps(
            {
                "VERTICAL_STATUS": value["status"],
                "frame_operation": frame.description,
                "frame_accuracy_m": frame.accuracy,
                "EGM_manual_PROJ_max_difference_m": max_difference,
                "geoid_correction_horizontal_sensitivity_m_per_m": gradient_max,
            }
        ),
        flush=True,
    )
    return value


def seal_result(inputs, frozen, sources, status, reason, group=None):
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    complete = read(DATA / "receipts/m3_g01_source_delivery_completeness.json")
    causal = read(DATA / "receipts/m3_g01_r13_gap_causal_analysis.json")
    native_path = DATA / "receipts/m3_g01_t10_continuous_manifest.json"
    native = read(native_path) if native_path.exists() else None
    pending = {
        "status": "NOT_EXECUTED_EARLIER_BINDING_GATE",
        "assets": [],
        "binding_status": status,
    }

    def staged(name):
        p = DATA / "receipts" / name
        return read(p) if p.exists() else dict(pending)

    eligible = status == "PASS_FIRST_REAL_GROUP_BUILT"
    require(
        not eligible or (group is not None and group.get("GROUP_ELIGIBLE") is True),
        "SUCCESS_REQUIRES_REAL_ELIGIBLE_GROUP",
    )
    if group is None:
        group = {
            **pending,
            "GROUP_ID": r13.GROUP_ID,
            "GROUP_ELIGIBLE": False,
            "grid": continuous_contract(frozen)["grid"],
            "all_170_source_LAZ_hashes": {s["path"]: s["sha256"] for s in sources},
            "arrays_materialized": False,
            "preserved_native_outputs": native["outputs"] if native else {},
            "channel_order": r13.r12.r11.CHANNELS,
            "channel7_source": "B10 validity only",
            "R_target_formula": "T10_EGM2008 - B10 on mutually valid cells",
            "physical_height_units": "metres",
            "target_centering": False,
            "fitted_vertical_offset": False,
            "split_assignment": None,
        }
    else:
        group = {
            **group,
            "arrays_materialized": True,
            "source_provenance": {
                "R13_result_sha256": r13.RESULT_SHA,
                "R14_native_manifest_sha256": receipt(native_path)["sha256"],
                "vertical_transform_contract_sha256": receipt(
                    DATA / "receipts/m3_g01_vertical_transform_contract.json"
                )["sha256"],
                "fabdem_manifest_sha256": receipt(DATA / "receipts/m3_g01_fabdem_manifest.json")[
                    "sha256"
                ],
                "sentinel_manifest_sha256": receipt(
                    DATA / "receipts/m3_g01_sentinel_manifest.json"
                )["sha256"],
            },
        }
    statistics = {
        "R12_valid_fraction": 0.19271728515625,
        "R13_valid_fraction": 0.72205322265625,
        "R14_valid_fraction": native["support"]["TARGET_VALID_FRACTION"] if native else None,
        "R13_invalid_cell_count": 113847,
        "gap_class_cell_counts": causal["class_cell_counts"],
        "source_footprint_coverage": complete["SOURCE_FOOTPRINT_COVERAGE_FRACTION"],
        "source_delivery_complete": complete["SOURCE_DELIVERY_COMPLETE"],
        "cells_recovered": native["support"]["R13_INVALID_R14_VALID"] if native else None,
        "cells_still_invalid": native["support"]["R13_INVALID_R14_INVALID"] if native else None,
        "GROUP_ELIGIBLE": eligible,
        "prior_valid_cell_deltas": native["support"] if native else None,
        "physical_group_statistics": group.get("statistics"),
        "no_statistics_select_block_adapter_scene_or_transform": True,
    }
    artifacts = {
        "m3_g01_r13_input_authentication.json": staged("m3_g01_r13_input_authentication.json"),
        "m3_g01_source_delivery_completeness.json": complete,
        "m3_g01_r13_gap_causal_analysis.json": causal,
        "m3_g01_continuous_tin_contract.json": staged("m3_g01_continuous_tin_contract.json"),
        "m3_g01_continuous_tin_support.json": staged("m3_g01_continuous_tin_support.json"),
        "m3_g01_t10_continuous_manifest.json": native or dict(pending),
        "m3_g01_vertical_transform_contract.json": staged(
            "m3_g01_vertical_transform_contract.json"
        ),
        "m3_g01_fabdem_manifest.json": staged("m3_g01_fabdem_manifest.json"),
        "m3_g01_sentinel_manifest.json": staged("m3_g01_sentinel_manifest.json"),
        "m3_g01_group_manifest.json": group,
        "m3_g01_group_statistics.json": statistics,
    }
    native_support = native["support"] if native else {}
    next_stage = {
        "PASS_FIRST_REAL_GROUP_BUILT": (
            "S02_I16A_M3_SECOND_INDEPENDENT_REAL_TARGET_GROUP_ACQUISITION"
        ),
        "REJECT_GEOSAMPA_ACQUISITION_GAPS": "S02_I16A_M3_GEOSAMPA_GEOMETRIC_BLOCK_RESELECTION",
        "REJECT_GEOSAMPA_CONTINUOUS_MDT_SUPPORT": (
            "S02_I16A_M3_GEOSAMPA_GEOMETRIC_BLOCK_RESELECTION"
        ),
        "BLOCKED_GEOSAMPA_EGM2008_TRANSFORM": (
            "S02_I16A_M3_GEOSAMPA_EGM2008_TRANSFORM_IMPLEMENTATION"
        ),
    }.get(status, "STOP_AT_RECORDED_BINDING_GATE")
    decision = {
        "M3_R14_STATUS": status,
        "reason": reason,
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN": HEAD,
        "BASELINE_WORKTREE_CLEAN_OBSERVED": True,
        "R13_RESULT_SHA256": r13.RESULT_SHA,
        "R13_HISTORICAL_STATUS": "REJECT_GEOSAMPA_TIN_SUPPORT",
        "PRIMARY_BLOCK_ID": frozen["block_id"],
        "GROUP_ID": r13.GROUP_ID,
        "GROUP_ELIGIBLE": eligible,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": int(eligible),
        "SOURCE_DELIVERY_COMPLETE": complete["SOURCE_DELIVERY_COMPLETE"],
        "SOURCE_FOOTPRINT_COVERAGE_FRACTION": complete["SOURCE_FOOTPRINT_COVERAGE_FRACTION"],
        "TARGET_VALID_CELL_COUNT": native_support.get("TARGET_VALID_CELL_COUNT"),
        "TARGET_TOTAL_CELL_COUNT": 409600,
        "TARGET_VALID_FRACTION": native_support.get("TARGET_VALID_FRACTION"),
        "R13_INVALID_R14_VALID": native_support.get("R13_INVALID_R14_VALID"),
        "R13_INVALID_R14_INVALID": native_support.get("R13_INVALID_R14_INVALID"),
        "AUTHENTICATED_LAZ_COUNT": 170,
        "NEXT_STAGE": next_stage,
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "GEOBASES_DEFERRED": True,
        "user_mean_rule_amendment": AMENDMENT,
        **dict.fromkeys(
            (
                "TARGET_SOURCE_REDOWNLOADS",
                "NEW_BLOCK_SELECTIONS",
                "CUSTOM_GROUND_CLASSIFICATION_RUNS",
                "REAL_MODEL_FORWARDS",
                "M3_TRAINING_STEPS",
                "OPTIMIZER_STEPS",
                "PEC_REFERENCE_ELEVATION_READS",
                "I15_TARGET_READS",
                "M3_CONFIRM_SCIENTIFIC_READS",
                "EMAILS_SENT",
                "MESSAGES_SENT",
                "PROVIDER_CONTACT_ACTIONS",
            ),
            0,
        ),
    }
    package = DATA / "group" / r13.GROUP_ID
    save(package / "m3_g01_group_manifest.json", group)
    for path in sorted(DATA.rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    OUT.mkdir(parents=True)
    for name, value in artifacts.items():
        save(OUT / name, value)
    manifest = {
        "schema": "m3_geosampa_gap_causal_continuous_mdt.v1",
        "decision": decision,
        "artifacts": {n: receipt(OUT / n) for n in artifacts},
        "inputs": inputs,
    }
    save(OUT / "result_manifest.json", manifest)
    save(
        OUT / "decision.json",
        {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
    )
    save(package / "decision.json", read(OUT / "decision.json"))
    return read(OUT / "decision.json")


def verify(out=OUT):
    """Offline/read-only integrity and array identities; no scientific reconstruction."""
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
    source = read(out / "m3_g01_source_delivery_completeness.json")
    causal = read(out / "m3_g01_r13_gap_causal_analysis.json")
    native = read(out / "m3_g01_t10_continuous_manifest.json")
    support = read(out / "m3_g01_continuous_tin_support.json")
    contract = read(out / "m3_g01_continuous_tin_contract.json")
    require(
        source["SOURCE_DELIVERY_COMPLETE"]
        and source["SOURCE_FOOTPRINT_COVERAGE_FRACTION"] >= 0.999999,
        "DELIVERY_GATE_DRIFT",
    )
    require(
        sum(causal["class_cell_counts"].values()) == causal["R13_invalid_cell_count"] == 113847,
        "GAP_CLASS_ACCOUNTING_DRIFT",
    )
    require(
        contract["max_edge_threshold"] is None
        and contract["cell_required_nodes"] == 95
        and contract["group_required_valid_fraction"] == 0.95,
        "CONTINUOUS_CONTRACT_DRIFT",
    )
    require(contract["user_amendment"] == AMENDMENT, "USER_CLARIFICATION_DRIFT")
    require(
        native["all_170_source_LAZ_hashes"] == {s["path"]: s["sha256"] for s in sources},
        "SOURCE_TARGET_LINEAGE_DRIFT",
    )
    require(
        native["continuous_contract_sha256"]
        == receipt(out / "m3_g01_continuous_tin_contract.json")["sha256"],
        "CONTINUOUS_CONTRACT_HASH_DRIFT",
    )

    def raster(path, unit=None):
        with rasterio.open(path) as src:
            require(
                src.shape == (640, 640)
                and src.res == (10, 10)
                and list(src.transform)[:6] == frozen["affine"]
                and src.crs.to_epsg() == 31983,
                "GRID_DRIFT",
            )
            if unit:
                require(src.units == (unit,), "PHYSICAL_UNIT_DRIFT")
            return src.read(1)

    native_values = raster(DATA / "continuous_tin/t10_native_imbituba_continuous_tin.tif", "metre")
    node_count = raster(DATA / "continuous_tin/t10_continuous_support_count.tif")
    native_valid = raster(DATA / "continuous_tin/t10_continuous_validity.tif").astype(bool)
    require(
        np.array_equal(native_valid, node_count >= 95)
        and np.array_equal(native_valid, np.isfinite(native_values)),
        "NATIVE_VALIDITY_IDENTITY_DRIFT",
    )
    require(
        float(native_valid.mean())
        == support["TARGET_VALID_FRACTION"]
        == decision["TARGET_VALID_FRACTION"],
        "TARGET_VALID_FRACTION_DRIFT",
    )
    require(
        int(native_valid.sum())
        == support["TARGET_VALID_CELL_COUNT"]
        == decision["TARGET_VALID_CELL_COUNT"],
        "TARGET_VALID_COUNT_DRIFT",
    )
    group = read(out / "m3_g01_group_manifest.json")
    if decision["GROUP_ELIGIBLE"]:
        require(
            decision["M3_R14_STATUS"] == "PASS_FIRST_REAL_GROUP_BUILT"
            and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 1,
            "ELIGIBILITY_DRIFT",
        )
        require(native_valid.mean() >= 0.95, "TARGET_GATE_DRIFT")
        vertical = read(out / "m3_g01_vertical_transform_contract.json")
        require(
            vertical["executed"] and vertical["empirical_vertical_correction"] is False,
            "VERTICAL_CONTRACT_DRIFT",
        )
        require(
            vertical["preregistration_sha256"]
            == receipt(DATA / "receipts/vertical_transform_preregistration.json")["sha256"],
            "VERTICAL_TRANSFORM_IDENTITY_DRIFT",
        )
        nmap = raster(DATA / "vertical/n_mapgeo2015.tif", "metre")
        hs = raster(DATA / "vertical/ellipsoidal_sirgas2000.tif", "metre")
        ht = raster(DATA / "vertical/ellipsoidal_wgs84.tif", "metre")
        negm = raster(DATA / "vertical/n_egm2008.tif", "metre")
        target = raster(DATA / "vertical/t10_egm2008.tif", "metre")
        require(
            np.array_equal(hs, native_values + nmap, equal_nan=True)
            and np.array_equal(target, ht - negm, equal_nan=True),
            "VERTICAL_PHYSICAL_IDENTITY_DRIFT",
        )
        base = raster(DATA / "fabdem/b10_fabdem_egm2008.tif", "metre")
        base_valid = raster(DATA / "fabdem/b10_validity.tif").astype(bool)
        require(np.array_equal(base_valid, np.isfinite(base)), "B10_VALIDITY_IDENTITY_DRIFT")
        require(
            float(base_valid[np.isfinite(target)].mean())
            == read(out / "m3_g01_fabdem_manifest.json")["FABDEM_STRICT_VALID_FRACTION"]
            >= 0.95,
            "FABDEM_GATE_DRIFT",
        )
        spectral = [
            raster(DATA / "sentinel/aligned" / f"{band}_reflectance.tif", "1")
            for band in ("B04", "B03", "B02", "B08")
        ]
        joint = np.logical_and.reduce([np.isfinite(a) for a in spectral])
        require(
            float(joint.mean())
            == read(out / "m3_g01_sentinel_manifest.json")["SENTINEL_4BAND_JOINT_VALID_FRACTION"]
            >= 0.95,
            "SENTINEL_GATE_DRIFT",
        )
        ndvi = raster(DATA / "sentinel/aligned/ndvi.tif", "1")
        expected_ndvi = (spectral[3] - spectral[0]) / (spectral[3] + spectral[0] + 1e-6)
        require(np.array_equal(ndvi, expected_ndvi, equal_nan=True), "NDVI_PHYSICAL_IDENTITY_DRIFT")
        package = DATA / "group" / r13.GROUP_ID
        for name, info in group["files"].items():
            require(
                receipt(package / name) == {k: info[k] for k in ("sha256", "bytes", "mtime_ns")},
                "GROUP_FILE_DRIFT",
            )
        with np.load(package / "m3_g01_input_7ch.npz", allow_pickle=False) as data:
            stack = data["input"]
            require(
                stack.shape == (7, 640, 640)
                and data["channel_order"].tolist() == r13.r12.r11.CHANNELS,
                "INPUT_STACK_SHAPE_ORDER_DRIFT",
            )
            require(
                set(np.unique(stack[6])).issubset({0.0, 1.0})
                and np.array_equal(stack[6], base_valid),
                "CHANNEL7_IDENTITY_DRIFT",
            )
            expected = np.stack([base, *spectral, ndvi, base_valid.astype(np.float64)])
            require(np.array_equal(stack, expected, equal_nan=True), "INPUT_CHANNEL_IDENTITY_DRIFT")
        with np.load(package / "m3_g01_target_t10_egm2008.npz", allow_pickle=False) as data:
            require(
                data["physical_unit"].item() == "metres"
                and np.array_equal(data["target"], target, equal_nan=True),
                "TARGET_ARRAY_IDENTITY_DRIFT",
            )
        with np.load(package / "m3_g01_target_validity.npz", allow_pickle=False) as data:
            require(
                np.array_equal(data["validity"], np.isfinite(target)), "TARGET_VALIDITY_ARRAY_DRIFT"
            )
        truth = np.isfinite(target) & base_valid
        with np.load(package / "m3_g01_rtarget.npz", allow_pickle=False) as data:
            require(
                data["physical_unit"].item() == "metres"
                and np.array_equal(data["validity"], truth),
                "R_TARGET_UNIT_MASK_DRIFT",
            )
            require(
                np.array_equal(data["r_target"][truth], (target - base)[truth]),
                "R_TARGET_PHYSICAL_IDENTITY_DRIFT",
            )
        require(
            group["target_centering"] is False
            and group["fitted_vertical_offset"] is False
            and group["split_assignment"] is None,
            "GROUP_SCIENTIFIC_CONTRACT_DRIFT",
        )
    else:
        require(
            decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0
            and group["arrays_materialized"] is False,
            "UNBUILT_GROUP_ELIGIBILITY_DRIFT",
        )
    package = DATA / "group" / r13.GROUP_ID
    require(
        read(package / "m3_g01_group_manifest.json") == group
        and read(package / "decision.json") == decision,
        "PACKAGE_MANIFEST_DRIFT",
    )
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "LAZ_DECODES": 0,
        "TIN_RECOMPUTATIONS": 0,
        "RASTER_RECOMPUTATIONS": 0,
        "SOURCE_MUTATIONS": 0,
        "MODEL_EXECUTIONS": 0,
        "authenticated_LAZ_count": len(sources),
        "authenticated_input_count": len(manifest["inputs"]),
        "GROUP_ARRAY_IDENTITIES_VERIFIED": decision["GROUP_ELIGIBLE"],
        "M3_R14_STATUS": decision["M3_R14_STATUS"],
        RESULT_KEY: digest,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--causal", action="store_true")
    parser.add_argument("--continuous", action="store_true")
    parser.add_argument("--workers", type=int, choices=(2, 4), default=2)
    parser.add_argument("--models", action="store_true")
    parser.add_argument("--vertical", action="store_true")
    parser.add_argument("--downstream", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(encode(verify()).decode())
        return
    inputs, frozen, sources = authenticate(initial=True)
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    save(
        DATA / "receipts/m3_g01_r13_input_authentication.json",
        {
            "HEAD": HEAD,
            "R13_result_sha256": r13.RESULT_SHA,
            "R13_status": "REJECT_GEOSAMPA_TIN_SUPPORT",
            "authenticated_source_count": 170,
            "historical_input_count": len(inputs),
            "source_redownloads": 0,
            "user_clarification": AMENDMENT,
        },
    )
    delivery = source_completeness(frozen, sources)
    print(
        json.dumps(
            {
                k: delivery[k]
                for k in (
                    "SOURCE_DELIVERY_COMPLETE",
                    "SOURCE_FOOTPRINT_COVERAGE_FRACTION",
                    "block_inside_global_Delaunay_domain",
                )
            }
        ),
        flush=True,
    )
    if args.audit:
        return
    if args.models:
        extraction = acquire_mapgeo2015_package()
        print(
            json.dumps(
                {
                    "source_installer": extraction["source_installer"],
                    "installer_executed": False,
                    "extracted_files": list(extraction["files"]),
                }
            ),
            flush=True,
        )
        return
    if args.vertical:
        build_vertical(frozen)
        return
    if args.downstream:
        base = build_fabdem(frozen)
        print(
            json.dumps({"FABDEM_STRICT_VALID_FRACTION": base["FABDEM_STRICT_VALID_FRACTION"]}),
            flush=True,
        )
        spectral = build_sentinel(frozen)
        print(
            json.dumps(
                {
                    "SENTINEL_4BAND_JOINT_VALID_FRACTION": spectral[
                        "SENTINEL_4BAND_JOINT_VALID_FRACTION"
                    ]
                }
            ),
            flush=True,
        )
        return
    if args.continuous:
        # Delivery/domain proof is complete; XY-only causal computation can run independently.
        if args.workers != 2:
            save(
                DATA / "receipts/continuous_execution_scheduling.json",
                {
                    "initial_worker_count": 2,
                    "resumed_worker_count": args.workers,
                    "reason": (
                        "Checkpoint restart for computational scheduling only; independent "
                        "chunk cores and all frozen scientific contract values unchanged"
                    ),
                    "scientific_adapter_changed": False,
                },
            )
        build_continuous(frozen, sources, delivery, args.workers)
        return
    build_causal(frozen, delivery)
    if args.causal:
        return
    if not delivery["SOURCE_DELIVERY_COMPLETE"]:
        print(
            encode(
                seal_result(
                    inputs,
                    frozen,
                    sources,
                    "REJECT_GEOSAMPA_ACQUISITION_GAPS",
                    (
                        "Frozen block has incomplete authenticated source delivery; no "
                        "interpolation across acquisition gaps"
                    ),
                )
            ).decode()
        )
        return
    native = build_continuous(frozen, sources, delivery, args.workers)
    if native["support"]["TARGET_VALID_FRACTION"] < 0.95:
        print(
            encode(
                seal_result(
                    inputs,
                    frozen,
                    sources,
                    "REJECT_GEOSAMPA_CONTINUOUS_MDT_SUPPORT",
                    (
                        "Complete-source continuous TIN did not reach the unchanged >=95% "
                        "target-valid fraction"
                    ),
                )
            ).decode()
        )
        return
    build_vertical(frozen)
    build_fabdem(frozen)
    build_sentinel(frozen)
    group = package_group(frozen)
    print(
        encode(
            seal_result(
                inputs,
                frozen,
                sources,
                "PASS_FIRST_REAL_GROUP_BUILT",
                (
                    "All frozen source, continuous target, vertical, strict FABDEM, "
                    "four-band Sentinel, physical array and provenance gates passed"
                ),
                group,
            )
        ).decode()
    )


if __name__ == "__main__":
    main()
