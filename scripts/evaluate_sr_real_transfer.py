#!/usr/bin/env python3
"""I16A: real transfer, frozen comparators, no conditioning or reference values.

Exclusive-create execution. Verification only reads bytes/receipts; it never
loads weights, opens reference bands, downloads assets or modifies products.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
for _env in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_env] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.warp import reproject, transform_bounds  # noqa: E402
from rasterio.windows import Window, from_bounds  # noqa: E402

import ablate_sr_tiling_merge as frozen  # noqa: E402
import build_sr_proxy_corpus as corpus  # noqa: E402
import establish_sr_scientific_baseline as science  # noqa: E402
import train_sr_proxy_m1 as training  # noqa: E402
from dtm_sr.application.processing.tiling import (  # noqa: E402
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
    _finalize_merge,
    _merge_tile_output,
)
from dtm_sr.ml.pytorch_model_runner import (  # noqa: E402
    PyTorchModelRunner,
    PyTorchModelRunnerConfig,
)

ROOT = science.ROOT
OUT = ROOT / "outputs/diagnostics/S02-I16A-real-30-to-10-transfer/run01"
STORAGE = Path("D:/teste_fathom_SR/S02-I16A/run01")
REPORT = ROOT / "docs/V1_1_S02_REAL_30_TO_10_TRANSFER.md"
BASELINE = "6eb279e20443618d338adeb5fa10d332dc0abb82"
SOURCE = Path("D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif")
SOURCE_SHA = "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"
CHECKPOINTS = {
    "M2": (
        Path("D:/teste_fathom_SR/S02-I14B/run01/selected_checkpoint.pt"),
        "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f",
    ),
    "M1": (
        training.OUTPUT / "run01/selected_checkpoint.pt",
        "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e",
    ),
    "LEGACY": (
        ROOT / "models/deepdem_model.ckpt",
        "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd",
    ),
}
I15 = ROOT / "outputs/diagnostics/S02-I15-one-shot-balanced-proxy-holdout/run01"
SENTINEL_CONTRACT = corpus.OUTPUT / "sentinel_selection_contract.json"
NORMALIZATION = corpus.OUTPUT / "run05/normalization_v1.json"
ROI_NAMES = (
    "ocean_core",
    "flat_land",
    "moderate_slope",
    "steep_rough",
    "valley_like",
    "historical_positive_extreme",
    "historical_south_edge_interior",
    "historical_south_edge_boundary",
    "multichunk_control",
)
MODELS = ("LEGACY", "M1", "M2")
NODATA = -9999.0
read, write, sha = science.read, science.write, science.sha


def require(ok, message):
    if not ok:
        raise ValueError(message)


def receipt(path):
    return {**science.identity(path), "mtime_ns": Path(path).stat().st_mtime_ns}


def check_receipt(item):
    path = Path(item["path"])
    require(path.is_file(), "MISSING_RECEIPT_FILE: " + str(path))
    require(sha(path) == item["sha256"], "CHANGED_BYTES: " + str(path))
    require(path.stat().st_size == item["bytes"], "CHANGED_SIZE: " + str(path))
    require(path.stat().st_mtime_ns == item["mtime_ns"], "CHANGED_MTIME: " + str(path))


def authenticate_head():
    refs = science.refs()
    require(refs["branch"] == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for key in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(refs[key] == BASELINE, "WRONG_" + key)
    require(not science.git("diff", "--name-only"), "TRACKED_WORKTREE_MUTATION")
    require(not science.git("diff", "--cached", "--name-only"), "INDEX_MUTATION")
    return refs


def authenticate():
    refs = authenticate_head()
    evidence = []
    for name, (path, expected) in CHECKPOINTS.items():
        require(sha(path) == expected, "CHECKPOINT_AUTHENTICATION_FAILED: " + name)
        evidence.append(receipt(path))
    require(sha(SOURCE) == SOURCE_SHA, "FATHOM_IDENTITY_FAILED")
    evidence.append(receipt(SOURCE))
    # I15 is historical evidence: authenticate only JSON, never decode holdout.
    seal = read(I15 / "final_seal.json")
    decision_item = next(x for x in seal["files"] if Path(x["path"]).name == "decision.json")
    check_receipt(decision_item)
    decision = read(I15 / "decision.json")
    for key, expected in {
        "I15_STATUS": "PASS",
        "M2_PROXY_DECISION": "ACCEPT_PROXY",
        "ALL_FROZEN_GATES_PASS": True,
        "M2_SELECTED_EPOCH": 49,
        "M2_SELECTED_GLOBAL_STEP": 3724,
    }.items():
        require(decision[key] == expected, "I15_BASELINE_FAILED: " + key)
    evidence.extend([receipt(I15 / "final_seal.json"), receipt(I15 / "decision.json")])
    manifest = read(science.I06 / "replay_manifest.json")
    historical_source = manifest["inputs"]["source_dem"]["files"][0]
    require(historical_source["sha256"] == SOURCE_SHA, "HISTORICAL_SOURCE_DISAGREES")
    records = read(science.I06 / "controlled_replay.json")["ROIs"]
    require(tuple(r["name"] for r in records) == ROI_NAMES, "FROZEN_ROI_SET_CHANGED")
    selections = manifest["roi_selection"]
    if isinstance(selections, dict):
        selections = selections.get("ROIs", selections.get("rois", []))
    require(len(selections) == 9, "FROZEN_SELECTION_COUNT")
    for record, selected in zip(records, selections, strict=True):
        require(record["selection"] == selected, "FROZEN_ROI_GEOMETRY_CHANGED")
        require(record["target_grid"] == record["final"]["grid"], "FROZEN_FINAL_GRID_CHANGED")
        frozen.authenticate(record)
        for f in record["raw_forward_records"]:
            evidence.extend([receipt(f["file"]["path"]), receipt(f["raw_output_file"]["path"])])
        for c in record["local_chunks"]:
            evidence.extend([receipt(c["stage_file"]["path"]), receipt(c["output_file"]["path"])])
        selection = record.get("source_window_selection")
        if selection:
            for item in selection["identity"]["files"]:
                require(sha(item["path"]) == item["sha256"], "NATIVE_WINDOW_CHANGED")
                evidence.append(receipt(item["path"]))
    for path in (
        science.I06 / "replay_manifest.json",
        science.I06 / "controlled_replay.json",
        SENTINEL_CONTRACT,
        frozen.BASE / "acceptance_gates.json",
        NORMALIZATION,
    ):
        evidence.append(receipt(path))
    require(
        sha(NORMALIZATION) == training.EXPECTED_HASHES["normalization"],
        "TRAIN_NORMALIZATION_CHANGED",
    )
    contract = read(SENTINEL_CONTRACT)
    require(
        contract["spectral_factor"] == 0.0001 and not contract["cloud_SCL_mask"],
        "SENTINEL_CONTRACT_CHANGED",
    )
    return {
        "refs": refs,
        "records": records,
        "evidence": evidence,
        "I15": decision,
        "sentinel_contract": contract,
    }


def scale_raw(raw, valid):
    """Mask first, divide float32 raw by100 ONCE, round2 before resampling."""
    result = np.full(np.shape(raw), np.nan, dtype=np.float32)
    np.divide(np.asarray(raw, dtype=np.float32), np.float32(100), out=result, where=valid)
    return np.round(result, 2)


def real_base(path, grid):
    transform = Affine(*grid["transform"])
    bounds = rasterio.transform.array_bounds(grid["height"], grid["width"], transform)
    with rasterio.open(path) as src:
        win = from_bounds(*bounds, transform=src.transform)
        c0, r0 = int(np.floor(win.col_off)) - 1, int(np.floor(win.row_off)) - 1
        c1 = int(np.ceil(win.col_off + win.width)) + 1
        r1 = int(np.ceil(win.row_off + win.height)) + 1
        win = Window(c0, r0, c1 - c0, r1 - r0)
        raw = src.read(1, window=win, boundless=True, fill_value=np.nan, out_dtype="float32")
        valid = (src.read_masks(1, window=win, boundless=True) > 0) & np.isfinite(raw)
        if src.nodata is not None:
            valid &= raw != src.nodata
        scaled = scale_raw(raw, valid)
        base = np.full((grid["height"], grid["width"]), np.nan, dtype=np.float32)
        target_valid = np.zeros(base.shape, dtype=np.uint8)
        kwargs = {
            "src_transform": src.window_transform(win),
            "src_crs": src.crs,
            "dst_transform": transform,
            "dst_crs": grid["crs"],
        }
        reproject(
            scaled,
            base,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
            **kwargs,
        )
        reproject(
            valid.astype(np.uint8),
            target_valid,
            src_nodata=0,
            dst_nodata=0,
            resampling=Resampling.nearest,
            **kwargs,
        )
    valid = (target_valid > 0) & np.isfinite(base)
    return np.where(valid, base, np.nan), valid


def normalize(inputs):
    x = np.array(inputs, dtype=np.float32, copy=True)
    valid = x[6] == 1
    require(np.isin(x[6], [0, 1]).all(), "INVALID_CHANNEL7")
    mean = np.asarray(training.MEAN, dtype=np.float32)[:, None, None]
    std = np.asarray(training.STD, dtype=np.float32)[:, None, None]
    x[:6] = np.where(valid[None], (x[:6] - mean) / std, 0)
    require(np.isfinite(x).all(), "NONFINITE_INPUT")
    return x


def sentinel_inputs(record, base, valid, folder):
    grid = record["target_grid"]
    bounds = record["selection"]["bounds"]
    geographic = transform_bounds(record["selection"]["crs"], "EPSG:4326", *bounds, densify_pts=21)
    features, query = corpus.search_items(list(geographic))
    item, assets, ordering = corpus.choose_item(features)
    write(folder / "sentinel_query.json", query)
    write(folder / "sentinel_item.json", item)
    manifest = {
        "item_id": item["id"],
        "selection_order": ordering,
        "bands": {},
        "contract": receipt(SENTINEL_CONTRACT),
        "geographic_bounds": geographic,
    }
    bands = []
    target = {"crs": grid["crs"], "transform": grid["transform"], "shape": list(base.shape)}
    for band in corpus.BANDS:
        values, audit = corpus.warp_raw(assets[band], target, folder / (band + "_raw.npy"))
        bands.append(values)
        manifest["bands"][band] = audit
    inputs = np.stack(
        [
            np.where(valid, base, 0),
            *bands,
            training.design.ndvi(bands[0], bands[3]),
            valid.astype(np.float32),
        ]
    )
    x = normalize(inputs)
    np.savez_compressed(folder / "transfer_inputs.npz", inputs=inputs, normalized=x, valid=valid)
    manifest["inputs_sha256"] = corpus.logical_hash(x)
    manifest["M1_M2_IDENTICAL_INPUTS"] = True
    write(folder / "sentinel_receipt.json", manifest)
    return x, manifest


def checkpoint_position(payload, name):
    return {
        "epoch": payload["epoch"],
        "global_step": payload["global_step" if name == "M2" else "optimizer_steps"],
    }


def load_models():
    import torch

    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)
    models, audit = {}, {}
    for name in ("M1", "M2"):
        payload = torch.load(CHECKPOINTS[name][0], map_location="cpu", weights_only=True)
        require(payload["metadata"]["architecture"] == training.ARCHITECTURE, "ARCHITECTURE")
        require(training.finite_tensors(payload["model_state_dict"].values()), "STATE_NONFINITE")
        if name == "M2":
            require((payload["epoch"], payload["global_step"]) == (49, 3724), "M2_EPOCH_STEP")
            require(payload["metadata"]["target_scale_m"] == training.SCALE, "M2_SCALE")
        else:
            require(payload["metadata"]["TARGET_SCALE_M"] == training.SCALE, "M1_SCALE")
        model = training.new_model()
        model.load_state_dict(payload["model_state_dict"], strict=True)
        model.requires_grad_(False)
        model.eval()
        models[name] = model
        audit[name] = {
            **checkpoint_position(payload, name),
            "parameters_sha256": training.parameter_hash(model),
            "eval": True,
            "no_grad": True,
            "strict": True,
        }
    return models, audit


def merge_tiles(tiles, shape, *, guard=True):
    merged = [[0.0] * shape[1] for _ in range(shape[0])]
    weights = [[0.0] * shape[1] for _ in range(shape[0])]
    rejected = 0
    for window, values in tiles:
        rejected += _merge_tile_output(
            merged,
            weights,
            values.tolist(),
            window,
            TileMergeStrategy.COSINE_FEATHER,
            max_abs_residual_m=50 if guard else None,
        )
    return np.asarray(_finalize_merge(merged, weights, empty_as_zero=guard)), rejected


def infer(model, x):
    import torch

    require(not model.training, "MODEL_NOT_EVAL")
    shape = x.shape[1:]
    plan = TilePlanner(TilePlannerConfig(tile_size=128, overlap=16)).plan(
        channel_count=7, height=shape[0], width=shape[1]
    )
    tiles, raw_values = [], []
    with torch.no_grad():
        for w in plan.windows:
            patch = x[:, w.input_row_start : w.input_row_end, w.input_col_start : w.input_col_end]
            tensor = torch.from_numpy(patch[None].copy())
            h, width = tensor.shape[-2:]
            prediction = model(tensor)[0, 0, :h, :width].cpu().numpy()
            residual = prediction.astype(np.float64) * training.SCALE
            require(np.isfinite(residual).all(), "FAIL_TECHNICAL_NONFINITE_OUTPUT")
            tiles.append((w, residual))
            raw_values.append(residual.ravel())
    effective, rejected = merge_tiles(tiles, shape)
    raw_merged, _ = merge_tiles(tiles, shape, guard=False)
    return (
        effective,
        {
            "raw_forward": stats(np.concatenate(raw_values)),
            "raw_merged": stats(raw_merged),
            "raw_rejected_contributions": rejected,
            "forward_count": len(tiles),
        },
        tiles,
    )


def compose(base, residual, valid):
    require(np.isfinite(residual[valid]).all(), "FAIL_TECHNICAL_NONFINITE_OUTPUT")
    rejected = valid & (np.abs(residual) > 50)
    applied = np.where(valid & ~rejected, residual, 0)
    return np.where(valid, base.astype(np.float64) + applied, np.nan), int(rejected.sum())


def write_tif(path, values, grid, valid):
    require(not path.exists(), "REFUSE_OVERWRITE: " + str(path))
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        crs=grid["crs"],
        transform=Affine(*grid["transform"]),
        width=grid["width"],
        height=grid["height"],
        count=1,
        dtype="float64",
        nodata=NODATA,
        compress="deflate",
        tiled=True,
    ) as dst:
        dst.write(np.where(valid, values, NODATA).astype(np.float64), 1)


def legacy_replay(record, folder):
    """Current runner/merge/rejection/finalizer/COG/chunk mosaic, frozen real S01 inputs."""
    runner = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=CHECKPOINTS["LEGACY"][0],
            device="cpu",
            architecture="deepdem-smp-unet-resnet34",
        )
    )
    paths, raw_all, audits = [], [], []
    for i, chunk in enumerate(record["local_chunks"]):
        model_input, _ = frozen.reconstructed_input(record, i)
        x = np.asarray(model_input.values)
        plan = TilePlanner(TilePlannerConfig(tile_size=128, overlap=16)).plan_for_input(model_input)
        # Use the current production tiler and runner without replacing preprocessing.
        from dtm_sr.application.processing.tiling import TiledSuperResolutionRunner

        captured = []
        handle = runner._load_model().model.register_forward_hook(
            lambda _model, _args, result, captured=captured: captured.append(
                result.detach().cpu().numpy().copy()
            )
        )
        try:
            result = TiledSuperResolutionRunner(runner, TilePlanner(plan.config)).predict(
                model_input, max_abs_residual_m=50
            )
        finally:
            handle.remove()
        raw_all.extend(p.ravel() for p in captured)
        arrays = {"B_current": x[0], "source_invalid": x[6] == 0}
        local = frozen.local_downstream(np.asarray(result.output.values), arrays, chunk)
        path = folder / f"chunk_{i:05d}.tif"
        from dtm_sr.application.ports import ModelOutput
        from dtm_sr.infrastructure.raster.cog_exporter import CogExporter

        cog = CogExporter().export(
            ModelOutput(
                model_id=result.output.model_id,
                model_version=result.output.model_version,
                target_grid=result.output.target_grid,
                values=local["C_current"],
                metadata={"output_semantics": "absolute_dem_meters"},
            ),
            filename=path.name,
        )
        with path.open("xb") as stream:
            stream.write(cog.content)
        paths.append(path)
        audits.append(
            {
                "raw_rejected_contributions": result.output.metadata.get(
                    "raw_rejected_contributions", 0
                ),
                "finalizer_rejected": int(local["rejected"].sum()),
                "raw_merged": stats(np.asarray(result.output.values)),
                "effective": stats(local["A_local"][x[6] == 1]),
            }
        )
    if len(paths) == 1:
        final = local["C_current"]
        stages = {}
    else:
        final, stages = frozen.mosaic(paths, record, science.I06 / ("roi_" + record["name"]))
    valid = np.isfinite(final) & (final != NODATA)
    return (
        np.where(valid, final, np.nan),
        valid,
        {
            "raw_forward": stats(np.concatenate(raw_all)),
            "chunks": audits,
            "mosaic": {k: v for k, v in stages.items() if k != "U"},
            "acquisition": "AUTHENTICATED_S01_REAL_SENTINEL_STACK_REPLAY",
            "pipeline": "CURRENT_EXACT_INFERENCE_COMPOSITION_ON_FROZEN_REAL_INPUTS",
        },
    )


def stats(values):
    result = science.stats(values)
    x = np.asarray(values, dtype=np.float64)
    x = x[np.isfinite(x)]
    if x.size:
        result["exceedance_fraction_m"] = {
            str(t): float((np.abs(x) > t).mean()) for t in (0.25, 0.5, 1, 2, 5, 10, 50)
        }
    return result


def difference(a, b):
    x = np.asarray(a - b)
    x = x[np.isfinite(x)]
    require(x.size > 0, "EMPTY_PRODUCT_DIFFERENCE")
    return {
        "MAE": float(np.abs(x).mean()),
        "RMSE": float(np.sqrt(np.mean(x * x))),
        "mean": float(x.mean()),
        "std": float(x.std()),
        "max_abs": float(np.abs(x).max()),
    }


def deterministic_control(tiles, shape):
    """Legal processing orders, canonical production accumulation in tile-index order.

    Production float64 accumulation is sequential; reversed *accumulation* may
    differ at machine precision. Scheduling is free, accumulation remains frozen.
    Both deltas are reported; exact scheduling identity is the technical contract.
    """
    canonical, _ = merge_tiles(tiles, shape)
    reverse_processing = list(reversed(tiles))
    scheduled, _ = merge_tiles(sorted(reverse_processing, key=lambda t: t[0].index), shape)
    reversed_sum, _ = merge_tiles(list(reversed(tiles)), shape)
    exact = np.array_equal(canonical, scheduled)
    return {
        "status": "PASS" if exact else "FAIL",
        "processing_orders": ["forward", "reverse"],
        "accumulation": "frozen ascending tile.index",
        "max_abs_difference_m": float(np.max(np.abs(canonical - scheduled))),
        "reverse_accumulation_max_abs_m": float(np.max(np.abs(canonical - reversed_sum))),
    }


def diagnostics(record, products, residuals, valid):
    grid = record["target_grid"]
    features, geometry = {}, None
    for name, product in products.items():
        features[name], geometry = science.derived(product, grid)
    structural = {}
    for name in ("B0", *MODELS):
        structural[name] = {}
        for key in training.PRIMARY:
            delta = difference(features[name][key], features["B0"][key])
            structural[name][key] = {"surface": stats(features[name][key]), "change_vs_B0": delta}
    h, w = valid.shape
    boundary = np.zeros(valid.shape, dtype=bool)
    boundary[:, list(range(128, w, 128))] = True
    boundary[list(range(128, h, 128)), :] = True
    hydro = {
        name: frozen.hydrology_gate(products["B0"], products[name], 0.01, boundary)
        for name in MODELS
    }
    seams = {}
    basis = np.asarray(geometry["basis_m"])
    for name in MODELS:
        axes = {}
        locations = {}
        for axis, size in (("x", w), ("y", h)):
            locations[axis] = (axis, list(range(128, size, 128)))
            if len(record["local_chunks"]) > 1:
                locations["chunk_" + axis] = (axis, frozen.chunk_coordinates(record, axis))
                inverse = ~Affine(*grid["transform"])
                coords = []
                for chunk in record["local_chunks"]:
                    tr = Affine(*chunk["grid"]["transform"])
                    dimension = chunk["grid"]["width" if axis == "x" else "height"]
                    for position in range(128, dimension, 128):
                        point = (position, 0) if axis == "x" else (0, position)
                        mapped = inverse * (tr * point)
                        coords.append(round(mapped[0 if axis == "x" else 1]))
                locations["legacy_tile_" + axis] = (axis, coords)
        for label, (axis, coords) in locations.items():
            size = w if axis == "x" else h
            coords = sorted({c for c in coords if 2 <= c < size - 1})
            old = science.boundary_metrics(residuals["LEGACY"], coords, axis)
            new = science.boundary_metrics(residuals[name], coords, axis)
            axes[label] = frozen.seam_comparison(old, new, 0.01)
            axes[label]["individual_boundaries"] = [
                frozen.seam_comparison(
                    science.boundary_metrics(residuals["LEGACY"], [c], axis),
                    science.boundary_metrics(residuals[name], [c], axis),
                    0.01,
                )
                for c in coords
            ]
        periodicity = frozen.periodicity(residuals["LEGACY"], residuals[name], basis, 0.01)
        failed = periodicity["status"] == "FAIL" or any(
            a["status"] == "FAIL" or any(b["status"] == "FAIL" for b in a["individual_boundaries"])
            for a in axes.values()
        )
        seams[name] = {
            "status": "FAIL" if failed else "PASS",
            "axes": axes,
            "periodicity": periodicity,
        }
    water = (
        {name: stats(product[valid]) for name, product in products.items()}
        if record["name"] == "ocean_core"
        else "NOT_ASSESSABLE_I16A"
    )
    return {
        "structural": structural,
        "hydrology": hydro,
        "seams": seams,
        "waterbody": water,
        "geometry": geometry,
    }


def check_products(paths, grid, valid):
    mismatches = 0
    nonfinite = 0
    for path in paths:
        with rasterio.open(path) as src:
            require(
                str(src.crs) == grid["crs"]
                and src.shape == valid.shape
                and tuple(src.transform)[:6] == tuple(grid["transform"])
                and src.nodata == NODATA,
                "PRODUCT_GRID_MISMATCH",
            )
            values = src.read(1)
            mask = src.read_masks(1) > 0
            mismatches += int(np.count_nonzero(mask != valid))
            nonfinite += int(np.count_nonzero(valid & ~np.isfinite(values)))
    require(nonfinite == 0, "FAIL_TECHNICAL_NONFINITE_OUTPUT")
    require(mismatches == 0, "PRODUCT_NODATA_MISMATCH")
    return {
        "SOURCE_INVALID_PIXELS": int((~valid).sum()),
        "OUTPUT_INVALID_PIXELS": int((~valid).sum()),
        "NODATA_MISMATCH_PIXELS": mismatches,
        "NONFINITE_VALID_OUTPUT_COUNT": nonfinite,
        "product_count": len(paths),
    }


def evaluate_roi(record, models):
    name, grid = record["name"], record["target_grid"]
    folder = STORAGE / name
    folder.mkdir()
    legacy_folder = folder / "legacy_pipeline"
    legacy_folder.mkdir()
    source = SOURCE
    if record.get("source_window_selection"):
        source = Path(record["source_window_selection"]["identity"]["path"])
    base, valid = real_base(source, grid)
    products = {"B0": base.astype(np.float64)}
    legacy, legacy_valid, legacy_audit = legacy_replay(record, legacy_folder)
    require(np.array_equal(valid, legacy_valid), "LEGACY_SOURCE_MASK_MISMATCH")
    products["LEGACY"] = legacy
    x, sentinel = sentinel_inputs(record, base, valid, folder)
    audits = {"LEGACY": legacy_audit}
    determinism = {"status": "NOT_SELECTED_REAL_REPEAT", "scope": "shared synthetic order control"}
    for model_name in ("M1", "M2"):
        effective, audit, tiles = infer(models[model_name], x)
        products[model_name], final_rejected = compose(base, effective, valid)
        audit["finalizer_rejected"] = final_rejected
        if model_name == "M2" and name == "ocean_core":
            second, _, _ = infer(models[model_name], x)
            repeated, _ = compose(base, second, valid)
            exact = np.array_equal(products[model_name][valid], repeated[valid])
            determinism = {
                "status": "PASS" if exact else "FAIL",
                "real_ROI": name,
                "same_input_sha256": corpus.logical_hash(x),
                "max_abs_difference_m": float(
                    np.max(np.abs(products[model_name][valid] - repeated[valid]))
                ),
                "tile_order": deterministic_control(tiles, valid.shape),
            }
            require(exact and determinism["tile_order"]["status"] == "PASS", "DETERMINISM_FAILED")
        # Persist all raw predictions, including contributions rejected by50m safety.
        np.savez_compressed(
            folder / (model_name + "_raw_tiles.npz"), **{f"tile_{w.index:05d}": p for w, p in tiles}
        )
        audits[model_name] = audit
    residuals = {n: products[n] - products["B0"] for n in MODELS}
    paths = []
    for product_name, values in products.items():
        path = folder / ("B0.tif" if product_name == "B0" else product_name + "_SR.tif")
        write_tif(path, values, grid, valid)
        paths.append(path)
    for product_name, values in residuals.items():
        path = folder / (product_name + "_RESIDUAL.tif")
        write_tif(path, values, grid, valid)
        paths.append(path)
    sanity = check_products(paths, grid, valid)
    results = {
        "ROI": name,
        "grid": grid,
        "selection": record["selection"],
        "valid_pixels": int(valid.sum()),
        "nodata": sanity,
        "sentinel": sentinel,
        "audit": audits,
        "determinism": determinism,
        "product_stats": {n: stats(v[valid]) for n, v in products.items()},
        "residual_stats": {n: stats(v[valid]) for n, v in residuals.items()},
        "product_differences": {
            a + "-" + b: difference(products[a], products[b])
            for a, b in (
                ("M1", "B0"),
                ("M2", "B0"),
                ("LEGACY", "B0"),
                ("M2", "M1"),
                ("M2", "LEGACY"),
            )
        },
        **diagnostics(record, products, residuals, valid),
    }
    write(OUT / (name + ".json"), results)
    return results


def macro(rows):
    result = {}
    for name in MODELS:
        result[name] = {
            "residual_mean_abs_m": float(
                np.mean([r["residual_stats"][name]["mean_abs"] for r in rows])
            ),
            "structural_mean_abs_change_vs_B0": {
                key: float(
                    np.mean([r["structural"][name][key]["change_vs_B0"]["MAE"] for r in rows])
                )
                for key in training.PRIMARY
            },
            "structural_surface_mean": {
                key: float(np.mean([r["structural"][name][key]["surface"]["mean"] for r in rows]))
                for key in training.PRIMARY
            },
            "mean_seam_score_m_per_pixel": float(
                np.mean(
                    [
                        np.mean(
                            [
                                a["candidate"]["SEAM_SCORE_m_per_pixel"]
                                for label, a in r["seams"][name]["axes"].items()
                                if label in ("x", "y")
                                and a["candidate"].get("SEAM_SCORE_m_per_pixel") is not None
                            ]
                        )
                        for r in rows
                    ]
                )
            ),
            "periodicity_mode_change_m": {
                axis + "/" + str(period): float(
                    np.mean(
                        [
                            r["seams"][name]["periodicity"]["modes"][axis][str(period)][
                                "mode_amplitude_change_m"
                            ]
                            for r in rows
                            if str(period) in r["seams"][name]["periodicity"]["modes"][axis]
                        ]
                    )
                )
                for axis in ("x", "y")
                for period in (128, 160, 32, 16)
            },
            "new_robust_pits": float(
                np.mean([r["hydrology"][name]["new_robust_pits"] for r in rows])
            ),
            "robust_downslope_loss": float(
                np.mean([r["hydrology"][name]["robust_downslope_loss"] for r in rows])
            ),
            "seam_failure_fraction": float(
                np.mean([r["seams"][name]["status"] == "FAIL" for r in rows])
            ),
        }
    return {"weighting": "EQUAL_ROI", "ROI_count": len(rows), "models": result}


def build_decision(rows, error=None):
    completed = len(rows)
    hydro_fail = any(r["hydrology"]["M2"]["status"] == "FAIL" for r in rows)
    seam_fail = any(r["seams"]["M2"]["status"] == "FAIL" for r in rows)
    deterministic = bool(rows and rows[0]["determinism"]["status"] == "PASS")
    ok = completed == 9 and not error and not hydro_fail and not seam_fail and deterministic
    status = "PASS" if ok else "FAIL"
    if error and "NONFINITE" in error:
        status = "FAIL_TECHNICAL_NONFINITE_OUTPUT"
    return {
        "I16A_STATUS": status,
        "TRANSFER_STATUS": "REAL_30_TO_10_TRANSFER_TECHNICALLY_" + ("VALID" if ok else "INVALID"),
        "BASELINE_HEAD": BASELINE,
        **{n + "_CHECKPOINT_SHA256": CHECKPOINTS[n][1] for n in MODELS},
        "ROI_COUNT": 9,
        "COMPLETED_ROI_COUNT": completed,
        "OPTIMIZER_STEPS": 0,
        "NONFINITE_VALID_OUTPUT_COUNT": 1 if status.endswith("NONFINITE_OUTPUT") else 0,
        "NODATA_MISMATCH_PIXELS": sum(r["nodata"]["NODATA_MISMATCH_PIXELS"] for r in rows),
        "DETERMINISM_STATUS": "PASS" if deterministic else "NOT_COMPLETED",
        "STRUCTURAL_STATUS": "DESCRIPTIVE_NO_TRUTH" if completed == 9 else "INCOMPLETE",
        "HYDRO_DIAGNOSTIC_STATUS": "FAIL_FROZEN_GATE_E"
        if hydro_fail
        else "PASS"
        if completed == 9
        else "INCOMPLETE",
        "SEAM_STATUS": "FAIL_FROZEN_GATE_F"
        if seam_fail
        else "PASS"
        if completed == 9
        else "INCOMPLETE",
        "REFERENCE_VALUES_BLINDED": True,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": "S02_I16B_WATERBODY_LEVELING"
        if ok
        else "S02_I16A_TRANSFER_FAILURE_DIAGNOSIS",
        "M1_HISTORICAL_STATUS": "REJECT_PROXY",
        "M1_ROLE": "DESCRIPTIVE_COMPARATOR_ONLY",
        "M2_SCOPE": "EXPERIMENTAL_PROXY_ACCEPTED_NOT_PRODUCTION",
        "error": error,
        "failure_ROIs": {
            r["ROI"]: {"hydro": r["hydrology"]["M2"]["status"], "seam": r["seams"]["M2"]["status"]}
            for r in rows
            if r["hydrology"]["M2"]["status"] == "FAIL" or r["seams"]["M2"]["status"] == "FAIL"
        },
    }


def summary_rows(rows):
    return [
        {
            "ROI": r["ROI"],
            "valid_pixels": r["valid_pixels"],
            **{n + " residual mean_abs": r["residual_stats"][n]["mean_abs"] for n in MODELS},
            "M2 max_abs residual": r["residual_stats"]["M2"]["max_abs"],
            **{
                pair + " MAE": r["product_differences"][pair]["MAE"]
                for pair in ("M2-B0", "M2-M1", "M2-LEGACY")
            },
            **{
                key + " change MAE": r["structural"]["M2"][key]["change_vs_B0"]["MAE"]
                for key in training.PRIMARY
            },
            "pit/downloss": r["hydrology"]["M2"]["status"],
            "seam": r["seams"]["M2"]["status"],
            "determinism": r["determinism"]["status"],
        }
        for r in rows
    ]


def markdown_table(rows):
    if not rows:
        return "No completed ROI."
    keys = list(rows[0])

    def cell(v):
        return f"{v:.8g}" if isinstance(v, float) else str(v)

    return "\n".join(
        [
            "| " + " | ".join(keys) + " |",
            "| " + " | ".join("---" for _ in keys) + " |",
            *("| " + " | ".join(cell(r[k]) for k in keys) + " |" for r in rows),
        ]
    )


def report(rows, decision):
    sections = [
        (
            "objective",
            "Real Fathom ~30m → bilinear10m → real Sentinel → frozen residual model. "
            "No conditioning, retraining, fine tuning, PEC evaluation or promotion.",
        ),
        ("baseline", f"Branch feature/hydrology-sr-v1.1; HEAD/origin `{BASELINE}` authenticated."),
        (
            "I15 accepted candidate",
            "Historical evidence only: I15 PASS; ACCEPT_PROXY; all G1–G7 "
            "passed, 20/20 blocks improved vs B0. No holdout decoded or forwarded again. "
            "Historical macro MAE M1=1.1284478580477662, M2=1.1587879362098767. "
            "M1 was slightly better there; this does not establish real-transfer superiority.",
        ),
        (
            "checkpoint authentication",
            "\n".join(f"{n}: `{p}`; SHA256 `{h}`." for n, (p, h) in CHECKPOINTS.items())
            + "\nM2 epoch49/global_step3724, strict load, eval, no_grad; optimizer steps0.",
        ),
        (
            "real source authentication",
            f"`{SOURCE}`; SHA256 `{SOURCE_SHA}` authenticated against S01. "
            "Invalid raw masked before float32(raw)/100 once, round2 then "
            "bilinear; validity nearest. "
            "Zero remains valid. Multichunk uses the authenticated unmodified"
            " native source window.",
        ),
        (
            "ROI set",
            "Exactly nine S01 selections and final grids, with original bounds/CRS/transforms "
            "in roi_manifest.json. Overlapping selections are a technical "
            "suite, not independent samples.",
        ),
        (
            "Sentinel contract",
            "M1/M2 reuse I09/I13C complete paginated query, August2026, cloud≤30, "
            "sentinel-2-l2a; total sort cloud/date/id; first four-band item. "
            "Frozen warp_raw bilinear "
            "WarpedVRT, float32×0.0001 once, zero fill per spectral channel, "
            "NDVI=(NIR−Red)/(NIR+Red+1e-6), "
            "no clipping or SCL. Actual query/item/raw caches retained. "
            "Missing assets fail technically. "
            "LEGACY replays authenticated S01 real acquisition/tensors to preserve exact current "
            "production preprocessing, including its own NDVI convention; no "
            "Sentinel reselection for it.",
        ),
        (
            "real transfer adapter",
            "M1 and M2 share byte-identical seven-channel tensors: B_real,Red,"
            "Green,Blue,NIR,NDVI,DEM-valid. Frozen six-channel TRAIN "
            "mean/std; channel7 unchanged 1/0. "
            "CPU deterministic algorithms, one thread, eval/no_grad. No new "
            "normalization or calibration. "
            "Tile core128/halo16/support≤160; external partial tiles retain exact native shape, "
            "as in the frozen production runner; no extra padding.",
        ),
        (
            "B0 composition",
            "Bilinear source on each exact frozen final grid, float64 export retaining "
            "float32 base values. No residual and no rounding of interpolated values.",
        ),
        (
            "legacy composition",
            "Current PyTorchModelRunner, cosine tiler, ±50m contribution rejection, "
            "local finalizer/Python round2, float32 COG export; current chunk"
            " blend/repair/mask/round "
            "for multichunk. Frozen S01 input replay. Final comparable "
            "wrapper is lossless float64. "
            "Legacy residual=exported LEGACY−B0 includes productive quantization/base differences.",
        ),
        (
            "M1 composition",
            "Shared adapter; float64(residual_norm)×3.276184347757525 meters; "
            "production cosine contribution safety ±50m; SR=B_real+effective "
            "residual. REJECT_PROXY "
            "remains historical status, DESCRIPTIVE_COMPARATOR_ONLY.",
        ),
        (
            "M2 composition",
            "Same adapter/composition as M1, only frozen checkpoint differs. "
            "Raw predictions retained before rejection. No Gaussian/high-pass"
            " reconstruction, new clamp, "
            "smoothing or post-training calibration. Final float64 SR "
            "preserves composition identity.",
        ),
        (
            "nodata",
            "All seven products per ROI checked for identical CRS/transform/width/height/"
            "nodata−9999/masks. Invalid source remains invalid; no model infill. "
            + f"NODATA_MISMATCH_PIXELS={decision['NODATA_MISMATCH_PIXELS']}.",
        ),
        (
            "residual statistics",
            "Per-ROI JSON: mean,mean_abs,std,p01,p05,p50,p95,p99,min,max; "
            "fractions abs>0.25,0.5,1,2,5,10,50m. Raw forward observations "
            "repeat halos; raw merged "
            "and effective unique-grid statistics use different denominators."
            " Rejected contributions logged.",
        ),
        (
            "product difference metrics",
            "MAE/RMSE/mean/std/max_abs for M1−B0,M2−B0,LEGACY−B0,"
            "M2−M1,M2−LEGACY. Product differences, never truth errors.\n\n"
            + markdown_table(summary_rows(rows)),
        ),
        (
            "structural metrics",
            "Exact S02 science.derived slope/roughness/curvature/local_relief_3x3 "
            "with physical metric basis. Surface statistics and paired change"
            " MAE vs B0; no accuracy "
            "gate inferred from proxy truth-error criteria. Equal-ROI macro in macro_summary.json.",
        ),
        (
            "hydrological diagnostics",
            "Exact frozen Gate E paired complete3×3, baseline robust where "
            "all8 absolute neighbor differences>0.02m; new robust pits and robust downslope loss "
            "must both be0. B0 comparator frozen before results. Existing "
            "strict pits/downslope proxies "
            "and ambiguous budget reported. No validated routing/fill engine: accumulation/network/"
            "depression volume unavailable. Ocean_core is existing "
            "deterministic water proxy; variability "
            "only. Other ROIs WATERBODY_DIAGNOSTIC=NOT_ASSESSABLE_I16A. No "
            "flatten/burn/breach/fill.",
        ),
        (
            "seam/periodicity diagnostics",
            "Exact S02 Gate F operators; LEGACY residual is frozen "
            "baseline at same boundaries: seam/first differences allowance0.02m, derivative0.04m; "
            "individual boundaries and axes checked. PSD linear detrend/Hann/complete transects, "
            "128/160/32/16px amplitude increase≤0.01m. Boundary-vs-interior "
            "distributions retained. "
            "Association does not prove tile causality. Missing support is "
            "not interpreted as PASS.",
        ),
        (
            "determinism",
            "Ocean_core M2 run twice on identical inputs; exact output required. "
            "Tile processing forward/reverse with frozen canonical "
            "accumulation; exact identity required. "
            "Reverse accumulation float64 roundoff separately reported. No nine-ROI duplicate run.",
        ),
        (
            "M1 descriptive comparison",
            "Frozen historical REJECT_PROXY comparator only; no candidate "
            "selection or checkpoint per ROI. Equal ROI weighting regardless of grid area.",
        ),
        (
            "legacy descriptive comparison",
            "Exact current inference on historical authenticated real "
            "stacks, including productive NDVI/rounding/chunk behavior. "
            "Acquisition differences and "
            "normalization mean comparison cannot isolate checkpoint weights alone.",
        ),
        (
            "reference blinding",
            "REFERENCE_VALUES_BLINDED=true. No Amapá/RS reference elevation band "
            "opened; no PEC/RMSE/LE90 against truth. Optional I17 coverage "
            "skipped to keep I16A focused.",
        ),
        (
            "production isolation",
            "All preexisting tracked files and production checkpoint hashed "
            "before/after. No API/config/default-model changes; no "
            "commits/pushes. OPTIMIZER_STEPS=0. "
            "Historical evidence and product hashes/mtimes sealed. --verify reads receipts only. "
            "Validation commands/results in validation.json: Ruff, format --check, "
            "git diff --check, "
            "new I16A and pertinent historical tests. No I15 holdout inference. Initial historical "
            "hardlink permission errors were rerun unchanged with the required Windows permission.",
        ),
        (
            "limitations",
            "Nine overlapping ROIs in one region; no truth, no true10m/PEC/hydrological "
            "superiority/production-readiness claim. Seam and hydrology blockers reuse existing "
            "conservative criteria; failure must be diagnosed separately, not silently repaired. "
            "Before inference, one evaluator bookkeeping attempt failed on the M1 step-key name "
            "(optimizer_steps versus global_step). Its original code/traceback/receipts/report "
            "were preserved in bootstrap-failure01; zero forwards and zero transfer products. "
            "Only the audit-field reader was corrected; "
            "no model or scientific result was repaired.",
        ),
        ("decision", "```json\n" + json.dumps(decision, indent=2, ensure_ascii=False) + "\n```"),
        ("next stage", decision["NEXT_STAGE"] + ". I16B is not executed automatically."),
    ]
    REPORT.write_text(
        "# S02-I16A — Real 30→10 transfer without conditioning\n\n"
        + "\n\n".join(f"## {i}. {title}\n\n{body}" for i, (title, body) in enumerate(sections, 1))
        + "\n",
        encoding="utf-8",
    )


def execute():
    require(not OUT.exists() and not STORAGE.exists(), "REFUSE_EXISTING_RUN01")
    context = authenticate()
    validation = read(OUT.parent / "validation_pre_execution.json")
    require(validation["status"] == "PASS", "VALIDATION_REQUIRED")
    protected = [
        receipt(ROOT / p) for p in science.git("ls-files").splitlines() if (ROOT / p).is_file()
    ]
    OUT.mkdir(parents=True)
    STORAGE.mkdir(parents=True)
    write(OUT / "authentication.json", {k: v for k, v in context.items() if k != "records"})
    write(OUT / "preservation_before.json", protected)
    write(OUT / "validation.json", validation)
    write(
        OUT / "preregistration.json",
        {
            "timestamp_utc": science.now(),
            "ROI_names": ROI_NAMES,
            "hydro_baseline": "B0",
            "hydro_gate": frozen.definitions()["rules"]["E"],
            "seam_baseline": "LEGACY",
            "quantum_m": 0.01,
            "seam_gate": frozen.definitions()["rules"]["seam"],
            "frequency_gate": frozen.definitions()["rules"]["frequency"],
            "M1_M2_target_scale_m": training.SCALE,
            "tile_core": 128,
            "halo": 16,
            "merge": "COSINE_FEATHER",
            "raw_contribution_rejection_m": 50,
            "model_selection": False,
            "conditioning": False,
            "reference_values_blinded": True,
        },
    )
    write(
        OUT / "roi_manifest.json",
        [
            {"name": r["name"], "selection": r["selection"], "grid": r["target_grid"]}
            for r in context["records"]
        ],
    )
    write(OUT / "execution_code.json", receipt(__file__))
    rows, error = [], None
    try:
        models, audit = load_models()
        write(OUT / "model_audit_before.json", audit)
        for record in context["records"]:
            print("RUN", record["name"], flush=True)
            rows.append(evaluate_roi(record, models))
            print(
                "COMPLETE",
                record["name"],
                "hydro",
                rows[-1]["hydrology"]["M2"]["status"],
                "seam",
                rows[-1]["seams"]["M2"]["status"],
                flush=True,
            )
        for name, model in models.items():
            require(
                training.parameter_hash(model) == audit[name]["parameters_sha256"],
                "WEIGHTS_MUTATED",
            )
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        write(OUT / "technical_failure.json", {"error": error, "traceback": traceback.format_exc()})
    for item in protected + context["evidence"]:
        check_receipt(item)
    authenticate_head()
    decision = build_decision(rows, error)
    write(OUT / "decision.json", decision)
    write(OUT / "summary_table.json", summary_rows(rows))
    if rows:
        write(OUT / "macro_summary.json", macro(rows))
    report(rows, decision)
    seal()
    print(json.dumps(decision, indent=2), flush=True)
    return 0 if decision["I16A_STATUS"] == "PASS" else 2


def seal():
    files = [p for p in OUT.rglob("*") if p.is_file() and p.name != "final_seal.json"]
    files += [p for p in STORAGE.rglob("*") if p.is_file()]
    files += [REPORT, Path(__file__), ROOT / "tests/unit/test_sr_real_transfer.py"]
    write(
        OUT / "final_seal.json",
        {"files": [receipt(p) for p in sorted(set(files))], "schema": "S02-I16A-seal.v1"},
    )


def verify(out=OUT):
    """Read only: no raster opening, torch.load, inference, network or writes."""
    authenticate_head()
    sealed = read(out / "final_seal.json")
    for item in sealed["files"]:
        check_receipt(item)
    for item in read(out / "preservation_before.json"):
        check_receipt(item)
    authentication = read(out / "authentication.json")
    for item in authentication["evidence"]:
        check_receipt(item)
    decision = read(out / "decision.json")
    rows = [read(out / (name + ".json")) for name in ROI_NAMES if (out / (name + ".json")).exists()]
    require(decision == build_decision(rows, decision["error"]), "DECISION_RECEIPT_INCONSISTENT")
    print(
        json.dumps(
            {
                "VERIFY": "PASS",
                "I16A_STATUS": decision["I16A_STATUS"],
                "files": len(sealed["files"]),
                "models_rerun": 0,
                "downloads": 0,
                "writes": 0,
            }
        ),
        flush=True,
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight", action="store_true")
    group.add_argument("--execute", action="store_true")
    group.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        return verify()
    if args.preflight:
        context = authenticate()
        print(
            json.dumps(
                {
                    "authentication": "PASS",
                    "ROIs": len(context["records"]),
                    "source": SOURCE_SHA,
                    "HEAD": BASELINE,
                }
            ),
            flush=True,
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
