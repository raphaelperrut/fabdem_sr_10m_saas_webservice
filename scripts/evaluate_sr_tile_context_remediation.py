#!/usr/bin/env python3
"""One-shot R1 evaluation of the authenticated R0 tile-context contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import traceback
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from statistics import fmean

sys.dont_write_bytecode = True
os.environ["GIT_OPTIONAL_LOCKS"] = "0"
for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np  # noqa: E402

import design_sr_tile_context_remediation as r0  # noqa: E402
import diagnose_sr_real_transfer_failure as diag  # noqa: E402
import evaluate_sr_real_transfer as transfer  # noqa: E402

ROOT = r0.ROOT
R0_PATH = r0.OUT / r0.CONTRACT
ATTEMPT = 2
RUN01 = r0.DIAGNOSTICS / "S02-I16A-R1-tile-context-remediation-evaluation/run01"
OUT = RUN01.with_name("run02")
STORAGE = Path("D:/teste_fathom_SR/S02-I16A-R1/run02")
REPORT = ROOT / "docs/V1_1_S02_TILE_CONTEXT_REMEDIATION_EVALUATION.md"
HEAD = "e764d664c174bd3675bcd58d384a5c9d40b272c2"
R0_SHA = "147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb"
NAMES = tuple(g.name for g in r0.GEOMETRIES)
C0 = NAMES[0]
SCIENCE = transfer.science
FROZEN = transfer.frozen
read, write, sha, require = r0.read, r0.write, r0.sha, r0.require
receipt, check = transfer.receipt, transfer.check_receipt
logical = transfer.corpus.logical_hash
LOCKS = {
    "OPTIMIZER_STEPS": 0,
    "I15_NEW_FORWARDS": 0,
    "REFERENCE_VALUES_BLINDED": True,
    "REFERENCE_USED": False,
    "PRODUCTION_CHANGE": False,
    "I16B_WATERBODY_LEVELING": "BLOCKED",
    "I16C_DRAINAGE_CONDITIONING": "BLOCKED",
}


def authenticate_head():
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(r0.git("rev-parse", "HEAD^") == r0.HEAD, "WRONG_PARENT")
    require(not r0.git("diff", "HEAD", "--name-only"), "TRACKED_MUTATION")
    require(not r0.git("diff", "--cached", "--name-only"), "INDEX_MUTATION")


def authenticate_contract():
    require(sha(R0_PATH) == R0_SHA, "BLOCKED_R0_CONTRACT_MISMATCH")
    contract = read(R0_PATH)
    decision = read(R0_PATH.parent / "decision.json")
    require(
        contract["I16A_R0_STATUS"] == decision["I16A_R0_STATUS"] == "PASS_DESIGN_ONLY", "R0_STATUS"
    )
    require(decision == r0.make_decision(contract, R0_SHA), "R0_DECISION_MISMATCH")
    require(
        contract["BASELINE_HEAD"] == r0.HEAD and contract["NEXT_STAGE"] == r0.NEXT_STAGE,
        "R0_BASELINE",
    )
    require(contract["ROI_NAMES"] == list(r0.ROI_NAMES), "R0_ROI_SET")
    require(contract["ROI_SUITE_ROLE"] == "DEVELOPMENT_DIAGNOSTIC_ONLY", "R0_ROI_ROLE")
    require(contract["candidates"] == [g.record(True) for g in r0.GEOMETRIES], "R0_GEOMETRIES")
    require(
        contract["SELECTION_RULE"] == r0.RULE and contract["HYDRO_GUARDRAIL"] == r0.HYDRO,
        "R0_SELECTOR_DRIFT",
    )
    require(contract["technical_eligibility"] == r0.TECHNICAL, "R0_TECHNICAL_DRIFT")
    require(contract["GATE_F_REQUIRED_PASS_ROIS"] == len(r0.ROI_NAMES), "R0_GATE_F_DRIFT")
    require(contract["architecture"] == r0.architecture(), "M2_RUNTIME_ARCHITECTURE_DRIFT")
    require(sha(Path(r0.__file__)) == contract["design_script_sha256"], "R0_SOURCE_DRIFT")
    for path, digest in contract["operator_source_sha256"].items():
        require(sha(ROOT / path) == digest, f"FROZEN_OPERATOR_DRIFT: {path}")
    require(contract["M2_CHECKPOINT_SHA256"] == r0.M2_SHA == sha(r0.CHECKPOINT), "M2_SHA")
    require(contract["invariants"]["TARGET_SCALE_M"] == transfer.training.SCALE, "TARGET_SCALE")
    return contract


def authenticate():
    authenticate_head()
    contract = authenticate_contract()
    i16a, rows = diag.authenticate_i16a()
    history = r0.sealed_metadata(r0.I16A, ("decision", "model_audit_before", "authentication"))
    diagnosis = r0.sealed_metadata(r0.DIAG, ("decision", "execution"))
    historic_decision, d = history["decision"], diagnosis["decision"]
    require(
        historic_decision["TRANSFER_STATUS"] == "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID",
        "I16A_TRANSFER_STATUS",
    )
    require(d["I16A_DIAG_STATUS"] == "PASS", "DIAG_STATUS")
    require(d["PRIMARY_FAILURE_MECHANISM"] == "TILE_CONTEXT", "DIAG_PRIMARY")
    require(
        d["SECONDARY_FAILURE_MECHANISM"] == contract["SECONDARY_FAILURE_MECHANISM"],
        "DIAG_SECONDARY",
    )
    require(all(d[k] == v for k, v in r0.HYPOTHESES.items()), "DIAG_HYPOTHESES")
    audit = history["model_audit_before"]["M2"]
    require(audit == diagnosis["execution"]["model"], "M2_AUDIT_DRIFT")
    require((audit["epoch"], audit["global_step"]) == (49, 3724), "M2_POSITION")
    needed = {transfer.NORMALIZATION.resolve(), transfer.SENTINEL_CONTRACT.resolve()}
    nested = [
        item
        for item in history["authentication"]["evidence"]
        if Path(item["path"]).resolve() in needed
    ]
    require(len(nested) == len(needed), "MISSING_INPUT_CONTRACTS")
    for item in nested:
        check(item)
    sealed_diag = r0.DIAG / "final_seal.json"
    keep = [
        R0_PATH,
        R0_PATH.parent / "decision.json",
        sealed_diag,
        r0.DIAG / "decision.json",
        r0.DIAG / "execution.json",
        r0.CHECKPOINT,
        Path(__file__),
        ROOT / "tests/unit/test_sr_tile_context_remediation_evaluation.py",
        *[ROOT / p for p in contract["operator_source_sha256"]],
    ]
    inputs = [*i16a, *nested, *(receipt(path) for path in keep)]
    require([row["ROI"] for row in rows] == list(contract["ROI_NAMES"]), "ROI_ORDER")
    return contract, rows, inputs, audit


def load_roi(row):
    name = row["ROI"]
    folder = transfer.STORAGE / name
    base, valid = diag.raster_values(folder / "B0.tif")
    cache = diag.input_cache(name)
    legacy, legacy_valid = diag.raster_values(folder / "LEGACY_RESIDUAL.tif")
    physical, normalized = cache["inputs"], cache["normalized"]
    require(
        np.array_equal(valid, cache["valid"]) and np.array_equal(valid, legacy_valid),
        "INPUT_MASK_DRIFT",
    )
    require(np.array_equal(physical[0], np.where(valid, base, 0)), "PHYSICAL_B_DRIFT")
    require(np.array_equal(physical[6], valid), "CHANNEL7_DRIFT")
    require(np.array_equal(normalized, transfer.normalize(physical)), "NORMALIZATION_DRIFT")
    digests = {
        "B0": logical(base),
        "physical_inputs": logical(physical),
        "normalized": logical(normalized),
        "channels": [logical(channel) for channel in physical],
        "valid": logical(valid),
        "legacy": logical(legacy),
    }
    require(digests["normalized"] == row["sentinel"]["inputs_sha256"], "I16A_INPUT_DIGEST_DRIFT")
    return base, valid, legacy, normalized, digests


def load_m2(audit):
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)
    payload = torch.load(r0.CHECKPOINT, map_location="cpu", weights_only=True)
    require(
        transfer.checkpoint_position(payload, "M2")
        == {k: audit[k] for k in ("epoch", "global_step")},
        "M2_CHECKPOINT_POSITION",
    )
    meta = payload["metadata"]
    require(meta["architecture"] == transfer.training.ARCHITECTURE, "M2_ARCHITECTURE")
    require(meta["target_scale_m"] == transfer.training.SCALE, "M2_SCALE")
    model = transfer.training.new_model()
    model.load_state_dict(payload["model_state_dict"], strict=True)
    model.requires_grad_(False)
    model.eval()
    require(transfer.training.finite_tensors(model.state_dict().values()), "M2_NONFINITE_STATE")
    require(transfer.training.parameter_hash(model) == audit["parameters_sha256"], "M2_PARAMETERS")
    return model


def state_fingerprint(model):
    digests = {}
    for key, tensor in model.state_dict().items():
        array = tensor.detach().cpu().numpy()
        if array.ndim == 0:
            header = json.dumps({"shape": [], "dtype": array.dtype.str}, sort_keys=True).encode()
            digests[key] = hashlib.sha256(header + array.tobytes()).hexdigest()
        else:
            digests[key] = logical(array)
    return digests


def prior_attempt_artifacts():
    execution = RUN01 / "execution_receipt.json"
    decision = RUN01 / "decision.json"
    require(
        sha(execution) == "0965323c826b7040d1180459980d0df01817462533c8b1bb809a7e352dd14c9b",
        "RUN01_EXECUTION_RECEIPT_CHANGED",
    )
    require(
        sha(decision) == "d413fd3dbdb6f52ce026cbd749d8b97a7455b099c5c47246e913f675465e5325",
        "RUN01_DECISION_CHANGED",
    )
    failure = RUN01 / "technical_failure.json"
    require(sha(failure) == sha(decision), "RUN01_FAILURE_RECEIPT_CHANGED")
    require(not any(STORAGE.with_name("run01").iterdir()), "RUN01_LARGE_OUTPUTS_NOT_EMPTY")
    archive = RUN01.with_name("run01_source")
    validation = read(RUN01 / "pre_execution_validation.json")
    for path, key in (
        (archive / Path(__file__).name, "code_sha256"),
        (archive / "test_sr_tile_context_remediation_evaluation.py", "tests_sha256"),
    ):
        require(sha(path) == validation[key], f"RUN01_SOURCE_ARCHIVE_CHANGED: {path.name}")
    return [receipt(p) for p in sorted([*RUN01.rglob("*.json"), *archive.iterdir()])]


def plan_tiles(shape, geometry):
    planner = transfer.TilePlanner(
        transfer.TilePlannerConfig(
            tile_size=geometry["core"],
            overlap=geometry["context_margin"],
        )
    )
    return planner.plan(channel_count=7, height=shape[0], width=shape[1]).windows


def merge_checked(tiles, shape):
    h, w = shape
    sums = [[0.0] * w for _ in range(h)]
    weights = [[0.0] * w for _ in range(h)]
    coverage = np.zeros(shape, np.uint8)
    rejected = 0
    for index, (tile, values) in enumerate(tiles):
        require(tile.index == index, "TILE_ACCUMULATION_ORDER")
        require(values.shape == (tile.input_height, tile.input_width), "TILE_CROP")
        coverage[
            tile.core_row_start : tile.core_row_end, tile.core_col_start : tile.core_col_end
        ] += 1
        rejected += transfer._merge_tile_output(
            sums,
            weights,
            values.tolist(),
            tile,
            transfer.TileMergeStrategy.COSINE_FEATHER,
            max_abs_residual_m=50,
        )
    require(np.all(coverage == 1), "TILE_CORE_COVERAGE")
    a = np.asarray(weights)
    require(np.isfinite(a).all() and (a >= 0).all(), "TILE_WEIGHT_FAILURE")
    merged = np.asarray(transfer._finalize_merge(sums, weights, empty_as_zero=True))
    require(merged.shape == shape and np.isfinite(merged).all(), "MERGE_FAILURE")
    require(not np.any((a == 0) & (merged != 0)), "EMPTY_AS_ZERO_DRIFT")
    return (
        merged,
        rejected,
        {
            "status": "PASS",
            "tiles": len(tiles),
            "one_core_per_cell": True,
            "weight_min": float(a.min()),
            "weight_max": float(a.max()),
            "all_rejected_zero_weight_cells": int((a == 0).sum()),
        },
    )


def predict(model, x, windows, counters, label, *, reverse=False):
    tiles = []
    for tile in reversed(windows) if reverse else windows:
        r, c = diag.tile_region(tile)
        tiles.append((tile, diag.model_forward(model, x[:, r, c], counters, label)))
    return sorted(tiles, key=lambda pair: pair[0].index)


def gate_f(row, residual, legacy, stride, quantum):
    grid = row["grid"]
    axes, pairs = {}, {}
    old_axes = row["seams"]["M2"]["axes"]
    for label, historical in old_axes.items():
        axis = label[-1]
        size = grid["width" if axis == "x" else "height"]
        coords = (
            list(range(stride, size, stride))
            if label in ("x", "y")
            else [
                item["candidate"]["coordinates_pixels"][0]
                for item in historical["individual_boundaries"]
            ]
        )
        coords = [c for c in coords if 2 <= c < size - 1]

        def comparison(points, axis=axis):
            old = SCIENCE.boundary_metrics(legacy, points, axis)
            new = SCIENCE.boundary_metrics(residual, points, axis)
            a, b = new.get("SEAM_SCORE_m_per_pixel"), old.get("SEAM_SCORE_m_per_pixel")
            if a is not None and b is not None:
                pairs[axis, tuple(points)] = (a, b)
            return FROZEN.seam_comparison(old, new, quantum)

        axes[label] = comparison(coords)
        axes[label]["individual_boundaries"] = [comparison([c]) for c in coords]
    basis, _ = SCIENCE.physical_geometry(grid)
    periodic = FROZEN.periodicity(legacy, residual, basis, quantum)
    failed = periodic["status"] == "FAIL" or any(
        a["status"] == "FAIL" or any(b["status"] == "FAIL" for b in a["individual_boundaries"])
        for a in axes.values()
    )
    scores = list(pairs.values())
    return {
        "status": "FAIL" if failed else "PASS",
        "axes": axes,
        "periodicity": periodic,
        "matched_scores": scores,
        "max_supported": max((a for a, _ in scores), default=None),
        "mean_increase": fmean(a - b for a, b in scores) if scores else None,
    }


def overlap(tiles, valid):
    records = []
    for i, a in enumerate(tiles):
        for b in tiles[i + 1 :]:
            pair = diag.overlap_pair(a, b)
            if pair is None:
                continue
            keep = valid[pair["rows"], pair["cols"]]
            if keep.any():
                records.append(
                    (
                        pair["difference"][keep],
                        *(
                            pair[key][keep].astype(np.uint16)
                            for key in ("support_a", "support_b", "core_a", "core_b")
                        ),
                    )
                )
    if not records:
        return {"OVERLAP_PIXEL_PAIRS": 0, "status": "NOT_ASSESSABLE"}
    delta, sa, sb, ca, cb = (np.concatenate(seq) for seq in zip(*records, strict=True))
    del records
    absolute = np.abs(delta)
    stats = diag.distribution(absolute)
    return {
        "status": "ASSESSABLE",
        "OVERLAP_PIXEL_PAIRS": len(delta),
        "OVERLAP_MEAN_ABS_DIFF": stats["mean"],
        "OVERLAP_RMSE": stats["rmse"],
        "OVERLAP_P50_ABS_DIFF": stats["p50"],
        "OVERLAP_P90_ABS_DIFF": stats["p90"],
        "OVERLAP_P95_ABS_DIFF": stats["p95"],
        "OVERLAP_P99_ABS_DIFF": stats["p99"],
        "OVERLAP_MAX_ABS_DIFF": stats["max"],
        "mean_signed": float(delta.mean()),
        "minimum_pair_support_edge": diag.binned(absolute, np.minimum(sa, sb)),
        "support_edge_samples": diag.binned(np.tile(absolute, 2), np.concatenate((sa, sb))),
        "core_edge_samples": diag.binned(np.tile(absolute, 2), np.concatenate((ca, cb))),
    }


def hydro(base, surface, valid, stride):
    canonical = diag.boundary_geometry(valid.shape)
    result, pits, down = diag.hydro_partition(base, surface, valid, canonical)
    _, _, common, robust = diag.hydro_masks(base, surface, valid)
    result["robust_baseline_cells"] = int(robust.sum())
    result["complete_cells"] = int(common.sum())
    result["fixed_interior_mask_sha256"] = logical(canonical["interior"])

    def distances(n):
        coordinates = np.arange(n)
        result = np.full(n, np.inf)
        for edge in range(stride, n, stride):
            result = np.minimum(result, np.abs(coordinates - edge))
        return result

    h, w = valid.shape
    native = (
        (distances(h)[:, None] >= 32)
        & (distances(w)[None, :] >= 32)
        & (canonical["outer_distance"] >= 32)
    )[1:-1, 1:-1]
    result["candidate_native"] = {
        "interior_pits": int((pits & native).sum()),
        "interior_downloss": int((down & native).sum()),
        "near_seam_pits": int((pits & ~native).sum()),
        "near_seam_downloss": int((down & ~native).sum()),
    }
    return result


def core_mosaic(tiles, shape, valid):
    result = np.zeros(shape)
    for tile, p in tiles:
        r, c = tile.core_row_offset, tile.core_col_offset
        result[tile.core_row_start : tile.core_row_end, tile.core_col_start : tile.core_col_end] = (
            p[r : r + tile.core_height, c : c + tile.core_width]
        )
    return np.where(valid, result, np.nan)


def tile_receipts(tiles):
    return [
        {
            "index": tile.index,
            "support": [
                tile.input_row_start,
                tile.input_row_end,
                tile.input_col_start,
                tile.input_col_end,
            ],
            "core": [
                tile.core_row_start,
                tile.core_row_end,
                tile.core_col_start,
                tile.core_col_end,
            ],
        }
        for tile, _ in tiles
    ]


def evaluate_roi(candidate, row, model, expected_input, counters, quantum):
    name, label = row["ROI"], candidate["id"]
    base, valid, legacy, normalized, digests = load_roi(row)
    require(digests == expected_input, "CANDIDATE_INPUT_DRIFT")
    normalized.flags.writeable = False
    windows = plan_tiles(valid.shape, candidate)
    if label == C0:
        tiles = diag.load_tiles(name, "M2")
        require(tile_receipts(tiles) == tile_receipts((w, None) for w in windows), "C0_WINDOWS")
        folder = transfer.STORAGE / name
        surface, _ = diag.raster_values(folder / "M2_SR.tif")
        residual, _ = diag.raster_values(folder / "M2_RESIDUAL.tif")
        paths = [folder / n for n in ("M2_SR.tif", "M2_RESIDUAL.tif")]
    else:
        folder = STORAGE / label / name
        folder.mkdir()
        tiles = predict(model, normalized, windows, counters, label)
        with (folder / "raw_tiles.npz").open("xb") as stream:
            np.savez_compressed(stream, **{f"tile_{w.index:05d}": p for w, p in tiles})
        write(folder / "tile_geometry.json", tile_receipts(tiles))
        paths = [folder / n for n in ("M2_SR.tif", "M2_RESIDUAL.tif")]
    merged, rejected, coverage = merge_checked(tiles, valid.shape)
    rebuilt, post = transfer.compose(base, merged, valid)
    if label == C0:
        require(np.array_equal(surface, rebuilt, equal_nan=True), "C0_COMPOSITION_DRIFT")
        require(np.array_equal(surface - base, residual, equal_nan=True), "C0_RESIDUAL_DRIFT")
    else:
        surface, residual = rebuilt, rebuilt - base
        for path, values in zip(paths, (surface, residual), strict=True):
            transfer.write_tif(path, values, row["grid"], valid)
    technical = transfer.check_products(paths, row["grid"], valid)
    control = None
    if name == "ocean_core":
        if label == C0:
            control = row["determinism"]
        else:
            repeat = predict(model, normalized, windows, counters, label, reverse=True)
            again, _, _ = merge_checked(repeat, valid.shape)
            repeat_sr, _ = transfer.compose(base, again, valid)
            delta = float(np.max(np.abs(repeat_sr[valid] - surface[valid])))
            raw_delta = max(
                float(np.max(np.abs(a - b))) for (_, a), (_, b) in zip(tiles, repeat, strict=True)
            )
            control = {
                "status": "PASS" if delta == raw_delta == 0 else "FAIL",
                "real_ROI": name,
                "max_abs_difference_m": delta,
                "raw_tiles_max_abs_difference_m": raw_delta,
                "repeat_schedule": "reverse forward order, same ascending accumulation order",
            }
        require(control["status"] == "PASS", "DETERMINISM_FAILURE")
    seams = gate_f(row, residual, legacy, candidate["stride"], quantum)
    canonical = seams if candidate["stride"] == 128 else gate_f(row, residual, legacy, 128, quantum)
    raw = gate_f(row, core_mosaic(tiles, valid.shape, valid), legacy, candidate["stride"], quantum)
    h = hydro(base, surface, valid, candidate["stride"])
    if label == C0:
        historical = row["hydrology"]["M2"]
        require(seams["status"] == row["seams"]["M2"]["status"], "C0_GATE_F_DRIFT")
        require(
            seams["periodicity"]["failures"] == row["seams"]["M2"]["periodicity"]["failures"],
            "C0_PERIODICITY_DRIFT",
        )
        require(
            (h["Gate_E"], h["new_pits"], h["downloss"])
            == (
                historical["status"],
                historical["new_robust_pits"],
                historical["robust_downslope_loss"],
            ),
            "C0_GATE_E_DRIFT",
        )
    return {
        "ROI": name,
        "candidate": label,
        "valid_pixels": int(valid.sum()),
        "input_digests": digests,
        "coverage": coverage,
        "technical": technical,
        "determinism": control,
        "gate_f": seams,
        "fixed_C0_seams": {k: canonical[k] for k in ("max_supported", "mean_increase", "status")},
        "raw_core_mosaic": {k: raw[k] for k in ("max_supported", "mean_increase", "status")},
        "overlap": overlap(tiles, valid),
        "hydro": h,
        "rejected_premerge": rejected,
        "rejected_postmerge": post,
        "residual": {
            **transfer.stats(residual[valid]),
            "max_abs": float(np.abs(residual[valid]).max()),
        },
        "structural": diag.structural(base, surface, row["grid"]),
    }


def summarize(rows, geometry, contract):
    hydro = [r["hydro"] for r in rows]
    gating = {r["ROI"]: r["gate_f"]["status"] for r in rows}
    pairs = {r["ROI"]: r["gate_f"]["matched_scores"] for r in rows}
    have_scores = all(pairs.values())
    macro = r0.seam_rank(pairs) if have_scores else (None, None)
    canonical = [r["fixed_C0_seams"]["max_supported"] for r in rows]
    raw = [r["raw_core_mosaic"]["max_supported"] for r in rows]
    control = next(r["determinism"] for r in rows if r["determinism"] is not None)
    gates = contract["technical_eligibility"]
    numbers = {
        "TOTAL_NEW_ROBUST_PITS": sum(h["new_pits"] for h in hydro),
        "TOTAL_ROBUST_DOWNSLOPE_LOSSES": sum(h["downloss"] for h in hydro),
        "INTERIOR_NEW_ROBUST_PITS": sum(h["INTERIOR"]["new_pits"] for h in hydro),
        "INTERIOR_ROBUST_DOWNSLOPE_LOSSES": sum(h["INTERIOR"]["downloss"] for h in hydro),
        "NEAR_SEAM_NEW_ROBUST_PITS": sum(h["NEAR_SEAM"]["new_pits"] for h in hydro),
        "NEAR_SEAM_ROBUST_DOWNSLOPE_LOSSES": sum(h["NEAR_SEAM"]["downloss"] for h in hydro),
    }
    metrics = {
        **gates,
        **numbers,
        "gate_f_by_roi": gating,
        "matched_supported_seam_scores": pairs,
        "NONFINITE_VALID_OUTPUT_COUNT": sum(
            r["technical"]["NONFINITE_VALID_OUTPUT_COUNT"] for r in rows
        ),
        "NODATA_MISMATCH_PIXELS": sum(r["technical"]["NODATA_MISMATCH_PIXELS"] for r in rows),
        "DETERMINISM_STATUS": control["status"],
    }
    technically_eligible = (
        all(metrics[k] == v for k, v in gates.items())
        and all(r["coverage"]["status"] == "PASS" for r in rows)
        and geometry["technical_status"] == "FEASIBLE"
    )
    return {
        **metrics,
        "geometry": geometry,
        "ROI_COUNT": len(rows),
        "TECHNICAL_ELIGIBILITY": technically_eligible,
        "INPUT_IDENTITY": "PASS",
        "GATE_F_PASS_9_OF_9": gating == dict.fromkeys(r0.ROI_NAMES, "PASS"),
        "GATE_F_PASS_ROI_COUNT": sum(v == "PASS" for v in gating.values()),
        "GATE_F_FAIL_ROI_COUNT": sum(v == "FAIL" for v in gating.values()),
        "GATE_E_PASS_ROIS": sum(h["Gate_E"] == "PASS" for h in hydro),
        "HYDRO_GUARDRAIL_ALL_FOUR_PASS": all(
            numbers[k] <= v for k, v in contract["HYDRO_GUARDRAIL"].items()
        ),
        "HYDRO_GUARDRAIL_COMPONENTS": {
            k: numbers[k] <= v for k, v in contract["HYDRO_GUARDRAIL"].items()
        },
        "CANDIDATE_ELIGIBLE": technically_eligible and r0.eligible(metrics),
        "DETERMINISM_MAX_ABS_DIFF": control["max_abs_difference_m"],
        "EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC": macro[0],
        "EQUAL_ROI_MACRO_SEAM_INCREASE_VS_LEGACY": macro[1],
        "FIXED_C0_MACRO_MAX_SUPPORTED": fmean(canonical) if None not in canonical else None,
        "RAW_CORE_MACRO_MAX_SUPPORTED": fmean(raw) if None not in raw else None,
        "MEAN_OVERLAP_MEAN_ABS_DIFF": fmean(r["overlap"]["OVERLAP_MEAN_ABS_DIFF"] for r in rows),
        "MEAN_OVERLAP_P95_ABS_DIFF": fmean(r["overlap"]["OVERLAP_P95_ABS_DIFF"] for r in rows),
        "MAX_OVERLAP_ABS_DIFF": max(r["overlap"]["OVERLAP_MAX_ABS_DIFF"] for r in rows),
        "PERIODICITY_FAIL_ROIS": sum(r["gate_f"]["periodicity"]["status"] == "FAIL" for r in rows),
        "PERIODICITY_FAIL_MODES": sum(len(r["gate_f"]["periodicity"]["failures"]) for r in rows),
        "REJECTED_PREMERGE": sum(r["rejected_premerge"] for r in rows),
        "REJECTED_POSTMERGE": sum(r["rejected_postmerge"] for r in rows),
        "RESIDUAL_MEAN_ABS_M": fmean(r["residual"]["mean_abs"] for r in rows),
        "STRUCTURAL_MAE": {
            key: fmean(r["structural"][key]["MAE"] for r in rows)
            for key in transfer.training.PRIMARY
        },
    }


def relative_to_c0(summaries):
    keys = (
        "EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC",
        "MEAN_OVERLAP_MEAN_ABS_DIFF",
        "MEAN_OVERLAP_P95_ABS_DIFF",
        *r0.HYDRO,
        "RESIDUAL_MEAN_ABS_M",
    )
    baseline = summaries[C0]
    for summary in summaries.values():
        delta = {}
        for key in keys:
            a, b = baseline[key], summary[key]
            delta[key] = {
                "absolute": b - a if a is not None and b is not None else None,
                "relative": (b - a) / a if a and b is not None else None,
            }
        cost = summary["geometry"]["relative_cost_vs_C0"]
        delta["relative_cost_vs_C0"] = {"absolute": cost - 1, "relative": cost - 1}
        summary["comparison_vs_C0"] = delta


def finalize_selection(summaries, contract):
    admissible = [k for k, s in summaries.items() if s["CANDIDATE_ELIGIBLE"]]
    metrics = {name: s if s["TECHNICAL_ELIGIBILITY"] else {} for name, s in summaries.items()}
    feasible = [g["id"] for g in contract["candidates"] if g["technical_status"] == "FEASIBLE"]
    picked = r0.select(metrics, feasible)
    selected = picked.get("candidate")
    require((selected in admissible if selected else not admissible), "SELECTOR_DISAGREEMENT")
    q = contract["GATE_F"]["quantum_m"]
    c0 = summaries[C0]
    improvements = {}
    for name in NAMES[1:]:
        candidate = summaries[name]
        score = candidate["FIXED_C0_MACRO_MAX_SUPPORTED"]
        improvements[name] = {
            "gate_f_pass_gain": candidate["GATE_F_PASS_ROI_COUNT"] - c0["GATE_F_PASS_ROI_COUNT"],
            "canonical_seam_drop": c0["FIXED_C0_MACRO_MAX_SUPPORTED"] - score
            if score is not None
            else None,
            "overlap_p95_drop": c0["MEAN_OVERLAP_P95_ABS_DIFF"]
            - candidate["MEAN_OVERLAP_P95_ABS_DIFF"],
        }
    response = "NOT_SUPPORTED"
    if any(s["gate_f_pass_gain"] > 0 for s in improvements.values()) and not admissible:
        response = "PARTIALLY_SUPPORTED"
    if any(
        (improvements[name]["canonical_seam_drop"] or 0) > 2 * q
        and improvements[name]["overlap_p95_drop"] > 2 * q
        for name in admissible
        if name != C0
    ):
        response = "SUPPORTED"
    traces = {}
    for name in admissible:
        s = summaries[name]
        geometry = s["geometry"]
        traces[name] = [
            s["EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC"],
            s["EQUAL_ROI_MACRO_SEAM_INCREASE_VS_LEGACY"],
            s["TOTAL_NEW_ROBUST_PITS"] + s["TOTAL_ROBUST_DOWNSLOPE_LOSSES"],
            s["INTERIOR_NEW_ROBUST_PITS"] + s["INTERIOR_ROBUST_DOWNSLOPE_LOSSES"],
            str(Fraction(geometry["exact_relative_cost"])),
            geometry["geometry_delta_vs_C0"],
        ]
    outcome = {
        "ELIGIBLE_CANDIDATES": admissible,
        "SELECTED_CANDIDATE": selected,
        "TILE_CONTEXT_REMEDIATION_DECISION": "SELECTED" if selected else picked["decision"],
        "H2_REMEDIATION_RESPONSE": response,
        "H2_COMPONENTS": improvements,
        "INTRINSIC_RESIDUAL_GEOMORPHOLOGY_REMAINS": True,
        "NEXT_STAGE": picked.get("next_stage"),
        "SELECTION_RULE": contract["SELECTION_RULE"],
        "lexicographic_trace": traces,
    }
    chosen = summaries[selected] if selected else None
    for key in ("support", "core", "stride", "context_margin", "support_overlap", "relative_cost"):
        field = "relative_cost_vs_C0" if key == "relative_cost" else key
        outcome["SELECTED_" + key.upper()] = chosen["geometry"][field] if chosen else None
    if chosen:
        remains = any(chosen[key] for key in r0.HYDRO if key.startswith("INTERIOR"))
        complete = not remains and chosen["GATE_E_PASS_ROIS"] == 9
        outcome["INTRINSIC_RESIDUAL_GEOMORPHOLOGY_REMAINS"] = remains
        outcome["NEXT_STAGE"] = (
            "S02_I16A_REMEDIATED_TRANSFER_CONFIRMATION_DESIGN"
            if complete
            else "S02_I16A_RESIDUAL_GEOMORPHOLOGY_REMEDIATION_DESIGN"
        )
    return outcome


def preflight(contract, historical, artifacts):
    input_rows = {row["ROI"]: load_roi(row)[-1] for row in historical}
    c0 = contract["candidates"][0]
    quantum = contract["GATE_F"]["quantum_m"]
    rows = [evaluate_roi(c0, row, None, input_rows[row["ROI"]], {}, quantum) for row in historical]
    summary = summarize(rows, c0, contract)
    require(
        all(summary[key] == limit for key, limit in contract["HYDRO_GUARDRAIL"].items()),
        "C0_HYDRO_GUARDRAIL_DRIFT",
    )
    require(
        summary["GATE_F_FAIL_ROI_COUNT"] == 9 and summary["GATE_E_PASS_ROIS"] == 1,
        "C0_GATE_COUNT_DRIFT",
    )
    require(summary["TECHNICAL_ELIGIBILITY"], "C0_TECHNICAL_FAILURE")
    paths = {item["path"]: item for item in artifacts}
    manifest = paths[str((r0.I16A / "roi_manifest.json").resolve())]
    return (
        rows,
        summary,
        {
            "R1_EXECUTION_ATTEMPT": ATTEMPT,
            "BASELINE_HEAD": HEAD,
            "R0_CONTRACT_SHA256": R0_SHA,
            "M2_CHECKPOINT_SHA256": r0.M2_SHA,
            "candidates": contract["candidates"],
            "ROI_SUITE_ROLE": contract["ROI_SUITE_ROLE"],
            "ROI_manifest": manifest,
            "inputs": input_rows,
            "historical_artifacts": list(paths.values()),
            "GATE_F": contract["GATE_F"],
            "HYDRO_GUARDRAIL": contract["HYDRO_GUARDRAIL"],
            "SELECTION_RULE": contract["SELECTION_RULE"],
            "hydro_domain": contract["hydro_domain"],
            "determinism": "Treatments repeat ocean_core in reverse order and merge "
            "in canonical ascending order; C0 uses its sealed repeat receipt.",
            "H2_materiality": "Positive Gate F pass-count gain with zero eligible candidates means "
            "partial. Supported requires an eligible candidate with drops greater than historical "
            "2q in both canonical-grid macro seam max and mean per-ROI p95 overlap disagreement. "
            "This classification does not affect eligibility or ranking.",
            "issued_utc": datetime.now(UTC).isoformat(),
            **LOCKS,
        },
    )


def make_manifest(contract, summaries, outcome, counters):
    summary_receipts = {name: receipt(OUT / name / "summary.json") for name in NAMES}
    selection = {
        **outcome,
        **LOCKS,
        "BASELINE_HEAD": HEAD,
        "R0_CONTRACT_SHA256": R0_SHA,
        "M2_CHECKPOINT_SHA256": r0.M2_SHA,
        "candidate_result_receipts": summary_receipts,
        "candidate_eligibility": {name: s["CANDIDATE_ELIGIBLE"] for name, s in summaries.items()},
        "selected_utc": datetime.now(UTC).isoformat(),
    }
    write(OUT / "selection_receipt.json", selection)
    result = {
        "I16A_R1_STATUS": "PASS",
        "BASELINE_HEAD": HEAD,
        "R0_CONTRACT_SHA256": R0_SHA,
        "M2_CHECKPOINT_SHA256": r0.M2_SHA,
        "R1_EXECUTION_ATTEMPT": ATTEMPT,
        "ROI_COUNT": len(r0.ROI_NAMES),
        "ROI_SUITE_ROLE": contract["ROI_SUITE_ROLE"],
        "C0_REUSED": True,
        "CANDIDATES_EVALUATED": list(NAMES),
        "CANDIDATE_RESULTS": summary_receipts,
        "GATE_F_RESULTS": {n: s["gate_f_by_roi"] for n, s in summaries.items()},
        "HYDRO_GUARDRAIL_RESULTS": {
            n: s["HYDRO_GUARDRAIL_COMPONENTS"] for n, s in summaries.items()
        },
        "OVERLAP_RESULTS": {
            n: {
                k: s[k]
                for k in (
                    "MEAN_OVERLAP_MEAN_ABS_DIFF",
                    "MEAN_OVERLAP_P95_ABS_DIFF",
                    "MAX_OVERLAP_ABS_DIFF",
                )
            }
            for n, s in summaries.items()
        },
        "REAL_MODEL_FORWARDS": sum(counters.values()),
        "forward_counts": counters,
        **outcome,
        **LOCKS,
    }
    artifacts = [
        receipt(p) for p in sorted([*OUT.rglob("*.json"), *STORAGE.rglob("*")]) if p.is_file()
    ]
    manifest = OUT / "result_manifest.json"
    write(manifest, {"decision": result, "artifacts": artifacts})
    write(
        OUT / "decision.json", {**result, "TILE_CONTEXT_REMEDIATION_RESULT_SHA256": sha(manifest)}
    )
    return read(OUT / "decision.json")


def execute(validation_path):
    require(not OUT.exists() and not STORAGE.exists(), "REFUSE_EXISTING_R1_RUN")
    validation = read(validation_path)
    require(
        validation["status"] == "PASS" and validation["code_sha256"] == sha(Path(__file__)),
        "PRE_EXECUTION_VALIDATION_REQUIRED",
    )
    tests = ROOT / "tests/unit/test_sr_tile_context_remediation_evaluation.py"
    require(validation["tests_sha256"] == sha(tests), "PRE_EXECUTION_TEST_BYTES_CHANGED")
    contract, historical, artifacts, audit = authenticate()
    c0_rows, baseline, execution = preflight(
        contract, historical, [*artifacts, *prior_attempt_artifacts()]
    )
    OUT.mkdir(parents=True)
    execution_path = OUT / "execution_receipt.json"
    write(OUT / "pre_execution_validation.json", validation)
    write(execution_path, execution)
    execution_identity = receipt(execution_path)
    counters = {}
    current = "MODEL_STATE_AUTHENTICATION"
    roi = None
    try:
        STORAGE.mkdir(parents=True)
        summaries = {C0: baseline}
        (OUT / C0).mkdir()
        for row in c0_rows:
            write(OUT / C0 / f"{row['ROI']}.json", row)
        model = load_m2(audit)
        state = state_fingerprint(model)
        for geometry in contract["candidates"][1:]:
            current = geometry["id"]
            (STORAGE / current).mkdir()
            (OUT / current).mkdir()
            rows = []
            for historical_row in historical:
                roi = historical_row["ROI"]
                print(f"{current} {roi}", flush=True)
                row = evaluate_roi(
                    geometry,
                    historical_row,
                    model,
                    execution["inputs"][roi],
                    counters,
                    contract["GATE_F"]["quantum_m"],
                )
                rows.append(row)
                write(OUT / current / f"{roi}.json", row)
            summaries[current] = summarize(rows, geometry, contract)
            print(f"{current} Gate F {summaries[current]['GATE_F_PASS_ROI_COUNT']}/9", flush=True)
        require(state == state_fingerprint(model), "M2_STATE_MUTATION")
        require(tuple(summaries) == NAMES, "INCOMPLETE_CANDIDATE_SUITE")
        relative_to_c0(summaries)
        for name, s in summaries.items():
            write(OUT / name / "summary.json", s)
        check(execution_identity)
        for item in execution["historical_artifacts"]:
            check(item)
        authenticate_head()
        outcome = finalize_selection(summaries, contract)
        decision = make_manifest(contract, summaries, outcome, counters)
    except (Exception, KeyboardInterrupt) as exc:
        failure = {
            "I16A_R1_STATUS": "TECHNICAL_FAILURE",
            "R1_EXECUTION_ATTEMPT": ATTEMPT,
            "CANDIDATE_RUNTIME_TECHNICAL_FAILURE": current,
            "ROI": roi,
            "REAL_MODEL_FORWARDS": sum(counters.values()),
            "forward_counts": counters,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            **LOCKS,
        }
        write(OUT / "technical_failure.json", failure)
        if not (OUT / "decision.json").exists():
            write(OUT / "decision.json", failure)
        raise
    print(decision["TILE_CONTEXT_REMEDIATION_DECISION"], flush=True)
    print(decision["TILE_CONTEXT_REMEDIATION_RESULT_SHA256"], flush=True)


def verify():
    authenticate_head()
    authenticate_contract()
    manifest = OUT / "result_manifest.json"
    package = read(manifest)
    expected = {**package["decision"], "TILE_CONTEXT_REMEDIATION_RESULT_SHA256": sha(manifest)}
    require((OUT / "decision.json").read_bytes() == r0.encode(expected), "DECISION_CHANGED")
    require(expected["I16A_R1_STATUS"] == "PASS", "RUN_NOT_COMPLETE")
    required = {
        OUT / name
        for name in (
            "execution_receipt.json",
            "selection_receipt.json",
            "pre_execution_validation.json",
        )
    }
    for name in NAMES:
        required.update(OUT / name / f"{roi}.json" for roi in r0.ROI_NAMES)
        required.add(OUT / name / "summary.json")
    for name in NAMES[1:]:
        for roi in r0.ROI_NAMES:
            required.update(
                STORAGE / name / roi / file
                for file in ("raw_tiles.npz", "tile_geometry.json", "M2_SR.tif", "M2_RESIDUAL.tif")
            )
    actual = {Path(item["path"]).resolve() for item in package["artifacts"]}
    require(actual == {path.resolve() for path in required}, "R1_OUTPUT_INVENTORY_CHANGED")
    for item in package["artifacts"]:
        check(item)
    execution = read(OUT / "execution_receipt.json")
    require(execution["R0_CONTRACT_SHA256"] == R0_SHA, "EXECUTION_CONTRACT_CHANGED")
    for item in execution["historical_artifacts"]:
        diag.assert_allowed(item["path"])
        check(item)
    require(
        expected["TILE_CONTEXT_REMEDIATION_RESULT_SHA256"] in REPORT.read_text(encoding="utf-8"),
        "REPORT_RESULT_DIGEST_MISSING",
    )
    print(
        r0.encode(
            {
                "VERIFY_STATUS": "PASS",
                "READ_ONLY": True,
                "MODEL_FORWARDS": 0,
                "DOWNLOADS": 0,
                "REFERENCE_READS": 0,
                "SCIENTIFIC_RECOMPUTATIONS": 0,
            }
        )
        .decode()
        .strip()
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--execute", type=Path, metavar="VALIDATION_JSON")
    args = parser.parse_args()
    if args.verify:
        verify()
    elif args.preflight:
        contract, historical, artifacts, _ = authenticate()
        _, summary, _ = preflight(contract, historical, artifacts)
        print(f"PREFLIGHT PASS, C0 Gate F failures {summary['GATE_F_FAIL_ROI_COUNT']}/9")
    else:
        execute(args.execute)


if __name__ == "__main__":
    main()
