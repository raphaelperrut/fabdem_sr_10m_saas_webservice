"""Experimental S025 validation: fixed physical alpha, one frozen GeoSampa attempt."""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import design_sr_m3_intervention as design  # noqa: E402

frozen = design.frozen
confirm = design.diagnosis.confirm
ROOT = Path(__file__).resolve().parents[1]
HEAD = "20423f4f1138327e682018860ceadb1a55c27cfc"
DESIGN_SHA = "d0905d68452354cdbfad33b9c03d424ee4d8e182b5872320c2ca06f92f79ea65"
CHECKPOINT_SHA = "ea9564a698de06b7a6168711810c6c39a6094b13ed42e4daac258eff6ca87d67"
ALPHA = 0.25
OUT = Path("D:/teste_fathom_SR/S02-I16A-M3-SHRINKAGE-VALIDATION")
RESULT_KEY = "M3_SHRINKAGE_VALIDATION_RESULT_SHA256"
require, receipt, read, encode = frozen.require, frozen.receipt, frozen.read, frozen.encode


class BlockedError(RuntimeError):
    """Acquisition/build/support failure, never a scientific model rejection."""


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def baseline():
    require(frozen.git("rev-parse", "HEAD") == HEAD, "BASELINE_HEAD_MISMATCH")
    require(frozen.git("branch", "--show-current") == frozen.BRANCH, "BRANCH_MISMATCH")


def authenticate():
    baseline()
    require(
        receipt(design.OUT / "result_manifest.json")["sha256"] == DESIGN_SHA,
        "INTERVENTION_RESULT_SHA256_MISMATCH",
    )
    original = design.baseline
    try:
        design.baseline = baseline
        with contextlib.redirect_stdout(io.StringIO()):
            design.verify()
    finally:
        design.baseline = original
    manifest = read(design.OUT / "result_manifest.json")
    decision = read(design.OUT / "decision.json")
    contract = read(design.OUT / "m3_intervention_contract.json")
    require(
        decision["SELECTED_INTERVENTION"] == "M3_C2_S025"
        and decision["ALPHA"] == ALPHA
        and decision["INDEPENDENT_VALIDATION"] == "PENDING",
        "FROZEN_DESIGN_MISMATCH",
    )
    require(
        contract["ALPHA"] == ALPHA
        and contract["parent"]["sha256"] == CHECKPOINT_SHA
        and receipt(confirm.CHECKPOINT)["sha256"] == CHECKPOINT_SHA,
        "CHECKPOINT_OR_ALPHA_MISMATCH",
    )
    require(
        contract["composition"]["ordered_operations"][1]["application_count"] == 1,
        "SHRINKAGE_ORDER_MISMATCH",
    )
    require(
        contract["independent_block_protocol"]["max_block_acquisition_attempts"] == 1,
        "ATTEMPT_LIMIT_MISMATCH",
    )
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        inputs[(design.OUT / name).as_posix()] = expected
    for path in (
        design.OUT / "decision.json",
        design.OUT / "result_manifest.json",
        Path(__file__),
        ROOT / "tests/unit/test_sr_m3_shrinkage_validation.py",
    ):
        inputs[path.as_posix()] = receipt(path)
    return {
        "BASELINE_HEAD": HEAD,
        "INTERVENTION_RESULT_SHA256": DESIGN_SHA,
        "inputs": inputs,
        "contract": contract,
        "checkpoint_sha256": CHECKPOINT_SHA,
    }


def compose(base_m, residual_c2_m, alpha=ALPHA):
    """Experimental path only; input residual is ALREADY denormalized to metres."""
    require(alpha in (0.0, ALPHA, 1.0), "ALPHA_TUNING_FORBIDDEN")
    return frozen.compose(base_m, alpha * residual_c2_m)


def historical_regression():
    import numpy as np

    oracle = read(design.diagnosis.OUT / "m3_diag_shrinkage.json")
    results = {}
    for group in ("g01", "g02"):
        with np.load(
            confirm.OUT / "predictions" / f"{group}_confirm.npz", allow_pickle=False
        ) as cache:
            b, t, p, valid = (cache[k] for k in ("B0", "T10", "P", "paired_valid"))
            require(np.array_equal(compose(b, p, 0.0), b, equal_nan=True), "ALPHA_ZERO_IDENTITY")
            require(
                np.array_equal(compose(b, p, 1.0), cache["SR"], equal_nan=True),
                "ALPHA_ONE_IDENTITY",
            )
            metrics = frozen.pixel_metrics(compose(b, p), t, valid)
            require(
                metrics == oracle["domains"][f"{group}_CONFIRM"]["0.25"],
                "HISTORICAL_ALPHA025_REPLAY_MISMATCH",
            )
            results[group] = {
                "metrics": metrics,
                "alpha0_equals_B0": True,
                "alpha1_equals_original_C2": True,
                "new_model_forwards": 0,
            }
    value = {
        "role": "HISTORICAL_REGRESSION_DIAGNOSTICS_ONLY",
        "CONFIRM_consumed": True,
        "original_C2_rejection_remains_valid": True,
        "ALPHA": ALPHA,
        "groups": results,
        "DEV_stored_diagnostic_metrics": {
            g: oracle["domains"][f"{g}_DEV"]["0.25"] for g in ("g01", "g02")
        },
        "DEV_mode": "Existing stored metrics only; no cached DEV predictions exist; no new forward",
        "independent_validation": False,
    }
    save("historical_regression.json", value)
    return value


def load_adapter():
    path = ROOT / "scripts/build_sr_m3_second_real_group.py"
    spec = importlib.util.spec_from_file_location("s025_r15_isolated_adapter", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.DATA, module.OUT, module.HEAD = OUT / "independent_data", OUT / "build", HEAD
    return module


def bind(auth, path, expected=None):
    path = Path(path)
    actual = receipt(path)
    if expected:
        require(
            all(actual[k] == expected[k] for k in actual if k in expected),
            f"METADATA_DRIFT: {path}",
        )
    auth["inputs"][path.as_posix()] = actual


def exposure_ledger(auth):
    """Metadata only; exclude complete prior source domains conservatively."""
    import pyproj
    import rasterio
    import shapely
    from shapely.geometry import box, mapping
    from shapely.ops import transform

    records = []

    def add(identifier, bounds, crs, provenance):
        polygon = box(*bounds)
        if crs != "EPSG:31983":
            polygon = transform(
                pyproj.Transformer.from_crs(crs, 31983, always_xy=True).transform,
                shapely.segmentize(polygon, max(polygon.bounds[2] - polygon.bounds[0], 0.01) / 128),
            )
        records.append({"id": identifier, "geometry": mapping(polygon), "provenance": provenance})

    old_auth = read(confirm.TRAIN / "m3_input_authentication.json")
    for g in old_auth["groups"]:
        grid = g["grid"]
        add(
            g["group_id"],
            [grid[k] for k in ("xmin", "ymin", "xmax", "ymax")],
            grid["crs"],
            "Authenticated complete G01/G02 extent",
        )
    corpus_path = ROOT / "outputs/diagnostics/S02-I09-proxy-corpus/run05/proxy_corpus_manifest.json"
    bind(auth, corpus_path)
    source = read(corpus_path)["source"]
    source_path = Path(source["path"])
    bind(auth, source_path, source)
    # Header only, no elevation pixels: excludes the ENTIRE original proxy mosaic.
    with rasterio.open(source_path) as dataset:
        add(
            "PRE_M3_PROXY_MOSAIC_FULL_EXTENT",
            list(dataset.bounds),
            dataset.crs.to_string(),
            source_path.as_posix(),
        )
    proxy_root = ROOT / "outputs/diagnostics/S02-I13C-balanced-multisource-holdout/run03"
    for name in ("amapa", "rs"):
        path = proxy_root / f"source_group_geometry_{name}.json"
        bind(auth, path)
        g = read(path)
        affine = g["transform"]
        h, w = g["shape"]
        add(
            f"PRE_M3_PROXY_{name.upper()}_FULL_SOURCE_DOMAIN",
            [affine[2], affine[5] + h * affine[4], affine[2] + w * affine[0], affine[5]],
            g["CRS"],
            path.as_posix(),
        )
    roi_path = ROOT / "outputs/diagnostics/S02-I16A-real-30-to-10-transfer/run01/roi_manifest.json"
    bind(auth, roi_path)
    for row in read(roi_path):
        grid = row["grid"]
        a = grid["transform"]
        add(
            "I16A_" + row["name"],
            [a[2], a[5] + grid["height"] * a[4], a[2] + grid["width"] * a[0], a[5]],
            grid["crs"],
            roi_path.as_posix(),
        )
    # Complete recorded source supports of the historical controlled replay.
    for path in sorted(
        (ROOT / "outputs/diagnostics/S01-I06-controlled-replay").glob("roi_*/input_manifest.json")
    ):
        bind(auth, path)
        value = read(path)
        for index, grid in enumerate(
            [value["target_grid"], *[r["grid"] for r in value["forwards"]]]
        ):
            a = grid["transform"]
            add(
                f"I06_{path.parent.name}_{index}",
                [a[2], a[5] + grid["height"] * a[4], a[2] + grid["width"] * a[0], a[5]],
                grid["crs"],
                path.as_posix(),
            )
    require(len(records) >= 15, "INCOMPLETE_EXPOSURE_LEDGER")
    value = {
        "crs": "EPSG:31983",
        "records": records,
        "scope": (
            "Full original proxy mosaic, full Amapa/RS proxy source geometries, "
            "historical I06 supports, nine I16A real-transfer ROIs and full "
            "G01/G02. Pre-M3 geographic source domains are excluded "
            "conservatively. No PEC or I15 targets/predictions read."
        ),
        "scientific_pixel_reads_for_ledger": 0,
    }
    save("exposure_ledger.json", value)
    return shapely.union_all([shapely.geometry.shape(r["geometry"]) for r in records])


def rank_key(distance, clearance, laz_count, new_tile_cost, x, y):
    return (-distance, -clearance, laz_count, new_tile_cost, x, y)


def select_block(adapter, auth, exposed):
    from zipfile import ZipFile

    import numpy as np
    import pyproj
    import shapely
    from shapely.geometry import mapping
    from shapely.ops import transform

    parent = frozen.DIAG / "S02-I16A-M3-R15-second-real-target-group/run01"
    path = parent / "m3_g02_candidate_inventory.json"
    bind(auth, path, read(parent / "result_manifest.json")["artifacts"][path.name])
    inventory = read(path)
    for p, expected in inventory["inputs"].items():
        bind(auth, p, expected)
    sheets, articulation, footprint, items, scenes, metadata = adapter.geographic_inputs()
    for p in metadata:
        bind(auth, p)
    r3 = adapter.r14.r13.r12.r11.r10.r3
    cache_path = r3.OUT / "fabdem_v1_2_tile_manifest.json"
    bind(auth, cache_path)
    archive = read(cache_path)["archives"]["S30W050-S20W040_FABDEM_V1-2.zip"]
    archive_path = Path(archive["source"]["destination"])
    bind(auth, archive_path, archive["file"])
    with ZipFile(archive_path) as stream:
        cached_members = set(stream.namelist())
    minimum = auth["contract"]["independent_block_protocol"][
        "minimum_edge_distance_from_exposed_domains_m"
    ]
    best_distance, finalists, feasible = -1.0, [], 0
    # R15's complete 10m inventory is a lossless superset: it already excludes G01,
    # which is also mandatory here. Filter every entry against the COMPLETE ledger.
    for row in inventory["enumeration"]:
        y = row["y"]
        for left, right in row["x_runs_inclusive_step10"]:
            xs = np.arange(left, right + 1, 10)
            candidates = shapely.box(xs, y, xs + 6400, y + 6400)
            distances = shapely.distance(candidates, exposed)
            keep = distances >= minimum
            feasible += int(keep.sum())
            if keep.any():
                local = float(distances[keep].max())
                if local > best_distance:
                    best_distance, finalists = local, []
                if local == best_distance:
                    finalists.extend((int(x), y) for x in xs[keep & (distances == local)])
    if not finalists:
        raise BlockedError("NO_UNEXPOSED_GEOGRAPHIC_BLOCK_AVAILABLE")
    # Frozen cache inventory; the authenticated regional archive already contains all
    # FABDEM tiles covering this municipal footprint. New network-tile cost is zero.
    ranks = []
    for x, y in finalists:
        block = shapely.box(x, y, x + 6400, y + 6400)
        require(shapely.covers(footprint, block), "INVENTORY_FOOTPRINT_MISMATCH")
        ids = sorted(k for k, g in sheets.items() if g.intersection(block).area > 0)
        clearance = block.distance(articulation.boundary)
        ranks.append((rank_key(best_distance, clearance, len(ids), 0, x, y), ids))
    ranks.sort()
    key, ids = ranks[0]
    x, y = key[-2:]
    block = shapely.box(x, y, x + 6400, y + 6400)
    selected_item = next(i for i, scene in zip(items, scenes, strict=True) if scene.covers(block))
    geographic = transform(
        pyproj.Transformer.from_crs(31983, 4326, always_xy=True).transform,
        shapely.segmentize(block, 10),
    )
    lon0, lat0, lon1, lat1 = geographic.bounds
    tiles = sorted(
        f"S{abs(lat):03d}W{abs(lon):03d}"
        for lat in range(math.floor(lat0 - 1 / 3600), math.floor(lat1 + 1 / 3600) + 1)
        for lon in range(math.floor(lon0 - 1 / 3600), math.floor(lon1 + 1 / 3600) + 1)
    )
    require(
        all(r3.official_filename(tile) in cached_members for tile in tiles),
        "FROZEN_ZERO_NEW_FABDEM_COST_NOT_PROVEN",
    )
    frozen_block = {
        "HEAD": HEAD,
        "block_id": f"E{x}_N{y}",
        "group_id": f"M3_S025_INDEPENDENT_CONFIRM_GEOSAMPA_E{x}_N{y}",
        "role": "EVALUATION_ONLY_NOT_G03_TRAINING",
        "crs": "EPSG:31983",
        "xmin": x,
        "ymin": y,
        "xmax": x + 6400,
        "ymax": y + 6400,
        "shape": [640, 640],
        "area_m2": 40960000,
        "resolution_m": 10,
        "affine": [10, 0, x, 0, -10, y + 6400],
        "SPLIT": "INDEPENDENT_CONFIRM_ONLY",
        "target_articulation_ids": ids,
        "required_LAZ_ids": ids,
        "required_fabdem_tile_ids": tiles,
        "required_source_files": [
            {
                "articulation_id": c,
                "filename": c + ".zip",
                "url": adapter.r14.r13.r12.r11.download_url(c),
            }
            for c in ids
        ],
        "Sentinel_search_geometry": mapping(geographic),
        "Sentinel_selected_item": selected_item,
        "minimum_distance_to_exposure_m": best_distance,
        "exposure_ledger_sha256": receipt(OUT / "exposure_ledger.json")["sha256"],
        "ranking": list(key),
        "scientific_selection_reads": 0,
        "membership": [
            {
                "patch_id": f"r{r}_c{c}",
                "core_rc": [r, c, r + 128, c + 128],
                "input_rc": [r - 16, c - 16, r + 144, c + 144],
            }
            for r in range(0, 640, 128)
            for c in range(0, 640, 128)
        ],
        "source_inventory_sha256": receipt(path)["sha256"],
        "FABDEM_cache_archive_sha256": receipt(archive_path)["sha256"],
        "feasible_metadata_candidates": feasible,
        "attempt_budget": 1,
    }
    save("independent_block_contract.json", frozen_block)
    print(
        f"FROZEN independent block {frozen_block['block_id']} "
        f"distance={best_distance} LAZ={len(ids)}",
        flush=True,
    )
    return frozen_block


def acquire_build(adapter, block, auth, exposed):
    import shapely
    from shapely.geometry import box

    save(
        "block_attempt_claim.json",
        {
            "block_id": block["block_id"],
            "attempt": 1,
            "block_contract_sha256": receipt(OUT / "independent_block_contract.json")["sha256"],
            "candidate": "M3_C2_S025",
            "checkpoint_sha256": CHECKPOINT_SHA,
            "ALPHA": ALPHA,
            "automatic_retry_or_fallback_block": False,
        },
    )
    first = block["required_source_files"][0]
    entry = {
        "articulation_id": first["articulation_id"],
        "filename": f"MDT_{first['articulation_id']}_1000.laz",
        "parent_filename": first["filename"],
        "official_url": first["url"].replace("downloadIfr.aspx", "downloadArquivo.aspx"),
    }
    source_adapter = adapter.local_module(Path(adapter.r14.r13.r12.__file__), "s025_first_source")
    try:
        # Fail on the first unavailable REQUIRED file, without queuing hundreds of
        # futile requests. It is part of the one frozen block attempt, not a new probe block.
        probe = source_adapter.acquire_one(entry, block)
        save("official_source_probe.json", {"status": "PASS", "source": probe})
        sources = adapter.acquire(block)
    except Exception as exc:
        save(
            "official_source_failure.json",
            {
                "block_id": block["block_id"],
                "required_first_source": entry,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "transport": (
                    "unchanged R12 official route; timeout(20,90); no redirects/mirror/fallback"
                ),
            },
        )
        raise BlockedError("OFFICIAL_MDT_REQUIRED_FILE_ACQUISITION_FAILED: " + str(exc)) from exc
    old_manifest_paths = [
        adapter.r14.r13.r12.OUT / "m3_g01_geosampa_laz_manifest.json",
        frozen.DIAG / "S02-I16A-M3-R15-second-real-target-group/run01/m3_g02_source_manifest.json",
    ]
    prior_boxes = []
    for path in old_manifest_paths:
        bind(auth, path)
        prior_boxes.extend(box(*r["bounds"]) for r in read(path)["sources"])
    new_support = shapely.union_all([box(*r["bounds"]) for r in sources])
    old_support = shapely.union_all(prior_boxes)
    proof = {
        "method": (
            "Conservative superset: all decoded source-file XY bounds, containing"
            " every indexed point and hence every TIN triangle used by the "
            "certified adapter"
        ),
        "new_source_bounds_disjoint_exposed_domains": new_support.disjoint(exposed),
        "new_source_bounds_disjoint_prior_G01_G02_source_support": new_support.disjoint(
            old_support
        ),
        "source_file_count": len(sources),
    }
    save("target_source_support_independence.json", proof)
    if not all(
        proof[k]
        for k in (
            "new_source_bounds_disjoint_exposed_domains",
            "new_source_bounds_disjoint_prior_G01_G02_source_support",
        )
    ):
        raise BlockedError("TARGET_CONTRIBUTING_SUPPORT_INDEPENDENCE_NOT_PROVEN")
    for row in sources:
        for key in ("path", "parent_archive"):
            p = Path(row[key])
            if not p.is_relative_to(OUT):
                bind(auth, p)
    phases = {}
    try:
        delivery = adapter.delivery_audit(block, sources)
        phases["delivery"] = delivery["SOURCE_DELIVERY_COMPLETE"]
        if not phases["delivery"]:
            raise BlockedError("OFFICIAL_MDT_DELIVERY_COVERAGE_INSUFFICIENT")
        target = adapter.native_target(block, sources, delivery)
        phases["target_valid_fraction"] = target["support"]["TARGET_VALID_FRACTION"]
        if phases["target_valid_fraction"] < 0.95:
            raise BlockedError("TARGET_CONSTRUCTION_SUPPORT_BELOW_FROZEN_95PCT")
        adapter.vertical_target(block)
        base = adapter.fabdem_target(block)
        phases["FABDEM_valid_fraction"] = base["FABDEM_STRICT_VALID_FRACTION"]
        if phases["FABDEM_valid_fraction"] < 0.95:
            raise BlockedError("FABDEM_STRICT_SUPPORT_BELOW_FROZEN_95PCT")
        sentinel = adapter.sentinel_target(block)
        phases["Sentinel_valid_fraction"] = sentinel["SENTINEL_4BAND_JOINT_VALID_FRACTION"]
        if phases["Sentinel_valid_fraction"] < 0.95:
            raise BlockedError("SENTINEL_SUPPORT_BELOW_FROZEN_95PCT")
        # Register raw dependencies authenticated by the reused scientific adapters.
        for tile in base["tiles"]:
            for key in ("source", "parent_archive"):
                bind(auth, tile[key]["path"], tile[key])
        for source in sentinel["sources"]:
            bind(auth, source["source_file"]["path"], source["source_file"])
        vertical = read(adapter.OUT / "m3_g02_vertical_transform_contract.json")
        for key in ("MAPGEO2015", "EGM2008"):
            item = vertical[key]
            if "path" in item:
                bind(auth, item["path"], item)
        save(
            "independent_build_manifest.json",
            {
                "status": "BUILT",
                "phases": phases,
                "block_id": block["block_id"],
                "pipeline": "unmodified isolated R15/R14 functions",
                "compatibility_filenames": (
                    "g02 names belong only to this new OUT/build and "
                    "OUT/independent_data; original G02 is untouched"
                ),
            },
        )
        return phases
    except Exception as exc:
        if not (OUT / "independent_build_manifest.json").exists():
            save(
                "independent_build_manifest.json",
                {
                    "status": "BLOCKED",
                    "phases": phases,
                    "block_id": block["block_id"],
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
            )
        if isinstance(exc, BlockedError):
            raise
        raise BlockedError(
            "INDEPENDENT_BLOCK_BUILD_INFRASTRUCTURE_OR_SUPPORT_FAILURE: " + str(exc)
        ) from exc


def read_built_group(adapter, block):
    rasters = [
        adapter.DATA / "vertical/t10_egm2008.tif",
        adapter.DATA / "fabdem/g02_b10_fabdem_egm2008.tif",
    ]
    rasters += [
        adapter.DATA / "sentinel/aligned" / name
        for name in (
            "B04_reflectance.tif",
            "B03_reflectance.tif",
            "B02_reflectance.tif",
            "B08_reflectance.tif",
            "ndvi.tif",
        )
    ]
    group = {
        "group_id": block["group_id"],
        "short": "independent",
        "grid": block,
        "rasters": [p.as_posix() for p in rasters],
    }
    original = frozen.allowed_read
    try:
        frozen.allowed_read = lambda split: require(
            split == "S025_INDEPENDENT", "READ_SCOPE_MISMATCH"
        )
        arrays = frozen.read_region(group, "S025_INDEPENDENT", [0, 0, 640, 640])
    finally:
        frozen.allowed_read = original
    return group, arrays


def native_support_audit(group, block, auth):
    """Actual four-cell bilinear source-stencil union; coordinates only, no fitting."""
    import numpy as np
    import pyproj
    import rasterio

    records = []
    old_groups = read(confirm.TRAIN / "m3_input_authentication.json")["groups"]
    datasets = []
    base = read(OUT / "build/m3_g02_fabdem_manifest.json")
    sentinel = read(OUT / "build/m3_g02_sentinel_manifest.json")
    datasets += [("FABDEM", t["source"]["path"]) for t in base["tiles"]]
    datasets += [(r["band"], r["source_file"]["path"]) for r in sentinel["sources"]]
    for name, path in datasets:
        with rasterio.open(path) as source:
            transform = ~source.transform
            operation = pyproj.Transformer.from_crs(block["crs"], source.crs, always_xy=True)

            def cells(grid, operation=operation, transform=transform):
                rows, cols = np.indices((640, 640))
                xx, yy = operation.transform(
                    grid["xmin"] + (cols + 0.5) * 10, grid["ymax"] - (rows + 0.5) * 10
                )
                cc, rr = transform * (xx, yy)
                cc, rr = np.floor(cc - 0.5).astype(np.int64), np.floor(rr - 0.5).astype(np.int64)
                points = np.concatenate(
                    [
                        np.column_stack(((rr + dr).ravel(), (cc + dc).ravel()))
                        for dr, dc in ((0, 0), (0, 1), (1, 0), (1, 1))
                    ]
                )
                # Pairs prevent aliasing when an old group is outside this source grid.
                return np.unique(
                    np.ascontiguousarray(points).view([("r", "<i8"), ("c", "<i8")]).ravel()
                )

            current = cells(block)
            for old in old_groups:
                shared = int(np.intersect1d(current, cells(old["grid"]), assume_unique=True).size)
                records.append(
                    {
                        "source": name,
                        "old_group": old["group_id"],
                        "shared_conservative_native_cells": shared,
                    }
                )
                if shared:
                    raise BlockedError("NATIVE_BILINEAR_SOURCE_SUPPORT_OVERLAP")
        bind(auth, path)
    save(
        "native_source_support_independence.json",
        {
            "records": records,
            "PASS": True,
            "zero_weight_neighbors_conservatively_included": True,
            "pixel_values_used_for_audit": False,
        },
    )


def gate_results(diagnostics, seam_results, deterministic, nonfinite, thresholds):
    structure = {
        key: {
            **v,
            "PASS": v["support"] > 0
            and v["SR_MAE"]
            <= (1 + thresholds["structural"]["max_relative_regression"]) * v["B0_MAE"],
        }
        for key, v in diagnostics["structural"].items()
    }
    hydro = {}
    for part in ("all", "interior"):
        b, s = diagnostics["hydro"]["B0"][part], diagnostics["hydro"]["SR"][part]
        hydro[part] = {
            "B0": b,
            "S025": s,
            "PASS": b["support"] == s["support"]
            and b["support"] > 0
            and all(s[k] <= b[k] for k in ("new_robust_pit", "downslope_order_loss")),
        }
    periodic = {}
    for axis, values in diagnostics["long_axis_640"].items():
        for period, value in values["SR"]["mode_amplitude_m"].items():
            delta = value - values["B0"]["mode_amplitude_m"][period]
            periodic[f"{axis}/{period}"] = {
                "delta_amplitude_m": delta,
                "PASS": delta <= thresholds["periodicity_gate_f"]["max_mode_amplitude_increase_m"],
            }
    phase = diagnostics["phase"]
    identity = diagnostics["identity_LOW"]
    phase_ok = (
        phase["mean"] <= thresholds["phase_consistency"]["max_mean_abs_m"]
        and phase["p95"] <= thresholds["phase_consistency"]["max_p95_abs_m"]
    )
    identity_ok = (
        identity["support"] > 0
        and identity["mean"] <= thresholds["identity"]["max_mean_abs_m"]
        and identity["p95"] <= thresholds["identity"]["max_p95_abs_m"]
    )
    return {
        "structural": structure,
        "hydrological": hydro,
        "periodicity": periodic,
        "seams": seam_results,
        "phase": {**phase, "PASS": phase_ok},
        "identity": {**identity, "PASS": identity_ok},
        "technical": {
            "deterministic": deterministic,
            "nonfinite_count": nonfinite,
            "PASS": deterministic and nonfinite == 0,
        },
        "all_applicable_PASS": all(v["PASS"] for v in structure.values())
        and all(v["PASS"] for v in hydro.values())
        and all(v["PASS"] for v in periodic.values())
        and all(v["status"] == "PASS" for v in seam_results)
        and phase_ok
        and identity_ok
        and deterministic
        and nonfinite == 0,
    }


def evaluate(adapter, block, auth):
    import numpy as np

    import ablate_sr_tiling_merge as seam_operator

    group, (x, t, v) = read_built_group(adapter, block)
    native_support_audit(group, block, auth)
    # Required support qualification before any new model output. No fallback block.
    try:
        qualification = frozen.strip_diagnostics(
            {**group, "short": "g01"},
            x[0],
            t,
            v,
            np.zeros_like(t),
            np.zeros_like(t),
            [0, 0, 640, 640],
        )
        frozen.strip_diagnostics(
            {**group, "short": "g02"},
            x[0],
            t,
            v,
            np.zeros_like(t),
            np.zeros_like(t),
            [0, 0, 640, 640],
        )
        require(
            qualification["hydro"]["B0"]["all"]["support"] > 0
            and qualification["hydro"]["B0"]["interior"]["support"] > 0
            and qualification["identity_LOW"]["support"] > 0,
            "MISSING_REQUIRED_HYDRO_OR_LOW_SUPPORT",
        )
    except Exception as exc:
        raise BlockedError("MISSING_REQUIRED_FROZEN_EVALUATION_SUPPORT: " + str(exc)) from exc
    model_auth = read(confirm.OUT / "m3_confirm_authentication.json")
    torch, model, device = confirm.load_model(model_auth)
    count = [0]

    def hook(module, args):
        require(not module.training and not torch.is_grad_enabled(), "TRAINING_FORBIDDEN")
        count[0] += 1

    handle = model.register_forward_pre_hook(hook)
    norm = model_auth["normalization"]
    predictions = [
        frozen.infer(model, x, norm, [0, 0, 640, 640], device, phase=phase)
        for phase in (0, 0, 64, 64)
    ]
    handle.remove()
    require(count[0] == 122, "REGISTERED_CONFIRMATION_PASS_COUNT_MISMATCH")
    p, repeat, shifted, shifted_repeat = predictions
    deterministic = np.array_equal(p, repeat) and np.array_equal(shifted, shifted_repeat)
    nonfinite = int(sum((~np.isfinite(a)).sum() for a in predictions))
    if nonfinite:
        return {
            "model_output_failure": "NONFINITE_OUTPUT",
            "nonfinite_count": nonfinite,
            "status": "REJECT_M3_SHRINKAGE_INDEPENDENT_CONFIRM",
        }
    correction, phase_correction = ALPHA * p, ALPHA * shifted
    sr = compose(x[0], p)
    b0, candidate = frozen.pixel_metrics(x[0], t, v), frozen.pixel_metrics(sr, t, v)
    dx = frozen.strip_diagnostics(
        {**group, "short": "g01"}, x[0], t, v, correction, phase_correction, [0, 0, 640, 640]
    )
    dy = frozen.strip_diagnostics(
        {**group, "short": "g02"}, x[0], t, v, correction, phase_correction, [0, 0, 640, 640]
    )
    dx["long_axis_640"] = {"x": dx["long_axis_640"], "y": dy["long_axis_640"]}
    dx["status"] = "FULL_640_BLOCK_R0_PER_BLOCK_GATES_APPLICABLE"
    comparisons = []
    for axis in ("x", "y"):
        for coordinates in ([128, 256, 384, 512], [128], [256], [384], [512]):
            comparisons.append(
                {
                    "axis": axis,
                    "coordinates": coordinates,
                    **seam_operator.seam_comparison(
                        seam_operator.anchor.boundary_metrics(
                            np.where(v, x[0] - t, np.nan), coordinates, axis
                        ),
                        seam_operator.anchor.boundary_metrics(
                            np.where(v, sr - t, np.nan), coordinates, axis
                        ),
                        0.01,
                    ),
                }
            )
    gates = gate_results(
        dx,
        comparisons,
        deterministic,
        nonfinite,
        auth["contract"]["acceptance"]["per_block_frozen_gates"],
    )
    error0, error1 = (x[0] - t)[v], (sr - t)[v]
    magnitude = design.diagnosis.magnitude_bins((t - x[0])[v], correction[v])
    amplitudes = {
        "R_target": design.diagnosis.describe((t - x[0])[v]),
        "P_C2_m": design.diagnosis.describe(p[v]),
        "P_S025_m": design.diagnosis.describe(correction[v]),
    }
    status = (
        "PASS_M3_SHRINKAGE_INDEPENDENT_CONFIRM"
        if deterministic
        and candidate["MAE"] < b0["MAE"]
        and candidate["RMSE"] <= b0["RMSE"]
        and gates["all_applicable_PASS"]
        else "REJECT_M3_SHRINKAGE_INDEPENDENT_CONFIRM"
    )
    value = {
        "status": status,
        "B0": b0,
        "S025": candidate,
        "absolute_MAE_improvement_m": b0["MAE"] - candidate["MAE"],
        "absolute_RMSE_improvement_m": b0["RMSE"] - candidate["RMSE"],
        "relative_MAE_improvement": confirm.relative(b0["MAE"], candidate["MAE"]),
        "relative_RMSE_improvement": confirm.relative(b0["RMSE"], candidate["RMSE"]),
        "fraction_pixels_improved": float((np.abs(error1) < np.abs(error0)).mean()),
        "amplitudes": amplitudes,
        "error_by_true_residual_magnitude": magnitude,
        "gates": gates,
        "diagnostics": dx,
        "determinism": deterministic,
        "nonfinite_count": nonfinite,
        "registered_parent_model_forwards": count[0],
        "independent_assessments": 1,
        "valid_fractions": {
            "target": float(np.isfinite(t).mean()),
            "B10": float(np.isfinite(x[0]).mean()),
            "paired": float(v.mean()),
            "Sentinel": float(np.isfinite(x[1:6]).all(axis=0).mean()),
        },
    }
    for name, array, units in (
        ("B0", x[0], "metre"),
        ("T10", t, "metre"),
        ("P_C2", p, "metre"),
        ("P_S025", correction, "metre"),
        ("SR_S025", sr, "metre"),
        ("E0", x[0] - t, "metre"),
        ("E1", sr - t, "metre"),
        ("paired_valid", v.astype("uint8"), "1"),
    ):
        adapter.r14.write_derived_tif(
            OUT / "diagnostic_rasters" / (name + ".tif"),
            array,
            block,
            units,
            np.nan if units == "metre" else None,
        )
    save("validation_metrics.json", value)
    return value


def base_decision():
    return {
        "M3_SHRINKAGE_VALIDATION_STATUS": "BLOCKED_INDEPENDENT_VALIDATION",
        "BASELINE_HEAD": HEAD,
        "INTERVENTION_RESULT_SHA256": DESIGN_SHA,
        "CHECKPOINT_SHA256": CHECKPOINT_SHA,
        "ALPHA": ALPHA,
        "INDEPENDENT_BLOCK_ID": None,
        "INDEPENDENT_BLOCK_VALID_FRACTIONS": None,
        "B0_MAE": None,
        "S025_MAE": None,
        "B0_RMSE": None,
        "S025_RMSE": None,
        "RELATIVE_MAE_IMPROVEMENT": None,
        "RELATIVE_RMSE_IMPROVEMENT": None,
        "STRUCTURAL_GATE_RESULTS": None,
        "HYDROLOGICAL_GATE_RESULTS": None,
        "DETERMINISM_STATUS": "NOT_RUN",
        "EARLIEST_BLOCKER": None,
        "TRAINING_STEPS": 0,
        "OPTIMIZER_STEPS": 0,
        "PEC_READS": 0,
        "I15_NEW_READS": 0,
        "PRODUCTION_CHANGE": False,
        "ORIGINAL_C2_REJECTION_REMAINS_VALID": True,
        "HISTORICAL_CONFIRM_CONSUMED": True,
        "ALPHA_TUNING_STEPS": 0,
        "SOURCE_FAMILY_GENERALIZATION": "NOT_TESTED",
        "INDEPENDENT_BLOCK_ACQUISITION_ATTEMPTS": 0,
        "NEXT_STAGE": "STOP_REPORT_FAILURE",
    }


def seal(decision, inputs):
    for path, expected in inputs.items():
        require(receipt(path) == expected, f"IMMUTABLE_INPUT_MUTATION: {path}")
    files = {
        p.relative_to(OUT).as_posix(): receipt(p) for p in sorted(OUT.rglob("*")) if p.is_file()
    }
    save("result_manifest.json", {"decision": decision, "inputs": inputs, "artifacts": files})
    save("decision.json", {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]})


def run():
    require(not OUT.exists(), "VALIDATION_OUTPUT_EXISTS_NO_SECOND_BLOCK_OR_AUTOMATIC_RETRY")
    auth = authenticate()
    save("authentication_manifest.json", auth)
    save(
        "implementation_contract.json",
        {
            "candidate": "M3_C2_S025",
            "ALPHA": ALPHA,
            "physical_composition": auth["contract"]["composition"],
            "design_contract_sha256": receipt(design.OUT / "m3_intervention_contract.json")[
                "sha256"
            ],
            "independent_passes": [
                "canonical",
                "canonical_repeat",
                "control64",
                "control64_repeat",
            ],
            "attempt_budget": 1,
            "training_steps": 0,
            "production_change": False,
        },
    )
    decision = base_decision()
    phase = "HISTORICAL_REGRESSION"
    try:
        historical_regression()
        phase = "EXPOSURE_LEDGER_AND_METADATA_SELECTION"
        adapter = load_adapter()
        exposed = exposure_ledger(auth)
        block = select_block(adapter, auth, exposed)
        decision["INDEPENDENT_BLOCK_ID"] = block["block_id"]
        phase = "OFFICIAL_SOURCE_ACQUISITION_AND_BUILD"
        decision["INDEPENDENT_BLOCK_ACQUISITION_ATTEMPTS"] = 1
        acquire_build(adapter, block, auth, exposed)
        phase = "SUPPORT_AUDIT_AND_FROZEN_INDEPENDENT_EVALUATION"
        result = evaluate(adapter, block, auth)
        decision["M3_SHRINKAGE_VALIDATION_STATUS"] = result["status"]
        if "B0" in result:
            decision.update(
                {
                    "INDEPENDENT_BLOCK_VALID_FRACTIONS": result["valid_fractions"],
                    "B0_MAE": result["B0"]["MAE"],
                    "S025_MAE": result["S025"]["MAE"],
                    "B0_RMSE": result["B0"]["RMSE"],
                    "S025_RMSE": result["S025"]["RMSE"],
                    "RELATIVE_MAE_IMPROVEMENT": result["relative_MAE_improvement"],
                    "RELATIVE_RMSE_IMPROVEMENT": result["relative_RMSE_improvement"],
                    "STRUCTURAL_GATE_RESULTS": result["gates"]["structural"],
                    "HYDROLOGICAL_GATE_RESULTS": result["gates"]["hydrological"],
                    "DETERMINISM_STATUS": "PASS" if result["determinism"] else "FAIL",
                }
            )
        else:
            save("validation_metrics.json", result)
        if result["status"] == "PASS_M3_SHRINKAGE_INDEPENDENT_CONFIRM":
            decision["NEXT_STAGE"] = "S02_I16A_M3_POST_FREEZE_EXTERNAL_CHECKS"
        else:
            decision["EARLIEST_BLOCKER"] = (
                "MODEL_OUTPUT_NONFINITE"
                if "B0" not in result
                else "FROZEN_INDEPENDENT_ACCEPTANCE_GATES_FAILED"
            )
    except Exception as exc:
        decision["M3_SHRINKAGE_VALIDATION_STATUS"] = "BLOCKED_INDEPENDENT_VALIDATION"
        decision["EARLIEST_BLOCKER"] = str(exc)
        decision["FAILURE_PHASE"] = phase
        decision["FAILURE_KIND"] = (
            "ACQUISITION_CONSTRUCTION_SUPPORT_OR_INFRASTRUCTURE_NOT_MODEL_REJECTION"
        )
        save(
            "failure.json",
            {
                "phase": phase,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "second_block_attempted": False,
            },
        )
        for name in (
            "independent_block_contract.json",
            "independent_build_manifest.json",
            "validation_metrics.json",
        ):
            if not (OUT / name).exists():
                save(
                    name,
                    {
                        "status": "NOT_COMPLETED",
                        "reason": str(exc),
                        "phase": phase,
                        "scientific_metrics": None,
                    },
                )
    save("final_input_authentication.json", {"inputs": auth["inputs"]})
    seal(decision, auth["inputs"])
    print(
        json.dumps(
            {
                "status": decision["M3_SHRINKAGE_VALIDATION_STATUS"],
                "block": decision["INDEPENDENT_BLOCK_ID"],
                "earliest_blocker": decision["EARLIEST_BLOCKER"],
            }
        ),
        flush=True,
    )


def verify():
    baseline()
    manifest, decision = read(OUT / "result_manifest.json"), read(OUT / "decision.json")
    require(
        decision
        == {**manifest["decision"], RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
        "RESULT_SEAL_MISMATCH",
    )
    require(
        decision["INTERVENTION_RESULT_SHA256"] == DESIGN_SHA
        and decision["CHECKPOINT_SHA256"] == CHECKPOINT_SHA
        and decision["ALPHA"] == 0.25,
        "FROZEN_ANCHOR_MISMATCH",
    )
    for path, expected in manifest["inputs"].items():
        require(receipt(path) == expected, f"INPUT_DRIFT: {path}")
    for name, expected in manifest["artifacts"].items():
        require(receipt(OUT / name) == expected, f"ARTIFACT_DRIFT: {name}")
    require(
        all(
            decision[k] == 0
            for k in (
                "TRAINING_STEPS",
                "OPTIMIZER_STEPS",
                "PEC_READS",
                "I15_NEW_READS",
                "ALPHA_TUNING_STEPS",
            )
        )
        and not decision["PRODUCTION_CHANGE"],
        "ISOLATION_FAILURE",
    )
    require(decision["INDEPENDENT_BLOCK_ACQUISITION_ATTEMPTS"] <= 1, "SECOND_BLOCK_FORBIDDEN")
    print(
        json.dumps(
            {
                "verify": "PASS",
                "status": decision["M3_SHRINKAGE_VALIDATION_STATUS"],
                "result_sha256": decision[RESULT_KEY],
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify()
    else:
        run()


if __name__ == "__main__":
    main()
