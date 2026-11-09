"""Design-only Gate F decomposition and synthetic merge controls."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

# Keep --verify from creating bytecode caches during imports.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

import numpy as np
import rasterio

import design_sr_tile_context_remediation as r0
from dtm_sr.application.processing.tiling import (
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
    _axis_merge_weights,
    _finalize_merge,
    _merge_tile_output,
)

HEAD = "52a63cc2ad51266a1054a08b4cbaa64b110a1282"
R1_SHA = "f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa"
R0_SHA = "147beef8ae8ce47b6757818da393c765db0f6cddbb3d9ae55e21526e687df3eb"
M2_SHA = "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
I16A_SEAL_SHA = "7cff99940c7257eb6f6e4f4c00bf30ae0a7de85910df334dd8c124ab195b4ecb"
DIAG_SEAL_SHA = "6913f3267ada97ace01ff487e3845248a7bdb3f9df326c38c89dd7dac5a10137"
R1 = r0.DIAGNOSTICS / "S02-I16A-R1-tile-context-remediation-evaluation/run02"
OUT = r0.DIAGNOSTICS / "S02-I16A-R2-R0-merge-gridlock-remediation-design/run01"
REPORT = r0.ROOT / "docs/V1_1_S02_MERGE_GRIDLOCK_REMEDIATION_DESIGN.md"
STORAGE = Path("D:/teste_fathom_SR")
CONTRACT = OUT / "merge_gridlock_remediation_contract.json"
DIGEST_KEY = "MERGE_GRIDLOCK_REMEDIATION_CONTRACT_SHA256"
NEXT = "S02_I16A_R2_R1_MERGE_GRIDLOCK_REMEDIATION_EVALUATION"
CORRECTION = "S02_I16A_MERGE_IMPLEMENTATION_CORRECTION_DESIGN"
PHASES = ((0, 0), (64, 0), (0, 64), (64, 64))
ORACLE_ROIS = ("flat_land", "steep_rough")
PERIODS = (16, 32, 128, 160)
Q = 0.01
TOL = 1e-12
GEOMETRY = {"support": 160, "core": 128, "stride": 128, "margin": 16}
HISTORY = {
    "C0_CURRENT": (757, 757, 148, 148),
    "A1_CORE96": (741, 741, 147, 147),
    "A2_CORE64": (724, 724, 137, 137),
    "B1_SUPPORT192": (756, 756, 143, 143),
    "B2_SUPPORT256": (771, 771, 136, 136),
}
C0 = next(iter(HISTORY))
ISOLATION = {**r0.ISOLATION, "PEC_REFERENCE_READS": 0, "DOWNLOADS": 0}
require, read, sha = r0.require, r0.read, r0.sha
SELECTION = [
    "periodicity_failure_endpoint_count",
    "equal_ROI_macro_boundary_seam_metric",
    "equal_ROI_macro_total_Gate_F_seam_metric",
    "total_new_pits_plus_downloss",
    "interior_new_pits_plus_downloss",
    "relative_network_inference_cost",
    "conceptual_departure_rank",
]


def authenticate_head():
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not r0.git("--no-optional-locks", "diff", "HEAD", "--name-only"), "TRACKED_MUTATION")


def sealed(path, digest):
    require(sha(path) == digest, f"SHA_MISMATCH: {path}")
    return read(path)


class Evidence:
    """Read only explicitly requested paths whose receipts come from pinned manifests."""

    def __init__(self, receipts):
        self.receipts = {}
        self.used = {}
        for item in receipts:
            path = Path(item["path"]).resolve()
            if path in self.receipts:
                require(self.receipts[path]["sha256"] == item["sha256"], "RECEIPT_CONFLICT")
            self.receipts[path] = item

    def check(self, path):
        path = path.resolve()
        allowed_roots = (
            R1,
            r0.I16A,
            r0.DIAG,
            STORAGE / "S02-I16A/run01",
            STORAGE / "S02-I16A-R1/run02",
            STORAGE / "S02-I16A-DIAG/run01",
        )
        require(
            any(path.is_relative_to(root.resolve()) for root in allowed_roots)
            and not any(t in path.as_posix().casefold() for t in ("s02-i15", "pec_", "reference")),
            f"EVIDENCE_OUTSIDE_DESIGN_SCOPE: {path}",
        )
        if path not in self.used:
            item = self.receipts[path]
            require(path.stat().st_size == item["bytes"], f"SIZE_MISMATCH: {path}")
            require(sha(path) == item["sha256"], f"SHA_MISMATCH: {path}")
            self.used[path] = item["sha256"]
        return path

    def json(self, path):
        return read(self.check(path))

    def raster(self, path):
        with rasterio.open(self.check(path)) as src:
            band = src.read(1, masked=True).astype(np.float64)
        return band.filled(np.nan)


def authenticate():
    authenticate_head()
    package = sealed(R1 / "result_manifest.json", R1_SHA)
    old_contract = sealed(r0.OUT / r0.CONTRACT, R0_SHA)
    require(sha(r0.CHECKPOINT) == M2_SHA, "M2_SHA")
    for path, digest in old_contract["operator_source_sha256"].items():
        require(sha(r0.ROOT / path) == digest, f"FROZEN_OPERATOR_DRIFT: {path}")
    r1 = package["decision"]
    require(
        read(R1 / "decision.json") == {**r1, "TILE_CONTEXT_REMEDIATION_RESULT_SHA256": R1_SHA},
        "R1_DECISION_DRIFT",
    )
    require(r1["R0_CONTRACT_SHA256"] == R0_SHA and r1["M2_CHECKPOINT_SHA256"] == M2_SHA, "R1_KEYS")
    expected = {
        "I16A_R1_STATUS": "PASS",
        "TILE_CONTEXT_REMEDIATION_DECISION": "NO_ACCEPTABLE_CANDIDATE",
        "H2_REMEDIATION_RESPONSE": "NOT_SUPPORTED",
    }
    require(all(r1[k] == v for k, v in expected.items()), "R1_STATUS")
    require(r1["ELIGIBLE_CANDIDATES"] == [] and r1["SELECTED_CANDIDATE"] is None, "R1_ELIGIBILITY")
    run = Evidence(package["artifacts"])
    execution = run.json(R1 / "execution_receipt.json")
    i16a_seal = sealed(r0.I16A / "final_seal.json", I16A_SEAL_SHA)
    diag_seal = sealed(r0.DIAG / "final_seal.json", DIAG_SEAL_SHA)
    evidence = Evidence(
        [
            *package["artifacts"],
            *execution["historical_artifacts"],
            *i16a_seal["files"],
            *diag_seal["files"],
        ]
    )
    i16a = evidence.json(r0.I16A / "decision.json")
    diagnosis = evidence.json(r0.DIAG / "decision.json")
    audit = evidence.json(r0.I16A / "model_audit_before.json")["M2"]
    diag_execution = evidence.json(r0.DIAG / "execution.json")
    require(audit == diag_execution["model"], "M2_METADATA_DRIFT")
    require((audit["epoch"], audit["global_step"]) == (49, 3724), "M2_POSITION")
    baseline = {
        **expected,
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN_TRACKING_HEAD": HEAD,
        "R1_RESULT_SHA256": R1_SHA,
        "R0_CONTRACT_SHA256": R0_SHA,
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "M2_EPOCH": audit["epoch"],
        "M2_GLOBAL_STEP": audit["global_step"],
        "I16A_STATUS": i16a["I16A_STATUS"],
        "I16A_DIAG_STATUS": diagnosis["I16A_DIAG_STATUS"],
        "I16A_R0_STATUS": old_contract["I16A_R0_STATUS"],
        "H2_TILE_CONTEXT_FAILURE": diagnosis["H2_TILE_CONTEXT_FAILURE"],
        "H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY": diagnosis[
            "H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY_FAILURE"
        ],
    }
    for key, expected_value in {
        "I16A_STATUS": "FAIL",
        "I16A_DIAG_STATUS": "PASS",
        "I16A_R0_STATUS": "PASS_DESIGN_ONLY",
        "H2_TILE_CONTEXT_FAILURE": "SUPPORTED",
        "H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY": "SUPPORTED",
    }.items():
        require(baseline[key] == expected_value, key)
    summaries = {name: evidence.json(R1 / name / "summary.json") for name in HISTORY}
    for name, s in summaries.items():
        require(s["GATE_F_PASS_ROI_COUNT"] == 0 and s["GATE_F_FAIL_ROI_COUNT"] == 9, name)
        require(tuple(s[k] for k in r0.HYDRO) == HISTORY[name], f"R1_HYDRO: {name}")
        require(s["HYDRO_GUARDRAIL_ALL_FOUR_PASS"] == (name != "B2_SUPPORT256"), name)
        if name != C0:
            require(
                s["MEAN_OVERLAP_P95_ABS_DIFF"] < summaries[C0]["MEAN_OVERLAP_P95_ABS_DIFF"]
                and s["FIXED_C0_MACRO_MAX_SUPPORTED"]
                > summaries[C0]["FIXED_C0_MACRO_MAX_SUPPORTED"],
                f"R1_CONTRAST: {name}",
            )
    evidence.check(R1 / "execution_receipt.json")
    return baseline, evidence, summaries, execution


def windows(shape, core=128, margin=16):
    return (
        TilePlanner(TilePlannerConfig(tile_size=core, overlap=margin))
        .plan(channel_count=7, height=shape[0], width=shape[1])
        .windows
    )


def region(tile, core=False):
    if core:
        return np.s_[
            tile.core_row_start : tile.core_row_end, tile.core_col_start : tile.core_col_end
        ]
    return np.s_[
        tile.input_row_start : tile.input_row_end, tile.input_col_start : tile.input_col_end
    ]


def pair_weights(kind):
    t = (2 * np.arange(32) + 1) / 64
    rising = t if kind == "linear" else (1 - np.cos(np.pi * t)) / 2
    return 1 - rising, rising


def pou_axis(support, core, size, kind):
    """Index the full overlap even when it is truncated by the exterior."""
    start, end = core.start, core.stop
    pos = np.arange(support.start, support.stop)
    falling, rising = pair_weights(kind)
    result = np.ones(pos.size)
    if start > 0:
        band = pos < start + 16
        result[band] = rising[pos[band] - (start - 16)]
    if end < size:
        band = pos >= end - 16
        result[band] = falling[pos[band] - (end - 16)]
    return result


def weight_fields(tiles, shape, kind):
    fields = []
    for tile in tiles:
        support, core = region(tile), region(tile, core=True)
        if kind == "current":
            axes = [
                _axis_merge_weights(s.start, s.stop, c.start, c.stop, cosine=True)
                for s, c in zip(support, core, strict=True)
            ]
        else:
            axes = [pou_axis(s, c, n, kind) for s, c, n in zip(support, core, shape, strict=True)]
        fields.append(np.outer(*axes))
    return fields


def current_merge(tiles, values, shape, *, guard=None):
    numerator = [[0.0] * shape[1] for _ in range(shape[0])]
    denominator = [[0.0] * shape[1] for _ in range(shape[0])]
    for tile, field in zip(tiles, values, strict=True):
        _merge_tile_output(
            numerator,
            denominator,
            field.tolist(),
            tile,
            TileMergeStrategy.COSINE_FEATHER,
            max_abs_residual_m=guard,
        )
    output = _finalize_merge(numerator, denominator, empty_as_zero=guard is not None)
    return np.asarray(output), np.asarray(denominator)


def core_mosaic(tiles, values, shape):
    result = np.zeros(shape)
    coverage = np.zeros(shape, dtype=np.uint8)
    for tile, field in zip(tiles, values, strict=True):
        core = region(tile, core=True)
        y, x = tile.core_row_offset, tile.core_col_offset
        result[core] = field[y : y + tile.core_height, x : x + tile.core_width]
        coverage[core] += 1
    return result, coverage


def weight_stats(field):
    return {
        "WEIGHT_SUM_MIN": float(field.min()),
        "WEIGHT_SUM_MAX": float(field.max()),
        "WEIGHT_SUM_MEAN": float(field.mean()),
        "MAX_ABS_WEIGHT_SUM_MINUS_ONE": float(np.max(np.abs(field - 1))),
    }


def synthetic_fields(shape):
    y, x = np.indices(shape)
    return {
        "K=0": np.zeros(shape),
        "K=1": np.ones(shape),
        "K=-3.25": np.full(shape, -3.25),
        "plane": 0.03125 * x - 0.0234375 * y + 0.125,
        **{
            f"{axis}/{p}": np.broadcast_to(np.cos(2 * np.pi * pos / p), shape)
            for axis, pos in (("x", x), ("y", y))
            for p in PERIODS
        },
    }


def synthetic_shape(shape):
    tiles = windows(shape)
    fields = synthetic_fields(shape)
    denominators, errors = {}, {}
    coverage = np.zeros(shape, dtype=int)
    for tile in tiles:
        coverage[region(tile)] += 1
    for kind in ("current", "linear", "exact_cosine"):
        weights = weight_fields(tiles, shape, kind)
        raw, normalized = np.zeros(shape), np.zeros(shape)
        for tile, weight in zip(tiles, weights, strict=True):
            raw[region(tile)] += weight
        for tile, weight in zip(tiles, weights, strict=True):
            normalized[region(tile)] += weight / raw[region(tile)]
        by_count = {
            str(n): {
                "pixels": int((coverage == n).sum()),
                "pre": weight_stats(raw[coverage == n]),
                "post": weight_stats(normalized[coverage == n]),
            }
            for n in np.unique(coverage)
        }
        denominators[kind] = {
            "pre": weight_stats(raw),
            "post": weight_stats(normalized),
            "by_footprint_count": by_count,
        }
        require(denominators[kind]["post"]["MAX_ABS_WEIGHT_SUM_MINUS_ONE"] <= TOL, kind)
        if kind != "current":
            require(denominators[kind]["pre"]["MAX_ABS_WEIGHT_SUM_MINUS_ONE"] <= TOL, kind)
        errors[kind] = {}
        for name, field in fields.items():
            crops = [field[region(tile)] for tile in tiles]
            if kind == "current":
                output, actual = current_merge(tiles, crops, shape)
                require(np.array_equal(actual, raw), "PRODUCTION_WEIGHT_RECONSTRUCTION")
            else:
                output = np.zeros(shape)
                for tile, crop, weight in zip(tiles, crops, weights, strict=True):
                    output[region(tile)] += crop * weight
                output /= raw
            delta = output - field
            error = float(np.max(np.abs(delta)))
            require(error <= TOL, f"SHARED_FIELD_REPRODUCTION: {kind}/{name}")
            errors[kind][name] = {"max_abs_error": error}
            if "/" in name:
                gain = float(np.vdot(field, output) / np.vdot(field, field))
                errors[kind][name].update(gain=gain, outcome="PRESERVED_WITHIN_TOLERANCE")
            elif name == "plane":
                errors[kind][name]["max_error_single_footprint"] = float(
                    np.max(np.abs(delta[coverage == 1]))
                )
                if (coverage > 1).any():
                    errors[kind][name]["max_error_overlap"] = float(
                        np.max(np.abs(delta[coverage > 1]))
                    )
    plane = fields["plane"]
    core, core_count = core_mosaic(tiles, [plane[region(t)] for t in tiles], shape)
    require(np.all(core_count == 1) and np.array_equal(core, plane), "CENTER_VALID_COVERAGE")
    return {"weights": denominators, "errors": errors, "center_valid_coverage": "PASS"}


def phase_synthetics():
    x = np.arange(640, dtype=float)
    result = {}
    for period in PERIODS:
        fixed = np.cos(2 * np.pi * x / period)
        shifted = [np.cos(2 * np.pi * (x - dx) / period) for dx, _ in PHASES]
        mean = np.mean(shifted, axis=0)
        ratio = abs(np.cos(np.pi * 64 / period))
        observed = float(np.linalg.norm(mean) / np.linalg.norm(fixed))
        intrinsic = float(np.max(np.abs(np.mean([fixed] * 4, axis=0) - fixed)))
        require(abs(observed - ratio) <= TOL and intrinsic == 0, "PHASE_CONTROL")
        result[str(period)] = {
            "analytic_grid_locked_gain": ratio,
            "measured_grid_locked_gain": observed,
            "phase_independent_max_error": intrinsic,
        }
    return result


def audit_merge():
    # Full interior pair at seam b=256. The left core stays at one over its half.
    raw_left = np.array(_axis_merge_weights(112, 272, 128, 256, cosine=True))[-32:]
    raw_right = np.array(_axis_merge_weights(240, 400, 256, 384, cosine=True))[:32]
    pre = raw_left + raw_right
    effective_left = raw_left / pre
    exact_left, _ = pair_weights("exact_cosine")
    difference = float(np.max(np.abs(effective_left - exact_left)))
    require(difference > TOL and effective_left[15] == effective_left[16] == 0.5, "COSINE_IDENTITY")
    shape = (72, 256)
    tiles = windows(shape)
    shared = np.full(shape, 1.0)
    merged, _ = current_merge(
        tiles, [shared[region(tiles[0])] + 2, shared[region(tiles[1])] - 2], shape
    )
    error = merged - shared
    profile = error[0]
    fft = np.fft.rfft(profile - profile.mean())
    # Both tiles share the same step while their pointwise disagreement is smaller.
    step = shared.copy()
    step[:, 128:] += 1
    low_disagreement, _ = current_merge(
        tiles, [step[region(tiles[0])] + 0.5, step[region(tiles[1])] - 0.5], shape
    )
    low_disagreement_jump = float(abs(low_disagreement[0, 128] - low_disagreement[0, 127]))
    require(low_disagreement_jump == 1 and profile[128] == profile[127], "RAW_MERGED_CONTRAST")
    guard_tiles = [
        np.full_like(shared[region(tiles[0])], 51),
        np.full_like(shared[region(tiles[1])], 1),
    ]
    guarded, denom = current_merge(tiles, guard_tiles, shape, guard=50)
    require(np.array_equal(guarded, (denom > 0).astype(float)), "REJECTION_RENORMALIZATION")
    return {
        "CURRENT_MERGE_AUDIT_STATUS": "PASS",
        "CURRENT_MERGE_IS_EXACT_POU": False,
        "EFFECTIVE_NORMALIZED_POU": True,
        "MERGE_IMPLEMENTATION_DEFECT": "NOT_SUPPORTED",
        "synthetic_tolerance": TOL,
        "full_overlap_left_raw": raw_left.tolist(),
        "full_overlap_right_raw": raw_right.tolist(),
        "full_overlap_left_effective": effective_left.tolist(),
        "full_overlap_exact_cosine_left": exact_left.tolist(),
        "max_abs_effective_difference_vs_exact_cosine": difference,
        "shapes_yx": {
            f"{h}x{w}": synthetic_shape((h, w))
            for h, w in ((47, 65), (72, 256), (256, 72), (384, 384), (259, 273), (129, 131))
        },
        "guarded_control": {
            "no_positive_accepted_weight_pixels": int((denom == 0).sum()),
            "zero_weight_output": 0,
            "positive_weight_output": 1,
        },
        "disagreeing_control": {
            "shape_yx": list(shape),
            "shared_K": 1,
            "d": 2,
            "raw_absolute_disagreement": 4,
            "boundary_abs_error_x127_x128": np.abs(profile[127:129]).tolist(),
            "boundary_abs_first_difference": float(abs(profile[128] - profile[127])),
            "overlap_abs_error_mean": float(np.abs(profile[112:144]).mean()),
            "interior_abs_error_mean": float(np.abs(profile[np.r_[0:96, 161:256]]).mean()),
            "overlap_max_abs_first_difference": float(np.abs(np.diff(profile[111:145])).max()),
            "error_profile": profile.tolist(),
            "demeaned_error_spectrum_frequency_cycles_px": np.fft.rfftfreq(shape[1]).tolist(),
            "demeaned_error_spectrum_amplitude_m": (2 * np.abs(fft) / shape[1]).tolist(),
            "smaller_disagreement_shared_step": {
                "raw_absolute_disagreement": 1,
                "boundary_abs_first_difference": low_disagreement_jump,
            },
        },
        "phase_synthetics": phase_synthetics(),
    }


def component(endpoints):
    if "FAIL" in endpoints:
        return "FAIL"
    if any(s in {"PASS", "PARTIAL_DERIVATIVE_UNAVAILABLE"} for s in endpoints):
        return "PASS"
    return "NOT_ASSESSABLE"


def decompose(gate, shape):
    axes = gate["axes"]
    boundary = component(
        [
            item["status"]
            for axis in axes.values()
            for item in (axis, *axis["individual_boundaries"])
        ]
    )
    modes = {}
    periodicity = gate["periodicity"]
    for i, axis in enumerate(("x", "y")):
        endpoints = periodicity["modes"][axis]
        for period in PERIODS:
            name = f"{axis}/{period}"
            row = endpoints.get(str(period))
            modes[name] = (
                {"status": "NOT_ASSESSABLE", "reason": endpoints["status"]}
                if row is None
                else {
                    **row,
                    "candidate_amplitude_m": float(np.sqrt(row["candidate_power"] / shape[1 - i])),
                    "status": "FAIL" if name in periodicity["failures"] else "PASS",
                }
            )
    periodic = component([m["status"] for m in modes.values()])
    if boundary == periodic == "FAIL":
        failure_class = "BOUNDARY_AND_PERIODICITY"
    elif boundary == "NOT_ASSESSABLE" or periodic == "NOT_ASSESSABLE":
        failure_class = "NOT_ASSESSABLE"
    elif boundary == "FAIL":
        failure_class = "BOUNDARY_ONLY"
    elif periodic == "FAIL":
        failure_class = "PERIODICITY_ONLY"
    else:
        failure_class = "NO_GATE_F_FAILURE"
    require(("FAIL" in (boundary, periodic)) == (gate["status"] == "FAIL"), "GATE_F_DRIFT")
    return {
        "BOUNDARY_GATE_STATUS": boundary,
        "PERIODICITY_GATE_STATUS": periodic,
        "GATE_F_FAILURE_CLASS": failure_class,
        "GATE_F_STATUS": gate["status"],
        "boundary_axes": axes,
        "periodicity_modes": modes,
    }


def phase_coefficients(field, axis, period, other=None):
    """Signed exact-frequency transect fits with common support and linear trend."""
    traces = field if axis == "x" else field.T
    supported = np.isfinite(traces).all(axis=1)
    if other is not None:
        supported &= np.isfinite(other if axis == "x" else other.T).all(axis=1)
    n = traces.shape[1]
    if n < period or not supported.any():
        return None
    pos = np.arange(n)
    theta = 2 * np.pi * pos / period
    design = np.column_stack((np.ones(n), (pos - pos.mean()) / n, np.cos(theta), np.sin(theta)))
    fit = np.linalg.pinv(design) @ traces[supported].T
    return fit[2] - 1j * fit[3]


def phase_summary(coefficients):
    z = coefficients.mean()
    magnitude = np.abs(coefficients).mean()
    return {
        "complete_transects": int(coefficients.size),
        "amplitude_m": float(abs(z)),
        "coherence": float(abs(z) / magnitude) if magnitude else 0.0,
        "phase_rad_at_roi_origin": float(np.angle(z)) if magnitude else None,
    }


def landmarks(tiles, shape, axis):
    i = int(axis == "x")
    supports = {region(t)[i].start for t in tiles}
    ends = {region(t)[i].stop for t in tiles}
    cores = {region(t, core=True)[i].start for t in tiles}
    n = shape[i]
    return {
        "tile_input_origins": sorted(supports),
        "core_boundaries": sorted(cores - {0}),
        "support_boundaries": sorted((supports | ends) - {0, n}),
        "fixed_C0_boundaries": list(range(128, n, 128)),
    }


def phase_control_label(base, moved, period):
    delta = float(np.angle(moved.mean() * np.conj(base.mean())))
    expected = float(np.angle(np.exp(-2j * np.pi * 64 / period)))
    before, after = phase_summary(base), phase_summary(moved)
    ratio = after["amplitude_m"] / before["amplitude_m"] if before["amplitude_m"] else None
    label = "AMBIGUOUS"
    reason = "weak or unstable phase, or mismatch with both signatures"
    if abs(expected) < np.pi / 3:
        reason = "64 px shift aliases the fixed and grid-following signatures"
    elif (
        min(before["coherence"], after["coherence"]) >= 0.5
        and min(before["amplitude_m"], after["amplitude_m"]) > Q
        and ratio is not None
        and 0.5 <= ratio <= 2
    ):
        grid_error = abs(np.angle(np.exp(1j * (delta - expected))))
        if grid_error <= np.pi / 6:
            label, reason = "LOCKED_TO_TILE_GRID", "phase follows the same-geometry grid shift"
        elif abs(delta) <= np.pi / 6:
            label, reason = "NOT_LOCKED_TO_TILE_GRID", "phase stays fixed under grid shift"
    return {
        "classification": label,
        "reason": reason,
        "same_geometry_shift_px": 64,
        "observed_shift_rad": delta,
        "expected_grid_following_shift_rad": expected,
        "shifted_to_canonical_amplitude_ratio": ratio,
        "matched_canonical": before,
        "matched_shifted": after,
    }


def gridlock(residual, raw, tiles, modes, shifted):
    result = {}
    for axis in ("x", "y"):
        marks = landmarks(tiles, residual.shape, axis)
        for period in PERIODS:
            name = f"{axis}/{period}"
            coeff = phase_coefficients(residual, axis, period)
            if coeff is None or modes[name]["status"] == "NOT_ASSESSABLE":
                result[name] = {
                    "classification": "UNSUPPORTED",
                    "reason": "frozen transect unavailable or length below one exact period",
                }
                continue
            phase = phase_summary(coeff)
            theta = phase["phase_rad_at_roi_origin"]
            details = {
                "classification": "AMBIGUOUS",
                "reason": "no matched same-geometry shift for this candidate and ROI",
            }
            if shifted is not None:
                base = phase_coefficients(residual, axis, period, shifted)
                moved = phase_coefficients(shifted, axis, period, residual)
                if base is not None and moved is not None:
                    details = phase_control_label(base, moved, period)
                else:
                    details["reason"] = "no common complete transects for the shift comparison"
            interpretation = {
                "LOCKED_TO_TILE_GRID": "GRID_LOCKED_PERIODICITY_CANDIDATE",
                "NOT_LOCKED_TO_TILE_GRID": "INTRINSIC_MODEL_PERIODICITY_CANDIDATE",
            }.get(details["classification"])
            result[name] = {
                **details,
                "interpretation": interpretation,
                "merged_fit": phase,
                "raw_core_fit": phase_summary(phase_coefficients(raw, axis, period)),
                "phase_at_landmarks_rad": {
                    key: [
                        [pos, float(np.angle(np.exp(1j * (theta + 2 * np.pi * pos / period))))]
                        for pos in positions
                    ]
                    if theta is not None
                    else []
                    for key, positions in marks.items()
                },
            }
    return result


def local_overlap(tiles, values, valid):
    """Audit sealed raw tile disagreement on all pairs and beside fixed C0 seams."""
    parts, near, far = [], [], []
    y, x = np.indices(valid.shape)
    seam_band = np.zeros(valid.shape, dtype=bool)
    for axis, pos in enumerate((y, x)):
        for boundary in range(128, valid.shape[axis], 128):
            seam_band |= (pos >= boundary - 3) & (pos < boundary + 3)
    for (a, av), (b, bv) in combinations(zip(tiles, values, strict=True), 2):
        ra, ca = region(a)
        rb, cb = region(b)
        top, bottom = max(ra.start, rb.start), min(ra.stop, rb.stop)
        left, right = max(ca.start, cb.start), min(ca.stop, cb.stop)
        if top >= bottom or left >= right:
            continue
        cell = np.s_[top:bottom, left:right]
        keep, band = valid[cell], seam_band[cell]
        diff = np.abs(
            av[top - ra.start : bottom - ra.start, left - ca.start : right - ca.start]
            - bv[top - rb.start : bottom - rb.start, left - cb.start : right - cb.start]
        )
        parts.append(diff[keep])
        near.append(diff[keep & band])
        far.append(diff[keep & ~band])

    def summarize(seq):
        field = np.concatenate(seq) if seq else np.array([])
        return {
            "pairs": int(field.size),
            "p95_m": float(np.percentile(field, 95)) if field.size else None,
        }

    return {
        "all_overlap": summarize(parts),
        "within_3px_fixed_C0": summarize(near),
        "other_overlap": summarize(far),
    }


def load_row(evidence, name, roi, record, shifted):
    c0 = name == C0
    folder = STORAGE / ("S02-I16A/run01" if c0 else f"S02-I16A-R1/run02/{name}") / roi
    residual = evidence.raster(folder / "M2_RESIDUAL.tif")
    valid = np.isfinite(residual)
    require(int(valid.sum()) == record["valid_pixels"], "RESIDUAL_MASK_COUNT")
    geometry = next(g for g in r0.GEOMETRIES if g.name == name)
    tiles = windows(valid.shape, geometry.core, geometry.margin)
    if not c0:
        saved_geometry = evidence.json(folder / "tile_geometry.json")
        require(
            saved_geometry
            == [
                {
                    "index": tile.index,
                    "support": [value for s in region(tile) for value in (s.start, s.stop)],
                    "core": [value for s in region(tile, core=True) for value in (s.start, s.stop)],
                }
                for tile in tiles
            ],
            "RAW_GEOMETRY_DRIFT",
        )
    with np.load(
        evidence.check(folder / ("M2_raw_tiles.npz" if c0 else "raw_tiles.npz"))
    ) as archive:
        require(archive.files == [f"tile_{t.index:05d}" for t in tiles], "RAW_INVENTORY")
        values = [archive[k] for k in archive.files]
    require(
        all(
            a.shape == (t.input_height, t.input_width) and np.isfinite(a).all()
            for t, a in zip(tiles, values, strict=True)
        ),
        "INVALID_RAW_TILE",
    )
    raw, coverage = core_mosaic(tiles, values, valid.shape)
    require(np.all(coverage == 1), "RAW_CORE_COVERAGE")
    overlap = local_overlap(tiles, values, valid)
    require(
        overlap["all_overlap"]["pairs"] == record["overlap"]["OVERLAP_PIXEL_PAIRS"], "OVERLAP_N"
    )
    require(
        abs(overlap["all_overlap"]["p95_m"] - record["overlap"]["OVERLAP_P95_ABS_DIFF"]) <= TOL,
        "OVERLAP_P95",
    )
    breakdown = decompose(record["gate_f"], valid.shape)
    native, raw_native = (
        record["gate_f"]["max_supported"],
        record["raw_core_mosaic"]["max_supported"],
    )
    return {
        "candidate": name,
        "ROI": roi,
        **breakdown,
        "raw_overlap": overlap,
        "fixed_C0_boundary_metric_m_per_px": record["fixed_C0_seams"]["max_supported"],
        "native_boundary_metric_m_per_px": native,
        "raw_core_native_boundary_metric_m_per_px": raw_native,
        "native_merged_minus_raw_core_m_per_px": (
            native - raw_native if native is not None and raw_native is not None else None
        ),
        "gridlock": gridlock(
            residual, np.where(valid, raw, np.nan), tiles, breakdown["periodicity_modes"], shifted
        ),
    }


def historical_phase(evidence):
    shifted = {}
    phase = {}
    for roi in ORACLE_ROIS:
        row = evidence.json(r0.DIAG / f"{roi}.json")
        base = evidence.raster(STORAGE / "S02-I16A/run01" / roi / "B0.tif")
        folder = STORAGE / "S02-I16A-DIAG/run01" / roi
        with np.load(evidence.check(folder / "phase_shift_control.npz")) as archive:
            shifted[roi] = np.where(np.isfinite(base), archive["surface"] - base, np.nan)
        phase[roi] = row["phase"]["association"]
        if roi == "flat_land":
            mono = row["monolithic"]
            a = mono["canonical_seams"]["mean_supported_seam_metric"]
            b = mono["monolithic_seams"]["mean_supported_seam_metric"]
            with np.load(evidence.check(folder / "monolithic_control.npz")) as archive:
                mono_residual = np.where(np.isfinite(base), archive["surface"] - base, np.nan)
            prior = {
                "ROI": roi,
                "canonical_seam_m_per_px": a,
                "monolithic_seam_m_per_px": b,
                "relative_reduction": (a - b) / a,
                "monolithic_exact_frequency_fits": {
                    f"{axis}/{p}": phase_summary(phase_coefficients(mono_residual, axis, p))
                    for axis in ("x", "y")
                    for p in PERIODS
                },
            }
    return shifted, phase, prior


def pearson(pairs):
    usable = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(usable)
    if n >= 3:
        a, b = np.asarray(usable).T
        if np.ptp(a) and np.ptp(b):
            return {"n": n, "r": float(np.corrcoef(a, b)[0, 1])}
    return {"n": n, "r": None}


def associations(rows):
    def compare(group):
        def x(row):
            return row["raw_overlap"]["all_overlap"]["p95_m"]

        return {
            "p95_vs_fixed_C0_boundary": pearson(
                (x(r), r["fixed_C0_boundary_metric_m_per_px"]) for r in group
            ),
            "p95_vs_frozen_mode_amplitude": {
                mode: pearson(
                    (x(r), r["periodicity_modes"][mode].get("candidate_amplitude_m")) for r in group
                )
                for mode in group[0]["periodicity_modes"]
            },
        }

    baseline = {r["ROI"]: r for r in rows if r["candidate"] == C0}
    for r in rows:
        b = baseline[r["ROI"]]
        seam, base_seam = (q["fixed_C0_boundary_metric_m_per_px"] for q in (r, b))
        r["paired_delta_vs_C0"] = {
            "raw_overlap_p95_m": (
                r["raw_overlap"]["all_overlap"]["p95_m"] - b["raw_overlap"]["all_overlap"]["p95_m"]
            ),
            "fixed_C0_boundary_m_per_px": (
                seam - base_seam if seam is not None and base_seam is not None else None
            ),
            "mode_amplitude_m": {
                mode: val["candidate_amplitude_m"]
                - b["periodicity_modes"][mode]["candidate_amplitude_m"]
                if "candidate_amplitude_m" in val
                and "candidate_amplitude_m" in b["periodicity_modes"][mode]
                else None
                for mode, val in r["periodicity_modes"].items()
            },
        }
    return {
        "by_ROI_across_geometries": {
            roi: compare([r for r in rows if r["ROI"] == roi]) for roi in r0.ROI_NAMES
        },
        "by_geometry_across_ROIs": {
            name: compare([r for r in rows if r["candidate"] == name]) for name in HISTORY
        },
    }


def diagnose(evidence, summaries):
    shifted, phase_prior, mono_prior = historical_phase(evidence)
    rows = [
        load_row(
            evidence,
            name,
            roi,
            evidence.json(R1 / name / f"{roi}.json"),
            shifted.get(roi) if name == C0 else None,
        )
        for name in HISTORY
        for roi in r0.ROI_NAMES
    ]
    macro = {}
    for name, summary in summaries.items():
        group = [r for r in rows if r["candidate"] == name]
        boundary = Counter(r["BOUNDARY_GATE_STATUS"] for r in group)
        periodic = Counter(r["PERIODICITY_GATE_STATUS"] for r in group)
        require(periodic["FAIL"] == summary["PERIODICITY_FAIL_ROIS"], "PERIODICITY_COUNT_DRIFT")
        macro[name] = {
            "BOUNDARY_FAIL_ROIS": boundary["FAIL"],
            "BOUNDARY_PASS_ROIS": boundary["PASS"],
            "BOUNDARY_NOT_ASSESSABLE_ROIS": boundary["NOT_ASSESSABLE"],
            "PERIODICITY_FAIL_ROIS": periodic["FAIL"],
            "PERIODICITY_PASS_ROIS": periodic["PASS"],
            "PERIODICITY_NOT_ASSESSABLE_ROIS": periodic["NOT_ASSESSABLE"],
            "BOTH_FAIL_ROIS": sum(
                r["GATE_F_FAILURE_CLASS"] == "BOUNDARY_AND_PERIODICITY" for r in group
            ),
            "GATE_F_FAIL_ROIS": sum(r["GATE_F_STATUS"] == "FAIL" for r in group),
            "MEAN_RAW_OVERLAP_P95_M": summary["MEAN_OVERLAP_P95_ABS_DIFF"],
            "NATIVE_MACRO_SEAM_M_PER_PX": summary["EQUAL_ROI_MACRO_MAX_SUPPORTED_SEAM_METRIC"],
            "FIXED_C0_MACRO_SEAM_M_PER_PX": summary["FIXED_C0_MACRO_MAX_SUPPORTED"],
            "HYDRO_COUNTS": dict(zip(r0.HYDRO, HISTORY[name], strict=True)),
            "HYDRO_GUARDRAIL_PASS": summary["HYDRO_GUARDRAIL_ALL_FOUR_PASS"],
        }
    return {
        "rows": rows,
        "macro": macro,
        "raw_to_merged_associations": associations(rows),
        "gridlock_counts": dict(
            Counter(mode["classification"] for row in rows for mode in row["gridlock"].values())
        ),
        "historical_boundary_phase_association": phase_prior,
        "historical_monolithic_prior": mono_prior,
    }


def weight_definition(kind):
    falling, rising = pair_weights(kind)
    pairs = np.column_stack((falling, rising)).astype("<f8")
    return {
        "samples": 32,
        "coordinate": "j = global position - (core boundary - 16), j=0..31",
        "endpoint_convention": "pixel centers, t=(2*j+1)/64",
        "rising_formula": "t" if kind == "linear" else "(1-cos(pi*t))/2",
        "falling_formula": "1-rising",
        "pairs_falling_rising": pairs.tolist(),
        "pairs_sha256_float64_le_row_major": hashlib.sha256(pairs.tobytes()).hexdigest(),
        "exterior": "Unit axis weight outside internal transition bands. Clip support to ROI; "
        "evaluate j on the original 32-position band even if clipped.",
    }


def candidate_design(exact_pou):
    common = {
        "geometry": GEOMETRY,
        "selection_pool": True,
        "phases_xy": [list(PHASES[0])],
        "new_forwards": False,
        "network_cost_vs_C0": 1,
    }
    result = [
        {
            **common,
            "id": "R2_C0_CURRENT",
            "family": "BASELINE",
            "merge": "COSINE_FEATHER",
            "conceptual_departure_rank": 0,
            "reuse": "I16A/R1 C0 products and raw C0 tiles",
            "question": "What does the frozen current merge do?",
        },
        {
            **common,
            "id": "R2_M1_CENTER_VALID",
            "family": "M",
            "merge": "CENTER_VALID",
            "conceptual_departure_rank": 3,
            "reuse": "raw C0 tiles",
            "crop_full_yx": [[16, 144], [16, 144]],
            "crop_partial": "Clip exterior cores and supports to ROI. Crop each tile by its "
            "recorded core offsets and extents; only its owner contributes.",
            "question": "Does removing feather reduce failures with the same predictions?",
        },
        {
            **common,
            "id": "R2_M2_LINEAR_POU",
            "family": "M",
            "merge": "LINEAR_POU",
            "conceptual_departure_rank": 2,
            "reuse": "raw C0 tiles",
            "weights": weight_definition("linear"),
            "question": "Does changing the feather window reduce boundary or periodic failures?",
        },
    ]
    if not exact_pou:
        result.append(
            {
                **common,
                "id": "R2_M3_EXACT_COSINE_POU",
                "family": "M",
                "merge": "EXACT_COSINE_POU",
                "conceptual_departure_rank": 1,
                "reuse": "raw C0 tiles",
                "weights": weight_definition("exact_cosine"),
                "question": "Does a full-width complementary cosine improve the merge?",
            }
        )
    result.append(
        {
            **common,
            "id": "R2_P4_FOUR_PHASE_AVERAGE",
            "family": "P",
            "merge": "COSINE_FEATHER per phase; uniform arithmetic mean",
            "conceptual_departure_rank": 4,
            "new_forwards": True,
            "phases_xy": [list(p) for p in PHASES],
            "network_cost_vs_C0": 4,
            "reuse": "Reuse P0. Evaluate PX, PY and PXY with identical cached inputs. Prior DIAG "
            "shift is diagnostic and does not substitute for an R2 phase receipt.",
            "question": "Do grid shifts suppress modes as predicted by phase cancellation?",
        }
    )
    return result


def make_contract(baseline, evidence, execution, audit, diagnosis, diagnosis_sha, synthetic_sha):
    active = candidate_design(audit["CURRENT_MERGE_IS_EXACT_POU"])
    defect = audit["MERGE_IMPLEMENTATION_DEFECT"] == "SUPPORTED"
    return {
        "schema_version": 1,
        **baseline,
        **ISOLATION,
        **{
            k: audit[k]
            for k in (
                "CURRENT_MERGE_AUDIT_STATUS",
                "CURRENT_MERGE_IS_EXACT_POU",
                "EFFECTIVE_NORMALIZED_POU",
                "MERGE_IMPLEMENTATION_DEFECT",
                "max_abs_effective_difference_vs_exact_cosine",
            )
        },
        "R2_R0_STATUS": "PASS_DESIGN_ONLY_MERGE_DEFECT_FOUND" if defect else "PASS_DESIGN_ONLY",
        "NEXT_STAGE": CORRECTION if defect else NEXT,
        "R2_REMEDIATION_DECISION": "NOT_RUN_DESIGN_ONLY",
        "BOUNDARY_DECOMPOSITION_STATUS": "PASS",
        "PERIODICITY_DECOMPOSITION_STATUS": "PASS_WITH_UNSUPPORTED_ENDPOINTS",
        "branch": r0.BRANCH,
        "ROI_NAMES": list(r0.ROI_NAMES),
        "ROI_SUITE_ROLE": "DEVELOPMENT_DIAGNOSTIC_ONLY",
        "ACTIVE_CANDIDATES": [c["id"] for c in active],
        "inactive_candidates": (
            {"R2_M3_EXACT_COSINE_POU": "NOT_DISTINCT_FROM_BASELINE"}
            if audit["CURRENT_MERGE_IS_EXACT_POU"]
            else {}
        ),
        "historical_only_candidates": list(HISTORY)[1:],
        "candidates": active,
        "GATE_F_REQUIRED_PASS_ROIS": 9,
        "GATE_F": {
            **execution["GATE_F"],
            "periods_px": list(PERIODS),
            "boundary_component": (
                "Frozen grouped and individual seam_comparison statuses, including matched "
                "first-difference bands, seam contrast, derivative and denominators. A partial "
                "derivative comparison counts as assessed if the seam endpoint was supported."
            ),
            "periodicity_component": (
                "Frozen nearest-bin PSD/complete-transect comparison against LEGACY. Preserve "
                "each supported x/y endpoint and record shared FFT bins without deduplicating "
                "the historical endpoint count. Absolute phase fits are descriptive only."
            ),
            "component_status": "FAIL if any frozen endpoint fails, PASS if at least one is "
            "assessed and none fails, otherwise NOT_ASSESSABLE.",
            "failure_classes": [
                "BOUNDARY_ONLY",
                "PERIODICITY_ONLY",
                "BOUNDARY_AND_PERIODICITY",
                "NO_GATE_F_FAILURE",
                "NOT_ASSESSABLE",
            ],
            "class_support": "Both failures => BOTH; otherwise any wholly unassessable component "
            "=> NOT_ASSESSABLE with the known component and frozen Gate F status retained.",
            "acceptance": "Complete executed I16A/R1 Gate F PASS on all nine ROIs using its frozen "
            "unsupported-endpoint semantics. Neither component can fail. "
            "Any loss of expected support must be recorded and resolved as a "
            "technical eligibility failure before selection.",
            "R2_boundary_coordinates": "Use the C0 core coordinates and frozen legacy/chunk "
            "extras for all final products, including P4. Additional "
            "shifted P4 boundaries are descriptive.",
        },
        "current_merge": {
            "operator": "COSINE_FEATHER",
            "support_and_prediction_footprint": "Clipped core expanded 16 px on each side; "
            "model result cropped to that exact window.",
            "core": "Stride-128 nonoverlapping output partition; core axis weights are one.",
            "axis_weight": "Core w=1; halo w=(1-cos(pi*k/(h-1)))/2 for h>=2, "
            "k=distance from outer support sample toward the core, 0..h-1. "
            "One-sample halo w=0.",
            "2D_weight": "Product of the two axis weights; 2 contributors share a 1D transition; "
            "4 contributors multiply the two adjacent-axis transitions.",
            "normalization": "Sum raw weighted residuals and accepted weights in ascending tile "
            "index with Python binary64 floats; divide numerator by denominator "
            "after accumulation. Zero accepted weight returns residual zero.",
            "exterior": "No external tile or padding in planner. Clip cores and supports at "
            "ROI extent, omit outside halo and taper only actual interior halo.",
            "partial_tile": "Use actual bounds and halo lengths; do not stretch the core.",
            "expected_math": "Guarded normalized cosine feather. Pre-normalization "
            "POU was not part of the operator semantics.",
            "full_numerical_audit": "synthetic_merge_audit.json",
        },
        "P4_PHASES": [list(p) for p in PHASES],
        "phase_ensemble": {
            "coordinates": "x then y, target 10 m pixels, relative to each unchanged ROI origin",
            "planner": "For each axis use sorted unique boundaries {0, size} plus phase+128*k "
            "strictly inside ROI (integer k). Consecutive clipped cores are expanded "
            "by 16 and clipped to ROI without padding. Row-major tile order.",
            "average": "((P0 + PX) + PY + PXY) / 4 in binary64 on the intersection of all phase "
            "valid masks. Require that intersection to equal the authenticated C0 mask.",
            "reject_and_compose": "Use the frozen policy to drop nonfinite or abs>50 residuals, "
            "renormalize accepted weights, and use zero residual if no "
            "accepted positive weight. Apply frozen post-merge rejection "
            "to each phase. Average accepted residual surfaces, then apply "
            "the frozen post guard and compose B_real + residual once.",
            "grid_locked_mode_gain": audit["phase_synthetics"],
            "signature": "A translated sinusoid gains abs(cos(pi*64/p)) for an axial mode. "
            "128 cancels, 160 partially attenuates, 16/32 are invariant to this "
            "shift. Persistence at a predicted invariant mode is uninformative. "
            "Persistence at a sensitive mode can support a grid-independent source "
            "if matched phase and amplitude remain stable.",
        },
        "merge_only": {
            "input": "Reuse authenticated physical raw C0 residual tiles, crop using C0 "
            "tile geometry, same validity mask, no model calls.",
            "rejection": "Same pre/post abs>50 policy and zero residual on abstention; no "
            "fallback to a neighbor for CENTER_VALID. No value clipping/smoothing.",
            "pou_normalization": "Form separable axis products, process ascending tile index "
            "in binary64 and divide by summed accepted weights.",
            "CENTER_VALID_signature": "Improved boundary status implicates overlap handling; "
            "persistent periodicity weakens feather as its main source.",
            "LINEAR_POU_signature": "Improvement implicates the window shape. Similar results "
            "weaken window shape as the primary cause.",
        },
        "MONOLITHIC_ORACLE_ROIS": list(ORACLE_ROIS),
        "oracle": {
            "id": "R2_ORACLE_MONOLITHIC",
            "selection_pool": False,
            "roi_scope": list(ORACLE_ROIS),
            "feasibility": "Frozen DIAG limit, minimum axis >=16 and at most 300000 pixels. "
            "If no full monolithic product is technically feasible, mark that "
            "ROI unavailable; no substituted ROI or internally tiled oracle.",
            "coordinates": "Evaluate at the same virtual C0 boundaries, plus frozen PSD modes, "
            "on the same ROI and valid mask without internal tiles.",
            "signature": "Persistence of supported modes without internal tiles supports intrinsic "
            "model/residual periodicity. Large removal supports tile-grid dependence. "
            "Mixed modes support partial attribution.",
        },
        "HYDRO_GUARDRAIL": r0.HYDRO,
        "hydro_domain": execution["hydro_domain"],
        "hydro_scope": "Each count must be <= its cap. Use fixed C0 interior mask and unchanged "
        "robust Gate E measurements. H3 remains unresolved as remediation.",
        "technical_eligibility": {
            **r0.TECHNICAL,
            "COVERAGE": "PASS",
            "SAME_MODEL_AND_INPUT_AUTHENTICATION": "PASS",
            "REFERENCE_USED": False,
            "support_loss": "No loss of support relative to authenticated frozen C0 diagnostics.",
            "determinism": "Use ascending accumulation and prove exact reproducibility under "
            "reverse prediction/replay schedule with unchanged accumulation order "
            "on ocean_core for each operator and required phase.",
        },
        "eligibility_rule": "Technical PASS and full frozen Gate F PASS 9/9 and all four "
        "hydro guardrails PASS. Oracle excluded.",
        "SELECTION_RULE": SELECTION,
        "selection_details": {
            "order": "Ascending lexicographic over the seven frozen keys, no weighted composite "
            "and no tolerance/rounding before sorting.",
            "periodicity_failure_endpoint_count": "Count frozen failed ROI/axis/period endpoints.",
            "equal_ROI_macro_boundary_seam_metric": "Arithmetic mean of per-ROI maxima over "
            "supported matched grouped/individual scores.",
            "equal_ROI_macro_total_Gate_F_seam_metric": "Use R1 equal-ROI macro mean signed "
            "seam increase vs LEGACY over the distinct "
            "matched boundary coordinate/axis sets "
            "within each ROI. PSD failures are separately "
            "counted and never combined with seam units.",
            "metric_support": "Never replace missing scores by zero. A missing rank for an "
            "otherwise eligible candidate is a technical evaluation failure.",
            "no_eligible": "NO_ACCEPTABLE_CANDIDATE",
            "conceptual_departure": "Frozen per-candidate rank reflects cosine continuity, "
            "window change, removed overlap, then multi-grid inference.",
        },
        "cost": {
            "definition": "Nominal tiled network inference relative to one full C0 pass, "
            "independent of cache reuse, and excludes merge/implementation overhead. "
            "Measure actual tiles, support pixels and timing separately.",
            "merge_only_and_C0": 1,
            "P4": 4,
            "P4_cost_warning": "Approximate 4x may prevent production adoption; science "
            "eligibility uses gates and cost is only the sixth rank key.",
            "oracle": "Excluded from selection.",
        },
        "input_lock": {
            "checkpoint": str(r0.CHECKPOINT),
            "channel_order": ["B_real", "Red", "Green", "Blue", "NIR", "NDVI", "validity_mask"],
            "input_digests_by_ROI": execution["inputs"],
            "same": [
                "rasters",
                "CRS/affine",
                "mask",
                "Sentinel",
                "normalization",
                "M2 state",
                "residual scale",
                "pre/post rejection",
                "composition",
            ],
            "execution": "CPU deterministic eval/no_grad",
            "residual_scale_m": r0.TARGET_SCALE,
            "absolute_rejection_threshold_m": 50,
        },
        "reference_lock": "No PEC elevation or I15 scientific targets, decoding, forward, "
        "bootstrap or re-evaluation. No reference use.",
        "production_isolation": "Do not change deployed checkpoint, tiler, cosine operator, "
        "API or configuration. No retraining, conditioning or scaling.",
        "prohibited": [
            "geometry sweep",
            "factorial crosses",
            "additional phases",
            "data-driven phase weights",
            "oracle selection",
            "residual scaling",
            "hydro conditioning",
            "production adoption",
            "new holdout",
        ],
        "future_preflight": "Authenticate the independently recorded exact R2-R0 contract "
        "SHA-256 and sealed input locks before the first new real forward. "
        "Write the future execution receipt before model calls.",
        "gridlock_method": {
            "mode_fit": "On finite complete transects at least one exact period long, fit "
            "intercept, linear trend, cos and sin at 1/p. Aggregate complex "
            "coefficients by mean; report its phase and amplitude. Rotate to "
            "input origins, core boundaries, support boundaries, fixed C0 boundaries.",
            "coherence": "abs(mean(z))/mean(abs(z)); a scalar across parallel transects.",
            "classification": "Use common complete transects for available matched DIAG C0 "
            "shift64 only. Require amplitude >0.01 m in both, coherence "
            ">=0.5, amplitude ratio [0.5,2], phase within pi/6 of shifted "
            "or fixed signature, and distinguishable signatures. Aliased "
            "shifts and absent matched evidence are ambiguous. Unsupported "
            "PSD/phase transects are marked separately. No causal inference "
            "from relative phase in one static grid.",
            "counts": diagnosis["gridlock_counts"],
        },
        "hypotheses": {
            "H6_MERGE_OPERATOR_CAUSAL": {
                "status": "PARTIALLY_SUPPORTED",
                "evidence": "Native-boundary metrics differ between raw core mosaic and "
                "feather. Controlled disagreement is redistributed by merge. "
                "Primary responsibility for Gate F remains unresolved.",
            },
            "H7_GRID_LOCKED_PERIODICITY": {
                "status": "UNRESOLVED",
                "evidence": "The historical phase movement experiment cannot establish "
                "mode-level locking. Threshold/alias and support details are "
                "reported per mode.",
            },
            "H8_INTRINSIC_MODEL_PERIODICITY": {
                "status": "PARTIALLY_SUPPORTED",
                "evidence": "Some coherent modes remain in the historical flat_land "
                "monolithic fit. This is one ROI and fixed geography/inputs "
                "also contribute structure. No intrinsic-only attribution.",
            },
        },
        "provenance": {
            "R1_run": "run02",
            "I16A_SEAL_SHA256": I16A_SEAL_SHA,
            "DIAG_SEAL_SHA256": DIAG_SEAL_SHA,
            "design_script_sha256": sha(Path(__file__)),
            "sealed_evidence_sha256": {str(p): digest for p, digest in evidence.used.items()},
            "gate_f_decomposition_sha256": diagnosis_sha,
            "synthetic_merge_audit_sha256": synthetic_sha,
        },
    }


def markdown_table(headers, rows):
    return "\n".join(
        "| " + " | ".join(map(str, row)) + " |" for row in (headers, ["---"] * len(headers), *rows)
    )


def make_report(contract, diagnosis, audit, digest):
    rows, macro = diagnosis["rows"], diagnosis["macro"]
    counts = diagnosis["gridlock_counts"]
    mono = diagnosis["historical_monolithic_prior"]
    full = audit["shapes_yx"]["384x384"]["weights"]["current"]
    max_errors = {
        label: max(
            field["max_abs_error"]
            for shape in audit["shapes_yx"].values()
            for name, field in shape["errors"]["current"].items()
            if match(name)
        )
        for label, match in (
            ("constante", lambda n: n.startswith("K")),
            ("plano", lambda n: n == "plane"),
            ("periódico", lambda n: "/" in n),
        )
    }
    candidate_rows = [
        (
            c["id"],
            "160/128/128/16",
            c["merge"],
            ", ".join(str(tuple(p)) for p in c["phases_xy"]),
            "Sim" if c["new_forwards"] else "Não",
            "Sim, sujeito aos gates",
            f"{c['network_cost_vs_C0']}×",
            c["question"],
        )
        for c in contract["candidates"]
    ]
    candidate_rows.append(
        (
            "R2_ORACLE_MONOLITHIC",
            "ROI inteira",
            "Nenhum merge interno",
            "—",
            "Sim, se viável",
            "Não",
            "Excluído",
            "A periodicidade persiste sem tiles internos?",
        )
    )
    relative = "outputs/diagnostics/" + OUT.parent.name + "/run01/"
    macro_table = markdown_table(
        [
            "Candidato",
            "Borda FAIL",
            "Periodicidade FAIL",
            "Ambos FAIL",
            "Gate F FAIL",
            "p95 bruto médio (m)",
            "Costura nativa (m/px)",
            "Costura C0 fixa (m/px)",
        ],
        [
            (
                name,
                m["BOUNDARY_FAIL_ROIS"],
                m["PERIODICITY_FAIL_ROIS"],
                m["BOTH_FAIL_ROIS"],
                m["GATE_F_FAIL_ROIS"],
                f"{m['MEAN_RAW_OVERLAP_P95_M']:.5f}",
                f"{m['NATIVE_MACRO_SEAM_M_PER_PX']:.5f}",
                f"{m['FIXED_C0_MACRO_SEAM_M_PER_PX']:.5f}",
            )
            for name, m in macro.items()
        ],
    )
    hydro_table = markdown_table(
        ["Candidato", "Pits", "Perdas", "Pits interiores", "Perdas interiores", "Guardrail"],
        [
            (n, *m["HYDRO_COUNTS"].values(), "PASS" if m["HYDRO_GUARDRAIL_PASS"] else "FAIL")
            for n, m in macro.items()
        ],
    )
    roi_table = markdown_table(
        ["Candidato", "ROI", "Borda", "Periodicidade", "Classe", "Modos FAIL"],
        [
            (
                r["candidate"],
                r["ROI"],
                r["BOUNDARY_GATE_STATUS"],
                r["PERIODICITY_GATE_STATUS"],
                r["GATE_F_FAILURE_CLASS"],
                ", ".join(n for n, m in r["periodicity_modes"].items() if m["status"] == "FAIL")
                or "—",
            )
            for r in rows
        ],
    )
    merge_table = markdown_table(
        ["Propriedade", "Implementação atual", "Semântica esperada", "Confere?", "Evidência"],
        [
            (
                "Footprint",
                "Core stride 128, halo de até 16 de cada lado; suporte nominal 160",
                "Predição recortada ao suporte",
                "Sim",
                "TilePlanner e TileWindow",
            ),
            (
                "Janela",
                "Core unitário, cosseno no halo; produto separável",
                "Feather com normalização posterior",
                "Sim",
                "_axis_merge_weights",
            ),
            (
                "Sobreposição",
                "Dois pesos no eixo, quatro produtos no cruzamento",
                "Combinação convexa após a divisão",
                "Sim",
                "Controles de 1, 2 e 4 footprints",
            ),
            (
                "Acumulação",
                "Numerador e denominador em float binário64, ordem do índice",
                "Dividir pela soma dos pesos positivos aceitos",
                "Sim",
                "_finalize_merge",
            ),
            (
                "Borda externa/parcial",
                "Recorta suporte e core no ROI; ausência de halo externo",
                "Cobertura até a borda com comprimentos reais",
                "Sim",
                "Casos 259×273 e 129×131",
            ),
            (
                "Rejeição",
                "Descarta contribuição inválida ou acima de ±50 m",
                "Renormaliza aceitos; abstenção vira residual zero",
                "Sim",
                "Controle guardado",
            ),
            (
                "Equivalência a cosseno POU",
                "Duas amostras centrais com peso efetivo 0,5",
                "Cosseno complementar em toda a largura seria outro operador",
                "Distintos",
                f"Máx. diferença {audit['max_abs_effective_difference_vs_exact_cosine']:.6f}",
            ),
        ],
    )
    weight_rows = [
        (
            stage,
            f"{stats['WEIGHT_SUM_MIN']:.16g}",
            f"{stats['WEIGHT_SUM_MAX']:.16g}",
            f"{stats['WEIGHT_SUM_MEAN']:.16g}",
            f"{stats['MAX_ABS_WEIGHT_SUM_MINUS_ONE']:.3g}",
        )
        for stage, stats in ((s, full[s]) for s in ("pre", "post"))
    ]
    weight_table = markdown_table(
        ["384×384", "Mínimo", "Máximo", "Média", "Máx. |soma − 1|".replace("|", "\\|")], weight_rows
    )
    control = audit["disagreeing_control"]
    correlations = diagnosis["raw_to_merged_associations"]["by_geometry_across_ROIs"]
    correlation_summary = ", ".join(
        f"{n} {v['p95_vs_fixed_C0_boundary']['r']:.3f}" for n, v in correlations.items()
    )
    mono_modes = [
        m
        for m, v in mono["monolithic_exact_frequency_fits"].items()
        if v["amplitude_m"] > Q and v["coherence"] >= 0.5
    ]
    candidate_table = markdown_table(
        [
            "Candidato",
            "Suporte/core/stride/margem",
            "Merge",
            "Fases (x,y)",
            "Forwards novos?",
            "Elegível em princípio?",
            "Custo nominal",
            "Pergunta causal",
        ],
        candidate_rows,
    )
    hypothesis_table = markdown_table(
        ["Hipótese", "Status", "Evidência e limite"],
        [(n, row["status"], row["evidence"]) for n, row in contract["hypotheses"].items()],
    )
    return f"""# S02-I16A-R2-R0 — Redesenho de merge e fase da grade

## Decisão e cadeia de custódia

**{contract["R2_R0_STATUS"]}**. Baseline HEAD e referência local de origin `{HEAD}`.
R1 `run02` autenticado em `{R1_SHA}`. Contrato R0 autenticado em `{R0_SHA}`.
M2 autenticado em `{M2_SHA}`, epoch 49 e global step 3724, pelos recibos selados
e pelo hash dos bytes do checkpoint. I16A FAIL, DIAG PASS, R0 PASS_DESIGN_ONLY.
R1 PASS com `NO_ACCEPTABLE_CANDIDATE`. H2 dependência de contexto SUPPORTED,
resposta à geometria R1 NOT_SUPPORTED, H3 geomorfologia intrínseca SUPPORTED.

Contrato SHA-256 `{digest}`.

- [Contrato congelado](../{relative}merge_gridlock_remediation_contract.json)
- [Decisão](../{relative}decision.json)
- [Decomposição, métricas e fases em precisão de origem](../{relative}gate_f_decomposition.json)
- [Auditoria numérica e espectros sintéticos](../{relative}synthetic_merge_audit.json)

## Gate F histórico

A borda agrega comparações congeladas de primeira diferença, contraste com o interior,
derivada e denominadores, em grupos e limites individuais. A periodicidade preserva os
bins PSD congelados de 16, 32, 128 e 160 px e as direções x/y. O Gate F histórico falha
se algum endpoint falha. Para cada candidato houve 0 PASS de borda, 1 PASS periódico
(`ocean_core`) e 1 ROI sem transecto periódico completo (`multichunk_control`).
O `NOT_ASSESSABLE` da última ROI classifica a atribuição de falha incompleta, mantendo
o FAIL de borda e o FAIL do Gate F. Uma falha de borda pode vir da faixa de controle
interior, mesmo quando o escore de contraste de uma linha é zero.

{macro_table}

{roi_table}

{hydro_table}

## Atribuição entre overlap bruto e saída fundida

O p95 bruto compara valores absolutos de dois tiles no mesmo pixel e reúne todos
os pares válidos, inclusive diagonais. A costura fixa compara diferenças entre
pixels adjacentes no produto final e desconta a média de diferenças a mais de 32 px.
A troca de geometria altera os conjuntos de pares, distâncias aos halos e o contexto
das predições. Uma redução de p95 pode ocorrer longe das linhas C0 enquanto o gradiente
fundido, a geometria do residual compartilhado ou o contraste com o interior piora
nessas linhas. A1 ilustra a dependência das coordenadas com escore nativo 0,30260 e
escore nas linhas C0 de 2,75305 m/px.

Se `M=Σ αᵢPᵢ`, com pesos efetivos normalizados, a primeira diferença discreta
é `ΔM=Σ αᵢ(x+1)ΔPᵢ + Σ Δαᵢ Pᵢ(x)`, em que contribuições ausentes têm peso zero
e só se requer uma extensão algébrica nos extremos do suporte. O primeiro termo
preserva gradientes compartilhados entre tiles. O segundo responde à distribuição
espacial do desacordo e aos pesos. O p95 agregado mede a magnitude entre pares,
sem limitar nenhum desses termos em uma linha fixa. O controle discordante
isolou o segundo mecanismo. A diferença entre mosaico bruto de cores e fundido
nos produtos R1 também depende da geometria e da ROI.

Um segundo controle reduziu o desacordo bruto de 4 para 1 m e acrescentou
um degrau compartilhado. O salto fundido na linha subiu de 0 para 1 m/px.
O controle demonstra a dissociação entre as métricas para as mesmas
coordenadas e pesos.

Os pares brutos reproduziram as contagens e os p95 selados nas 45 células. O JSON
separa a banda de 3 px das linhas C0 do restante do overlap, traz deltas pareados
em relação a C0 e correlações descritivas para cada modo com suporte. Pearson
entre p95 bruto e costura C0 fixa, entre ROIs dentro de cada geometria, foi
{correlation_summary}. A variação entre terrenos e as mudanças simultâneas de
geometria impedem atribuição causal por essas correlações.

## Auditoria COSINE_FEATHER

{merge_table}

Em cada eixo de halo com `h≥2`, o peso é `(1−cos(π k/(h−1)))/2`, com `k=0…h−1`
da borda do suporte ao core. Em um halo de um pixel o peso é zero. No overlap de
32 px um core tem peso bruto 1 em cada metade, ao lado do halo do vizinho. A soma
bruta ideal é 1 a 2 em um eixo e chega a 4 no cruzamento. A divisão produz uma
partição de unidade efetiva em todo pixel com peso aceito positivo. A janela
normalizada repete 0,5 em ambos os lados imediatos da linha do core e difere
do cosseno complementar em 32 amostras. O audit não demonstrou defeito na
matemática pretendida do operador.

{weight_table}

Os erros máximos em valor absoluto foram {max_errors["constante"]:.3g} m para
K em {{0, 1, −3,25}}, {max_errors["plano"]:.3g} m para o plano e
{max_errors["periódico"]:.3g} m para as oito combinações de modo e eixo, todos
abaixo da tolerância determinística de {TOL:g}. Os erros do plano ficaram restritos
ao arredondamento na sobreposição. Todos os modos compartilhados foram preservados.

Com resíduos `1+2` e `1−2`, o erro absoluto nas duas amostras da linha foi
{control["boundary_abs_error_x127_x128"]} m, contra erro absoluto médio
{control["interior_abs_error_mean"]:.3g} m fora da transição. O maior salto
entre pixels na faixa de overlap foi {control["overlap_max_abs_first_difference"]:.5f}
m/px. O espectro da transição consta no JSON.

## Fase espacial

Para cada modo com suporte estimamos fase assinada no residual bruto de cores
e no fundido por regressão com tendência linear e seno/cosseno na frequência
exata. O JSON expressa a fase do fundido em relação à origem de entrada de cada
tile, limites de core, limites do suporte e limites C0. O ajuste de fase é
descritivo e não altera a PSD congelada. Em eixos de 258 px os endpoints 128 e
160 podem cair no mesmo bin congelado. O ajuste exato permite registrar ambos
separadamente, com o limite de apenas poucos ciclos observados.

Dos 360 modos direcionais, {counts.get("AMBIGUOUS", 0)} ficaram ambíguos e
{counts.get("UNSUPPORTED", 0)} ficaram sem suporte. O deslocamento histórico
pareado de 64 px só existe para C0 em `flat_land` e `steep_rough`. Nas demais
células, a relação espacial com a grade é observável, mas o teste de deslocamento
com contexto fixo é indisponível. Mesmo nas duas ROIs pareadas, nenhum modo
satisfez as condições de identificação. Os detalhes por modo distinguem alias,
amplitude, coerência e fase observada.

O controle monolítico de `flat_land` reduziu o escore médio de
{mono["canonical_seam_m_per_px"]:.5f} para {mono["monolithic_seam_m_per_px"]:.5f}
m/px, redução de {mono["relative_reduction"]:.2%}. Os ajustes monolíticos ainda
têm amplitude acima de 0,01 m e coerência ≥0,5 em {", ".join(mono_modes)}.
A contribuição de tiling à costura tem suporte. Os modos remanescentes podem
refletir a rede, as entradas ou a geografia; o controle não demonstra remediação
completa nem atribuição exclusiva à rede.

{hypothesis_table}

## Candidatos R2 congelados

{candidate_table}

Os pares POU são definidos nos centros das 32 amostras, com
`t=(2j+1)/64` e pesos `(1−r, r)`. Linear usa `r=t`, cosseno exato usa
`r=(1−cos(πt))/2`. O contrato armazena os arrays e hashes. CENTER_VALID
usa `16:144` em cada eixo completo, com recorte por offsets nas bordas.
O cosseno exato entrou como quinto candidato pela diferença de pesos efetivos.

P4 combina apenas P0, PX, PY e PXY com pesos iguais na interseção dos
pixels válidos. Para um modo axial que acompanha a grade, o ganho é
`|cos(π·64/p)|`, igual a 1 em 16/32, 0 em 128 e aproximadamente 0,309 em
160 px. Um modo independente da fase fica inalterado. Persistência em 16/32
não distingue as duas hipóteses com esse conjunto de fases. O custo nominal
de 4× pode impedir a adoção em produção, mesmo se P4 for elegível.

Elegibilidade exige Gate F completo 9/9, aprovação técnica e as quatro
contagens ≤757/757/148/148 na máscara interior C0. O desempate lexicográfico
usa falhas periódicas, máximo de costura macro, aumento médio macro de
costura, duas somas hidrológicas, custo e distância conceitual, nessa ordem.
Sem elegíveis, a decisão é `NO_ACCEPTABLE_CANDIDATE`.

Próxima etapa `{contract["NEXT_STAGE"]}`, condicionada à autenticação
do hash congelado antes do primeiro forward novo. Nesta etapa os contadores
de forwards reais, otimizador, I15 e leituras PEC são zero. A referência
permanece cega e a produção permanece intacta.
"""


def decision(contract, digest, report_digest):
    keys = (
        "R2_R0_STATUS",
        "BASELINE_HEAD",
        "R1_RESULT_SHA256",
        "R0_CONTRACT_SHA256",
        "M2_CHECKPOINT_SHA256",
        "BOUNDARY_DECOMPOSITION_STATUS",
        "PERIODICITY_DECOMPOSITION_STATUS",
        "CURRENT_MERGE_AUDIT_STATUS",
        "CURRENT_MERGE_IS_EXACT_POU",
        "MERGE_IMPLEMENTATION_DEFECT",
        "ACTIVE_CANDIDATES",
        "P4_PHASES",
        "MONOLITHIC_ORACLE_ROIS",
        "GATE_F_REQUIRED_PASS_ROIS",
        "HYDRO_GUARDRAIL",
        "SELECTION_RULE",
        "R2_REMEDIATION_DECISION",
        "NEXT_STAGE",
    )
    return {
        **{key: contract[key] for key in keys},
        **ISOLATION,
        DIGEST_KEY: digest,
        "REPORT_SHA256": report_digest,
    }


def build():
    require(not OUT.exists() and not REPORT.exists(), "DESIGN_ALREADY_EXISTS")
    baseline, evidence, summaries, execution = authenticate()
    diagnosis = diagnose(evidence, summaries)
    audit = audit_merge()
    OUT.mkdir(parents=True)
    decomposition = OUT / "gate_f_decomposition.json"
    synthetic = OUT / "synthetic_merge_audit.json"
    r0.write(decomposition, diagnosis)
    r0.write(synthetic, audit)
    contract = make_contract(
        baseline, evidence, execution, audit, diagnosis, sha(decomposition), sha(synthetic)
    )
    r0.write(CONTRACT, contract)
    digest = sha(CONTRACT)
    with REPORT.open("xb") as stream:
        stream.write(make_report(contract, diagnosis, audit, digest).encode("utf-8"))
    result = decision(contract, digest, sha(REPORT))
    r0.write(OUT / "decision.json", result)
    return result


def verify():
    baseline, evidence, _, _ = authenticate()
    saved = read(OUT / "decision.json")
    contract = sealed(CONTRACT, saved[DIGEST_KEY])
    require(saved == decision(contract, sha(CONTRACT), sha(REPORT)), "DESIGN_DECISION_DRIFT")
    require(saved[DIGEST_KEY] in REPORT.read_text(encoding="utf-8"), "REPORT_CONTRACT_MISMATCH")
    require(all(contract[key] == value for key, value in baseline.items()), "BASELINE_DRIFT")
    require(all(contract[key] == value for key, value in ISOLATION.items()), "ISOLATION_DRIFT")
    provenance = contract["provenance"]
    require(sha(Path(__file__)) == provenance["design_script_sha256"], "DESIGN_SCRIPT_DRIFT")
    require(
        sha(OUT / "gate_f_decomposition.json") == provenance["gate_f_decomposition_sha256"],
        "DECOMPOSITION_DRIFT",
    )
    require(
        sha(OUT / "synthetic_merge_audit.json") == provenance["synthetic_merge_audit_sha256"],
        "SYNTHETIC_AUDIT_DRIFT",
    )
    for path, expected in provenance["sealed_evidence_sha256"].items():
        verified = evidence.check(Path(path))
        require(evidence.used[verified] == expected, f"EVIDENCE_DRIFT: {path}")
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "SCIENTIFIC_RECOMPUTATIONS": 0,
        DIGEST_KEY: saved[DIGEST_KEY],
        **ISOLATION,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = verify() if args.verify else build()
    print(r0.encode(result).decode().strip())


if __name__ == "__main__":
    main()
