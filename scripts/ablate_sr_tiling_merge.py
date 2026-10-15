#!/usr/bin/env python3
"""S02-I04: authenticated, geometry-only tile merge ablation; no model forwards.

Refuse overwrite, authenticate all inputs, reproduce all baseline merges BEFORE
evaluating candidates, and fail closed. Production adoption is a separate phase.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import rasterio
from affine import Affine
from rasterio.warp import reproject
from rasterio.windows import Window

import establish_sr_scientific_baseline as anchor
from dtm_sr.application.ports import ModelInput, ModelOutput
from dtm_sr.application.processing.spatial_chunking import (
    SpatialChunkPlanner,
    SpatialChunkPlannerConfig,
)
from dtm_sr.application.processing.tiling import (
    TiledSuperResolutionRunner,
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
    TileWindow,
    _axis_feather_weight,
    _finalize_merge,
    _merge_tile_output,
)
from dtm_sr.application.workers.real_pipeline_execution import finalize_residual_model_output
from dtm_sr.domain import AreaOfInterest
from dtm_sr.infrastructure.raster.chunked_executor import _mosaic_outputs
from dtm_sr.infrastructure.raster.cog_exporter import CogExporter
from dtm_sr.infrastructure.raster.sr_controlled_replay_diagnostics import (
    load_captured_tensor,
    tensor_hash,
)
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import (
    SourceTerrain,
    classify_terrain,
    local_moments,
)

ROOT = anchor.ROOT
BASE = ROOT / "outputs/diagnostics/S02-I01-scientific-baseline"
EXPECTED_HEAD = "505f89b4435da331f3ae10bbedde66912b850e7a"
VARIANTS = ("core_crop", "distance_partition", "cosine_halo")


def definitions():
    """Fixed before any candidate evaluation; no value-dependent weights."""
    return {
        "schema": "S02-I04-preregistration.v1",
        "hypothesis": "HYPOTHESIS_S02_I04: tile composition induces spatial discontinuities",
        "baseline": "SR_BASELINE_S02_V1",
        "pipeline_sha": anchor.EXPECTED,
        "only_variable": "TILE_OUTPUT_MERGE",
        "variants": {
            "core_crop": "w=1 inside core rectangle; 0 outside; normalize explicitly",
            "distance_partition": (
                "separable partition across full 2*halo overlap: at pixel center p+0.5, "
                "left ramp clip((p+0.5-(core_start-h))/(2*h),0,1), right symmetric; "
                "no ramp on external mosaic edge; multiply axis ramps; normalize"
            ),
            "cosine_halo": (
                "baseline geometry/core plateau; replace each linear halo ramp t "
                "by (1-cos(pi*t))/2; multiply axes and normalize"
            ),
        },
        "selection_order": [
            "A",
            "local_regression",
            "seam_macro",
            "derivative_macro",
            "interior",
            "D",
            "E",
            "water_NoData",
            "compute",
        ],
        "tie_break": "first passing in simplicity order core_crop, distance_partition, cosine_halo",
        "rules": {
            "A": "zero new nonfinite/leak/loss/grid difference; two exact deterministic replays",
            "seam": (
                "equal-ROI mean of mean supported chunk/axis SEAM_SCORE strictly lower; "
                "each ROI and each boundary <= baseline+2q; derivative macro <= baseline; "
                "each derivative <= baseline+4q; first difference and all distance bins "
                "<= baseline+2q; chunk boundaries use same envelopes; no unavailable->PASS"
            ),
            "B": "frozen stratum mean abs correction <= baseline+q; max abs <= baseline+q",
            "interior": "P and final C max abs change on distance>32 pixels <=q; report exactness",
            "D": (
                "frozen physical stencil propagation of q outside stitching support; "
                "gradient component <=q*inverse_basis_column_L1; slope <=atan(norm(bounds)); "
                "Laplacian <=q*coefficient_L1; box roughness <=q; relief <=2q. "
                "Use only complete unchanged-region footprints for larger boxes. "
                "TPI uses +/-2q numerator and +/-q std interval; if std<=q use "
                "unnormalized shift<=2q. Report all-domain differences too; "
                "aspect circular, both slopes>=2deg"
            ),
            "E": (
                "paired complete 3x3, baseline robust if all 8 neighbor differences abs>2q; "
                "new robust pits=0; robust downslope loss=0; report ambiguous budget"
            ),
            "water": "ocean_core only: frozen ceiling; other ROIs unavailable",
            "frequency": (
                "same detrend/Hann/complete transects as I01; report PSD at 128,160,32,16px; "
                "mode amplitude sqrt(PSD/n) cannot increase >q; no global high-frequency target"
            ),
            "compute": "three merge repeats; >10% operational flag to investigate; no E2E claim",
        },
        "holdout_consumed": False,
        "claim_scope": "TECHNICAL_IMPROVEMENT_ONLY",
    }


def contract(records):
    return {
        "name": "CURRENT_STITCHING_CONTRACT",
        "pipeline_sha": anchor.EXPECTED,
        "call_graph": [
            "ChunkedRealPipelineExecutor.execute -> RealPipelineExecutor.execute",
            "TiledSuperResolutionRunner.predict -> TilePlanner.plan_for_input -> plan",
            "_slice_model_input -> model.predict [FIXED captured P_raw for this experiment]",
            "_merge_tile_output(FEATHER) -> _merge_feather_tile_output -> _axis_feather_weight",
            "_finalize_merge -> finalize_residual_model_output -> CogExporter.export",
            "_mosaic_outputs -> _blend_chunk_with_feather -> _repair_mosaic_with_reference_dem",
            "_apply_original_dem_mask_to_mosaic -> numpy.round(float32) -> CogExporter.export",
        ],
        "tile_core_size_px": 128,
        "captured_halo_px": 16,
        "module_default_halo_px_not_used": 32,
        "interior_output_support_px": [160, 160],
        "adjacent_output_overlap_px": 32,
        "feather_width_px": 16,
        "axis_weight": (
            "core [c0,c1):1; left halo (p-i0)/(c0-i0-1); "
            "right halo (i1-1-p)/(i1-c1-1); halo width<=1:0"
        ),
        "weight_2D": "row_weight*col_weight",
        "normalization": "Python float64 sequential sum(P*w)/sum(w); row-major tile order",
        "counts": "counts is float sum of weights for FEATHER, not tile count",
        "coverage": "1/2/4 tile outputs away from small truncated cores; actual counts recorded",
        "external_edges": "clipped halo; core has weight1 so external pixels remain covered",
        "NoData": "merge precedes source mask; finite raw outputs; geometry-only tile weights",
        "downstream": (
            "merge -> source-invalid short circuit -> reject !finite or abs(P)>50 "
            "-> B+accepted residual -> Python round(2) -> float32 local export "
            "-> unchanged chunk blend/repair/mask -> float32 numpy.round(2) -> float32 export"
        ),
        "chunk_contract": {
            "size_arcmin": 10,
            "halo_arcsec": 45,
            "weights": "2D min distance to source edge +1; normalized incremental float32",
            "mapping": "nearest elevation; bilinear weights; expanded WGS84 AOI geometry mask",
            "near_zero": "adaptive frozen algorithm removes near-zero within edge distance<=32",
            "repair": "production repair; frozen source; scale=0.01; zero_is_nodata=False",
            "distinct_from_tile_merge": True,
        },
        "ROI_geometry": {
            name: [{"grid": c["grid"], "tile_plan": c["tile_plan"]} for c in r["local_chunks"]]
            for name, r in records.items()
        },
    }


def axis_weights(window, axis, size, variant):
    lo = getattr(window, f"input_{axis}_start")
    hi = getattr(window, f"input_{axis}_end")
    c0 = getattr(window, f"core_{axis}_start")
    c1 = getattr(window, f"core_{axis}_end")
    p = np.arange(lo, hi, dtype=np.float64)
    if variant == "core_crop":
        return ((p >= c0) & (p < c1)).astype(float)
    if variant == "cosine_halo":
        linear = np.array(
            [
                _axis_feather_weight(
                    position=int(x),
                    input_start=lo,
                    input_end=hi,
                    core_start=c0,
                    core_end=c1,
                )
                for x in p
            ]
        )
        return (1 - np.cos(np.pi * linear)) / 2
    if variant != "distance_partition":
        raise ValueError("unknown variant")
    weights = np.ones(len(p))
    # Full overlap ramp extends into the core. Fixed 16px captured halo;
    # external sides have no ramp. Actual clipped internal halos handled explicitly.
    if c0 > 0:
        h = c0 - lo
        if h:
            weights *= np.clip((p + 0.5 - lo) / (2 * h), 0, 1)
    if c1 < size:
        h = hi - c1
        if h:
            weights *= np.clip((hi - p - 0.5) / (2 * h), 0, 1)
    return weights


def remerge(tiles, shape, variant):
    if variant == "baseline":
        merged = [[0.0] * shape[1] for _ in range(shape[0])]
        weights = [[0.0] * shape[1] for _ in range(shape[0])]
        for window, raw in tiles:
            _merge_tile_output(merged, weights, raw.tolist(), window, TileMergeStrategy.FEATHER)
        return np.asarray(_finalize_merge(merged, weights)), np.asarray(weights)
    merged = np.zeros(shape, dtype=np.float64)
    weights = np.zeros(shape, dtype=np.float64)
    first = np.zeros(shape, dtype=np.float64)
    available = np.zeros(shape, dtype=bool)
    for window, raw in tiles:
        region = np.s_[
            window.input_row_start : window.input_row_end,
            window.input_col_start : window.input_col_end,
        ]
        w = (
            axis_weights(window, "row", shape[0], variant)[:, None]
            * axis_weights(window, "col", shape[1], variant)[None, :]
        )
        if raw.shape != w.shape or not np.isfinite(raw).all() or not (w >= 0).all():
            raise ValueError("invalid raw/weight contract")
        missing = ~available[region]
        first[region][missing] = raw[missing]
        available[region] = True
        merged[region] += raw * w
        weights[region] += w
    # Geometry-only first-available fallback; never use predicted magnitude.
    missing = (weights == 0) & available
    weights[missing] = 1
    merged[missing] = first[missing]
    if not available.all() or not (weights > 0).all():
        raise ValueError("uncovered output")
    result = merged / weights
    if not np.isfinite(result).all():
        raise ValueError("new nonfinite")
    return result, weights


def local_downstream(p, arrays, chunk):
    captured = {}

    def observer(event, payload):
        if event == "local_composition":
            captured.update(
                {
                    k: np.asarray(payload[k])
                    for k in ("P_candidate", "A_local", "U", "accepted", "rejected")
                }
            )

    grid = anchor.grid_obj(chunk["grid"])
    output = finalize_residual_model_output(
        stack=SimpleNamespace(
            target_grid=grid,
            channel_order=("dem_base",),
            values=(arrays["B_current"],),
            invalid_mask=arrays["source_invalid"],
        ),
        raw_output=ModelOutput(
            model_id="deepdem-fabdem-s2-v0",
            model_version="0.1.0-experimental",
            target_grid=grid,
            values=p,
            metadata={"output_semantics": "residual_dem_meters"},
        ),
        max_abs_residual_m=chunk["threshold_m"],
        output_precision_decimals=chunk["rounding_decimals"],
        diagnostic_observer=observer,
    )
    captured["C_current"] = np.asarray(output.values, dtype=np.float32).astype(np.float64)
    captured["output_valid"] = np.isfinite(captured["C_current"]) & (captured["C_current"] != -9999)
    return captured


def write_raster(path, values, grid):
    if path.exists():
        raise FileExistsError(path)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=grid["width"],
        height=grid["height"],
        count=1,
        dtype="float32",
        nodata=-9999,
        crs=grid["crs"],
        transform=Affine(*grid["transform"]),
        compress="deflate",
    ) as dst:
        dst.write(np.asarray(values, dtype=np.float32), 1)


def mosaic(paths, record, folder):
    # The executor directly delegates when only one spatial chunk is needed.
    meta = record["final"]["export_metadata"]["source_metadata"]["spatial_chunking"]
    source_aoi = AreaOfInterest(bounds=tuple(meta["source_aoi"]["bounds"]), crs="EPSG:4326")
    cfg = SpatialChunkPlannerConfig(
        chunk_size_arc_minutes=meta["chunk_size_arc_minutes"],
        overlap_arc_seconds=meta["overlap_arc_seconds"],
    )
    chunks = SpatialChunkPlanner(cfg).plan(source_aoi)
    if len(chunks) != len(record["local_chunks"]):
        raise ValueError("chunk geometry mismatch")
    frozen = anchor.read(anchor.I06 / "replay_manifest.json")
    source = folder / "native_source_window.tif"
    if not source.exists():
        source = Path(frozen["inputs"]["source_dem"]["path"])
    stages = {}

    def observer(event, payload):
        if event == "mosaic_pre_round":
            stages["U"] = np.asarray(payload["U"], dtype=np.float64).copy()
        if event == "mosaic_repair":
            stages["repair_count"] = stages.get("repair_count", 0) + int(
                payload["repair_mask"].sum()
            )

    result = _mosaic_outputs(
        paths,
        chunks,
        "deepdem-fabdem-s2-v0",
        "0.1.0-experimental",
        source_aoi,
        anchor.grid_obj(record["target_grid"]),
        cfg,
        reference_dem_path=source,
        dem_vertical_scale=0.01,
        dem_zero_is_nodata=False,
        output_precision_decimals=2,
        diagnostic_observer=observer,
    )
    return np.asarray(result.values, dtype=np.float64), stages


def distance_grid(shape, windows):
    rows, cols = np.indices(shape)
    distance = np.full(shape, np.inf)
    coverage = np.zeros(shape, dtype=np.uint16)
    for window, _ in windows:
        region = np.s_[
            window.input_row_start : window.input_row_end,
            window.input_col_start : window.input_col_end,
        ]
        coverage[region] += 1
    for axis, coords, size in (("row", rows, shape[0]), ("col", cols, shape[1])):
        borders = sorted(
            {getattr(w, f"core_{axis}_start") for w, _ in windows}
            | {getattr(w, f"core_{axis}_end") for w, _ in windows}
        )
        for border in borders:
            if 0 < border < size:
                distance = np.minimum(distance, np.abs(coords - border))
    return distance, coverage


def map_stitching(record, chunk_data):
    grid = record["target_grid"]
    combined = np.zeros((grid["height"], grid["width"]), dtype=np.uint8)
    for chunk, data in zip(record["local_chunks"], chunk_data, strict=True):
        source = (data["distance"] <= 32).astype(np.uint8)
        dest = np.zeros(combined.shape, dtype=np.uint8)
        reproject(
            source,
            dest,
            src_transform=Affine(*chunk["grid"]["transform"]),
            src_crs=chunk["grid"]["crs"],
            dst_transform=Affine(*grid["transform"]),
            dst_crs=grid["crs"],
            resampling=rasterio.enums.Resampling.nearest,
        )
        combined |= dest
    return combined > 0


def chunk_coordinates(record, axis):
    inv = ~Affine(*record["target_grid"]["transform"])
    intervals, coords = [], []
    for chunk in record["local_chunks"]:
        grid = chunk["grid"]
        tr = Affine(*grid["transform"])
        c0, r0 = inv * (tr.c, tr.f)
        c1, r1 = inv * (tr * (grid["width"], grid["height"]))
        lo, hi = (c0, c1) if axis == "x" else (r0, r1)
        intervals.append((min(lo, hi), max(lo, hi)))
        coords.extend((round(lo), round(hi)))
    for i, a in enumerate(intervals):
        for b in intervals[i + 1 :]:
            if np.allclose(a, b, rtol=0, atol=1e-6):
                continue
            lo, hi = max(a[0], b[0]), min(a[1], b[1])
            if hi > lo:
                coords.append(round((lo + hi) / 2))
    return coords


def hydrology_gate(current, candidate, q, stitching):
    old = np.lib.stride_tricks.sliding_window_view(current, (3, 3))
    new = np.lib.stride_tricks.sliding_window_view(candidate, (3, 3))
    common = np.isfinite(old).all(axis=(-2, -1)) & np.isfinite(new).all(axis=(-2, -1))
    old_d = old[..., 1, 1, None] - old.reshape(*old.shape[:2], 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
    new_d = new[..., 1, 1, None] - new.reshape(*new.shape[:2], 9)[..., [0, 1, 2, 3, 5, 6, 7, 8]]
    robust = common & (np.abs(old_d) > 2 * q).all(axis=-1)
    added = robust & ~(old_d < 0).all(axis=-1) & (new_d < 0).all(axis=-1)
    lost = robust & (old_d > 0).any(axis=-1) & ~(new_d > 0).any(axis=-1)
    return {
        "status": "PASS" if not added.any() and not lost.any() else "FAIL",
        "denominator": int(common.sum()),
        "robust": int(robust.sum()),
        "ambiguous_budget": int((common & ~robust).sum()),
        "new_robust_pits": int(added.sum()),
        "robust_downslope_loss": int(lost.sum()),
        "new_robust_pits_near_stitching": int((added & stitching[1:-1, 1:-1]).sum()),
        "baseline": anchor.hydro(current, q),
        "candidate": anchor.hydro(candidate, q),
    }


def complete_footprint(mask, radius_row, radius_col):
    """Box erosion via integral image: no SciPy dependency, no artificial padding."""
    valid = np.zeros(mask.shape, dtype=bool)
    h, w = 2 * radius_row + 1, 2 * radius_col + 1
    if h > mask.shape[0] or w > mask.shape[1]:
        return valid
    integral = np.pad(mask.astype(np.int64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    sums = integral[h:, w:] - integral[:-h, w:] - integral[h:, :-w] + integral[:-h, :-w]
    valid[
        radius_row : mask.shape[0] - radius_row or None,
        radius_col : mask.shape[1] - radius_col or None,
    ] = sums == h * w
    return valid


def geomorphology(current, candidate, grid, q, stitching):
    old, geometry = anchor.derived(current, grid)
    new, _ = anchor.derived(candidate, grid)
    basis = np.asarray(geometry["basis_m"])
    inv = np.linalg.inv(basis)
    g_bounds = q * np.abs(inv).sum(axis=0)
    metric = inv @ inv.T
    curvature_bound = q * (4 * (metric[0, 0] + metric[1, 1]) + 2 * abs(metric[0, 1]))
    limits = {
        "gradient": float(np.linalg.norm(g_bounds)),
        "slope": float(np.degrees(np.arctan(np.linalg.norm(g_bounds)))),
        "curvature": float(curvature_bound),
        "local_relief_3x3": 2 * q,
    }
    outside = ~stitching & np.isfinite(current) & np.isfinite(candidate)
    core_support = complete_footprint(outside, 1, 1)
    results, failures = {}, []
    for key in old:
        if key == "elevation":
            continue
        delta = new[key] - old[key]
        support = core_support.copy()
        if key == "aspect":
            delta = (delta + 180) % 360 - 180
            delta[(old["slope"] < 2) | (new["slope"] < 2)] = np.nan
        if key.startswith(("roughness", "tpi")):
            # terrain_attributes uses ceil(radius / norm(column/row vectors)).
            radius = 300 if "intermediate" in key else 90
            support = complete_footprint(
                outside,
                int(np.ceil(radius / np.linalg.norm(basis[:, 1]))),
                int(np.ceil(radius / np.linalg.norm(basis[:, 0]))),
            )
            if key.startswith("roughness"):
                limits[key] = q
        stat = anchor.stats(delta[support])
        limit = limits.get(key)
        status = (
            "NOT_PRIMARY_GATE"
            if limit is None
            else "NOT_ASSESSABLE_NO_COMPLETE_INTERIOR_FOOTPRINT"
            if not stat["n"]
            else "PASS"
            if stat["max_abs"] <= limit + 1e-10
            else "FAIL"
        )
        if key.startswith("tpi"):
            ry = max(1, int(np.ceil(radius / np.linalg.norm(basis[:, 1]))))
            rx = max(1, int(np.ceil(radius / np.linalg.norm(basis[:, 0]))))
            mean_old, std_old = local_moments(current, ry, rx)
            mean_new, _ = local_moments(candidate, ry, rx)
            numerator = current - mean_old
            usable = support & np.isfinite(numerator) & np.isfinite(new[key])
            stable = usable & (std_old > q)
            corners = [
                (numerator[stable] + sign_num * 2 * q) / (std_old[stable] + sign_std * q)
                for sign_num in (-1, 1)
                for sign_std in (-1, 1)
            ]
            tpi_bad = (new[key][stable] < np.min(corners, axis=0) - 1e-10) | (
                new[key][stable] > np.max(corners, axis=0) + 1e-10
            )
            flat = usable & ~stable
            unnormalized = (candidate - mean_new) - numerator
            flat_bad = np.abs(unnormalized[flat]) > 2 * q + 1e-10
            status = (
                "NOT_ASSESSABLE_NO_COMPLETE_INTERIOR_FOOTPRINT"
                if not usable.any()
                else "FAIL"
                if tpi_bad.any() or flat_bad.any()
                else "PASS"
            )
            limit = "frozen q numerator/std interval; unnormalized <=2q on std<=q"
        if status == "FAIL":
            failures.append(key)
        results[key] = {
            "baseline": anchor.stats(old[key]),
            "candidate": anchor.stats(new[key]),
            "difference": anchor.stats(delta),
            "outside_stitching": stat,
            "limit": limit,
            "status": status,
        }
    return {
        "status": "FAIL" if failures else "PASS",
        "failures": failures,
        "geometry": geometry,
        "metrics": results,
        "support_note": "large boxes with no complete outside-stitching footprint are unavailable",
    }


def periodicity(current_residual, candidate_residual, basis, q):
    baseline = anchor.frequencies(current_residual, basis)
    candidate = anchor.frequencies(candidate_residual, basis)
    modes, failures = {}, []
    for axis in ("x", "y"):
        old, new = baseline["axis"][axis], candidate["axis"][axis]
        if "psd" not in old or "psd" not in new:
            modes[axis] = {"status": "NOT_ASSESSABLE_NO_COMPLETE_TRANSECT"}
            continue
        modes[axis] = {}
        frequency = np.asarray(old["frequencies_cycles_pixel"])
        n = current_residual.shape[1 if axis == "x" else 0]
        for period in (128, 160, 32, 16):
            idx = int(np.argmin(np.abs(frequency - 1 / period)))
            a, b = old["psd"][idx], new["psd"][idx]
            delta = float(np.sqrt(b / n) - np.sqrt(a / n))
            if delta > q:
                failures.append(f"{axis}/{period}")
            modes[axis][str(period)] = {
                "frequency": float(frequency[idx]),
                "baseline_power": a,
                "candidate_power": b,
                "mode_amplitude_change_m": delta,
            }
    return {
        "status": "FAIL" if failures else "PASS",
        "failures": failures,
        "modes": modes,
        "baseline": baseline,
        "candidate": candidate,
    }


def seam_comparison(old, new, q):
    if old.get("SEAM_SCORE_m_per_pixel") is None or new.get("SEAM_SCORE_m_per_pixel") is None:
        return {"status": "NOT_ASSESSABLE_NO_SUPPORTED_BOUNDARY", "baseline": old, "candidate": new}
    old_derivative = old["first_derivative_jump_m_per_pixel"]
    new_derivative = new["first_derivative_jump_m_per_pixel"]
    supported_derivative = bool(old_derivative["n"] and new_derivative["n"])
    changes = {
        "seam": new["SEAM_SCORE_m_per_pixel"] - old["SEAM_SCORE_m_per_pixel"],
        "derivative": new_derivative["mean"] - old_derivative["mean"]
        if supported_derivative
        else None,
    }
    failures = []
    if changes["seam"] > 2 * q:
        failures.append("seam")
    if supported_derivative and changes["derivative"] > 4 * q:
        failures.append("derivative")
    if old_derivative["n"] != new_derivative["n"]:
        failures.append("derivative_denominator")
    for key, before in old["distance_distributions"].items():
        after = new["distance_distributions"][key]
        if before["n"] and after["n"]:
            changes[key] = after["mean"] - before["mean"]
            if changes[key] > 2 * q:
                failures.append(key)
        elif before["n"] != after["n"]:
            failures.append("denominator/" + key)
    return {
        "status": "FAIL"
        if failures
        else "PASS"
        if supported_derivative
        else "PARTIAL_DERIVATIVE_UNAVAILABLE",
        "failures": failures,
        "changes": changes,
        "baseline": old,
        "candidate": new,
        "derivative_support": "SUPPORTED"
        if supported_derivative
        else "NOT_ASSESSABLE_NO_COMPLETE_STENCIL",
    }


def mean_supported(values, key):
    values = [x[key] for x in values if x.get(key) is not None]
    return float(np.mean(values)) if values else None


def roi_metrics(name, record, data, baseline, candidate, stages, locals_new, gates, strata):
    surfaces = anchor.bands(anchor.I06 / ("roi_" + name) / "stages_float.tif")
    masks = anchor.bands(anchor.I06 / ("roi_" + name) / "stages_masks.tif")
    valid = masks["output_valid_mask"] > 0
    cv = np.isfinite(candidate) & (candidate != -9999)
    q = gates["B"]["per_ROI_quantum"][name]
    base = np.where(valid, surfaces["B_current"], np.nan)
    old = np.where(valid, baseline, np.nan)
    new = np.where(cv, candidate, np.nan)
    change = new - old
    stitching = map_stitching(record, data)
    tile_seams, interior_raw, coverage = [], [], []
    for i, (_c, d, replay) in enumerate(zip(record["local_chunks"], data, locals_new, strict=True)):
        shape = d["arrays"]["B_current"].shape
        lv = d["arrays"]["output_valid"]
        old_res = np.where(lv, d["arrays"]["C_current"] - d["arrays"]["B_current"], np.nan)
        new_res = np.where(
            replay["output_valid"], replay["C_current"] - d["arrays"]["B_current"], np.nan
        )
        interior_raw.append(
            anchor.stats((replay["P_candidate"] - d["arrays"]["P_candidate"])[d["distance"] > 32])
        )
        unique, counts = np.unique(d["coverage"], return_counts=True)
        coverage.append(dict(zip(map(str, unique), map(int, counts), strict=True)))
        for axis, size in (("x", shape[1]), ("y", shape[0])):
            coords = list(range(128, size, 128))
            comparisons = seam_comparison(
                anchor.boundary_metrics(old_res, coords, axis),
                anchor.boundary_metrics(new_res, coords, axis),
                q,
            )
            individual = [
                seam_comparison(
                    anchor.boundary_metrics(old_res, [x], axis),
                    anchor.boundary_metrics(new_res, [x], axis),
                    q,
                )
                for x in coords
            ]
            tile_seams.append({"chunk": i, "axis": axis, **comparisons, "per_boundary": individual})
    chunk_seams = []
    if len(data) > 1:
        for axis in ("x", "y"):
            coords = chunk_coordinates(record, axis)
            chunk_seams.append(
                {
                    "axis": axis,
                    **seam_comparison(
                        anchor.boundary_metrics(old - base, coords, axis),
                        anchor.boundary_metrics(new - base, coords, axis),
                        q,
                    ),
                }
            )
    correction_old, correction_new = anchor.stats(old - base), anchor.stats(new - base)
    stratum_stats, b_failures = {}, []
    for key, classes in strata.items():
        stratum_stats[key] = {}
        for value in np.unique(classes[np.isfinite(classes)]):
            support = valid & (classes == value)
            a, b = anchor.stats((old - base)[support]), anchor.stats((new - base)[support])
            failed = bool(a["n"] and (b["n"] != a["n"] or b["mean_abs"] > a["mean_abs"] + q))
            if failed:
                b_failures.append(f"{key}/{value}")
            stratum_stats[key][str(int(value))] = {
                "baseline": a,
                "candidate": b,
                "status": "FAIL" if failed else "PASS",
            }
    if correction_new["max_abs"] > correction_old["max_abs"] + q:
        b_failures.append("max_abs_correction")
    geom = geomorphology(old, new, record["target_grid"], q, stitching)
    hydro = hydrology_gate(old, new, q, stitching)
    freq = periodicity(old - base, new - base, np.asarray(geom["geometry"]["basis_m"]), q)
    interior = anchor.stats(change[valid & ~stitching])
    interior_pass = (
        interior["n"] > 0
        and interior["max_abs"] <= q
        and all(s["n"] > 0 and s["max_abs"] <= q for s in interior_raw)
    )
    water = {"status": "NOT_ASSESSABLE_NO_VALIDATED_WATER_MASK"}
    if name == "ocean_core":
        water_stat = anchor.stats(new)
        water = {
            "status": "PASS"
            if water_stat["mean_abs"] <= gates["WATER"]["ceiling_mean_abs_C_m"]
            else "FAIL",
            "C_candidate": water_stat,
            "ceiling": gates["WATER"]["ceiling_mean_abs_C_m"],
        }
    integrity = {
        "new_nonfinite": int((valid & ~np.isfinite(candidate)).sum()),
        "invalid_to_valid_leak": int((~valid & cv).sum()),
        "valid_to_invalid_loss": int((valid & ~cv).sum()),
        "CRS_difference": 0,
        "transform_difference": 0,
        "shape_difference": int(candidate.shape != baseline.shape),
    }
    integrity["status"] = "PASS" if not any(integrity.values()) else "FAIL"
    supported = [s for s in tile_seams if s["status"] != "NOT_ASSESSABLE_NO_SUPPORTED_BOUNDARY"]
    severe = any(s["status"] == "FAIL" for s in supported + chunk_seams) or any(
        b["status"] == "FAIL" for s in tile_seams for b in s["per_boundary"]
    )
    seam_old = mean_supported([s["baseline"] for s in supported], "SEAM_SCORE_m_per_pixel")
    seam_new = mean_supported([s["candidate"] for s in supported], "SEAM_SCORE_m_per_pixel")
    der_old = np.mean(
        [s["baseline"]["first_derivative_jump_m_per_pixel"]["mean"] for s in supported]
    )
    der_new = np.mean(
        [s["candidate"]["first_derivative_jump_m_per_pixel"]["mean"] for s in supported]
    )
    final_regions = {
        "tile_boundary": anchor.stats(change[valid & stitching]),
        "interior_gt32": interior,
        "external_edge": anchor.outer_metrics(change),
        "invalid_boundary": anchor.invalid_edge_metrics(change, valid),
    }
    return {
        "ROI": name,
        "grid": record["target_grid"],
        "quantum_m": q,
        "A": integrity,
        "B": {
            "status": "FAIL" if b_failures else "PASS",
            "failures": b_failures,
            "strata": stratum_stats,
        },
        "D": geom,
        "E": hydro,
        "WATER": water,
        "frequency": freq,
        "F": {
            "status": "FAIL" if severe or freq["status"] == "FAIL" else "PASS",
            "tile_seams": tile_seams,
            "chunk_seams": chunk_seams,
            "baseline_seam": seam_old,
            "candidate_seam": seam_new,
            "baseline_derivative": float(der_old),
            "candidate_derivative": float(der_new),
        },
        "interior": {
            "status": "PASS" if interior_pass else "FAIL",
            "P_candidate": interior_raw,
            "C_candidate": interior,
        },
        "correction": {
            "baseline_C_minus_B": correction_old,
            "candidate_C_minus_B": correction_new,
            "A_effective_candidate": anchor.stats(
                np.where(cv, stages["U"] - surfaces["B_current"], np.nan)
            ),
            "candidate_minus_baseline": anchor.stats(change),
            "regions": final_regions,
        },
        "local_regions": [
            {
                "chunk": i,
                "coverage_counts": coverage[i],
                "overlap_change": anchor.stats(
                    (n["C_current"] - d["arrays"]["C_current"])[
                        d["arrays"]["output_valid"] & (d["coverage"] > 1)
                    ]
                ),
                "single_coverage_change": anchor.stats(
                    (n["C_current"] - d["arrays"]["C_current"])[
                        d["arrays"]["output_valid"] & (d["coverage"] == 1)
                    ]
                ),
                "threshold_rejected_baseline": int(d["arrays"]["rejected"].sum()),
                "threshold_rejected_candidate": int(n["rejected"].sum()),
            }
            for i, (d, n) in enumerate(zip(data, locals_new, strict=True))
        ],
        "repair_count_candidate": stages.get("repair_count", 0),
    }


def preservation_files():
    paths = {ROOT / p for p in anchor.git("ls-files").splitlines()}
    for folder in (ROOT / "outputs/diagnostics").iterdir():
        if folder.is_dir() and folder.name.startswith(("S01-", "S02-I01", "S02-I02", "S02-I03")):
            paths.update(p for p in folder.rglob("*") if p.is_file())
    paths.add(ROOT / "models/deepdem_model.ckpt")
    capture = anchor.read(anchor.I06 / "replay_manifest.json")
    for value in capture["inputs"].values():
        for item in value.get("files", []):
            paths.add(Path(item["path"]))
    return [anchor.identity(p) for p in sorted(paths)]


def authenticate(record):
    for chunk in record["local_chunks"]:
        for item in (chunk["stage_file"], chunk["output_file"]):
            if anchor.sha(item["path"]) != item["sha256"]:
                raise ValueError("changed chunk capture")
    for forward in record["raw_forward_records"]:
        for item in (forward["file"], forward["raw_output_file"]):
            if anchor.sha(item["path"]) != item["sha256"]:
                raise ValueError("changed raw/tensor capture")
    output = record["final"]["output_file"]
    if anchor.sha(output["path"]) != output["sha256"]:
        raise ValueError("changed final capture")


def load_chunks(record, folder):
    data = []
    for i, chunk in enumerate(record["local_chunks"]):
        with np.load(folder / f"chunk_{i:05d}/local_stages.npz", allow_pickle=False) as archive:
            arrays = {k: archive[k] for k in archive.files}
        tiles = []
        forwards = [f for f in record["raw_forward_records"] if f["chunk_index"] == i]
        for f, planned in zip(forwards, chunk["tile_plan"]["windows"], strict=True):
            window = TileWindow(**planned)
            actual = f["input_metadata"]["tile_input_window"]
            if any(actual[k] != planned[k] for k in actual):
                raise ValueError("captured/planned geometry differs")
            with np.load(f["raw_output_file"]["path"], allow_pickle=False) as archive:
                raw = archive["P_raw"][0, 0].astype(np.float64)
            tiles.append((window, raw))
        distance, coverage = distance_grid(arrays["B_current"].shape, tiles)
        data.append({"arrays": arrays, "tiles": tiles, "distance": distance, "coverage": coverage})
    return data


def reproduce(name, record, data, out, variant):
    target = out / variant / name
    target.mkdir(parents=True, exist_ok=False)
    locals_new, paths, timings, repeated = [], [], [], []
    for i, (chunk, d) in enumerate(zip(record["local_chunks"], data, strict=True)):
        repeats = []
        for _ in range(3):
            start = time.perf_counter()
            p, weights = remerge(d["tiles"], d["arrays"]["B_current"].shape, variant)
            timings.append({"chunk": i, "seconds": time.perf_counter() - start})
            repeats.append(p)
        exact = all(np.array_equal(repeats[0], r) for r in repeats[1:])
        local = local_downstream(p, d["arrays"], chunk)
        second = local_downstream(repeats[0], d["arrays"], chunk)
        exact &= all(np.array_equal(local[k], second[k], equal_nan=True) for k in local)
        repeated.append(bool(exact))
        if variant == "baseline":
            for k in local:
                if not np.array_equal(local[k], d["arrays"][k], equal_nan=True):
                    raise ValueError(f"BASELINE_REMERGE_EXACT=false: {name}/{i}/{k}")
        path = target / f"chunk_{i:05d}.tif"
        write_raster(path, local["C_current"], chunk["grid"])
        paths.append(path)
        locals_new.append(local)
        anchor.write(
            target / f"chunk_{i:05d}_merge.json",
            {
                "sum_weights": anchor.stats(weights),
                "repeat_exact": bool(exact),
                "merged_logical_sha256": __import__("hashlib").sha256(p.tobytes()).hexdigest(),
            },
        )
    if len(paths) == 1:
        final = locals_new[0]["C_current"].copy()
        stages = {"U": locals_new[0]["U"].copy()}
        second, second_stages = final.copy(), {"U": stages["U"].copy()}
    else:
        final, stages = mosaic(paths, record, anchor.I06 / ("roi_" + name))
        second, second_stages = mosaic(paths, record, anchor.I06 / ("roi_" + name))
    repeat_exact = (
        all(repeated)
        and np.array_equal(final, second)
        and np.array_equal(stages["U"], second_stages["U"], equal_nan=True)
    )
    if variant == "baseline":
        with rasterio.open(record["final"]["output_file"]["path"]) as src:
            if not np.array_equal(src.read(1).astype(np.float64), final):
                raise ValueError(f"BASELINE_FINAL_EXACT=false: {name}")
        frozen = anchor.bands(anchor.I06 / ("roi_" + name) / "stages_float.tif")
        valid = final != -9999
        # Diagnostic TIFFs intentionally serialize float64 local U as float32.
        # The full-precision NPZ comparison above remains exact, without tolerance.
        if not np.array_equal(stages["U"][valid].astype(np.float32), frozen["U"][valid]):
            raise ValueError(f"BASELINE_U_EXACT=false: {name}")
    write_raster(target / "C_candidate.tif", final, record["target_grid"])
    return final, stages, locals_new, timings, repeat_exact


def select_variant(scorecard):
    summaries = {}
    for variant, rows in scorecard.items():
        old = np.mean([r["F"]["baseline_seam"] for r in rows])
        new = np.mean([r["F"]["candidate_seam"] for r in rows])
        der_old = np.mean([r["F"]["baseline_derivative"] for r in rows])
        der_new = np.mean([r["F"]["candidate_derivative"] for r in rows])
        failures = [
            f"{r['ROI']}/{g}"
            for r in rows
            for g in ("A", "B", "D", "E", "F", "interior", "WATER")
            if r[g]["status"] == "FAIL"
        ]
        if not new < old:
            failures.append("macro_seam_not_reduced")
        if der_new > der_old + 1e-12:
            failures.append("macro_derivative_increased")
        summaries[variant] = {
            "status": "PASS" if not failures else "REJECT",
            "failures": failures,
            "baseline_macro_seam": float(old),
            "candidate_macro_seam": float(new),
            "relative_seam_reduction": float((old - new) / old) if old else None,
            "baseline_macro_derivative": float(der_old),
            "candidate_macro_derivative": float(der_new),
        }
    selected = next((v for v in VARIANTS if summaries[v]["status"] == "PASS"), None)
    return {
        "state": "SELECTED_VARIANT" if selected else "NO_VARIANT_PASSES",
        "SELECTED_VARIANT": selected,
        "variants": summaries,
        "selection": "automatic frozen gates, no composite score",
    }


def reconstructed_input(record, chunk_index):
    chunk = record["local_chunks"][chunk_index]
    shape = (7, chunk["grid"]["height"], chunk["grid"]["width"])
    values = np.full(shape, np.nan, dtype=np.float32)
    covered = np.zeros(shape[1:], dtype=bool)
    forwards = [f for f in record["raw_forward_records"] if f["chunk_index"] == chunk_index]
    for f in forwards:
        tensor, _ = load_captured_tensor(Path(f["file"]["path"]), f["tensor_logical_sha256"])
        w = f["input_metadata"]["tile_input_window"]
        region = np.s_[
            w["input_row_start"] : w["input_row_end"], w["input_col_start"] : w["input_col_end"]
        ]
        overlap = covered[region]
        if overlap.any() and not np.array_equal(
            values[:, region[0], region[1]][:, overlap], tensor[0][:, overlap]
        ):
            raise ValueError("captured overlapping inputs disagree")
        values[:, region[0], region[1]] = tensor[0]
        covered[region] = True
    if not covered.all() or not np.isfinite(values).all():
        raise ValueError("incomplete frozen input stack")
    first = forwards[0]
    return ModelInput(
        schema_version=first["schema_version"],
        model_id=first["model_id"],
        model_version=first["model_version"],
        target_grid=anchor.grid_obj(chunk["grid"]),
        channel_order=tuple(first["channel_order"]),
        values=values.tolist(),
        metadata={
            k: v
            for k, v in first["input_metadata"].items()
            if k not in ("tile_index", "tile_input_window")
        },
    ), forwards


class AuthenticatedForwards:
    """Actual production model; authenticate delivered tensors and new raw outputs."""

    def __init__(self, runner, forwards):
        self.runner = runner
        self.forwards = forwards
        self.records = []

    def predict(self, model_input):
        f = self.forwards[len(self.records)]
        delivered = []

        def before_forward(_model, args):
            delivered.append(tensor_hash(args[0].detach().cpu().numpy()))

        handle = self.runner._load_model().model.register_forward_pre_hook(before_forward)
        start = time.perf_counter()
        try:
            output = self.runner.predict(model_input)
        finally:
            handle.remove()
        with np.load(f["raw_output_file"]["path"], allow_pickle=False) as archive:
            expected = archive["P_raw"][0, 0].astype(np.float64)
        exact = np.array_equal(np.asarray(output.values), expected)
        same_input = delivered == [f["tensor_logical_sha256"]]
        if not exact or not same_input or output.metadata["checkpoint_sha256"] != anchor.CHECKPOINT:
            raise ValueError("real forward changed a scientific invariant")
        self.records.append(
            {
                "forward": f["forward_index"],
                "input_exact": same_input,
                "P_raw_exact": bool(exact),
                "seconds": time.perf_counter() - start,
            }
        )
        return output


def productive_pass(name, record, data, runner, destination, strategy):
    destination.mkdir(parents=True, exist_ok=False)
    locals_new, paths, forward_checks, merge_times = [], [], [], []
    start = time.perf_counter()
    for i, (chunk, d) in enumerate(zip(record["local_chunks"], data, strict=True)):
        model_input, forwards = reconstructed_input(record, i)
        model = AuthenticatedForwards(runner, forwards)
        config = TilePlannerConfig(**{**chunk["tile_plan"]["config"], "merge_strategy": strategy})
        tiled = TiledSuperResolutionRunner(model, TilePlanner(config))
        t0 = time.perf_counter()
        result = tiled.predict(model_input)
        inference_seconds = time.perf_counter() - t0
        if len(model.records) != len(forwards):
            raise ValueError("number of forwards changed")
        p = np.asarray(result.output.values)
        if strategy == TileMergeStrategy.FEATHER:
            if not np.array_equal(p, d["arrays"]["P_candidate"]):
                raise ValueError("production linear comparator changed")
        else:
            offline, _ = remerge(d["tiles"], p.shape, "cosine_halo")
            delta = float(np.max(np.abs(p - offline)))
            if delta > 1e-12:
                raise ValueError("productive cosine differs from selected offline formula")
        local = local_downstream(p, d["arrays"], chunk)
        locals_new.append(local)
        path = destination / f"chunk_{i:05d}.tif"
        cog = CogExporter().export(
            ModelOutput(
                model_id=result.output.model_id,
                model_version=result.output.model_version,
                target_grid=result.output.target_grid,
                values=local["C_current"],
                metadata={
                    "output_semantics": "absolute_dem_meters",
                    "merge_strategy": strategy.value,
                },
            ),
            filename=path.name,
        )
        with path.open("xb") as stream:
            stream.write(cog.content)
        paths.append(path)
        forward_checks.extend(model.records)
        # Compare implementations with identical frozen predictions, three timed
        # repetitions per chunk; isolate merge from forward/model and I/O costs.
        costs = []
        for _ in range(3):
            merged = [[0.0] * p.shape[1] for _ in range(p.shape[0])]
            weights = [[0.0] * p.shape[1] for _ in range(p.shape[0])]
            t0 = time.perf_counter()
            for w, raw in d["tiles"]:
                _merge_tile_output(merged, weights, raw.tolist(), w, strategy)
            measured = np.asarray(_finalize_merge(merged, weights))
            costs.append(time.perf_counter() - t0)
            if not np.array_equal(measured, p):
                raise ValueError("productive merge non-deterministic")
        merge_times.append(
            {"chunk": i, "seconds": costs, "tiled_inference_seconds": inference_seconds}
        )
    if len(paths) == 1:
        final = locals_new[0]["C_current"]
        stages = {"U": locals_new[0]["U"]}
    else:
        final, stages = mosaic(paths, record, anchor.I06 / ("roi_" + name))
    cog = CogExporter().export(
        ModelOutput(
            model_id="deepdem-fabdem-s2-v0",
            model_version="0.1.0-experimental",
            target_grid=anchor.grid_obj(record["target_grid"]),
            values=final,
            metadata={"output_semantics": "absolute_dem_meters", "merge_strategy": strategy.value},
        ),
        filename="C_candidate.tif",
    )
    with (destination / "C_candidate.tif").open("xb") as stream:
        stream.write(cog.content)
    with rasterio.open(destination / "C_candidate.tif") as dst:
        if not np.array_equal(final, dst.read(1).astype(np.float64)):
            raise ValueError("COG export changed product")
        g = record["target_grid"]
        if (
            str(dst.crs) != g["crs"]
            or tuple(dst.transform)[:6] != tuple(g["transform"])
            or dst.shape != (g["height"], g["width"])
        ):
            raise ValueError("productive grid changed")
    cost = {
        "ROI": name,
        "seconds": time.perf_counter() - start,
        "forwards": len(forward_checks),
        "forward_checks": forward_checks,
        "merges": merge_times,
        "tiles": len(forward_checks),
        "chunks": len(data),
        "pixels": final.size,
    }
    cost["seconds_per_megapixel"] = cost["seconds"] / (final.size / 1e6)
    return final, stages, locals_new, cost


def production_replay(out):
    decision = anchor.read(out / "selected_variant.json")
    if decision["SELECTED_VARIANT"] != "cosine_halo":
        raise ValueError("no selected cosine variant; production replay prohibited")
    if TilePlannerConfig().merge_strategy is not TileMergeStrategy.COSINE_FEATHER:
        raise ValueError("production default does not use selected strategy")
    destination = out / "production"
    if destination.exists():
        raise FileExistsError("production outputs exist; refusing overwrite")
    destination.mkdir(exist_ok=False)
    before = anchor.read(out / "manifest_before.json")
    refs = anchor.refs()
    allowed = ROOT / "src/dtm_sr/application/processing/tiling.py"
    updated_default_test = ROOT / "tests/unit/test_tiled_inference.py"
    updated_metadata_test = ROOT / "tests/unit/test_sr_controlled_replay_diagnostics.py"
    changed = [
        p["path"]
        for p in before["protected_files"]
        if anchor.sha(p["path"]) != p["sha256"]
        and Path(p["path"]) not in (allowed, updated_default_test, updated_metadata_test)
    ]
    if (
        changed
        or refs != before["git"]
        or anchor.sha(ROOT / "models/deepdem_model.ckpt") != anchor.CHECKPOINT
    ):
        raise ValueError("protected scientific contract changed")
    # An existing default-contract assertion must change with the default enum.
    # All numerical S01/S02 reports, captures, inputs and source modules are fixed.
    anchor.write(
        destination / "manifest_before.json",
        {
            "started_utc": anchor.now(),
            "git": refs,
            "checkpoint": anchor.identity(ROOT / "models/deepdem_model.ckpt"),
            "pipeline_baseline": anchor.EXPECTED,
            "production_files": [anchor.identity(allowed)],
            "script": anchor.identity(__file__),
            "phase1_script": anchor.identity(out / "phase1_script_snapshot.py"),
            "mode": "real CPU forwards; productive tiling/composition/chunk repair/mask/COG",
            "preprocessing": "authenticated captured tensor reconstruction; no new STAC/alignment",
            "repetitions_each": 3,
            "holdout_consumed": False,
        },
    )
    anchor.torch.set_num_threads(1)
    anchor.torch.set_num_interop_threads(1)
    anchor.torch.manual_seed(42)
    runner = anchor.PyTorchModelRunner(
        config=anchor.PyTorchModelRunnerConfig(
            checkpoint_path=ROOT / "models/deepdem_model.ckpt",
            device="cpu",
            architecture="deepdem-smp-unet-resnet34",
        )
    )
    runner._load_model()
    gates = anchor.read(out / "frozen_gates.json")
    selections = anchor.read(BASE / "roi_manifest.json")["ROIs"]
    scorecard, determinism, compute = [], [], []
    for selection in selections:
        name = selection["name"]
        print("productive paired repeats: " + name, flush=True)
        record = anchor.read(anchor.I06 / ("roi_" + name) / "stage_stats.json")
        authenticate(record)
        data = load_chunks(record, anchor.I06 / ("roi_" + name))
        saved = {"baseline": [], "candidate": []}
        costs = {"baseline": [], "candidate": []}
        for repetition in range(3):
            for label, strategy in (
                ("baseline", TileMergeStrategy.FEATHER),
                ("candidate", TilePlannerConfig().merge_strategy),
            ):
                final, stages, locals_new, cost = productive_pass(
                    name,
                    record,
                    data,
                    runner,
                    destination / name / f"{label}_{repetition + 1}",
                    strategy,
                )
                costs[label].append(cost)
                saved[label].append(final)
                if label == "candidate":
                    last_stages, last_locals = stages, locals_new
        exact = all(np.array_equal(saved[label][0], x) for label in saved for x in saved[label][1:])
        with rasterio.open(out / "baseline" / name / "C_candidate.tif") as dst:
            baseline_exact = np.array_equal(saved["baseline"][0], dst.read(1))
        with rasterio.open(out / "cosine_halo" / name / "C_candidate.tif") as dst:
            offline_exact = np.array_equal(saved["candidate"][0], dst.read(1))
        if not exact or not baseline_exact or not offline_exact:
            raise ValueError("productive validation differs from frozen offline product")
        baseline_manifest = anchor.read(BASE / "manifest_before.json")
        source = anchor.I06 / ("roi_" + name) / "native_source_window.tif"
        if not source.exists():
            source = Path(baseline_manifest["input_paths"]["source_dem"]["path"])
        with (
            rasterio.open(source) as src,
            rasterio.open(record["final"]["output_file"]["path"]) as dst,
        ):
            attrs = SourceTerrain(src, dst, 0.01, (90, 300)).read(
                Window(0, 0, dst.width, dst.height)
            )
        limits = anchor.read(BASE / "terrain_thresholds.json")
        strata = classify_terrain(
            attrs,
            tuple(limits["curvature"]["threshold_values"]),
            tuple(limits["roughness"]["threshold_values"]),
            0.01,
        )
        strata["elevation"] = np.digitize(attrs["elevation"], [0, 50, 200, 500, 1000]).astype(float)
        strata["elevation"][~np.isfinite(attrs["elevation"])] = np.nan
        metrics = roi_metrics(
            name,
            record,
            data,
            saved["baseline"][0],
            saved["candidate"][0],
            last_stages,
            last_locals,
            gates,
            strata,
        )
        metrics["A"]["deterministic_repeat_exact"] = bool(exact)
        scorecard.append(metrics)
        anchor.write(destination / (name + ".json"), metrics)
        determinism.append(
            {
                "ROI": name,
                "three_repeats_exact": bool(exact),
                "baseline_frozen_exact": bool(baseline_exact),
                "candidate_offline_exact": bool(offline_exact),
            }
        )
        a = float(np.median([c["seconds"] for c in costs["baseline"]]))
        b = float(np.median([c["seconds"] for c in costs["candidate"]]))
        # Timed pass includes the three diagnostic merge controls; report forward
        # and productive inference separately, without implying SaaS latency.
        inference = {
            label: float(
                np.median(
                    [sum(m["tiled_inference_seconds"] for m in c["merges"]) for c in costs[label]]
                )
            )
            for label in costs
        }
        compute.append(
            {
                "ROI": name,
                "paired_passes": costs,
                "baseline_median_seconds": a,
                "candidate_median_seconds": b,
                "ratio": b / a,
                "inference_medians": inference,
                "inference_ratio": inference["candidate"] / inference["baseline"],
            }
        )
    evaluated = select_variant(dict.fromkeys(VARIANTS, scorecard))["variants"]["cosine_halo"]
    anchor.write(
        out / "production_candidate_scorecard.json",
        {
            "ROIs": scorecard,
            "decision": evaluated,
            "new_forwards": sum(
                c["forwards"] for r in compute for rows in r["paired_passes"].values() for c in rows
            ),
            "scope": "new forwards on frozen stacks; productive tiling/downstream/COG",
        },
    )
    anchor.write(out / "production_determinism.json", {"ROIs": determinism, "exact": True})
    anchor.write(
        out / "production_compute.json",
        {
            "ROIs": compute,
            "memory": anchor.memory(),
            "scope": "CPU replay, same model preloaded; network/preprocessing excluded",
        },
    )
    anchor.write(
        out / "production_acceptance.json",
        {
            "SELECTED_VARIANT": "cosine_halo",
            "PRODUCTION_CHANGE": True,
            "status": "ACCEPTED_TECHNICAL_ONLY" if evaluated["status"] == "PASS" else "REJECT",
            "decision": evaluated,
            "CLAIM_SCOPE": "TECHNICAL_IMPROVEMENT_ONLY",
        },
    )
    anchor.write(
        destination / "manifest_after.json",
        {
            "finished_utc": anchor.now(),
            "git": anchor.refs(),
            "checkpoint": anchor.identity(ROOT / "models/deepdem_model.ckpt"),
            "production_files": [anchor.identity(allowed)],
            "outputs": [anchor.identity(p) for p in sorted(destination.rglob("*")) if p.is_file()],
        },
    )
    if evaluated["status"] != "PASS":
        raise ValueError("productive candidate failed: revert production adoption")
    print("production candidate PASS; 3 paired repetitions", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--production-replay", action="store_true")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if args.production_replay:
        if not out.is_relative_to(ROOT / "outputs/diagnostics"):
            parser.error("production outputs must be under workspace diagnostics")
        return production_replay(out)
    if out.exists():
        parser.error("output-dir exists; refusing overwrite")
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("output-dir must be under outputs/diagnostics")
    refs = anchor.refs()
    if (
        refs["HEAD"] != EXPECTED_HEAD
        or refs["branch"] != "feature/hydrology-sr-v1.1"
        or refs["main"] != anchor.PROTECTED
        or refs["v1.0.0^{}"] != anchor.PROTECTED
    ):
        parser.error("initial git gate failed")
    if anchor.sha(ROOT / "models/deepdem_model.ckpt") != anchor.CHECKPOINT:
        parser.error("checkpoint gate failed")
    if anchor.git("diff", anchor.EXPECTED, "--", "src", "models"):
        parser.error("production differs from scientific baseline")
    baseline_manifest = anchor.read(BASE / "manifest_before.json")
    if baseline_manifest["git"]["HEAD"] != anchor.EXPECTED:
        parser.error("scientific baseline identity differs")
    selections = anchor.read(BASE / "roi_manifest.json")
    if isinstance(selections, dict):
        selections = selections["ROIs"]
    names = [s["name"] for s in selections]
    if len(names) != 9 or "multichunk_control" not in names:
        parser.error("frozen nine ROI corpus required")
    records = {
        name: anchor.read(anchor.I06 / ("roi_" + name) / "stage_stats.json") for name in names
    }
    out.mkdir(parents=True, exist_ok=False)
    protected = preservation_files()
    prior = anchor.read(BASE / "preservation_before.json")
    frozen_capture_hashes = {
        p["path"]: p["sha256"] for p in prior if Path(p["path"]).is_relative_to(anchor.I06)
    }
    current_hashes = {p["path"]: p["sha256"] for p in protected}
    if any(current_hashes.get(path) != digest for path, digest in frozen_capture_hashes.items()):
        raise ValueError("I06 capture differs from frozen S02-I01 preservation hashes")
    before = {
        "started_utc": anchor.now(),
        "git": refs,
        "origin": anchor.git("remote", "-v"),
        "pipeline_baseline": anchor.EXPECTED,
        "baseline": "SR_BASELINE_S02_V1",
        "checkpoint": anchor.identity(ROOT / "models/deepdem_model.ckpt"),
        "software": {
            "Python": platform.python_version(),
            "NumPy": np.__version__,
            "Rasterio": rasterio.__version__,
        },
        "threads": {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "GDAL_NUM_THREADS": "1"},
        "protected_files": protected,
        "configuration": baseline_manifest["config"],
        "new_forwards": 0,
        "holdout_consumed": False,
        "script": anchor.identity(__file__),
    }
    anchor.write(out / "manifest_before.json", before)
    anchor.write(out / "current_stitching_contract.json", contract(records))
    anchor.write(out / "variant_definitions.json", definitions())
    gates = anchor.read(BASE / "acceptance_gates.json")
    anchor.write(out / "frozen_gates.json", gates)
    baselines, exact_rows = {}, []
    timings, determinism = {"baseline": []}, {"baseline": []}
    # Hard barrier: authenticate/reproduce entire corpus before ANY variant runs.
    for name, record in records.items():
        print("baseline exact replay: " + name, flush=True)
        authenticate(record)
        data = load_chunks(record, anchor.I06 / ("roi_" + name))
        final, _, _, cost, repeat = reproduce(name, record, data, out, "baseline")
        baselines[name] = final
        exact_rows.append(
            {"ROI": name, "P_candidate_exact": True, "downstream_exact": True, "final_exact": True}
        )
        timings["baseline"].append({"ROI": name, "merge_repetitions": cost})
        determinism["baseline"].append({"ROI": name, "exact": repeat})
    anchor.write(
        out / "baseline_remerge_exact.json", {"BASELINE_REMERGE_EXACT": True, "ROIs": exact_rows}
    )
    scorecard = {}
    for variant in VARIANTS:
        scorecard[variant], timings[variant], determinism[variant] = [], [], []
        for name, record in records.items():
            print(variant + ": " + name, flush=True)
            data = load_chunks(record, anchor.I06 / ("roi_" + name))
            start = time.perf_counter()
            final, stages, locals_new, cost, repeat = reproduce(name, record, data, out, variant)
            source = anchor.I06 / ("roi_" + name) / "native_source_window.tif"
            if not source.exists():
                source = Path(baseline_manifest["input_paths"]["source_dem"]["path"])
            with (
                rasterio.open(source) as src,
                rasterio.open(record["final"]["output_file"]["path"]) as dst,
            ):
                attrs = SourceTerrain(src, dst, 0.01, (90, 300)).read(
                    Window(0, 0, dst.width, dst.height)
                )
            limits = anchor.read(BASE / "terrain_thresholds.json")
            strata = classify_terrain(
                attrs,
                tuple(limits["curvature"]["threshold_values"]),
                tuple(limits["roughness"]["threshold_values"]),
                0.01,
            )
            strata["elevation"] = np.digitize(attrs["elevation"], [0, 50, 200, 500, 1000]).astype(
                float
            )
            strata["elevation"][~np.isfinite(attrs["elevation"])] = np.nan
            result = roi_metrics(
                name, record, data, baselines[name], final, stages, locals_new, gates, strata
            )
            if not repeat:
                result["A"]["status"] = "FAIL"
            result["A"]["deterministic_repeat_exact"] = repeat
            anchor.write(out / variant / (name + ".json"), result)
            scorecard[variant].append(result)
            timings[variant].append(
                {
                    "ROI": name,
                    "merge_repetitions": cost,
                    "diagnostic_seconds": time.perf_counter() - start,
                    "pixels": final.size,
                    "tiles": len(record["raw_forward_records"]),
                    "chunks": len(data),
                    "forwards": 0,
                }
            )
            determinism[variant].append({"ROI": name, "exact": repeat})
    decision = select_variant(scorecard)
    anchor.write(
        out / "offline_remerge_scorecard.json",
        {"BASELINE_REMERGE_EXACT": True, "variants": scorecard, "decision": decision},
    )
    anchor.write(out / "selected_variant.json", decision)
    anchor.write(out / "determinism.json", determinism)
    ratios = {}
    for variant in VARIANTS:
        a = sum(
            np.median([t["seconds"] for t in r["merge_repetitions"] if t["chunk"] == c])
            for r in timings["baseline"]
            for c in {t["chunk"] for t in r["merge_repetitions"]}
        )
        b = sum(
            np.median([t["seconds"] for t in r["merge_repetitions"] if t["chunk"] == c])
            for r in timings[variant]
            for c in {t["chunk"] for t in r["merge_repetitions"]}
        )
        ratios[variant] = {
            "median_chunk_sum_seconds": float(b),
            "baseline_seconds": float(a),
            "ratio": float(b / a),
            "over_10_percent": bool(b > 1.1 * a),
        }
    anchor.write(
        out / "compute.json",
        {
            "scope": "offline merge; NumPy candidate vs Python baseline; no E2E latency claim",
            "timings": timings,
            "ratios": ratios,
            "memory": anchor.memory(),
            "new_forwards": 0,
        },
    )
    changed = [p["path"] for p in protected if anchor.sha(p["path"]) != p["sha256"]]
    after = {
        "finished_utc": anchor.now(),
        "git": anchor.refs(),
        "protected_changed": changed,
        "checkpoint": anchor.identity(ROOT / "models/deepdem_model.ckpt"),
        "preservation_pass": not changed and anchor.refs() == refs,
        "outputs": [anchor.identity(p) for p in sorted(out.rglob("*")) if p.is_file()],
    }
    anchor.write(out / "manifest_after.json", after)
    anchor.write(
        out / "acceptance.json",
        {
            "BASELINE_REMERGE_EXACT": True,
            "VARIANTS_TESTED": list(VARIANTS),
            "SELECTED_VARIANT": decision["SELECTED_VARIANT"],
            "PRODUCTION_CHANGE": False,
            "phase2_phase3": "REQUIRED_IF_SELECTED"
            if decision["SELECTED_VARIANT"]
            else "NOT_TRIGGERED_NO_VARIANT_PASSES",
            "preservation_pass": after["preservation_pass"],
            "CLAIM_SCOPE": "TECHNICAL_IMPROVEMENT_ONLY",
        },
    )
    if not after["preservation_pass"]:
        raise ValueError("protected artifacts changed")
    print(json.dumps(decision, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
