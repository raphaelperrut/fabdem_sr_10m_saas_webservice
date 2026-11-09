#!/usr/bin/env python3
"""I16A-DIAG: frozen causal controls, never remediation or model selection.

--preflight authenticates and preregisters before new science. --execute creates
diagnostics exclusively. --verify reads hashes/receipts only, without inference,
network, raster opening, distribution recomputation or reference access.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.windows import Window, from_bounds  # noqa: E402

import evaluate_sr_real_transfer as transfer  # noqa: E402
from dtm_sr.application.processing.tiling import TileWindow  # noqa: E402

ROOT = transfer.ROOT
OUT = ROOT / "outputs/diagnostics/S02-I16A-transfer-failure-diagnosis/run01"
STORAGE = Path("D:/teste_fathom_SR/S02-I16A-DIAG/run01")
REPORT = ROOT / "docs/V1_1_S02_REAL_TRANSFER_FAILURE_DIAGNOSIS.md"
BASELINE = "d789909305bb9a2803cd5fc5cb2fb4df2f55e784"
PARENT = transfer.BASELINE
CORPUS = transfer.NORMALIZATION.parent
CHANNELS = ("B", "Red", "Green", "Blue", "NIR", "NDVI", "mask")
ALPHAS = (0.0, 0.25, 0.5, 0.75, 1.0)
PERIODS = (16, 32, 128, 160)
EDGE_BINS = ((0, 4), (4, 8), (8, 16), (16, 32), (32, None))
PHASE_ROIS = ("flat_land", "steep_rough")
MONOLITHIC_ROIS = ("ocean_core", "flat_land")
Q = 0.01
BLIND_TOKENS = ("s02-i15", "s02-i13c", "s02-i13-new", "amapa", "amapá", "reference", "mdt_rs")
read, write, sha = transfer.read, transfer.write, transfer.sha
require, receipt, check_receipt = transfer.require, transfer.receipt, transfer.check_receipt
science, frozen, proxy = transfer.science, transfer.frozen, transfer.training.design


def assert_allowed(path):
    """All data readers pass this guard; I15 and PEC elevation paths stay closed."""
    p = Path(path).resolve()
    lower = str(p).lower().replace("\\", "/")
    require(not any(token in lower for token in BLIND_TOKENS), "FORBIDDEN_DATA_PATH: " + str(p))
    return p


def load_array(path, *, mmap=False):
    return np.load(assert_allowed(path), allow_pickle=False, mmap_mode="r" if mmap else None)


def raster_values(path):
    with rasterio.open(assert_allowed(path)) as src:
        values, valid = src.read(1).astype(np.float64), src.read_masks(1) > 0
    return np.where(valid, values, np.nan), valid


def authenticate_head():
    refs = science.refs()
    require(refs["branch"] == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    require(refs["HEAD"] == BASELINE, "WRONG_HEAD")
    require(refs["origin/feature/hydrology-sr-v1.1"] == BASELINE, "WRONG_ORIGIN")
    require(science.git("rev-parse", "HEAD^") == PARENT, "WRONG_I16A_PARENT")
    require(not science.git("diff", "--name-only"), "TRACKED_MUTATION")
    require(not science.git("diff", "--cached", "--name-only"), "INDEX_MUTATION")
    return refs


def authenticate_i16a():
    seal_path = transfer.OUT / "final_seal.json"
    seal = read(assert_allowed(seal_path))
    for item in seal["files"]:
        assert_allowed(item["path"])
        check_receipt(item)
    decision = read(transfer.OUT / "decision.json")
    expected = {
        "I16A_STATUS": "FAIL",
        "BASELINE_HEAD": PARENT,
        "COMPLETED_ROI_COUNT": 9,
        "NONFINITE_VALID_OUTPUT_COUNT": 0,
        "NODATA_MISMATCH_PIXELS": 0,
        "DETERMINISM_STATUS": "PASS",
        "REFERENCE_VALUES_BLINDED": True,
        "PRODUCTION_CHANGE": False,
    }
    for key, value in expected.items():
        require(decision[key] == value, "I16A_AUTH: " + key)
    rows = [read(transfer.OUT / (name + ".json")) for name in transfer.ROI_NAMES]
    require(sum(r["hydrology"]["M2"]["new_robust_pits"] for r in rows) == 757, "I16A_PITS")
    require(
        sum(r["hydrology"]["M2"]["robust_downslope_loss"] for r in rows) == 757, "I16A_DOWNLOSS"
    )
    return [receipt(seal_path), *seal["files"]], rows


def corpus_inventory():
    manifest = read(CORPUS / "proxy_corpus_manifest.json")
    require(
        sha(CORPUS / "proxy_corpus_manifest.json") == transfer.training.EXPECTED_HASHES["corpus"],
        "CORPUS_IDENTITY",
    )
    evidence = [receipt(CORPUS / "proxy_corpus_manifest.json")]
    for key in ("shard_manifest", "patch_index", "normalization", "shared_source_assets"):
        item = manifest[key]
        assert_allowed(item["path"])
        require(sha(item["path"]) == item["sha256"], "CORPUS_MANIFEST_CHANGED: " + key)
        evidence.append(receipt(item["path"]))
    shards = read(manifest["shard_manifest"]["path"])["shards"]
    # Filter membership BEFORE reading/hashing any array, never touch PROXY_EVAL.
    shards = [r for r in shards if r["split"] in ("TRAIN", "DEV")]
    for record in shards:
        for key in ("inputs", "valid"):
            item = record["files"][key]
            require(sha(assert_allowed(item["path"])) == item["sha256"], "TRAIN_DEV_BYTES_CHANGED")
            evidence.append(receipt(item["path"]))
    patches = [
        p
        for p in read(manifest["patch_index"]["path"])["patches"]
        if p["split"] in ("TRAIN", "DEV")
    ]
    shared = read(manifest["shared_source_assets"]["path"])
    assets = {a["source"]["url"]: a["file"] for a in shared["assets"]}
    selected = set()
    for name in transfer.ROI_NAMES:
        s = read(transfer.STORAGE / name / "sentinel_receipt.json")
        selected.update(a["source_item_asset"]["href"] for a in s["bands"].values())
    cached = {}
    for url in sorted(selected):
        if url in assets and Path(assets[url]["path"]).exists():
            a = assets[url]
            require(sha(assert_allowed(a["path"])) == a["sha256"], "SENTINEL_SHARED_BYTES_CHANGED")
            evidence.append(receipt(a["path"]))
            cached[url] = a
    return evidence, shards, patches, cached


def preregistration():
    return {
        "frozen_before_new_science_utc": science.now(),
        "hypotheses": ["H1", "H2", "H3", "H4", "H5"],
        "ROI_names": transfer.ROI_NAMES,
        "alphas": ALPHAS,
        "alpha_selection": False,
        "phase_ROIs": PHASE_ROIS,
        "phase_pixels": [64, 64],
        "core": 128,
        "halo": 16,
        "support_max": 160,
        "merge": "COSINE_FEATHER",
        "rejection_m": 50,
        "monolithic_ROIs": MONOLITHIC_ROIS,
        "monolithic_max_pixels": 300_000,
        "edge_bins": EDGE_BINS,
        "interior_distance_px": 32,
        "outer_edges_in_interior_test": True,
        "H1_rule": "SUPPORTED if >=70% positive-B0 ROIs improve MAE and equal-ROI MAE decreases; "
        "PARTIALLY_SUPPORTED if only one condition; otherwise NOT_SUPPORTED. Zero B0 separate. "
        "Diagnostic broad-win fraction borrows I15 70%, not a new acceptance gate.",
        "H2_rule": "Consistent overlap materiality: p95>2q in >=70% ROIs. Edge dependence "
        "compares minimum pair support-edge distance0:3 vs8:15. Strong phase causality requires "
        "both fixed ROIs to reverse boundary-band association with positive interaction "
        ">4q; these are physical q/derivative materiality units. H2 supported "
        "with material overlap plus phase or monolithic reduction evidence; otherwise partial.",
        "H3_rule": "SUPPORTED with positive interior pits/downloss in a majority of non-ocean ROIs "
        "and a nondecreasing equal-ROI interior dose sequence. PARTIALLY_SUPPORTED otherwise with "
        "some interior failures. Monolithic/phase counterevidence reported; interior is not proof "
        "of independence from a CNN's full receptive field.",
        "H4_rule": "Distribution evidence only: quantile distance=max abs TRAIN-to-population "
        "p01,p05,p50,p95,p99 differences. Spectral SUPPORTED if REAL distance exceeds DEV distance "
        "in >=4/5 channels, partial if1:3; no significance/causal claim. DEM amplitude and "
        "spatial-scale descriptors reported separately. No refit of normalization.",
        "H5_rule": "Numeric audit of scale, normalization, target scale, independent cosine merge "
        "and composition. Any failed invariant supports H5; correct numeric operations do not. "
        "Training core-only versus real full-support/partial-tile use is explicitly DIFFERENT and "
        "belongs to context evidence, not proof of an algebraic bug.",
        "grid_locked_energy": "unique non-DC nearest bins for16/32/128/160px divided by same bins "
        "plus two neighbors each side; detrend/Hann/complete transects. No new gate.",
        "domain_support": "TRAIN/DEV unique union of actual support160 patches & proxy-valid; "
        "REAL valid DEM, pooled ROI observations; channel7 all delivered pixels.",
        "no_I15_data_access": True,
        "REFERENCE_VALUES_BLINDED": True,
        "OPTIMIZER_STEPS": 0,
        "PRODUCTION_CHANGE": False,
        "REMEDIATION_EXECUTED": False,
    }


def preflight():
    require(not OUT.exists(), "REFUSE_EXISTING_DIAG_RUN01")
    require(not STORAGE.exists() or not any(STORAGE.iterdir()), "REFUSE_EXISTING_LARGE_RUN01")
    refs = authenticate_head()
    evidence, rows = authenticate_i16a()
    corpus_evidence, shards, patches, cached = corpus_inventory()
    evidence += corpus_evidence
    for name, (path, expected) in transfer.CHECKPOINTS.items():
        require(sha(path) == expected, "CHECKPOINT_CHANGED: " + name)
        evidence.append(receipt(path))
    require(sha(transfer.SOURCE) == transfer.SOURCE_SHA, "SOURCE_CHANGED")
    evidence.append(receipt(transfer.SOURCE))
    native = science.I06 / "roi_multichunk_control/native_source_window.tif"
    original = read(transfer.OUT / "authentication.json")["evidence"]
    native_receipts = [item for item in original if Path(item["path"]) == native]
    require(len(native_receipts) == 1, "MISSING_NATIVE_WINDOW_RECEIPT")
    require(sha(assert_allowed(native)) == native_receipts[0]["sha256"], "NATIVE_WINDOW_CHANGED")
    evidence.append(receipt(native))
    protected = [
        receipt(ROOT / p)
        for p in science.git("ls-files").splitlines()
        if (ROOT / p).is_file() and not any(token in p.lower() for token in BLIND_TOKENS)
    ]
    OUT.mkdir(parents=True)
    write(
        OUT / "authentication.json",
        {
            "refs": refs,
            "evidence": evidence,
            "shards": shards,
            "patches": patches,
            "cached_sentinel": cached,
            "I16A_ROI_count": len(rows),
        },
    )
    write(OUT / "preservation_before.json", protected)
    write(OUT / "preregistration.json", preregistration())
    write(OUT / "execution_source.json", receipt(__file__))
    print(
        json.dumps(
            {
                "PREFLIGHT": "PASS",
                "authenticated_I16A_files": len(evidence),
                "TRAIN_DEV_shards": len(shards),
                "cached_Sentinel_assets": len(cached),
            }
        ),
        flush=True,
    )
    return 0


def tile_plan(shape, phase=0):
    """Half-core shift with clipped exterior cores, identical halo and support."""
    require(phase in (0, 64), "ONLY_PREREGISTERED_PHASE")
    h, w = shape

    def spans(size):
        edges = sorted({0, size, *range(phase, size, 128)})
        return list(zip(edges[:-1], edges[1:], strict=True))

    result = []
    for r0, r1 in spans(h):
        for c0, c1 in spans(w):
            result.append(
                TileWindow(
                    index=len(result),
                    input_row_start=max(0, r0 - 16),
                    input_row_end=min(h, r1 + 16),
                    input_col_start=max(0, c0 - 16),
                    input_col_end=min(w, c1 + 16),
                    core_row_start=r0,
                    core_row_end=r1,
                    core_col_start=c0,
                    core_col_end=c1,
                    estimated_memory_bytes=0,
                )
            )
    return result


def tile_region(w):
    return np.s_[w.input_row_start : w.input_row_end, w.input_col_start : w.input_col_end]


def model_forward(model, x, counters, label):
    import torch

    require(
        not model.training and all(not p.requires_grad for p in model.parameters()), "NO_TRAINING"
    )
    with torch.no_grad():
        output = model(torch.from_numpy(np.asarray(x[None], np.float32).copy()))[0, 0].cpu().numpy()
    counters[label] = counters.get(label, 0) + 1
    require(output.shape == x.shape[1:] and np.isfinite(output).all(), "INVALID_NEW_FORWARD")
    return output.astype(np.float64) * transfer.training.SCALE


def infer_plan(model, x, counters, label, phase=0):
    tiles = [
        (w, model_forward(model, x[:, tile_region(w)[0], tile_region(w)[1]], counters, label))
        for w in tile_plan(x.shape[1:], phase)
    ]
    merged, rejected = transfer.merge_tiles(tiles, x.shape[1:])
    return merged, tiles, rejected


def load_tiles(name, model_name):
    shape = tuple(read(transfer.OUT / (name + ".json"))["grid"][k] for k in ("height", "width"))
    with load_array(transfer.STORAGE / name / (model_name + "_raw_tiles.npz")) as saved:
        result = [(w, saved[f"tile_{w.index:05d}"].copy()) for w in tile_plan(shape)]
    require(all(a.shape == (w.input_height, w.input_width) for w, a in result), "RAW_TILE_GEOMETRY")
    return result


def input_cache(name):
    with load_array(transfer.STORAGE / name / "transfer_inputs.npz") as archive:
        return {k: archive[k].copy() for k in archive.files}


def distribution(values):
    a = np.asarray(values)
    a = a[np.isfinite(a)]
    if not a.size:
        return {"n": 0, "status": "NOT_ASSESSABLE"}
    q = np.percentile(a, [1, 5, 50, 90, 95, 99])
    return {
        "n": int(a.size),
        "mean": float(np.mean(a, dtype=np.float64)),
        "mean_abs": float(np.mean(np.abs(a), dtype=np.float64)),
        "std": float(np.std(a, dtype=np.float64)),
        "rmse": float(np.sqrt(np.mean(a * a, dtype=np.float64))),
        "min": float(a.min()),
        "max": float(a.max()),
        "max_abs": float(np.abs(a).max()),
        **dict(zip(("p01", "p05", "p50", "p90", "p95", "p99"), map(float, q), strict=True)),
        "abs_gt3_fraction": float((np.abs(a) > 3).mean()),
        "abs_gt5_fraction": float((np.abs(a) > 5).mean()),
    }


def difference(a, b):
    values = np.asarray(a - b)
    values = values[np.isfinite(values)]
    return {
        "MAE": float(np.abs(values).mean()),
        "RMSE": float(np.sqrt(np.mean(values * values))),
        "mean": float(values.mean()),
        "p95_abs": float(np.percentile(np.abs(values), 95)),
        "max_abs": float(np.abs(values).max()),
    }


def overlap_pair(a, b):
    wa, pa = a
    wb, pb = b
    r0, r1 = max(wa.input_row_start, wb.input_row_start), min(wa.input_row_end, wb.input_row_end)
    c0, c1 = max(wa.input_col_start, wb.input_col_start), min(wa.input_col_end, wb.input_col_end)
    if r1 <= r0 or c1 <= c0:
        return None
    rows, cols = np.mgrid[r0:r1, c0:c1]
    aa = pa[
        r0 - wa.input_row_start : r1 - wa.input_row_start,
        c0 - wa.input_col_start : c1 - wa.input_col_start,
    ]
    bb = pb[
        r0 - wb.input_row_start : r1 - wb.input_row_start,
        c0 - wb.input_col_start : c1 - wb.input_col_start,
    ]

    def distances(w):
        support = np.minimum.reduce(
            (
                rows - w.input_row_start,
                w.input_row_end - 1 - rows,
                cols - w.input_col_start,
                w.input_col_end - 1 - cols,
            )
        )
        core = np.minimum.reduce(
            (
                np.abs(rows - w.core_row_start),
                np.abs(rows - (w.core_row_end - 1)),
                np.abs(cols - w.core_col_start),
                np.abs(cols - (w.core_col_end - 1)),
            )
        )
        return support, core

    sa, ca = distances(wa)
    sb, cb = distances(wb)
    return {
        "difference": aa - bb,
        "support_a": sa,
        "support_b": sb,
        "core_a": ca,
        "core_b": cb,
        "rows": rows,
        "cols": cols,
        "tiles": [wa.index, wb.index],
    }


def binned(values, distances):
    return {
        f"{lo}-{hi - 1}" if hi else f">={lo}": distribution(
            values[(distances >= lo) & ((distances < hi) if hi else True)]
        )
        for lo, hi in EDGE_BINS
    }


def overlap_analysis(tiles, valid):
    records = []
    for i, a in enumerate(tiles):
        for b in tiles[i + 1 :]:
            pair = overlap_pair(a, b)
            if pair is None:
                continue
            mask = valid[pair["rows"], pair["cols"]]
            if mask.any():
                records.append(
                    {k: v[mask].ravel() for k, v in pair.items() if isinstance(v, np.ndarray)}
                )
    if not records:
        return {"status": "NOT_ASSESSABLE_NO_OVERLAP", "OVERLAP_PIXEL_PAIRS": 0}
    joined = {k: np.concatenate([r[k] for r in records]) for k in records[0]}
    delta = joined["difference"]
    absolute = np.abs(delta)
    paired_distance = np.minimum(joined["support_a"], joined["support_b"])
    stats = distribution(delta)
    abs_stats = distribution(absolute)
    return {
        "status": "ASSESSABLE",
        "OVERLAP_PIXEL_PAIRS": len(delta),
        "OVERLAP_MEAN_ABS_DIFF": stats["mean_abs"],
        "OVERLAP_P95_ABS_DIFF": abs_stats["p95"],
        "OVERLAP_MAX_ABS_DIFF": stats["max_abs"],
        "signed_difference": stats,
        "absolute_difference": abs_stats,
        "pair_count": len(records),
        "support_edge_samples": binned(
            np.tile(absolute, 2), np.concatenate([joined["support_a"], joined["support_b"]])
        ),
        "core_edge_samples": binned(
            np.tile(absolute, 2), np.concatenate([joined["core_a"], joined["core_b"]])
        ),
        "minimum_pair_support_edge": binned(absolute, paired_distance),
        "note": "Pairs count repeated physical pixels in multiway overlaps; edge samples count "
        "each prediction separately. Minimum pair distance16+ is geometrically unavailable.",
    }


def boundary_geometry(shape, phase=0):
    h, w = shape
    rows, cols = np.indices(shape)
    xs = [c for c in range(phase, w, 128) if 0 < c < w]
    ys = [r for r in range(phase, h, 128) if 0 < r < h]
    internal = np.full(shape, np.inf)
    for c in xs:
        internal = np.minimum(internal, np.abs(cols - c))
    for r in ys:
        internal = np.minimum(internal, np.abs(rows - r))
    outer = np.minimum.reduce((rows, cols, h - 1 - rows, w - 1 - cols))
    boundary = internal == 0
    return {
        "x": xs,
        "y": ys,
        "boundary": boundary,
        "internal_distance": internal,
        "outer_distance": outer,
        "interior": (internal >= 32) & (outer >= 32),
    }


def hydro_masks(base, surface, valid):
    old = np.lib.stride_tricks.sliding_window_view(np.where(valid, base, np.nan), (3, 3))
    new = np.lib.stride_tricks.sliding_window_view(np.where(valid, surface, np.nan), (3, 3))
    neighbors = [0, 1, 2, 3, 5, 6, 7, 8]
    od = old[..., 1, 1, None] - old.reshape(*old.shape[:2], 9)[..., neighbors]
    nd = new[..., 1, 1, None] - new.reshape(*new.shape[:2], 9)[..., neighbors]
    common = np.isfinite(old).all(axis=(-2, -1)) & np.isfinite(new).all(axis=(-2, -1))
    robust = common & (np.abs(od) > 2 * Q).all(axis=-1)
    pits = robust & ~(od < 0).all(axis=-1) & (nd < 0).all(axis=-1)
    down = robust & (od > 0).any(axis=-1) & ~(nd > 0).any(axis=-1)
    return pits, down, common, robust


def hydro_partition(base, surface, valid, geometry):
    pits, down, common, robust = hydro_masks(base, surface, valid)
    interior = geometry["interior"][1:-1, 1:-1]
    near_internal = geometry["internal_distance"][1:-1, 1:-1] < 32
    near_outer = geometry["outer_distance"][1:-1, 1:-1] < 32
    result = {
        "new_pits": int(pits.sum()),
        "downloss": int(down.sum()),
        "Gate_E": "PASS" if not pits.any() and not down.any() else "FAIL",
    }
    for label, mask in (
        ("INTERIOR", interior),
        ("NEAR_SEAM", ~interior),
        ("NEAR_INTERNAL_SEAM", near_internal),
        ("NEAR_OUTER_EDGE", near_outer),
    ):
        n, nr = int((common & mask).sum()), int((robust & mask).sum())
        p, d = int((pits & mask).sum()), int((down & mask).sum())
        result[label] = {
            "new_pits": p,
            "downloss": d,
            "complete_cells": n,
            "robust_cells": nr,
            "pit_density_per_robust_cell": p / nr if nr else None,
            "pit_fraction_of_total": p / result["new_pits"] if result["new_pits"] else 0,
            "downloss_fraction_of_total": d / result["downloss"] if result["downloss"] else 0,
        }
    return result, pits, down


def structural(base, surface, grid):
    before, _ = science.derived(base, grid)
    after, _ = science.derived(surface, grid)
    return {key: difference(after[key], before[key]) for key in transfer.training.PRIMARY}


def seams(residual, grid, phase=0, baseline=None):
    geometry = boundary_geometry(residual.shape, phase)
    basis, _ = science.physical_geometry(grid)
    result = {axis: science.boundary_metrics(residual, geometry[axis], axis) for axis in ("x", "y")}
    supported = [
        r["SEAM_SCORE_m_per_pixel"]
        for r in result.values()
        if r.get("SEAM_SCORE_m_per_pixel") is not None
    ]
    result["mean_supported_seam_metric"] = float(np.mean(supported)) if supported else None
    result["spectrum"] = spectrum(residual, basis)
    if baseline is not None:
        result["comparison"] = {
            axis: frozen.seam_comparison(
                science.boundary_metrics(baseline, geometry[axis], axis), result[axis], Q
            )
            for axis in ("x", "y")
        }
        result["periodicity"] = frozen.periodicity(baseline, residual, basis, Q)
    return result


def spectrum(residual, basis):
    psd = science.frequencies(residual, basis)
    result = {"method": psd["method"], "axis": {}}
    for axis, values in psd["axis"].items():
        if "psd" not in values:
            result["axis"][axis] = {"status": "NOT_ASSESSABLE_NO_COMPLETE_TRANSECT"}
            continue
        power, frequency = np.asarray(values["psd"]), np.asarray(values["frequencies_cycles_pixel"])
        indices = sorted({max(1, int(np.argmin(np.abs(frequency - 1 / p)))) for p in PERIODS})
        neighbors = sorted(
            {j for i in indices for j in range(max(1, i - 2), min(len(power), i + 3))}
        )
        numerator, denominator = float(power[indices].sum()), float(power[neighbors].sum())
        result["axis"][axis] = {
            "complete_transects": values["complete_transects"],
            "period_modes": {
                str(p): {"frequency": float(frequency[i]), "PSD": float(power[i])}
                for p in PERIODS
                for i in [int(np.argmin(np.abs(frequency - 1 / p)))]
            },
            "unique_mode_bins": indices,
            "neighborhood_bins": neighbors,
            "GRID_LOCKED_ENERGY_RATIO": numerator / denominator if denominator else None,
            "broadband_high_frequency_fraction_period_le4px": values[
                "high_frequency_fraction_period_le_4px"
            ],
            "total_nonDC_energy": float(power[1:].sum()),
            "bands": {
                "period4_to16": float(power[(frequency >= 1 / 16) & (frequency < 1 / 4)].sum()),
                "period16_to64": float(power[(frequency >= 1 / 64) & (frequency < 1 / 16)].sum()),
                "period_ge64": float(power[(frequency > 0) & (frequency < 1 / 64)].sum()),
            },
        }
    return result


def dose_surfaces(base, residual, valid):
    for alpha in ALPHAS:
        yield alpha, np.where(valid, base + alpha * residual, np.nan)


def dose_analysis(base, residual, valid, grid, folder):
    geometry = boundary_geometry(valid.shape)
    np.savez_compressed(
        folder / "boundary_partition.npz",
        **{k: geometry[k] for k in ("boundary", "internal_distance", "outer_distance", "interior")},
    )
    rows = []
    for alpha, surface in dose_surfaces(base, residual, valid):
        hydro, pits, down = hydro_partition(base, surface, valid, geometry)
        row = {
            "alpha": alpha,
            "residual_mean_abs": float(np.abs(residual[valid]).mean()) * alpha,
            **hydro,
            "structural_changes": structural(base, surface, grid),
            "seams": seams(np.where(valid, alpha * residual, np.nan), grid),
        }
        rows.append(row)
        np.savez_compressed(
            folder / f"dose_{alpha:.2f}.npz", surface=surface, new_pits=pits, downloss=down
        )
    return rows


def independent_merge(tiles, shape):
    sums, weights = np.zeros(shape), np.zeros(shape)
    rejected = 0

    def axis(lo, hi, c0, c1):
        p = np.arange(lo, hi)
        a = np.ones(len(p))
        a[p < c0] = (p[p < c0] - lo) / (c0 - lo - 1) if c0 - lo > 1 else 0
        a[p >= c1] = (hi - 1 - p[p >= c1]) / (hi - c1 - 1) if hi - c1 > 1 else 0
        return (1 - np.cos(np.pi * a)) / 2

    for w, values in tiles:
        accepted = np.isfinite(values) & (np.abs(values) <= 50)
        rejected += int((~accepted).sum())
        weight = (
            axis(w.input_row_start, w.input_row_end, w.core_row_start, w.core_row_end)[:, None]
            * axis(w.input_col_start, w.input_col_end, w.core_col_start, w.core_col_end)[None]
        )
        region = tile_region(w)
        sums[region] += np.where(accepted, values * weight, 0)
        weights[region] += np.where(accepted, weight, 0)
    return np.divide(sums, weights, out=np.zeros(shape), where=weights > 0), rejected


def adapter_audit(name, row, cache, base, valid, tiles, surface):
    source = transfer.SOURCE
    if name == "multichunk_control":
        source = science.I06 / "roi_multichunk_control/native_source_window.tif"
    rebuilt, mask = transfer.real_base(assert_allowed(source), row["grid"])
    numeric = {
        "B_real_reconstruction_max_abs_m": float(np.max(np.abs(base[valid] - rebuilt[valid]))),
        "DEM_validity_mismatch_pixels": int((mask != valid).sum()),
        "normalization_max_abs": float(
            np.max(np.abs(transfer.normalize(cache["inputs"]) - cache["normalized"]))
        ),
        "channel7_mismatch_pixels": int((cache["inputs"][6] != valid).sum()),
        "NDVI_max_abs": float(
            np.max(np.abs(proxy.ndvi(cache["inputs"][1], cache["inputs"][4]) - cache["inputs"][5]))
        ),
    }
    for index, band in enumerate(transfer.corpus.BANDS, 1):
        raw = load_array(transfer.STORAGE / name / (band + "_raw.npy"))
        reflectance = proxy.reflectance(raw, np.isfinite(raw))
        numeric[band + "_reflectance_scale_once_max_abs"] = float(
            np.max(np.abs(reflectance - cache["inputs"][index]))
        )
    numeric["residual_norm_recovery_max_abs_m"] = max(
        float(
            np.max(
                np.abs(
                    (p / transfer.training.SCALE).astype(np.float32).astype(np.float64)
                    * transfer.training.SCALE
                    - p
                )
            )
        )
        for _, p in tiles
    )
    independent, rejected = independent_merge(tiles, valid.shape)
    production, counted = transfer.merge_tiles(tiles, valid.shape)
    numeric["independent_merge_max_abs_m"] = float(np.max(np.abs(independent - production)))
    numeric["SR_composition_max_abs_m"] = float(
        np.max(np.abs((base + production)[valid] - surface[valid]))
    )
    exact_fields = [v for k, v in numeric.items() if k != "independent_merge_max_abs_m"]
    numerical_pass = (
        all(v == 0 for v in exact_fields) and numeric["independent_merge_max_abs_m"] <= 1e-12
    )
    require(rejected == counted, "REJECTION_COUNT_MISMATCH")
    return {
        "status": "PASS" if numerical_pass else "FAIL",
        "numeric": numeric,
        "rejected_contributions": rejected,
        "digests": {
            "physical_inputs": transfer.corpus.logical_hash(cache["inputs"]),
            "normalized_inputs": transfer.corpus.logical_hash(cache["normalized"]),
            "merged_residual": transfer.corpus.logical_hash(production),
        },
        "once_only_chain": "masked float32(raw)/100→round2→bilinear→frozen TRAIN normalization→"
        "network residual_norm→float64×TARGET_SCALE_M→cosine weighted merge with ±50 contribution "
        "rejection→final ±50 safety→B_real+residual; no post-training calibration",
    }


def registration_audit(name, grid):
    s = read(transfer.STORAGE / name / "sentinel_receipt.json")
    rows = {}
    for band, item in s["bands"].items():
        target = item["target_grid"]
        same = (
            target["crs"] == grid["crs"]
            and target["transform"] == grid["transform"]
            and target["shape"] == [grid["height"], grid["width"]]
        )
        centers = [(0.5, 0.5), (grid["width"] - 0.5, grid["height"] - 0.5)]
        tr, bt = Affine(*target["transform"]), Affine(*grid["transform"])
        offsets = [(~bt) * (tr * xy) for xy in centers]
        equivalent = max(
            max(abs(a - b) for a, b in zip(xy, off, strict=True))
            for xy, off in zip(centers, offsets, strict=True)
        )
        rows[band] = {
            "same_grid": same,
            "target_center_offset_pixels": equivalent,
            "resampling": item["resampling"],
            "source_grid": item["source_grid"],
        }
    return {
        "status": "PASS"
        if all(r["same_grid"] and r["target_center_offset_pixels"] < 1e-8 for r in rows.values())
        else "FAIL",
        "bands": rows,
        "scope": "Logical warp/pixel-center registration only.",
    }


def raw_attribution(tiles, merged, valid, grid):
    core = np.full(valid.shape, np.nan)
    for w, p in tiles:
        rr, cc = w.core_row_start - w.input_row_start, w.core_col_start - w.input_col_start
        core[w.core_row_start : w.core_row_end, w.core_col_start : w.core_col_end] = p[
            rr : rr + w.core_height, cc : cc + w.core_width
        ]
    return {
        "raw_core_mosaic": seams(np.where(valid, core, np.nan), grid),
        "merged": seams(np.where(valid, merged, np.nan), grid),
        "core_to_merged": difference(np.where(valid, core, np.nan), merged),
        "interpretation": "Core-only assembly is a diagnostic of pre-feather tile outputs, "
        "not a proposed replacement production merge.",
    }


def proxy_native_window(row):
    grid = row["grid"]
    bounds = rasterio.transform.array_bounds(
        grid["height"], grid["width"], Affine(*grid["transform"])
    )
    with rasterio.open(assert_allowed(transfer.SOURCE)) as src:
        window = from_bounds(*bounds, transform=src.transform)
        # Cover existing ROI with source-native pixels; align top-left to the
        # global D3 lattice; only incomplete bottom/right strips are discarded.
        c0, r0 = (
            max(0, int(np.floor(window.col_off)) // 3 * 3),
            max(0, int(np.floor(window.row_off)) // 3 * 3),
        )
        c1 = min(src.width, int(np.ceil(window.col_off + window.width)))
        r1 = min(src.height, int(np.ceil(window.row_off + window.height)))
        c1, r1 = c0 + (c1 - c0) // 3 * 3, r0 + (r1 - r0) // 3 * 3
        win = Window(c0, r0, c1 - c0, r1 - r0)
        raw = src.read(1, window=win, out_dtype="float32")
        valid = (src.read_masks(1, window=win) > 0) & np.isfinite(raw)
        if src.nodata is not None:
            valid &= raw != src.nodata
        target = transfer.scale_raw(raw, valid)
        tr = src.window_transform(win)
        native = {
            "crs": str(src.crs),
            "transform": list(tr)[:6],
            "width": int(win.width),
            "height": int(win.height),
            "resolution": list(src.res),
            "source_window": [c0, r0, c1 - c0, r1 - r0],
        }
    return target, valid, native


def proxy_sentinel(name, grid, cached, folder):
    source = read(transfer.STORAGE / name / "sentinel_receipt.json")
    bands, receipts = [], {}
    target = {
        "crs": grid["crs"],
        "transform": grid["transform"],
        "shape": [grid["height"], grid["width"]],
    }
    for band in transfer.corpus.BANDS:
        asset = source["bands"][band]["source_item_asset"].copy()
        uri = asset["href"]
        if uri in cached:
            asset.update(href=cached[uri]["path"], frozen_remote_href=uri)
        values, audit = transfer.corpus.warp_raw(asset, target, folder / (band + "_proxy_raw.npy"))
        bands.append(values)
        receipts[band] = audit
    return bands, {
        "item_id": source["item_id"],
        "same_I16A_item": True,
        "bands": receipts,
        "selection_requests": 0,
        "resampling": "frozen I09 native-grid WarpedVRT bilinear",
    }


def same_geography(row, model, cached, counters, folder):
    target, dem_valid, grid = proxy_native_window(row)
    coarse, base, expected, valid = proxy.proxy(
        target, dem_valid, Affine(*grid["transform"]), grid["crs"]
    )
    bands, sentinel = proxy_sentinel(row["ROI"], grid, cached, folder)
    inputs = np.stack(
        [
            np.where(valid, base, 0),
            *bands,
            proxy.ndvi(bands[0], bands[3]),
            dem_valid.astype(np.float32),
        ]
    )
    # Proxy normalization validity is the strict proxy-valid mask, as in I09.
    normalized = np.array(inputs, dtype=np.float32)
    mean = np.asarray(transfer.training.MEAN, np.float32)[:, None, None]
    std = np.asarray(transfer.training.STD, np.float32)[:, None, None]
    normalized[:6] = np.where(valid[None], (normalized[:6] - mean) / std, 0)
    residual, tiles, rejected = infer_plan(model, normalized, counters, "same_geography90_30")
    surface, final_rejected = transfer.compose(base, residual, valid)
    np.savez_compressed(
        folder / "same_geography90_30.npz",
        T30=target,
        L90=coarse,
        B30=base,
        valid=valid,
        inputs=inputs,
        normalized=normalized,
        M2=surface,
        residual=residual,
    )
    np.savez_compressed(
        folder / "proxy_raw_tiles.npz", **{f"tile_{w.index:05d}": p for w, p in tiles}
    )
    # Restrict both comparisons to the same strict-valid domain.
    baseline_error = difference(np.where(valid, base, np.nan), np.where(valid, target, np.nan))
    model_error = difference(surface, target)
    bmae, mmae = baseline_error["MAE"], model_error["MAE"]
    features_target, _ = science.derived(np.where(valid, target, np.nan), grid)
    structural_errors = {}
    for name, values in (("B30", base), ("M2", surface)):
        features, _ = science.derived(np.where(valid, values, np.nan), grid)
        structural_errors[name] = {
            k: difference(features[k], features_target[k]) for k in transfer.training.PRIMARY
        }
    geometry = boundary_geometry(valid.shape)
    hydro, _, _ = hydro_partition(base, surface, valid, geometry)
    return {
        "ROI": row["ROI"],
        "grid": grid,
        "valid_pixels": int(valid.sum()),
        "PROXY90_30_MAE_B0": bmae,
        "PROXY90_30_MAE_M2": mmae,
        "PROXY90_30_RMSE_B0": baseline_error["RMSE"],
        "PROXY90_30_RMSE_M2": model_error["RMSE"],
        "RELATIVE_IMPROVEMENT": (bmae - mmae) / bmae if bmae else None,
        "zero_baseline": bmae == 0,
        "zero_baseline_exact_M2": mmae == 0 if bmae == 0 else None,
        "structural_errors": structural_errors,
        "hydrology": hydro,
        "seams": seams(
            np.where(valid, residual, np.nan), grid, baseline=np.where(valid, 0.0, np.nan)
        ),
        "rejected_contributions": rejected,
        "final_rejected": final_rejected,
        "sentinel": sentinel,
        "checkpoint_sha256": transfer.CHECKPOINTS["M2"][1],
        "reconstruction_identity_max_abs_m": float(
            np.max(np.abs((base + expected)[valid] - target[valid]))
        ),
        "scope": "Same-source diagnostic target, separate from proxy acceptance. "
        "The native grid changes the proportion of exterior pixels.",
    }


def anomaly_map(residual):
    result = np.full(residual.shape, np.nan)
    result[1:-1, 1:-1] = (
        np.abs(residual[1:-1, 2:] - 2 * residual[1:-1, 1:-1] + residual[1:-1, :-2])
        + np.abs(residual[2:, 1:-1] - 2 * residual[1:-1, 1:-1] + residual[:-2, 1:-1])
    ) / 2
    return result


def phase_association(canonical, shifted, valid):
    a, b = boundary_geometry(valid.shape), boundary_geometry(valid.shape, 64)
    domain = valid & (a["outer_distance"] >= 32)
    ca = domain & (a["internal_distance"] <= 3) & (b["internal_distance"] >= 32)
    sb = domain & (b["internal_distance"] <= 3) & (a["internal_distance"] >= 32)
    am, bm = anomaly_map(canonical), anomaly_map(shifted)
    available = ca.any() and sb.any()
    means = {
        "canonical_at_canonical": float(np.nanmean(am[ca])) if ca.any() else None,
        "canonical_at_shifted": float(np.nanmean(am[sb])) if sb.any() else None,
        "shifted_at_canonical": float(np.nanmean(bm[ca])) if ca.any() else None,
        "shifted_at_shifted": float(np.nanmean(bm[sb])) if sb.any() else None,
    }
    interaction = None
    reversal = False
    if available:
        first = means["canonical_at_canonical"] - means["canonical_at_shifted"]
        second = means["shifted_at_shifted"] - means["shifted_at_canonical"]
        interaction, reversal = first + second, first > 0 and second > 0
    moves = True if available and reversal and interaction > 4 * Q else "ambiguous"
    return {
        "SEAM_MOVES_WITH_GRID": moves,
        "means_m_per_pixel2": means,
        "difference_in_differences": interaction,
        "reversal": reversal,
        "canonical_band_pixels": int(ca.sum()),
        "shifted_band_pixels": int(sb.sum()),
        "materiality_m": 4 * Q,
    }, {
        "canonical_boundaries": a["boundary"],
        "shifted_boundaries": b["boundary"],
        "canonical_anomaly": am,
        "shifted_anomaly": bm,
        "canonical_exclusive_band": ca,
        "shifted_exclusive_band": sb,
    }


def phase_control(row, model, cache, base, canonical, valid, counters, folder):
    residual, tiles, rejected = infer_plan(model, cache["normalized"], counters, "phase_shift", 64)
    surface, _ = transfer.compose(base, residual, valid)
    original = canonical - base
    association, maps = phase_association(original, np.where(valid, residual, np.nan), valid)
    np.savez_compressed(
        folder / "phase_shift_control.npz", surface=surface, residual=residual, **maps
    )
    np.savez_compressed(
        folder / "phase_raw_tiles.npz", **{f"tile_{w.index:05d}": p for w, p in tiles}
    )
    hydro, _, _ = hydro_partition(base, surface, valid, boundary_geometry(valid.shape, 64))
    d = difference(surface, canonical)
    return {
        "status": "COMPLETE",
        "same_input_sha256": transfer.corpus.logical_hash(cache["normalized"]),
        "GRID_PHASE_SHIFT_MAE": d["MAE"],
        "GRID_PHASE_SHIFT_MAX": d["max_abs"],
        "surface_difference": d,
        "association": association,
        "hydrology": hydro,
        "canonical_at_canonical": seams(original, row["grid"]),
        "canonical_at_shifted": seams(original, row["grid"], 64),
        "shifted_at_canonical": seams(np.where(valid, residual, np.nan), row["grid"]),
        "shifted_at_shifted": seams(np.where(valid, residual, np.nan), row["grid"], 64),
        "rejected_contributions": rejected,
    }


def monolithic_possible(shape):
    return min(shape) >= 16 and int(np.prod(shape)) <= 300_000


def monolithic_control(row, model, cache, base, canonical, valid, counters, folder):
    if not monolithic_possible(valid.shape):
        return {"status": "NOT_ASSESSABLE", "reason": "outside preregistered safe dimensions"}
    residual = model_forward(model, cache["normalized"], counters, "monolithic")
    surface, rejected = transfer.compose(base, residual, valid)
    np.savez_compressed(folder / "monolithic_control.npz", surface=surface, residual=residual)
    hydro, _, _ = hydro_partition(base, surface, valid, boundary_geometry(valid.shape))
    mono = seams(np.where(valid, surface - base, np.nan), row["grid"])
    old = seams(canonical - base, row["grid"])
    a, b = old["mean_supported_seam_metric"], mono["mean_supported_seam_metric"]
    return {
        "status": "COMPLETE",
        "shape": list(valid.shape),
        "no_internal_tiling": True,
        "surface_difference": difference(surface, canonical),
        "hydrology": hydro,
        "canonical_seams": old,
        "monolithic_seams": mono,
        "supported_seam_metric_reduction": a - b if a is not None and b is not None else None,
        "rejected_final_pixels": rejected,
    }


def normalized_values(inputs, valid):
    mean = np.asarray(transfer.training.MEAN, np.float32)[:, None, None]
    std = np.asarray(transfer.training.STD, np.float32)[:, None, None]
    normalized = np.array(inputs, dtype=np.float32, copy=True)
    normalized[:6] = np.where(valid[None], (normalized[:6] - mean) / std, 0)
    return normalized


def support_union(shape, patches):
    support = np.zeros(shape, dtype=bool)
    for patch in patches:
        c0, r0, c1, r1 = patch["local_support"]
        support[r0:r1, c0:c1] = True
    return support


def domain_samples(inputs, normalized, valid, support, grid):
    usable = valid & support
    require(np.isin(inputs[6], [0, 1]).all(), "INVALID_CHANNEL7")
    features, physical = science.derived(np.where(usable, inputs[0], np.nan), grid)
    return {
        "channels": {
            key: normalized[i][support if i == 6 else usable] for i, key in enumerate(CHANNELS)
        },
        "B_spatial": {
            key: features[key][usable].astype(np.float32) for key in transfer.training.PRIMARY
        },
        "physical_basis_m": physical["basis_m"],
    }


def pool_domain(samples):
    result = {
        group: {
            key: distribution(np.concatenate([sample[group][key] for sample in samples]))
            for key in samples[0][group]
        }
        for group in ("channels", "B_spatial")
    }
    result["valid_fraction"] = result["channels"]["mask"]["mean"]
    return result


def proxy_domain(inventory):
    blocks = {}
    for patch in inventory["patches"]:
        blocks.setdefault(patch["block_id"], []).append(patch)
    result = {}
    for split in ("TRAIN", "DEV"):
        samples = []
        for shard in inventory["shards"]:
            if shard["split"] != split or shard["block_id"] not in blocks:
                continue
            files = shard["files"]
            inputs = load_array(files["inputs"]["path"], mmap=True)
            valid = load_array(files["valid"]["path"], mmap=True)
            support = support_union(valid.shape, blocks[shard["block_id"]])
            grid = {**shard["grid"], "height": valid.shape[0], "width": valid.shape[1]}
            samples.append(
                domain_samples(inputs, normalized_values(inputs, valid), valid, support, grid)
            )
        result[split] = pool_domain(samples)
    return result


def invalid_proximity(valid, pits, down):
    from scipy.ndimage import distance_transform_edt

    if valid.all():
        return {"invalid_pixels": 0, "status": "NO_INVALID_PIXELS"}
    distances = distance_transform_edt(valid)[1:-1, 1:-1]
    return {
        "invalid_pixels": int((~valid).sum()),
        "pit_distance_px": distribution(distances[pits]),
        "downloss_distance_px": distribution(distances[down]),
    }


def adapter_table():
    return [
        [
            "Source spacing",
            "~90 m from strict D3",
            "~90 m from strict D3",
            "Native ~30 m",
            "DIFFERENT",
        ],
        ["Target spacing", "~30 m DEM grid", "~30 m DEM grid", "10 m EPSG:3857", "DIFFERENT"],
        [
            "Factor",
            "Exact D3 lattice",
            "Exact D3 lattice",
            "Nominal ×3, native affine to fixed 10 m",
            "ANALOGOUS",
        ],
        [
            "B construction",
            "Bilinear from D3 with strict support",
            "Same frozen strict support",
            "Bilinear from native DEM, nearest validity",
            "ANALOGOUS",
        ],
        [
            "Spectral grid",
            "Bilinear onto proxy target",
            "Bilinear onto proxy target",
            "Bilinear onto 10 m grid",
            "ANALOGOUS",
        ],
        ["Normalization", "Frozen I09 TRAIN mean/std", "Same", "Same", "IDENTICAL"],
        [
            "Target semantics",
            "Measured T30−B30",
            "Measured T30−B30",
            "10 m prediction over B_real, target blind",
            "DIFFERENT",
        ],
        [
            "Residual composition",
            "B + residual in metres",
            "B + residual in metres",
            "B + residual in metres, ±50 m safety",
            "ANALOGOUS",
        ],
        [
            "Mask",
            "DEM flag, strict proxy validity for continuous inputs",
            "Same",
            "Warped DEM flag also gates continuous inputs",
            "ANALOGOUS",
        ],
        [
            "Tile geometry",
            "160 support / 128 supervised core",
            "160 support / 128 scored core",
            "160 max support / 128 core, clipped exteriors",
            "ANALOGOUS",
        ],
        [
            "Halo/context",
            "16 halo, full support",
            "16 halo, full support",
            "16 halo where available, halo outputs merged",
            "DIFFERENT",
        ],
        [
            "Stitching",
            "None, per-patch core loss",
            "None, per-patch core scoring",
            "Cosine feather across supports",
            "DIFFERENT",
        ],
    ]


def classify(rows, domain):
    scale = [r["scale"] for r in rows if "PROXY90_30_MAE_B0" in r["scale"]]
    scale_complete = len(scale) == len(rows)
    positive = [r for r in scale if r["PROXY90_30_MAE_B0"] > 0]
    wins = sum(r["RELATIVE_IMPROVEMENT"] > 0 for r in positive)
    columns = ("PROXY90_30_MAE_B0", "PROXY90_30_MAE_M2", "PROXY90_30_RMSE_B0", "PROXY90_30_RMSE_M2")
    macro = {key: float(np.mean([r[key] for r in scale])) if scale else None for key in columns}
    macro["mean_per_ROI_relative_improvement"] = (
        float(np.mean([r["RELATIVE_IMPROVEMENT"] for r in positive])) if positive else None
    )
    broad = bool(positive) and wins / len(positive) >= 0.7
    improvement = bool(scale) and macro[columns[1]] < macro[columns[0]]
    h1 = (
        "SUPPORTED"
        if broad and improvement
        else "PARTIALLY_SUPPORTED"
        if broad or improvement
        else "NOT_SUPPORTED"
    )

    if not scale_complete:
        h1 = "UNRESOLVED"

    overlaps = [r["overlap"]["M2"] for r in rows if r["overlap"]["M2"]["OVERLAP_PIXEL_PAIRS"]]
    material = sum(r["OVERLAP_P95_ABS_DIFF"] > 2 * Q for r in overlaps)
    edge = sum(
        r["minimum_pair_support_edge"]["0-3"].get("mean", -1)
        > r["minimum_pair_support_edge"]["8-15"].get("mean", float("inf"))
        for r in overlaps
    )
    phase = [r["phase"]["association"]["SEAM_MOVES_WITH_GRID"] for r in rows if "phase" in r]
    mono = [r["monolithic"] for r in rows if r.get("monolithic", {}).get("status") == "COMPLETE"]
    strong_phase = len(phase) == 2 and all(value is True for value in phase)
    mono_support = any((r["supported_seam_metric_reduction"] or 0) > 4 * Q for r in mono)
    context = bool(overlaps) and material / len(overlaps) >= 0.7
    h2 = (
        "SUPPORTED"
        if context and (strong_phase or mono_support)
        else "PARTIALLY_SUPPORTED"
        if context or strong_phase or mono_support
        else "NOT_SUPPORTED"
    )

    metrics = ("new_pits", "downloss")
    dose = [
        {
            "alpha": alpha,
            **{
                part: {
                    key: sum(
                        (row["dose"][i] if part == "TOTAL" else row["dose"][i][part])[key]
                        for row in rows
                    )
                    for key in metrics
                }
                for part in ("TOTAL", "NEAR_SEAM", "INTERIOR")
            },
        }
        for i, alpha in enumerate(ALPHAS)
    ]
    monotone = all(
        b["INTERIOR"][key] >= a["INTERIOR"][key]
        for a, b in zip(dose[:-1], dose[1:], strict=True)
        for key in metrics
    )
    inland = [r for r in rows if r["ROI"] != "ocean_core"]
    interior_count = sum(
        all(row["dose"][-1]["INTERIOR"][key] > 0 for key in metrics) for row in inland
    )
    h3 = (
        "SUPPORTED"
        if interior_count > len(inland) / 2 and monotone
        else "PARTIALLY_SUPPORTED"
        if interior_count
        else "NOT_SUPPORTED"
    )

    distances = {}
    for name in CHANNELS[:-1]:
        ref = domain["TRAIN"]["channels"][name]
        distances[name] = {
            s: max(
                abs(ref[q] - domain[s]["channels"][name][q])
                for q in ("p01", "p05", "p50", "p95", "p99")
            )
            for s in ("DEV", "REAL")
        }
    spectral = sum(d["REAL"] > d["DEV"] for n, d in distances.items() if n != "B")
    h4 = (
        "SUPPORTED"
        if spectral >= 4
        else "PARTIALLY_SUPPORTED"
        if spectral or distances["B"]["REAL"] > distances["B"]["DEV"]
        else "NOT_SUPPORTED"
    )
    h5 = (
        "SUPPORTED"
        if any(
            r["adapter"]["status"] == "FAIL" or r["registration"]["status"] == "FAIL" for r in rows
        )
        else "NOT_SUPPORTED"
    )
    primary = "UNRESOLVED"
    secondary = None
    stage = "S02_I16A_ADDITIONAL_DIAGNOSTICS"
    if h5 == "SUPPORTED":
        primary, stage = "ADAPTER_COMPOSITION_MISMATCH", "S02_I16A_ADAPTER_CORRECTION_DESIGN"
    elif h1 == h2 == "SUPPORTED":
        primary, secondary = "SCALE_EXTRAPOLATION", "TILE_CONTEXT"
        stage = "S02_I16A_COMBINED_TRANSFER_REMEDIATION_DESIGN"
    elif h2 == "SUPPORTED":
        primary, stage = "TILE_CONTEXT", "S02_I16A_TILE_CONTEXT_REMEDIATION_DESIGN"
    elif h1 == "SUPPORTED":
        primary, stage = "SCALE_EXTRAPOLATION", "S02_I16A_SCALE_TRANSFER_RETRAINING_DESIGN"
    if secondary is None and primary != "UNRESOLVED" and h3 == "SUPPORTED":
        secondary = "INTRINSIC_RESIDUAL_GEOMORPHOLOGY"
    return {
        "I16A_DIAG_STATUS": "PASS" if scale_complete else "INCOMPLETE",
        "I16A_STATUS": "FAIL",
        "H1_SCALE_EXTRAPOLATION_FAILURE": h1,
        "H2_TILE_CONTEXT_FAILURE": h2,
        "H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY_FAILURE": h3,
        "H4_INPUT_DOMAIN_SHIFT": h4,
        "H5_ADAPTER_COMPOSITION_MISMATCH": h5,
        "TILE_GRID_CAUSALITY": "STRONGLY_SUPPORTED" if strong_phase else "PARTIAL_OR_WEAK",
        "SPECTRAL_DOMAIN_SHIFT": "SUPPORTED"
        if spectral >= 4
        else "WEAK"
        if spectral
        else "NOT_SUPPORTED",
        "PRIMARY_FAILURE_MECHANISM": primary,
        "SECONDARY_FAILURE_MECHANISM": secondary,
        "NEXT_STAGE": stage,
        "PRODUCTION_CHANGE": False,
        "REFERENCE_VALUES_BLINDED": True,
        "REFERENCE_USED": False,
        "OPTIMIZER_STEPS": 0,
        "alpha_selection": False,
        "evidence": {
            "scale_macro_equal_ROI": macro,
            "scale_wins": wins,
            "positive_baseline_ROIs": len(positive),
            "overlap_material_ROIs": material,
            "overlap_edge_gradient_ROIs": edge,
            "overlap_assessable_ROIs": len(overlaps),
            "phase_moves": phase,
            "mono_reduction_material": mono_support,
            "dose_pooled": dose,
            "interior_monotone": monotone,
            "non_ocean_ROIs_with_interior_failures": interior_count,
            "max_quantile_distances_z": distances,
            "spectral_channels_beyond_DEV": spectral,
        },
    }


def inspect_roi(row, model, cached, counters):
    name, grid = row["ROI"], row["grid"]
    source = transfer.STORAGE / name
    folder = STORAGE / name
    folder.mkdir()
    cache = input_cache(name)
    base, valid = raster_values(source / "B0.tif")
    surfaces, residuals, comparisons = {}, {}, {}
    for model_name in transfer.MODELS:
        surfaces[model_name], sr_valid = raster_values(source / (model_name + "_SR.tif"))
        residuals[model_name], res_valid = raster_values(source / (model_name + "_RESIDUAL.tif"))
        require(
            np.array_equal(valid, sr_valid) and np.array_equal(valid, res_valid), "VALIDITY_DRIFT"
        )
        require(
            np.array_equal((surfaces[model_name] - base)[valid], residuals[model_name][valid]),
            "EFFECTIVE_RESIDUAL_DRIFT",
        )
        comparisons[model_name] = {
            "residual": distribution(residuals[model_name][valid]),
            "structural": row["structural"][model_name],
            "frozen_Gate_E": row["hydrology"][model_name],
            "frozen_Gate_F": row["seams"][model_name],
            "effective": seams(residuals[model_name], grid),
        }
    overlap, attribution = {}, {}
    for name_model in ("M1", "M2"):
        tiles = load_tiles(name, name_model)
        merged, rejected = transfer.merge_tiles(tiles, valid.shape)
        unguarded, _ = transfer.merge_tiles(tiles, valid.shape, guard=False)
        overlap[name_model] = overlap_analysis(tiles, valid)
        attribution[name_model] = raw_attribution(tiles, merged, valid, grid)
        attribution[name_model]["merged_without_rejection"] = seams(
            np.where(valid, unguarded, np.nan), grid
        )
        attribution[name_model]["effective"] = comparisons[name_model]["effective"]
        attribution[name_model]["rejected_contributions"] = rejected
        attribution[name_model]["finalizer_rejected"] = row["audit"][name_model][
            "finalizer_rejected"
        ]
        if name_model == "M2":
            audit = adapter_audit(name, row, cache, base, valid, tiles, surfaces["M2"])
    dose = dose_analysis(base, residuals["M2"], valid, grid, folder)
    end = dose[-1]
    require(
        end["new_pits"] == row["hydrology"]["M2"]["new_robust_pits"]
        and end["downloss"] == row["hydrology"]["M2"]["robust_downslope_loss"],
        "DOSE_ENDPOINT_DRIFT",
    )
    _, pits, down = hydro_partition(base, surfaces["M2"], valid, boundary_geometry(valid.shape))
    try:
        scale = same_geography(row, model, cached, counters, folder)
    except transfer.corpus.CorpusBlockedError as exc:
        scale = {"status": "BLOCKED_SENTINEL", "reason": str(exc)}
    result = {
        "ROI": name,
        "scale": scale,
        "overlap": overlap,
        "dose": dose,
        "adapter": audit,
        "registration": registration_audit(name, grid),
        "raw_vs_merged": attribution,
        "model_comparison": comparisons,
        "invalid_proximity": invalid_proximity(valid, pits, down),
    }
    if name in PHASE_ROIS:
        result["phase"] = phase_control(
            row, model, cache, base, surfaces["M2"], valid, counters, folder
        )
    if name in MONOLITHIC_ROIS:
        result["monolithic"] = monolithic_control(
            row, model, cache, base, surfaces["M2"], valid, counters, folder
        )
    return result, domain_samples(
        cache["inputs"], cache["normalized"], valid, np.ones_like(valid), grid
    )


def execute():
    inventory = read(OUT / "authentication.json")
    check_receipt(read(OUT / "execution_source.json"))
    authenticate_head()
    for item in inventory["evidence"]:
        assert_allowed(item["path"])
        check_receipt(item)
    require(not (OUT / "decision.json").exists(), "REFUSE_EXISTING_RESULT")
    STORAGE.mkdir(parents=True, exist_ok=True)
    require(not any(STORAGE.iterdir()), "REFUSE_EXISTING_LARGE_RUN01")
    model, audit = transfer.load_models()
    rows, samples, counters = [], [], {}
    for name in transfer.ROI_NAMES:
        row = read(transfer.OUT / (name + ".json"))
        print("Diagnosing", name, flush=True)
        result, sample = inspect_roi(row, model["M2"], inventory["cached_sentinel"], counters)
        write(OUT / (name + ".json"), result)
        rows.append(result)
        samples.append(sample)
    print("Comparing TRAIN / DEV / REAL distributions", flush=True)
    domain = {"REAL": pool_domain(samples), **proxy_domain(inventory)}
    write(OUT / "domain.json", domain)
    write(OUT / "adapter_contract.json", adapter_table())
    decision = classify(rows, domain)
    for item in read(OUT / "preservation_before.json"):
        check_receipt(item)
    authenticate_head()
    write(OUT / "decision.json", decision)
    write(
        OUT / "execution.json",
        {
            "forward_counts": counters,
            "device": "CPU",
            "deterministic_algorithms": True,
            "model": audit["M2"],
        },
    )
    print(json.dumps(decision, indent=2), flush=True)
    return 0


def run_receipts():
    return [
        receipt(path)
        for path in sorted([*OUT.glob("*.json"), *STORAGE.rglob("*"), REPORT])
        if path.is_file() and path.name != "final_seal.json"
    ]


def seal():
    require(not (OUT / "final_seal.json").exists(), "REFUSE_EXISTING_SEAL")
    require((OUT / "execution.json").is_file(), "DIAG_EXECUTION_MISSING")
    require(REPORT.is_file(), "MISSING_REPORT")
    write(OUT / "final_seal.json", {"files": run_receipts()})
    return verify()


def verify():
    authenticate_head()
    final = read(OUT / "final_seal.json")
    required = {
        str(p.resolve())
        for p in (
            REPORT,
            OUT / "authentication.json",
            OUT / "decision.json",
            OUT / "preregistration.json",
            OUT / "preservation_before.json",
            OUT / "execution.json",
            OUT / "execution_source.json",
            OUT / "domain.json",
            OUT / "adapter_contract.json",
            *(OUT / (name + ".json") for name in transfer.ROI_NAMES),
        )
    }
    actual = {str(assert_allowed(item["path"])) for item in final["files"]}
    require(required <= actual, "INCOMPLETE_DIAG_SEAL")
    for item in final["files"]:
        check_receipt(item)
    for key, items in (
        ("inputs", read(OUT / "authentication.json")["evidence"]),
        ("preserved", read(OUT / "preservation_before.json")),
        ("script", [read(OUT / "execution_source.json")]),
    ):
        require(bool(items), "EMPTY_RECEIPTS: " + key)
        for item in items:
            assert_allowed(item["path"])
            check_receipt(item)
    print("VERIFY PASS (read-only)", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("preflight", "execute", "seal", "verify"):
        mode.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    for name, action in (
        ("preflight", preflight),
        ("execute", execute),
        ("seal", seal),
        ("verify", verify),
    ):
        if getattr(args, name):
            return action()
    raise AssertionError("Missing mode")


if __name__ == "__main__":
    sys.exit(main())
