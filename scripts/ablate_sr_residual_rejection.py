#!/usr/bin/env python3
"""S02-I05: location-only rejection ablation, frozen 50m threshold, no overwrite.

Offline audit precedes policies and new forwards. Reuse authenticated I04
downstream diagnostics, never mutate their inputs, reports or scientific anchors.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from rasterio.windows import Window  # noqa: E402

import ablate_sr_tiling_merge as i04  # noqa: E402
from dtm_sr.application.processing import tiling  # noqa: E402
from dtm_sr.application.workers import real_pipeline_execution as execution  # noqa: E402

a = i04.anchor
ROOT = a.ROOT
I04 = ROOT / "outputs/diagnostics/S02-I04-tiling-ablation"
EXPECTED = "852fba1a9f0de6f7c5f173e2c428a02ea487b0ae"
LIMIT = 50.0
NEAR = 40.0
LEVELS = (0.05, 0.10, 0.25, 0.50, 1, 2, 5, 10, 25, 50)
POLICIES = ("P0", "P1", "P2")


def logical_hash(array):
    x = np.ascontiguousarray(array)
    return hashlib.sha256(x.dtype.str.encode() + str(x.shape).encode() + x.tobytes()).hexdigest()


def distribution(values):
    result = a.stats(values)
    x = np.asarray(values, dtype=np.float64).ravel()
    x = x[np.isfinite(x)]
    result["counts_abs_gt_m"] = {str(t): int((np.abs(x) > t).sum()) for t in LEVELS}
    result["near_abs_ge_40_m"] = int((np.abs(x) >= NEAR).sum())
    result["exact_zero_fraction"] = result.get("zero_fraction")
    result["RMSE_magnitude_not_truth"] = result.get("rms")
    result["P99.9"] = float(np.percentile(x, 99.9)) if x.size >= 1000 else None
    return result


def definitions():
    return {
        "hypothesis": "HYPOTHESIS_S02_I05: reject extreme tile contributions before merge",
        "only_variable": "POLICY_LOCATION",
        "threshold_m": LIMIT,
        "near_preregistered_abs_m": NEAR,
        "P99.9_minimum_n": 1000,
        "policies": {
            "P0": "CURRENT_POST_MERGE_50; all contributions; existing post50",
            "P1": "PREMERGE_DROP_50_PLUS_POST_50; drop invalid raw AND its weight; renormalize",
            "P2": "PREMERGE_ZERO_50_PLUS_POST_50; diagnostic only; rejected value=0, keep weight",
        },
        "no_remaining_contribution": "P=0; NO_ACCEPTED_MODEL_PREDICTION; not DEM NoData",
        "acceptance": [
            "baseline rematches frozen productive I04 exactly before variants",
            "if no real raw violates 50, P1/P2 P and final C must be bit-exact to P0",
            "P1 synthetic extreme effective weights/leakage=0; P0 must expose known leakage",
            "Gate A exact; D/E/F inherited only under exact exported-array/grid/mask equality",
            "real violations/material effects -> separate analysis; no automatic adoption",
            "post50 retained; threshold magnitude KEEP_50 absent separate evidence",
            "runtime/merge/memory >10% -> investigate; no quality score from smaller residual",
        ],
        "clipping_tested": False,
        "new_forwards_offline": 0,
        "holdout_consumed": False,
    }


def freeze_module(out):
    path = out / "baseline_tiling.py"
    if not path.exists():
        with path.open("xb") as stream:
            stream.write((ROOT / "src/dtm_sr/application/processing/tiling.py").read_bytes())
    expected = a.read(out / "manifest_before.json")["tiling"]["sha256"]
    if a.sha(path) != expected:
        raise ValueError("baseline source snapshot not authenticated")
    spec = importlib.util.spec_from_file_location("s02_i05_frozen_tiling", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def source_location(function):
    return {
        "file": str(Path(inspect.getsourcefile(function)).resolve()),
        "start_line": inspect.getsourcelines(function)[1],
    }


def contract():
    from dtm_sr.application.ports.super_resolution_model import _normalize_grid
    from dtm_sr.ml.pytorch_model_runner import PyTorchModelRunner, _required_float

    return {
        "baseline_productive": EXPECTED,
        "historical_anchor": a.EXPECTED,
        "call_graph": [
            "RealPipelineExecutor.execute -> TiledSuperResolutionRunner.predict",
            "_slice_model_input -> PyTorchModelRunner.predict -> torch.float32 forward",
            "_output_to_grid -> _required_float -> ModelOutput/_normalize_grid -> P_raw",
            "_merge_tile_output(COSINE_FEATHER) -> feather merge -> _axis_merge_weights",
            "_finalize_merge -> P_candidate float64 -> ModelOutput validation",
            "finalize_residual_model_output: source-invalid short circuit -> post50 -> B+A_local",
            "Python round(2) -> float32 COG local -> unchanged chunk blend/repair/mask",
            "multichunk float32 numpy.round(2) -> float32 COG",
        ],
        "source_locations": {
            "predict": source_location(PyTorchModelRunner.predict),
            "raw_numeric_validation": source_location(_required_float),
            "DTO_finitude": source_location(_normalize_grid),
            "merge": source_location(tiling._merge_tile_output),
            "normalize": source_location(tiling._finalize_merge),
            "post_guard_and_composition": source_location(execution.finalize_residual_model_output),
        },
        "NaN_Inf": "real runner/ModelOutput fail closed before merge; never weaken DTO validation",
        "source_invalid": "first branch of composition; emits -9999 and no correction",
        "post_guard": "not finite(P) OR abs(P)>max_abs_residual_m; equality accepted",
        "A_local": "accepted P or zero; invalid DEM retains invalidity",
        "A_effective": "single chunk A_local; multichunk U minus frozen weighted/repaired base",
        "threshold_m": LIMIT,
        "merge_strategy": "COSINE_FEATHER",
        "dtype": "network float32; DTO/merge/local compose float64; exported/chunk float32",
        "architecture_note": (
            "merge currently has no residual-guard parameter; executor owns postguard config. "
            "Adoption must pass the same value to tile merge; preserve absolute/fake models "
            "and direct legacy merge defaults; do not introduce a second independent threshold."
        ),
    }


def weights(window, module):
    rw = module._axis_merge_weights(
        window.input_row_start,
        window.input_row_end,
        window.core_row_start,
        window.core_row_end,
        cosine=True,
    )
    cw = module._axis_merge_weights(
        window.input_col_start,
        window.input_col_end,
        window.core_col_start,
        window.core_col_end,
        cosine=True,
    )
    return np.asarray(rw)[:, None] * np.asarray(cw)[None, :]


def merge_policy(tiles, shape, policy, module):
    total, denominator = np.zeros(shape), np.zeros(shape)
    extreme_contributors = np.zeros(shape, dtype=bool)
    bad_count = 0
    for window, raw in tiles:
        region = np.s_[
            window.input_row_start : window.input_row_end,
            window.input_col_start : window.input_col_end,
        ]
        w = weights(window, module)
        accepted = np.isfinite(raw) & (np.abs(raw) <= LIMIT)
        bad_count += int((~accepted).sum())
        effective = w if policy in ("P0", "P2") else np.where(accepted, w, 0)
        contributing_bad = ~accepted & (effective > 0)
        if policy == "P2":
            contributing_bad[:] = False  # raw is explicitly replaced by zero, not clipped.
        extreme_contributors[region] |= contributing_bad
        if policy == "P0":
            total[region] += raw * w
        else:
            term = np.zeros(raw.shape)
            np.multiply(raw, effective, out=term, where=accepted)
            total[region] += term
        denominator[region] += effective
    p = np.divide(total, denominator, out=np.zeros(shape), where=denominator > 0)
    no_prediction = denominator == 0
    post_accepted = np.isfinite(p) & (np.abs(p) <= LIMIT)
    return p, {
        "number_raw_rejected": bad_count if policy != "P0" else 0,
        "number_pixels_without_remaining_contribution": int(no_prediction.sum()),
        "number_postmerge_rejected": int((~post_accepted).sum()),
        "NO_ACCEPTED_MODEL_PREDICTION": no_prediction,
        "extreme_blend_leakage_mask": extreme_contributors & post_accepted,
    }


def scalar_baseline(tiles, shape, module):
    total = [[0.0] * shape[1] for _ in range(shape[0])]
    sums = [[0.0] * shape[1] for _ in range(shape[0])]
    for window, raw in tiles:
        module._merge_tile_output(
            total, sums, raw.tolist(), window, module.TileMergeStrategy.COSINE_FEATHER
        )
    return np.asarray(module._finalize_merge(total, sums))


def strata_for_chunk(name, chunk):
    source = a.I06 / ("roi_" + name) / "native_source_window.tif"
    if not source.exists():
        source = Path(
            a.read(i04.BASE / "manifest_before.json")["input_paths"]["source_dem"]["path"]
        )
    grid = chunk["grid"]
    with rasterio.open(source) as src:
        attrs = i04.SourceTerrain(
            src,
            SimpleNamespace(crs=grid["crs"], transform=Affine(*grid["transform"])),
            0.01,
            (90, 300),
        ).read(Window(0, 0, grid["width"], grid["height"]))
    limits = a.read(i04.BASE / "terrain_thresholds.json")
    classes = i04.classify_terrain(
        attrs,
        tuple(limits["curvature"]["threshold_values"]),
        tuple(limits["roughness"]["threshold_values"]),
        0.01,
    )
    classes["elevation_interval"] = np.digitize(attrs["elevation"], [0, 50, 200, 500, 1000]).astype(
        float
    )
    classes["elevation_interval"][~np.isfinite(attrs["elevation"])] = np.nan
    return classes


def grouping_masks(data, strata):
    distance, coverage = data["distance"], data["coverage"]
    groups = {
        "single_coverage": coverage == 1,
        "overlap": coverage > 1,
        "DEM_valid": data["arrays"]["source_valid_mask"],
        "DEM_invalid": data["arrays"]["source_invalid"],
    }
    for name, lo, hi in (
        ("at", 0, 1),
        ("1_to_2", 1, 3),
        ("3_to_16", 3, 17),
        ("17_to_32", 17, 33),
        ("interior_gt32", 33, np.inf),
    ):
        groups["boundary/" + name] = (distance >= lo) & (distance < hi)
    for key, classes in strata.items():
        for value in np.unique(classes[np.isfinite(classes)]):
            groups[f"terrain/{key}/{int(value)}"] = classes == value
    return groups


def audit_chunk(data, p, groups, module):
    raw_by_group = {key: [] for key in groups}
    all_raw, per_tile = [], []
    bad = np.zeros(p.shape, dtype=bool)
    weighted_coverage = np.zeros(p.shape, dtype=np.uint16)
    for window, raw in data["tiles"]:
        region = np.s_[
            window.input_row_start : window.input_row_end,
            window.input_col_start : window.input_col_end,
        ]
        w = weights(window, module)
        weighted_coverage[region] += w > 0
        bad[region] |= (w > 0) & ((~np.isfinite(raw)) | (np.abs(raw) > LIMIT))
        all_raw.append(raw.ravel())
        tile_groups = {}
        for key, mask in groups.items():
            values = raw[mask[region]]
            raw_by_group[key].append(values)
            tile_groups[key] = distribution(values)
        per_tile.append(
            {
                "tile": window.index,
                "distribution": distribution(raw),
                "positive_geometric_weight": distribution(raw[w > 0]),
                "zero_geometric_weight": distribution(raw[w == 0]),
                "groups": tile_groups,
            }
        )
    source_valid = data["arrays"]["source_valid_mask"]
    leak = bad & np.isfinite(p) & (np.abs(p) <= LIMIT) & source_valid
    return {
        "raw": {
            "all": distribution(np.concatenate(all_raw)),
            "groups": {k: distribution(np.concatenate(v)) for k, v in raw_by_group.items()},
            "tiles": per_tile,
        },
        "candidate": {
            "all": distribution(p),
            "DEM_valid": distribution(p[source_valid]),
            "groups": {k: distribution(p[v]) for k, v in groups.items()},
        },
        "leakage": {
            "accepted_pixel_count": int(
                (source_valid & np.isfinite(p) & (np.abs(p) <= LIMIT)).sum()
            ),
            "raw_rejectable_contributor_pixels": int((bad & source_valid).sum()),
            "accepted_after_extreme_blend_pixels": int(leak.sum()),
            "groups": {k: int((leak & v).sum()) for k, v in groups.items()},
            "definition": "weight>0; raw !finite or abs>50; merged P accepted; DEM valid",
            "weighted_coverage_histogram": {
                str(k): int((weighted_coverage == k).sum()) for k in np.unique(weighted_coverage)
            },
        },
    }, np.concatenate(all_raw)


def finish_product(name, record, locals_new, destination):
    destination.mkdir(parents=True, exist_ok=False)
    paths = []
    for i, (chunk, local) in enumerate(zip(record["local_chunks"], locals_new, strict=True)):
        path = destination / f"chunk_{i:05d}.tif"
        i04.write_raster(path, local["C_current"], chunk["grid"])
        paths.append(path)
    if len(paths) == 1:
        final = locals_new[0]["C_current"]
    else:
        final, _ = i04.mosaic(paths, record, a.I06 / ("roi_" + name))
    i04.write_raster(destination / "C_candidate.tif", final, record["target_grid"])
    return final


def final_integrity(name, final, path):
    with (
        rasterio.open(path) as src,
        rasterio.open(I04 / "production" / name / "candidate_1/C_candidate.tif") as old,
    ):
        valid = old.read_masks(1) > 0
        cv = src.read_masks(1) > 0
        result = {
            "new_nonfinite": int((valid & ~np.isfinite(final)).sum()),
            "invalid_to_valid_leak": int((~valid & cv).sum()),
            "valid_to_invalid_loss": int((valid & ~cv).sum()),
            "CRS_difference": int(src.crs != old.crs),
            "transform_difference": int(src.transform != old.transform),
            "shape_difference": int(src.shape != old.shape),
        }
        result["status"] = "PASS" if not any(result.values()) else "REJECT"
        return result, valid, old.read(1).astype(float)


def difference(values):
    result = distribution(values)
    x = np.asarray(values)
    finite = x[np.isfinite(x)]
    result.update(
        changed_pixels=int(np.count_nonzero(finite)),
        changed_fraction=float(np.count_nonzero(finite) / finite.size) if finite.size else None,
        P95_abs_change=float(np.percentile(np.abs(finite), 95)) if finite.size else None,
        P99_abs_change=float(np.percentile(np.abs(finite), 99)) if finite.size else None,
    )
    return result


def synthetic_cases(module):
    cases = []
    for bad, good in ((51.0, -5.0), (-51.0, 5.0), (100.0, 0.0), (-100.0, 0.0), (1000.0, 0.2)):
        for shape in ((128, 128), (128, 256), (256, 256)):
            plan = module.TilePlanner(module.TilePlannerConfig(tile_size=128, overlap=16)).plan(
                channel_count=7, height=shape[0], width=shape[1]
            )
            tiles = [
                (w, np.full((w.input_height, w.input_width), bad if i == 0 else good))
                for i, w in enumerate(plan.windows)
            ]
            results = {}
            for policy in POLICIES:
                p, info = merge_policy(tiles, shape, policy, module)
                p2, info2 = merge_policy(tiles, shape, policy, module)
                invalid = np.zeros(shape, dtype=bool)
                invalid[0, :5] = True
                valid = ~invalid
                applied = np.where(np.isfinite(p) & (np.abs(p) <= LIMIT), p, 0)
                final = np.where(valid, 100 + applied, -9999)
                leak = int((info["extreme_blend_leakage_mask"] & valid).sum())
                results[policy] = {
                    "leakage": leak,
                    "repeat_exact": bool(np.array_equal(p, p2)),
                    "no_prediction": info["number_pixels_without_remaining_contribution"],
                    "NoData_preserved": bool((final[invalid] == -9999).all()),
                    "new_nonfinite": int((~np.isfinite(final)).sum()),
                    "max_abs_P": float(np.max(np.abs(p))),
                    "external_edge": distribution(applied[0]),
                    "postmerge_rejected": info["number_postmerge_rejected"],
                }
                if policy == "P1":
                    changed = [
                        (w, np.where(np.abs(raw) > LIMIT, raw * 10, raw)) for w, raw in tiles
                    ]
                    alternative, _ = merge_policy(changed, shape, policy, module)
                    results[policy]["rejected_value_counterfactual_invariance"] = bool(
                        np.array_equal(p, alternative)
                    )
                    assert leak == 0
                    assert np.array_equal(p, alternative)
                assert np.array_equal(p, p2)
                assert np.isfinite(final).all()
            cases.append(
                {
                    "extreme": bad,
                    "normal": good,
                    "tiles": len(tiles),
                    "shape": shape,
                    "policies": results,
                }
            )
    p0_leaks = sum(c["policies"]["P0"]["leakage"] for c in cases)
    assert p0_leaks > 0
    # Nonfinite defense at merge boundary; real model DTO rejects these earlier.
    nonfinite = []
    for value in (float("nan"), float("inf"), float("-inf")):
        w = (
            module.TilePlanner(module.TilePlannerConfig())
            .plan(channel_count=7, height=4, width=4)
            .windows[0]
        )
        p, info = merge_policy([(w, np.full((4, 4), value))], (4, 4), "P1", module)
        assert (p == 0).all()
        assert info["number_pixels_without_remaining_contribution"] == 16
        nonfinite.append(
            {"value": str(value), "P1_zero_finite": True, "real_DTO": "REJECT_BEFORE_MERGE"}
        )
    return {
        "classification": "ROBUSTNESS_TEST_NOT_REAL_OCCURRENCE",
        "cases": cases,
        "P0_known_leakage_pixels_synthetic_repeated_observations": p0_leaks,
        "P1_EXTREME_CONTRIBUTION_LEAKAGE": 0,
        "nonfinite": nonfinite,
        "status": "PASS",
        "clipping_tested": False,
    }


def offline(out):
    if (out / "policy_definitions.json").exists():
        raise FileExistsError("offline outputs exist; refusing overwrite")
    before = a.read(out / "manifest_before.json")
    if a.refs() != before["git"] or before["git"]["HEAD"] != EXPECTED:
        raise ValueError("baseline refs changed")
    module = freeze_module(out)
    a.write(out / "policy_definitions.json", definitions())
    a.write(out / "current_residual_acceptance_contract.json", contract())
    # Authenticate I04 outputs against their immutable delivery manifest.
    protected = {p["path"]: p["sha256"] for p in before["protected_files"]}
    for item in a.read(I04 / "delivery_manifest_after.json")["outputs"]:
        if a.sha(item["path"]) != item["sha256"]:
            raise ValueError("I04 archived output changed")
    changed = [path for path, digest in protected.items() if a.sha(path) != digest]
    if changed:
        raise ValueError("protected baseline changed before audit: " + str(changed))
    names = [r["name"] for r in a.read(i04.BASE / "roi_manifest.json")["ROIs"]]
    raw_results, candidate_results, leaks, baselines, all_raw, all_candidate = (
        [],
        [],
        [],
        [],
        [],
        [],
    )
    for name in names:
        print("audit + exact I04 replay: " + name, flush=True)
        record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
        i04.authenticate(record)
        data = i04.load_chunks(record, a.I06 / ("roi_" + name))
        local_rows, raw_chunks, candidate_chunks, leak_chunks = [], [], [], []
        for chunk, d in zip(record["local_chunks"], data, strict=True):
            p = scalar_baseline(d["tiles"], d["arrays"]["B_current"].shape, module)
            vector, _ = merge_policy(d["tiles"], p.shape, "P0", module)
            if not np.array_equal(vector, p):
                raise ValueError("vector diagnostic is not exact to frozen scalar cosine")
            local = i04.local_downstream(p, d["arrays"], chunk)
            local_rows.append(local)
            strata = strata_for_chunk(name, chunk)
            groups = grouping_masks(d, strata)
            stats, raw = audit_chunk(d, p, groups, module)
            raw_chunks.append(stats["raw"])
            candidate_chunks.append(stats["candidate"])
            leak_chunks.append(stats["leakage"])
            all_raw.append(raw)
            all_candidate.append(p.ravel())
            with (out / f"{name}_chunk_{chunk['chunk_index']:05d}_baseline.npz").open(
                "xb"
            ) as stream:
                np.savez_compressed(stream, P_candidate=p)
        final = finish_product(name, record, local_rows, out / "P0" / name)
        integrity, valid, old = final_integrity(name, final, out / "P0" / name / "C_candidate.tif")
        exact = np.array_equal(final, old)
        if not exact or integrity["status"] != "PASS":
            raise ValueError("BASELINE_REMERGE_EXACT=false: " + name)
        baselines.append(
            {"ROI": name, "exact": True, "logical_sha256": logical_hash(final), "A": integrity}
        )
        raw_results.append({"ROI": name, "chunks": raw_chunks})
        candidate_results.append({"ROI": name, "chunks": candidate_chunks})
        leaks.append({"ROI": name, "chunks": leak_chunks})
    raw_global = distribution(np.concatenate(all_raw))
    candidate_global = distribution(np.concatenate(all_candidate))
    a.write(
        out / "raw_distribution.json", {"global_repeated_support": raw_global, "ROIs": raw_results}
    )
    a.write(
        out / "candidate_distribution.json",
        {"global_local_chunk_support": candidate_global, "ROIs": candidate_results},
    )
    activity = (
        "ACTIVE"
        if raw_global["counts_abs_gt_m"]["50"] or candidate_global["counts_abs_gt_m"]["50"]
        else "NEAR"
        if raw_global["near_abs_ge_40_m"] or candidate_global["near_abs_ge_40_m"]
        else "INACTIVE_ON_FROZEN_CORPUS"
    )
    count = sum(c["accepted_after_extreme_blend_pixels"] for r in leaks for c in r["chunks"])
    a.write(
        out / "threshold_activity.json",
        {
            "THRESHOLD_ACTIVITY": activity,
            "MAX_ABS_P_RAW": raw_global["max_abs"],
            "MAX_ABS_P_CANDIDATE": candidate_global["max_abs"],
            "THRESHOLD_MARGIN_RAW": LIMIT - raw_global["max_abs"],
            "THRESHOLD_MARGIN_CANDIDATE": LIMIT - candidate_global["max_abs"],
            "NEAR_abs_ge_m": NEAR,
            "CURRENT_50M_THRESHOLD": "SAFETY_GUARD_NOT_ACTIVE_QUALITY_CONTROL"
            if activity == "INACTIVE_ON_FROZEN_CORPUS"
            else activity,
        },
    )
    a.write(
        out / "real_extreme_blend_leakage.json",
        {
            "REAL_EXTREME_BLEND_LEAKAGE": "OBSERVED" if count else "NOT_OBSERVED",
            "accepted_local_pixels_with_extreme_contributor": count,
            "ROIs": leaks,
            "unique_final_leakage_pixels": 0 if not count else "REQUIRES_SPATIAL_UNION_ANALYSIS",
            "occurrence_claim_allowed": bool(count),
        },
    )
    a.write(
        out / "baseline_remerge_exact.json", {"BASELINE_REMERGE_EXACT": True, "ROIs": baselines}
    )
    # Hard barrier: all real audits and exact baseline reconstructions precede policies.
    scores = []
    for policy in ("P1", "P2"):
        for name in names:
            print(policy + " offline: " + name, flush=True)
            record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
            data = i04.load_chunks(record, a.I06 / ("roi_" + name))
            local_rows, chunk_scores = [], []
            for chunk, d in zip(record["local_chunks"], data, strict=True):
                start = time.perf_counter()
                p, info = merge_policy(d["tiles"], d["arrays"]["B_current"].shape, policy, module)
                repeated, _ = merge_policy(d["tiles"], p.shape, policy, module)
                with np.load(
                    out / f"{name}_chunk_{chunk['chunk_index']:05d}_baseline.npz"
                ) as archive:
                    baseline_p = archive["P_candidate"]
                if raw_global["max_abs"] < LIMIT and not np.array_equal(p, baseline_p):
                    raise ValueError("normal-case merge must be exact")
                local = i04.local_downstream(p, d["arrays"], chunk)
                local_rows.append(local)
                groups = grouping_masks(d, strata_for_chunk(name, chunk))
                chunk_scores.append(
                    {
                        "chunk": chunk["chunk_index"],
                        "normal_P_exact": bool(np.array_equal(p, baseline_p)),
                        "deterministic_exact": bool(np.array_equal(p, repeated)),
                        "number_raw_rejected": info["number_raw_rejected"],
                        "number_pixels_without_remaining_contribution": info[
                            "number_pixels_without_remaining_contribution"
                        ],
                        "number_postmerge_rejected": info["number_postmerge_rejected"],
                        "change": difference(p - baseline_p),
                        "groups": {
                            k: difference((p - baseline_p)[mask]) for k, mask in groups.items()
                        },
                        "seconds": time.perf_counter() - start,
                    }
                )
            final = finish_product(name, record, local_rows, out / policy / name)
            integrity, valid, baseline = final_integrity(
                name, final, out / policy / name / "C_candidate.tif"
            )
            exact = np.array_equal(final, baseline)
            inherited = (
                "INHERITED_BY_EXACT_OUTPUT_EQUALITY"
                if exact
                else "REQUIRES_FULL_GATES_NO_AUTOMATIC_ADOPTION"
            )
            scores.append(
                {
                    "policy": policy,
                    "ROI": name,
                    "chunks": chunk_scores,
                    "A": integrity,
                    "NORMAL_CASE_EQUIVALENCE": "EXACT" if exact else "DIFFERENT",
                    "baseline_logical_sha256": logical_hash(baseline),
                    "candidate_logical_sha256": logical_hash(final),
                    "final_change": difference((final - baseline)[valid]),
                    "water_proxy": "ocean_core_only"
                    if name == "ocean_core"
                    else "NOT_ASSESSABLE_NO_VALIDATED_WATER_MASK",
                    "D": inherited,
                    "E": inherited,
                    "F": inherited,
                }
            )
    synthetic = synthetic_cases(module)
    a.write(out / "synthetic_robustness.json", synthetic)
    a.write(
        out / "offline_policy_scorecard.json",
        {"baseline": "SR_BASELINE_S02_I05", "POLICIES_TESTED": list(POLICIES), "ROIs": scores},
    )
    p1 = [r for r in scores if r["policy"] == "P1"]
    eligible = (
        raw_global["max_abs"] < LIMIT
        and all(r["NORMAL_CASE_EQUIVALENCE"] == "EXACT" and r["A"]["status"] == "PASS" for r in p1)
        and synthetic["status"] == "PASS"
    )
    a.write(
        out / "selected_policy.json",
        {
            "SELECTED_POLICY": "P1" if eligible else "NO_AUTOMATIC_ADOPTION",
            "PROPOSED_PRODUCTION_CHANGE": "PREMERGE_DROP_50_PLUS_POST_50" if eligible else None,
            "THRESHOLD_MAGNITUDE_DECISION": "KEEP_50",
            "THRESHOLD_POLICY_REAL_OUTPUT_EFFECT": "NONE_ON_FROZEN_CORPUS"
            if eligible
            else "REQUIRES_ANALYSIS",
            "NORMAL_CASE_EQUIVALENCE": "EXACT" if eligible else "NOT_ESTABLISHED",
            "SYNTHETIC_EXTREME_PROTECTION": "PASS",
            "PRODUCTION_CHANGE": False,
            "status": "ELIGIBLE_FOR_IMPLEMENTATION_AND_REAL_REPLAY"
            if eligible
            else "STOP_SEPARATE_ANALYSIS",
            "CLAIM_SCOPE": "ROBUSTNESS_IMPROVEMENT" if eligible else "DIAGNOSTIC_ONLY",
            "next_stage": "RESIDUAL_MAGNITUDE_AND_COMPOSITION_ABLATION"
            if eligible
            else "RESIDUAL_REJECTION_DEEP_DIVE",
        },
    )
    a.write(
        out / "offline_manifest_after.json",
        {
            "finished_utc": a.now(),
            "git": a.refs(),
            "new_forwards": 0,
            "protected_changed": [
                p["path"] for p in before["protected_files"] if a.sha(p["path"]) != p["sha256"]
            ],
            "script": a.identity(__file__),
            "outputs": [a.identity(p) for p in sorted(out.rglob("*")) if p.is_file()],
        },
    )
    print(json.dumps(a.read(out / "threshold_activity.json"), indent=2), flush=True)


def productive_once(name, record, data, runner, module, policy, destination):
    destination.mkdir(parents=True, exist_ok=False)
    locals_new, checks, timings = [], [], []
    start = time.perf_counter()
    for index, (chunk, d) in enumerate(zip(record["local_chunks"], data, strict=True)):
        mi, forwards = i04.reconstructed_input(record, index)
        model = i04.AuthenticatedForwards(runner, forwards)
        config = module.TilePlannerConfig(
            **{**chunk["tile_plan"]["config"], "merge_strategy": "cosine_feather"}
        )
        engine = module.TiledSuperResolutionRunner(model, module.TilePlanner(config))
        t0 = time.perf_counter()
        result = engine.predict(mi, **({"max_abs_residual_m": LIMIT} if policy == "P1" else {}))
        inference_seconds = time.perf_counter() - t0
        p = np.asarray(result.output.values)
        if len(model.records) != len(forwards):
            raise ValueError("forward count changed")
        with np.load(destination.parents[2] / f"{name}_chunk_{index:05d}_baseline.npz") as frozen:
            if not np.array_equal(p, frozen["P_candidate"]):
                raise ValueError("productive normal-case P not bit-exact to I04")
        local = i04.local_downstream(p, d["arrays"], chunk)
        locals_new.append(local)
        checks.extend(model.records)
        merges = []
        for _ in range(3):
            merged = [[0.0] * p.shape[1] for _ in range(p.shape[0])]
            counts = [[0.0] * p.shape[1] for _ in range(p.shape[0])]
            t0 = time.perf_counter()
            for window, raw in d["tiles"]:
                module._merge_tile_output(
                    merged,
                    counts,
                    raw.tolist(),
                    window,
                    module.TileMergeStrategy.COSINE_FEATHER,
                    **({"max_abs_residual_m": LIMIT} if policy == "P1" else {}),
                )
            merged = module._finalize_merge(
                merged, counts, **({"empty_as_zero": True} if policy == "P1" else {})
            )
            merges.append(time.perf_counter() - t0)
            if not np.array_equal(p, merged):
                raise ValueError("productive merge repeat differs")
        timings.append(
            {
                "chunk": index,
                "tiled_inference_seconds": inference_seconds,
                "merge_seconds": merges,
                "raw_rejected": int(result.output.metadata.get("raw_rejected_contributions", 0)),
                "NO_ACCEPTED_MODEL_PREDICTION": int(
                    result.output.metadata.get("NO_ACCEPTED_MODEL_PREDICTION", 0)
                ),
            }
        )
    # Existing production downstream, including COG conversion, chunk repair/mask.
    paths = []
    for index, (chunk, local) in enumerate(zip(record["local_chunks"], locals_new, strict=True)):
        path = destination / f"chunk_{index:05d}.tif"
        write_cog(path, local["C_current"], chunk["grid"])
        paths.append(path)
    final = (
        locals_new[0]["C_current"]
        if len(paths) == 1
        else i04.mosaic(paths, record, a.I06 / ("roi_" + name))[0]
    )
    write_cog(destination / "C_candidate.tif", final, record["target_grid"])
    integrity, valid, old = final_integrity(name, final, destination / "C_candidate.tif")
    if not np.array_equal(final, old) or integrity["status"] != "PASS":
        raise ValueError("productive C does not exactly preserve I04")
    elapsed = time.perf_counter() - start
    return final, {
        "ROI": name,
        "policy": policy,
        "seconds": elapsed,
        "seconds_per_megapixel": elapsed / (final.size / 1e6),
        "pixels": final.size,
        "chunks": len(data),
        "forwards": len(checks),
        "forward_checks": checks,
        "timings": timings,
        "A": integrity,
        "logical_sha256": logical_hash(final),
        "COG_sha256": a.sha(destination / "C_candidate.tif"),
    }


def write_cog(path, values, grid):
    exported = i04.CogExporter().export(
        i04.ModelOutput(
            model_id="deepdem-fabdem-s2-v0",
            model_version="0.1.0-experimental",
            target_grid=a.grid_obj(grid),
            values=values,
            metadata={
                "output_semantics": "absolute_dem_meters",
                "merge_strategy": "cosine_feather",
            },
        ),
        filename=path.name,
    )
    with path.open("xb") as stream:
        stream.write(exported.content)


def production(out, memory_policy=None):
    selected = a.read(out / "selected_policy.json")
    if selected["SELECTED_POLICY"] != "P1":
        raise ValueError("P1 not selected; production replay prohibited")
    target = out / ("production" if memory_policy is None else "memory_" + memory_policy)
    if target.exists():
        raise FileExistsError("productive outputs exist; refusing overwrite")
    target.mkdir(exist_ok=False)
    baseline = freeze_module(out)
    a.torch.set_num_threads(1)
    a.torch.set_num_interop_threads(1)
    a.torch.manual_seed(42)
    runner = a.PyTorchModelRunner(
        config=a.PyTorchModelRunnerConfig(
            checkpoint_path=ROOT / "models/deepdem_model.ckpt",
            device="cpu",
            architecture="deepdem-smp-unet-resnet34",
        )
    )
    runner._load_model()
    if a.sha(ROOT / "models/deepdem_model.ckpt") != a.CHECKPOINT:
        raise ValueError("checkpoint changed")
    before = a.read(out / "manifest_before.json")
    if a.refs() != before["git"]:
        raise ValueError("refs changed")
    a.write(
        target / "manifest_before.json",
        {
            "started_utc": a.now(),
            "git": a.refs(),
            "script": a.identity(__file__),
            "checkpoint": a.identity(ROOT / "models/deepdem_model.ckpt"),
            "baseline_productive": EXPECTED,
            "threshold_m": LIMIT,
            "threads": 1,
            "mode": "real forwards on authenticated I06 stacks; productive tiling/downstream/COG",
            "new_preprocessing": False,
            "memory_policy": memory_policy,
        },
    )
    rows = []
    for selection in a.read(i04.BASE / "roi_manifest.json")["ROIs"]:
        name = selection["name"]
        print(
            ("memory " + memory_policy if memory_policy else "paired productive replay")
            + ": "
            + name,
            flush=True,
        )
        record = a.read(a.I06 / ("roi_" + name) / "stage_stats.json")
        i04.authenticate(record)
        data = i04.load_chunks(record, a.I06 / ("roi_" + name))
        costs = {"P0": [], "P1": []}
        repetitions = range(1 if memory_policy else 3)
        for repeat in repetitions:
            for policy in (memory_policy,) if memory_policy else ("P0", "P1"):
                module = baseline if policy == "P0" else tiling
                # Parent topology is identical for main/memory runs, so the
                # authenticated baseline NPZ path is passed through a shallow link-free view.
                location = target / name / f"{policy}_{repeat + 1}"
                final, cost = productive_once(name, record, data, runner, module, policy, location)
                costs[policy].append(cost)
        active = [p for p in costs if costs[p]]
        for policy in active:
            if len({c["logical_sha256"] for c in costs[policy]}) != 1:
                raise ValueError("productive determinism failure")
        row = {
            "ROI": name,
            "passes": costs,
            "NORMAL_CASE_EQUIVALENCE": "EXACT",
            "D": "INHERITED_BY_EXACT_OUTPUT_EQUALITY",
            "E": "INHERITED_BY_EXACT_OUTPUT_EQUALITY",
            "F": "INHERITED_BY_EXACT_OUTPUT_EQUALITY",
            "deterministic_exact": True,
        }
        for policy in active:
            row[policy] = {
                "runtime_median_seconds": float(np.median([c["seconds"] for c in costs[policy]])),
                "inference_median_seconds": float(
                    np.median(
                        [
                            sum(t["tiled_inference_seconds"] for t in c["timings"])
                            for c in costs[policy]
                        ]
                    )
                ),
                "merge_median_seconds": float(
                    np.median(
                        [
                            sum(np.median(t["merge_seconds"]) for t in c["timings"])
                            for c in costs[policy]
                        ]
                    )
                ),
            }
        rows.append(row)
        a.write(target / (name + ".json"), row)
    summary = {
        "ROIs": rows,
        "memory": a.memory(),
        "new_forwards": sum(
            c["forwards"] for r in rows for values in r["passes"].values() for c in values
        ),
        "P_raw_and_input_individually_exact": True,
        "C_I04_exact": True,
        "deterministic_exact": True,
        "CLAIM_SCOPE": "ROBUSTNESS_IMPROVEMENT",
    }
    a.write(target / "scorecard.json", summary)
    if memory_policy is None:
        ratios = {}
        for field in ("runtime_median_seconds", "inference_median_seconds", "merge_median_seconds"):
            old = sum(r["P0"][field] for r in rows)
            new = sum(r["P1"][field] for r in rows)
            ratios[field] = {
                "P0_sum": old,
                "P1_sum": new,
                "ratio": new / old,
                "over_10_percent": new > 1.1 * old,
            }
        a.write(out / "production_candidate_scorecard.json", summary)
        a.write(
            out / "determinism.json",
            {
                "exact": True,
                "repetitions_per_policy": 3,
                "ROIs": [
                    {
                        "ROI": r["ROI"],
                        "P0": [c["logical_sha256"] for c in r["passes"]["P0"]],
                        "P1": [c["logical_sha256"] for c in r["passes"]["P1"]],
                    }
                    for r in rows
                ],
            },
        )
        a.write(
            out / "compute.json",
            {
                "ratios": ratios,
                "memory_shared_process": a.memory(),
                "scope": "CPU frozen-stack replay, no acquisition/preprocessing",
            },
        )
        print(json.dumps(ratios, indent=2), flush=True)
    a.write(
        target / "manifest_after.json",
        {
            "finished_utc": a.now(),
            "git": a.refs(),
            "checkpoint": a.identity(ROOT / "models/deepdem_model.ckpt"),
            "outputs": [a.identity(p) for p in sorted(target.rglob("*")) if p.is_file()],
        },
    )


def prepare_initial(out):
    """Standalone repeat: require the clean published productive baseline first."""
    if out.exists():
        raise FileExistsError("uninitialized output directory exists; refusing overwrite")
    refs = a.refs()
    if (
        refs["HEAD"] != EXPECTED
        or refs["origin/feature/hydrology-sr-v1.1"] != EXPECTED
        or refs["branch"] != "feature/hydrology-sr-v1.1"
        or refs["main"] != a.PROTECTED
        or refs["v1.0.0^{}"] != a.PROTECTED
    ):
        raise ValueError("requires published I04 baseline; never redefine historical anchor")
    status = a.git("status", "--short")
    if any(line != "?? scripts/ablate_sr_residual_rejection.py" for line in status.splitlines()):
        raise ValueError("baseline must be clean before diagnostic development")
    remote = subprocess.check_output(
        ["git", "ls-remote", "origin", "refs/heads/feature/hydrology-sr-v1.1"], cwd=ROOT, text=True
    ).split()[0]
    if remote != EXPECTED:
        raise ValueError("I04 must be published first; remote branch mismatch")
    checkpoint = a.identity(ROOT / "models/deepdem_model.ckpt")
    if checkpoint["sha256"] != a.CHECKPOINT:
        raise ValueError("checkpoint mismatch")
    preserved = {p["path"]: p for p in i04.preservation_files()}
    for folder in (ROOT / "outputs/diagnostics").glob("S02-I04*"):
        for p in folder.rglob("*"):
            if p.is_file():
                preserved[str(p.resolve())] = a.identity(p)
    out.mkdir(parents=True, exist_ok=False)
    a.write(
        out / "manifest_before.json",
        {
            "stage": "S02-I05",
            "started_utc": a.now(),
            "git": refs,
            "origin_url": a.git("remote", "get-url", "origin"),
            "remote_verified": {"SHA": remote, "confirmed_by_live_read": True},
            "working_tree_at_script_init": status or "CLEAN",
            "SR_BASELINE_S02_V1": a.EXPECTED,
            "SR_BASELINE_S02_I05": EXPECTED,
            "checkpoint": checkpoint,
            "tiling": a.identity(ROOT / "src/dtm_sr/application/processing/tiling.py"),
            "tiling_config": {"strategy": "COSINE_FEATHER", "core": 128, "halo": 16},
            "threshold_m": LIMIT,
            "near_preregistered_abs_m": NEAR,
            "protected_files": list(preserved.values()),
            "holdout_consumed": False,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--production-replay", action="store_true")
    parser.add_argument("--memory-policy", choices=("P0", "P1"))
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("output-dir must be inside workspace diagnostics")
    if not (out / "manifest_before.json").exists():
        if args.production_replay or args.memory_policy:
            parser.error("productive replay requires completed offline selection")
        prepare_initial(out)
    if args.production_replay or args.memory_policy:
        production(out, args.memory_policy)
    else:
        offline(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
