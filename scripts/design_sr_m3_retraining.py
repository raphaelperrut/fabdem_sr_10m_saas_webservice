"""Freeze or verify the M3 design without importing model or raster runtimes."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTICS = ROOT / "outputs/diagnostics"
OUT = DIAGNOSTICS / "S02-I16A-M3-R0-retraining-design/run01"
BRANCH = "feature/hydrology-sr-v1.1"
HEAD = "7bba8c0bdad57401da649dfad7a64d5a0a21fc89"
I15 = "S02-I15-one-shot-balanced-proxy-holdout/run01"
I16A = "S02-I16A-real-30-to-10-transfer/run01"
DIAG = "S02-I16A-transfer-failure-diagnosis/run01"
R1 = "S02-I16A-R1-tile-context-remediation-evaluation/run02"
R2 = "S02-I16A-R2-R1-merge-gridlock-remediation-evaluation/run02"
R1_SHA = "f990a882dc9359e1ce64dc7264cd93a53f3c64caa33e876905c80d4a12861faa"
R2_SHA = "c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7"
CHECKPOINT = Path("D:/teste_fathom_SR/S02-I14B/run01/selected_checkpoint.pt")
M2_SHA = "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
HISTORICAL_SHA = {
    f"{I15}/decision.json": "4125932909b3637210b1568906f4c9674b4281c2a39c10d7d2b1c3cb575081e5",
    f"{I16A}/decision.json": "be36303e81fdca77034f8449cb33e2d5d720e980f15a83a2f8b5193b06eed4f0",
    f"{I16A}/model_audit_before.json": (
        "db88729c6f1fca6e70b6d37343710098e341017c8a0b6a5578d4adc88038ca1d"
    ),
    f"{DIAG}/decision.json": "523a5225cb498212e5a5e63a8d696691832249fdc8fb16b1624d2c04bc6e3a7b",
    f"{R1}/result_manifest.json": R1_SHA,
    f"{R2}/result_manifest.json": R2_SHA,
    f"{R2}/decision.json": "3956a3d7fd6c58f69bbd4efdecf17d6d89d2d32f9318498815721d5c8f1599e9",
}
CLOSURE = {
    "M2_PROXY_STATUS": "ACCEPT_PROXY",
    "M2_REAL_30_TO_10_STATUS": "REJECT_REAL_TRANSFER",
    "M2_INFERENCE_REMEDIATION_STATUS": "EXHAUSTED_WITHOUT_ACCEPTABLE_CANDIDATE",
    "M2_PRODUCTION_STATUS": "NOT_ACCEPTED",
}
ISOLATION = {
    "REAL_MODEL_TRAINING_STEPS": 0,
    "REAL_MODEL_FORWARDS": 0,
    "OPTIMIZER_STEPS": 0,
    "I15_NEW_FORWARDS": 0,
    "I15_SCIENTIFIC_TARGET_READS": 0,
    "PEC_ELEVATION_READS": 0,
    "REFERENCE_VALUES_BLINDED": True,
    "EXISTING_PEC_REFERENCES_BLINDED": True,
    "EXISTING_PEC_REFERENCES_ALLOWED_FOR_TRAINING": False,
    "M3_TRAIN_USES_EXISTING_PEC_REFERENCES": False,
    "DATA_DOWNLOADS": 0,
    "PRODUCTION_CHANGE": False,
}
PRIMARY = "REAL_FATHOM_30_TO_INDEPENDENT_10"
A0 = "A0_CURRENT_UNET"
A1 = "A1_FULL_RESOLUTION_RESIDUAL_CNN"
L0 = "L0_M2_WEIGHTED_L1"
L1 = "L1_GEOMORPH_PHASE_OBJECTIVE"
CANDIDATES = {
    "M3_C0": [A0, L0],
    "M3_C1_OBJECTIVE": [A0, L1],
    "M3_C2_ARCH": [A1, L0],
    "M3_C3_ARCH_OBJECTIVE": [A1, L1],
}
PHASE = 64
MARGIN = 16
CORE = 128
SUPPORT = CORE + 2 * MARGIN
LOW = 0.1
ROBUST = 0.02
A0_COUNT = 24_448_913
NEXT_STAGE = "S02_I16A_M3_SOURCE_ACQUISITION_AND_QUALIFICATION"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], cwd=ROOT, text=True
    ).strip()


def authenticate_head():
    require(git("branch", "--show-current") == BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{BRANCH}") == HEAD, "WRONG_ORIGIN_TRACKING_REF")
    require(not git("diff", "--name-only", "HEAD", "--"), "TRACKED_WORKTREE_MUTATION")
    require(not git("diff", "--cached", "--name-only", "HEAD", "--"), "TRACKED_INDEX_MUTATION")


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def authenticate():
    authenticate_head()
    evidence = {}
    # Only these literal metadata paths are read. Manifest pointers are never followed.
    for relative, digest in HISTORICAL_SHA.items():
        path = DIAGNOSTICS / relative
        require(path.resolve() == path, f"REDIRECTED_EVIDENCE: {relative}")
        content = path.read_bytes()
        require(sha256(content) == digest, f"HISTORICAL_SHA_MISMATCH: {relative}")
        evidence[relative] = json.loads(content)

    require(CHECKPOINT.resolve() == CHECKPOINT, "REDIRECTED_M2_CHECKPOINT")
    with CHECKPOINT.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == M2_SHA, "M2_CHECKPOINT_SHA")
    i15 = evidence[f"{I15}/decision.json"]
    i16a = evidence[f"{I16A}/decision.json"]
    diag = evidence[f"{DIAG}/decision.json"]
    r1 = evidence[f"{R1}/result_manifest.json"]["decision"]
    r2 = evidence[f"{R2}/result_manifest.json"]["decision"]
    require(
        evidence[f"{R2}/decision.json"]
        == {**r2, "MERGE_GRIDLOCK_REMEDIATION_RESULT_SHA256": R2_SHA},
        "R2_DECISION_MISMATCH",
    )
    historical = {
        "I15_STATUS": i15["I15_STATUS"],
        "M2_PROXY_DECISION": i15["M2_PROXY_DECISION"],
        "I15_HOLDOUT_STATUS": i15["NEW_HOLDOUT_STATUS"],
        "I16A_STATUS": i16a["I16A_STATUS"],
        "TRANSFER_STATUS": i16a["TRANSFER_STATUS"],
        "I16A_DIAG_STATUS": diag["I16A_DIAG_STATUS"],
        "R1_REMEDIATION": r1["TILE_CONTEXT_REMEDIATION_DECISION"],
        "R2_REMEDIATION": r2["R2_REMEDIATION_DECISION"],
    }
    require(
        historical
        == {
            "I15_STATUS": "PASS",
            "M2_PROXY_DECISION": "ACCEPT_PROXY",
            "I15_HOLDOUT_STATUS": "CONSUMED_BY_I15",
            "I16A_STATUS": "FAIL",
            "TRANSFER_STATUS": "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID",
            "I16A_DIAG_STATUS": "PASS",
            "R1_REMEDIATION": "NO_ACCEPTABLE_CANDIDATE",
            "R2_REMEDIATION": "NO_ACCEPTABLE_CANDIDATE",
        },
        "HISTORICAL_STATUS_MISMATCH",
    )
    require(
        r1["I16A_R1_STATUS"] == r2["R2_R1_STATUS"] == "PASS"
        and r2["R1_RESULT_SHA256"] == HISTORICAL_SHA[f"{R1}/result_manifest.json"],
        "REMEDIATION_LINEAGE",
    )
    p4_name = "R2_P4_FOUR_PHASE_AVERAGE"
    require(
        not r1["ELIGIBLE_CANDIDATES"]
        and not r2["ELIGIBLE_CANDIDATES"]
        and len(r2["BOUNDARY_RESULTS"][p4_name]) == 9
        and set(r2["BOUNDARY_RESULTS"][p4_name].values()) == {"FAIL"}
        and r2["causal_evidence"]["oracle_persistent_ROIs"] == ["flat_land", "steep_rough"]
        and r2["INTRINSIC_RESIDUAL_GEOMORPHOLOGY_REMAINS"],
        "REMEDIATION_EVIDENCE_MISMATCH",
    )
    audit = evidence[f"{I16A}/model_audit_before.json"]["M2"]
    position = (audit["epoch"], audit["global_step"])
    require(
        position == (i15["M2_SELECTED_EPOCH"], i15["M2_SELECTED_GLOBAL_STEP"]) == (49, 3724),
        "M2_POSITION",
    )
    require(all(row["M2_CHECKPOINT_SHA256"] == M2_SHA for row in (i15, i16a, r1, r2)), "M2_LINEAGE")
    return {
        **historical,
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN_TRACKING_HEAD": HEAD,
        "BRANCH": BRANCH,
        "R2_RESULT_SHA256": R2_SHA,
        "M2_CHECKPOINT": CHECKPOINT.as_posix(),
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "M2_EPOCH": position[0],
        "M2_GLOBAL_STEP": position[1],
        "P4_GATE_F": "FAIL_9_OF_9",
        "ORACLE_PERIODICITY_WITHOUT_INTERNAL_TILING": r2["causal_evidence"][
            "oracle_persistent_ROIs"
        ],
        "INTERIOR_GEOMORPHOLOGY_FAILURE_REMAINS": True,
        "historical_metadata_sha256": HISTORICAL_SHA,
    }


def phase_core_slices():
    """Shared core in each view's local row/column coordinates, half open."""
    return (
        (MARGIN + PHASE, MARGIN + CORE),
        (MARGIN, MARGIN + CORE - PHASE),
    )


def synthetic_auxiliary_terms(pred_m, base, truth, valid, scales):
    """Differentiable equation reference on two synthetic 160x160 supports."""
    import torch

    core = slice(MARGIN, MARGIN + CORE)
    p = pred_m[:, core, core]
    b = base[:, core, core]
    t = truth[:, core, core]
    v = valid[:, core, core]
    sr = b + p
    zero = p[v].sum() * 0

    def scaled_mean(values, scale):
        return values.mean() / scale if values.numel() else zero

    gradient, order = [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        center = (slice(None), slice(0, CORE - dr), slice(max(0, -dc), CORE - max(0, dc)))
        neighbor = (slice(None), slice(dr, CORE), slice(max(0, dc), CORE + min(0, dc)))
        pair = v[center] & v[neighbor]
        dt = t[neighbor][pair] - t[center][pair]
        ds = sr[neighbor][pair] - sr[center][pair]
        if dr == 0 or dc == 0:
            gradient.append((ds - dt).abs())
        robust = dt.abs() > ROBUST
        # Reverse directed edges have the same hinge, so counting each once preserves the mean.
        order.append((ROBUST - dt[robust].sign() * ds[robust]).clamp_min(0))

    canonical, shifted = (slice(*bounds) for bounds in phase_core_slices())
    shared = valid[0, canonical, canonical] & valid[1, shifted, shifted]
    require(bool(shared.any()), "EMPTY_SHARED_PHASE_CORE")
    delta = pred_m[0, canonical, canonical][shared] - pred_m[1, shifted, shifted][shared]
    return {
        "L_identity": scaled_mean(p[v & ((t - b).abs() <= LOW)].abs(), scales["S_identity"]),
        "L_gradient": scaled_mean(torch.cat(gradient), scales["S_gradient"]),
        "L_neighbor_order": scaled_mean(torch.cat(order), scales["S_order"]),
        "L_phase_consistency": delta.abs().mean() / scales["S"],
    }


def data_contract():
    return {
        "schema": "m3_data_requirements.v1",
        "primary": PRIMARY,
        "task": "REAL_FATHOM_30_TO_REFERENCE_10_RESIDUAL",
        "missing_qualified_source": "M3_REAL_SUPERVISION=BLOCKED",
        "source_qualification": {
            "new_independent_bare_earth_elevation_required": True,
            "native_pixel_size_max_m_each_axis": 10,
            "require": [
                "authenticated provenance, dates, horizontal CRS and horizontal units",
                "vertical units, vertical datum and vertical uncertainty or precision metadata",
                "nodata semantics and quality masks",
                "documented license authorizing scientific use",
                "overlap with deployment Fathom and deterministic Sentinel coverage",
            ],
            "independence": "Reject Fathom derivatives or targets known to share elevation source "
            "lineage with deployment Fathom in the overlap. Record and qualify lineage explicitly.",
            "allowed_vertical_datum": [
                "same authenticated vertical datum",
                "deterministic authenticated conversion to Fathom datum",
            ],
            "conversion": "Convert units to meters and apply the pinned datum transform to native "
            "cell elevations before T10 construction. Freeze transform, grid hashes, software, "
            "epoch and uncertainty. Block unknown or out-of-grid transformations.",
            "incompatible_or_unknown_datum": "SOURCE_BLOCKED_VERTICAL_DATUM",
            "fitted_tile_offsets": False,
        },
        "grid": {
            "pixel_size_m": 10,
            "orientation": "north up",
            "crs": "One meter-based projected CRS per group. Freeze CRS and alignment from "
            "metadata before residuals. Use a 10m lattice anchored at CRS origin.",
            "T10": "Exact valid-cell copy on coincident grids, otherwise strict-valid "
            "area-weighted mean over full destination cell (overlap areas in target CRS). "
            "Use float64 accumulation and block a cell with uncovered or invalid "
            "contributing area. "
            "For aligned integer ratios use arithmetic mean over all native cells.",
            "target_sharpening": False,
            "target_cubic_interpolation": False,
            "F30": "Actual deployment Fathom ~30m bytes, version and source windows authenticated",
            "B10": "Bilinear F30 directly to exact T10 pixel centers with complete nonzero-weight "
            "valid source stencil. No intermediate raster or fill across invalid stencil.",
            "R_target": "T10 - B10",
            "B0": "B10",
            "SR_pred": "B10 + P_m",
            "output_valid": "Fathom B10 validity only. T10 mask applies to supervision/evaluation.",
            "truth_valid": "B10 valid AND T10 valid; spectral nodata does not change this mask",
        },
        "splits": {
            "names": ["M3_TRAIN", "M3_DEV", "M3_CONFIRM"],
            "unit": "geographic source groups assigned before patch creation",
            "no_random_patch_split": True,
            "leakage_checks": "Disjoint geographic reference polygons and contributing Fathom "
            "source-space windows including bilinear stencil and all support/phase halos. "
            "Use a 2.24 km inter-split geographic buffer where feasible and record any waiver "
            "before materialization. Overlap is disqualifying regardless of buffer.",
            "receipts": "Hash exact polygons, grids, block IDs, source footprints, split "
            "assignment and ordered sample inventory. Group overlapping acquisitions "
            "before split assignment.",
            "terrain_coverage_attempt": [
                "flat/low-relief",
                "moderate slope",
                "steep/rough",
                "valley-like",
                "water/coastal",
            ],
            "unsupported_terrain": "Report gaps without manufacturing balance",
            "min_train_groups": 2,
            "min_dev_groups": 6,
            "min_confirm_groups": 2,
            "min_blocks_each_of_dev_and_confirm": 8,
            "confirm_sealed": True,
            "confirm_release": "Only after one candidate, horizon, checkpoint, loss, normalization "
            "and inference geometry plus scorer and inventory have been frozen.",
            "historical_nine_rois": "HISTORICAL_DEVELOPMENT_DIAGNOSTIC_ONLY",
            "historical_roi_overlap_excluded_from_primary_splits": True,
        },
        "pec": {
            "reserved_roots": [
                "D:/teste_fathom_SR/referencias/amapa/",
                "D:/teste_fathom_SR/referencias/rio_grande_do_sul/",
            ],
            "forbidden_roles": [
                "TRAIN",
                "DEV",
                "CONFIRM",
                "normalization",
                "loss calibration",
                "architecture selection",
                "checkpoint selection",
            ],
            "exclude_geographic_footprints_using_metadata_only": True,
            "elevation_values_blinded": True,
            "release": "Post-CONFIRM pass and historical regression, with the candidate frozen",
        },
        "proxy": {
            "role": "AUXILIARY_SCALE_RECURSIVE_SUPERVISION",
            "allowed": "Only previously used TRAIN/DEV portions under exact historical contracts",
            "i15_holdout": "CLOSED",
            "used_in_four_candidate_matrix": False,
        },
        "input": {
            "channels": ["B10", "Red", "Green", "Blue", "NIR", "NDVI", "DEM validity mask"],
            "sentinel": {
                "collection": "sentinel-2-l2a",
                "bands": ["B04", "B03", "B02", "B08"],
                "policy": "Reuse I09 complete paginated search, date/cloud/asset checks and stable "
                "cloud-cover/datetime/id ascending sort. Freeze one item per metadata-defined "
                "block before any residuals. Reject insufficient coverage of this item. "
                "No mosaicking, SCL masking, coverage ranking or fallback.",
                "interval_utc": "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z",
                "cloud_cover_max_pct": 30,
                "minimum_joint_asset_coverage_of_b10_valid_pct": 95,
                "alignment": "I09 bilinear alignment to exact T10 grid",
                "reflectance_factor_once": 0.0001,
                "offset": 0,
                "ndvi": "(NIR - Red) / (NIR + Red + 1e-6)",
                "clipping": False,
                "item_reuse": "Permitted only across spatially non-overlapping split footprints",
            },
            "dem_mask": {"valid": 1, "invalid": 0, "preserve_native_invalid_patterns": True},
            "normalization": {
                "fit_split": "M3_TRAIN",
                "support": "Unique canonical supervised-core cells. Fit B10 on B10 valid, "
                "reflectance on its band-valid cells, NDVI on Red/NIR joint validity. "
                "Accumulate float64, population mean/std. Reject missing or zero std "
                "for channels 1–6.",
                "invalid_fill": "Invalid channels 1–6 get zero after normalization. Keep mask "
                "unstandardized with INPUT_MEAN[6]=0 and INPUT_STD[6]=1.",
                "target_scale_fit_split": "M3_TRAIN",
                "target_scale_m": "sqrt(mean(R_target**2)) on unique canonical truth-valid cores. "
                "Block zero/nonfinite scale. No historical statistics reused.",
                "persist_with_sha256": ["INPUT_MEAN", "INPUT_STD", "TARGET_SCALE"],
            },
        },
        "monitoring": {
            "input_by_split": "Per channel valid fraction, mean, std, q01/q05/q50/q95/q99 and "
            "fractions |z|>3 and |z|>5 using TRAIN normalization. Report raw binary mask "
            "statistics.",
            "target_by_split": "Truth-valid residual mean, mean_abs, std, min/max, "
            "q01/q05/q50/q95/q99, exact-zero and |R|<=0.1 fractions overall and by terrain regime.",
            "confirm_statistics": "Only after authorized one-shot opening",
        },
    }


def a1_parameter_count(width, blocks):
    # Biased 3x3 stem/head, two biased width-to-width 3x3 convolutions per block.
    return 73 * width + 1 + 2 * blocks * (9 * width**2 + width)


def architecture_contract():
    blocks = 20
    width = min(
        range(8, 513, 8),
        key=lambda value: (abs(a1_parameter_count(value, blocks) - A0_COUNT), value),
    )
    count = a1_parameter_count(width, blocks)
    require(0.5 * A0_COUNT <= count <= 1.5 * A0_COUNT, "A1_CAPACITY_OUT_OF_BAND")
    return {
        "schema": "m3_architecture_contract.v1",
        "input_shape": ["N", 7, SUPPORT, SUPPORT],
        "output_shape": ["N", 1, SUPPORT, SUPPORT],
        "output_semantics": "Unbounded normalized residual. P_m = output * TARGET_SCALE.",
        A0: {
            "class": "segmentation_models_pytorch.Unet",
            "smp_version": "0.5.0",
            "kwargs": {
                "encoder_name": "resnet34",
                "encoder_depth": 5,
                "encoder_weights": None,
                "decoder_channels": [256, 128, 64, 32, 16],
                "decoder_use_norm": "batchnorm",
                "decoder_attention_type": None,
                "decoder_interpolation": "nearest",
                "in_channels": 7,
                "classes": 1,
                "activation": None,
                "aux_params": None,
            },
            "trainable_parameters": A0_COUNT,
            "spatial_audit": {
                "encoder_sizes_px": [160, 80, 40, 20, 10, 5],
                "stem": "7x7 stride-2 pad-3 convolution, then 3x3 stride-2 pad-1 max pool",
                "stage1": "Both 3x3 convolutions in each of 3 basic blocks use stride 1, pad 1.",
                "stages2_to_4": "First block uses stride 2 in the first 3x3 pad-1 convolution "
                "and stride 2 in its 1x1 pad-0 shortcut. All other 3x3 use stride 1, pad 1. "
                "Stage block counts 4, 6, 3. No average pool or classifier.",
                "decoder_sizes_px": [10, 20, 40, 80, 160],
                "decoder": "Five nearest interpolations to encoder spatial sizes. Concatenate "
                "same-size skip in first four blocks, then two 3x3 stride-1 pad-1 convolutions "
                "with BatchNorm/ReLU per block. No skip in last block.",
                "head": "3x3 stride-1 pad-1 convolution",
                "other": "BatchNorm, ReLU, identity, additions and concatenation preserve H/W.",
            },
        },
        A1: {
            "width": width,
            "blocks": blocks,
            "trainable_parameters": count,
            "parameter_count_formula": "73*w + 1 + 2*b*(9*w*w + w)",
            "capacity_policy": "Fix b=20 and choose w from 8..512 step 8 minimizing absolute "
            "distance to A0 parameter count, tie to smaller width. Require [0.5,1.5] times A0.",
            "convolution": {"kernel": 3, "stride": 1, "padding": 1, "dilation": 1, "bias": True},
            "stem": "x = Conv3x3(7,w)(input)",
            "block": "x = x + 0.1 * Conv3x3(w,w)(ReLU(Conv3x3(w,w)(x)))",
            "head": "output = Conv3x3(w,1)(x)",
            "padding": "zeros",
            "allowed_operations": ["same-size Conv2d", "ReLU", "scalar multiplication", "add"],
            "forbidden_operations": [
                "downsampling",
                "upsampling",
                "pooling",
                "interpolation",
                "transposed convolution",
                "pixel shuffle",
                "spatial crop",
            ],
            "receptive_field_max_px": 85,
            "infeasible": "A1_TECHNICALLY_INFEASIBLE",
            "infeasibility_action": "Stop architecture finalization for explicit redesign. "
            "Preserve the preregistered width/depth. Do not add a substitute candidate.",
        },
        "causal_question": "Does changing the resolution hierarchy affect error periodicity "
        "on matched real supervision? The intervention is the architecture family.",
        "pre_training_audit": {
            "inputs": ["constant", "plane", "impulse", "checker pattern", "sinusoidal modes"],
            "sinusoidal_periods_px": [16, 32, 128, 160],
            "checks": "Verify layer sizes, parameter counts, deterministic output shape, center "
            "alignment, support/phase registration and response to the synthetic patterns. "
            "For A1 additionally verify interior integer translation on aligned common support.",
            "purpose": "Synthetic/static integrity and frequency characterization only",
            "memory_probe": "Before training and DEV, on the frozen device profile both A1 "
            "objectives with the exact paired batch and float32 backward/Adam memory. "
            "Use synthetic tensors with no scientific data. Any failure stops finalization.",
        },
    }


def loss_contract():
    return {
        "schema": "m3_loss_contract.v1",
        "low_threshold_m_inclusive": LOW,
        "neighbor_threshold_m_exclusive": ROBUST,
        "phase_offset_row_col_px": [PHASE, PHASE],
        "normalization_fit_split": "M3_TRAIN",
        "precision": "Compute physical residual membership from float64(T10) - float64(B10). "
        "Normalized target and model output float32; weighted accumulation float64 as M2.",
        "definitions": {
            "S": "TARGET_SCALE in meters",
            "p": "normalized network output",
            "y": "float32(R_target / S)",
            "P_m": "S * p",
            "SR_pred": "B10 + P_m",
            "V": "truth-valid pixels from both supervised cores, flatten view/row/col",
            "G": "valid right and down pairs entirely inside either supervised core",
            "O": "valid directed pairs over all 8 offsets within either core with abs(dT)>0.02m",
            "dT": "T10[neighbor] - T10[center]",
            "dSR": "SR_pred[neighbor] - SR_pred[center]",
            "H": "truth-valid shared physical core pixels, paired one-to-one",
        },
        L0: {
            "reference": "scripts/design_sr_proxy_m2_loss.py::weighted_l1",
            "equation": "sum_V(w * abs(p-y)) / sum_V(w)",
            "weight": "W_LOW if abs(R_target)<=0.1m else W_HIGH",
            "train_only": {
                "P_LOW": "N_LOW / N_VALID",
                "P_HIGH": "N_HIGH / N_VALID",
                "W_LOW": "0.5 / P_LOW",
                "W_HIGH": "0.5 / P_HIGH",
                "domain": "Unique canonical truth-valid TRAIN core pixels",
                "empty_domain": "Block TRAIN if either corpus domain is empty.",
            },
        },
        L1: {
            "equation": "sum(coefficient[term] * normalized_term)",
            "coefficients": {
                "L_residual": 1.0,
                "L_identity": 0.25,
                "L_gradient": 0.25,
                "L_neighbor_order": 0.125,
                "L_phase_consistency": 0.25,
            },
            "equations": {
                "L_residual": "L0",
                "L_identity": "mean_V_low(abs(P_m)) / S_identity",
                "L_gradient": "mean_G(abs(dSR - dT)) / S_gradient",
                "L_neighbor_order": "mean_O(relu(0.02m - sign(dT)*dSR)) / S_order",
                "L_phase_consistency": "mean_H(abs(P_m_canonical - P_m_shifted)) / S",
            },
            "scales": {
                "S_identity": "max(0.01m, sqrt(mean_V_low(R_target**2)))",
                "S_gradient": "max(0.01m, mean_G(abs(dT)))",
                "S_order": "max(0.01m, mean_O(abs(dT)))",
                "S": "Same TRAIN-only residual RMS as TARGET_SCALE",
                "support": "Unique canonical TRAIN cores, edges internal to each core. "
                "Block loss calibration if a required domain is empty/nonfinite.",
            },
            "empty_per_batch": "Identity, gradient and order contribute differentiable zero "
            "when their batch masks are empty. Reject meta-samples with empty H or either core. "
            "Fail any nonfinite eligible quantity or L0 with empty V.",
            "forbidden": [
                "adversarial or GAN loss",
                "image-network perceptual loss",
                "generic predicted residual smoothing",
                "blind suppression of output FFT bins",
            ],
        },
        "phase_mapping": {
            "canonical_support_origin": [0, 0],
            "shifted_support_origin": [PHASE, PHASE],
            "shared_core_half_open_per_axis": list(phase_core_slices()),
            "shared_shape_px": [CORE - PHASE, CORE - PHASE],
            "mask": "Intersection of both views' registered truth validity",
            "interpretation": "64px is a multiple of A0's 32px total stride, so this shift "
            "tests crop/tile context at fixed encoder lattice phase. The separate error "
            "periodicity gate still tests 16px and 32px wavelengths.",
        },
    }


def training_contract():
    return {
        "candidate_matrix": CANDIDATES,
        "contrasts": {
            "objective_at_A0": "C1 - C0",
            "architecture_at_L0": "C2 - C0",
            "interaction": "(C3 - C2) - (C1 - C0)",
            "supervision": "Fixed real corpus in 2x2. M2 is historical comparison only. "
            "Its different corpus prevents attributing M2/M3 differences to any single factor.",
        },
        "identical_across_candidates": [
            "TRAIN/DEV manifests",
            "tensors and view order",
            "normalization",
            "target scale",
            "augmentation",
            "batch policy",
            "optimizer",
            "seed and horizon policy",
        ],
        "initialization": "FROM_SCRATCH",
        "pretrained_weights": False,
        "m2_initialization": False,
        "optimizer": {
            "name": "Adam",
            "lr": 0.0001,
            "betas": [0.9, 0.999],
            "eps": 1e-8,
            "weight_decay": 0,
            "amsgrad": False,
            "foreach": False,
            "fused": False,
            "schedule": "constant",
        },
        "seed": 42,
        "randomness": "Seed Python, NumPy PCG64 and torch with 42. Fresh PCG64(42+epoch) "
        "for epoch shuffle of frozen TRAIN order (epoch starts at 1). Match initialization "
        "hash within each architecture. Enforce deterministic operations on one common "
        "frozen device/software profile. No mixed precision.",
        "batch": "One ordered paired meta-sample per optimizer step (2 supports in one batch). "
        "Both views contribute supervised pixels for all four. Only L1 uses paired differences. "
        "Same canonical population for all TRAIN statistics, so phase overlap is not refit.",
        "patch_geometry": {
            "meta_px": SUPPORT + PHASE,
            "support_px": SUPPORT,
            "core_px": CORE,
            "core_margin_px": MARGIN,
            "canonical_core_stride_px": CORE,
            "train_meta_origin": "Start at canonical core lattice (128*k,128*j) minus 16px. "
            "Enumerate in row-major order by group/block and keep only complete 224px footprints "
            "inside the qualified TRAIN group. Require nonempty truth-valid cores and shared H.",
            "augmentation": "NONE",
            "vertical_noise": False,
        },
        "max_epochs": 50,
        "early_stop_patience": 7,
        "early_stop_min_delta_m": 0,
        "early_stop_metric": "Strict decrease of equal-block DEV MAE against T10, checked "
        "after each epoch. Earliest on exact tie. Stop after 7 consecutive nonimprovements.",
        "checkpoint": "Keep the earliest minimum-macro-MAE epoch per candidate. Apply all hard "
        "DEV gates once to that epoch and do not fall back to another checkpoint. "
        "No candidate-specific horizon extension or optimizer changes.",
        "conditioning": {"waterbody_leveling": False, "drainage_burn_breach_fill": False},
    }


def selection_contract():
    return {
        "schema": "m3_selection_contract.v1",
        "baseline": "B0 = B10; score B0 and SR_pred against the same T10 and mask",
        "evaluation_geometry": {
            "block_px": 640,
            "block_policy": "Freeze disjoint 640x640 full blocks on the canonical 128px lattice "
            "before candidate evaluation. Score every admitted block in each split.",
            "tile_policy": "128px stride/core, 160px input support, 16px symmetric halo. "
            "Write each pixel from its unique core; crop exterior cores to the group extent. "
            "Pad missing support with normalized zeros and DEM mask=0. No feather, phase average, "
            "residual rejection, or conditioning in this research design.",
            "canonical_phase_row_col_px": [0, 0],
            "control_phase_row_col_px": [PHASE, PHASE],
            "control_policy": "Tile the same group extent using the translated infinite core "
            "lattice and include all cores intersecting the extent. Use every frozen evaluation "
            "block.",
            "support_qualification": "Require 64 complete truth-valid transects per axis, "
            "supported canonical boundary stencils and distance bins, valid structural stencils "
            "and nonempty truth-robust hydro support overall and in the interior per block. "
            "Check DEV support at corpus qualification. Freeze CONFIRM block IDs by metadata "
            "before opening and check their truth support inside the one-shot evaluation. "
            "Missing frozen support at scoring is FAIL; do not replace or drop frozen blocks.",
        },
        "dev_gates": {
            "accuracy": {
                "macro": "Unweighted arithmetic mean of per-block metrics. Per-block MAE and RMSE "
                "use paired truth-valid pixels. Require both macro MAE and macro RMSE < B0.",
                "median_relative_mae_improvement_min": 0.05,
                "relative_mae_improvement": "(MAE_B0 - MAE_candidate) / MAE_B0 over positive "
                "B0 blocks only; require at least one such block.",
                "fraction_blocks_strictly_improved_mae_min": 0.70,
                "strict_improvement_denominator": "All frozen blocks, including exact B0 zero.",
                "bootstrap": {
                    "replicates": 10000,
                    "seed": 42,
                    "rng": "NumPy Generator(PCG64)",
                    "unit": "Sample N geographic group IDs with replacement from sorted N IDs; "
                    "carry all paired block deltas in each drawn group, including multiplicity. "
                    "Average block MAE_candidate - MAE_B0 without pixel weights.",
                    "ci": "Linear percentiles [2.5,97.5] on replicate means",
                    "ci95_upper_bound_max_m": 0,
                },
                "exact_zero": "Freeze applicability per block from metadata-only exact-value "
                "precision and co-registration qualification, before candidate scoring. "
                "Where applicable, require exact candidate MAE=0 if B0 MAE=0. Otherwise "
                "report NOT_APPLICABLE. Do not round values or create zero blocks.",
            },
            "structural": {
                "operators": "scripts/establish_sr_scientific_baseline.py::derived",
                "metrics": ["slope", "roughness", "curvature", "local_relief_3x3"],
                "rule": "For each block and metric, MAE of derived SR vs derived T10 must be "
                "<= 1.02 times MAE of derived B0 vs derived T10, on identical finite complete "
                "stencils. An exactly zero baseline requires exactly zero candidate error.",
                "max_relative_regression": 0.02,
            },
            "hydro_gate_e": {
                "truth_robust": "Complete valid 3x3 with abs(T_neighbor - T_center)>0.02m "
                "for all 8 neighbors, and at least one lower truth neighbor.",
                "new_robust_pit": "Truth-robust cell with every product neighbor strictly higher.",
                "downslope_order_loss": "Truth-robust cell with no lower product neighbor "
                "among the neighbors that are lower in truth. Product ties count as loss.",
                "rule": "For each event count, candidate <= B0 per block and again within "
                "the interior subset (>=32 px from canonical seams and group exterior). "
                "Report counts, rates and denominators for interior and near seam/exterior. "
                "The same T10 truth masks score both products.",
                "inversions_for_ranking": "Sum candidate downslope_order_loss over all blocks.",
            },
            "periodicity_gate_f": {
                "signal": "Error E_candidate=SR_pred-T10 and E_B0=B0-T10",
                "operators": [
                    "scripts/establish_sr_scientific_baseline.py::frequencies",
                    "scripts/establish_sr_scientific_baseline.py::boundary_metrics",
                    "scripts/ablate_sr_tiling_merge.py::periodicity",
                    "scripts/ablate_sr_tiling_merge.py::seam_comparison",
                ],
                "periods_px": [16, 32, 128, 160],
                "axes": ["x", "y"],
                "mode_amplitude_rule": "Use complete paired length-640 transects, linear detrend "
                "and Hann. For each exact DFT bin, compare sqrt(mean power / 640) using the "
                "historical operator. Candidate minus B0 <=0.01m at every axis/block/period.",
                "max_mode_amplitude_increase_m": 0.01,
                "boundary_rule": "Apply historical seam_comparison with q=0.01m on error, "
                "at canonical core boundaries per axis jointly and individually. Require "
                "supported PASS for each; seam and first-difference bin increases <=0.02m/px, "
                "derivative-jump increase <=0.04m/px. Require both boundary and PSD PASS.",
            },
            "phase_consistency": {
                "statistic": "Per block compare abs(P_m canonical - P_m shifted) on the same "
                "truth-valid physical pixels. Linear p95 and arithmetic mean. Both must pass "
                "in each frozen block. Rank by mean of per-block p95.",
                "max_mean_abs_m": 0.02,
                "max_p95_abs_m": 0.10,
                "threshold_source": "Fixed design tolerance in physical meters, before DEV",
            },
            "identity": {
                "domain": "All truth-valid DEV LOW pixels; require nonempty support in the split.",
                "statistic": "Pooled mean and linear p95 of abs(P_m); report p50/p90/p95/p99.",
                "max_mean_abs_m": 0.05,
                "max_p95_abs_m": LOW,
            },
            "technical": {
                "required": [
                    "finite valid predictions and losses",
                    "preserved deployment DEM nodata",
                    "complete exactly-once core coverage",
                    "bit-identical repeat inference on both phases in the same frozen environment",
                    "identical grids and masks",
                    "zero optimizer anomalies",
                    "checkpoint/contract/input hash authentication",
                ],
            },
        },
        "eligibility": "Every frozen hard gate must pass. Undefined required support fails closed.",
        "no_eligible": {
            "M3_SELECTION": "NO_ACCEPTABLE_CANDIDATE",
            "NEXT_STAGE": "M3_FAILURE_DIAGNOSIS",
            "confirm_remains_sealed": True,
        },
        "lexicographic_ascending": [
            "equal_block_DEV_MAE",
            "equal_block_DEV_RMSE",
            "periodicity_failure_endpoint_count",
            "truth_referenced_hydro_inversion_count",
            "equal_block_phase_p95",
            "canonical_forward_MACs_per_160px_support",
            "conceptual_departure_rank",
        ],
        "departure_rank": dict(zip(CANDIDATES, range(4), strict=True)),
        "compute_cost": "Count convolution MACs on one 160x160 support including projections; "
        "multiply output elements by kernel area and input channels per group. "
        "Freeze before candidate evaluation.",
        "confirm": {
            "required": True,
            "sealed_until_selected_candidate_freeze": True,
            "freeze": [
                "one checkpoint",
                "one architecture",
                "one loss contract",
                "one normalization and target scale",
                "one training horizon",
                "one inference geometry",
                "confirmation manifest and scorer hashes",
            ],
            "evaluations": 1,
            "gates": "Apply the same frozen DEV gates to unseen M3_CONFIRM groups without refit, "
            "using the sealed training audit for optimizer/lineage. Require all to pass.",
            "on_fail": "Stop before historical regression and PEC. No alternate candidate, "
            "epoch, retraining, coefficients or threshold changes using this confirmation.",
            "on_pass": "Run historical nine-ROI regression with the frozen model, then PEC.",
            "historical_nine_role_after_pass": "HISTORICAL_REGRESSION_SUITE",
            "pec_opening": "Only after selection, frozen model/checkpoint and CONFIRM PASS "
            "followed by historical regression. Opening consumes independence for any "
            "subsequent model/threshold tuning; such work requires fresh independent PEC.",
        },
    }


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def package(baseline):
    files = {
        "m3_data_requirements.json": encode(data_contract()),
        "m3_architecture_contract.json": encode(architecture_contract()),
        "m3_loss_contract.json": encode(loss_contract()),
        "m3_selection_contract.json": encode(selection_contract()),
    }
    contract_hashes = {name: sha256(data) for name, data in files.items()}
    decision = {
        "M3_R0_STATUS": "PASS_DESIGN_ONLY",
        **baseline,
        **CLOSURE,
        **ISOLATION,
        "PRIMARY_M3_SUPERVISION": PRIMARY,
        "M3_REAL_SUPERVISION_QUALIFICATION": "PENDING_SOURCE_QUALIFICATION",
        "ARCHITECTURE_COUNT": 2,
        "ARCHITECTURES": [A0, A1],
        "OBJECTIVE_COUNT": 2,
        "OBJECTIVES": [L0, L1],
        "M3_CANDIDATE_COUNT": len(CANDIDATES),
        "M3_CANDIDATES": list(CANDIDATES),
        "M3_CONFIRM_REQUIRED": True,
        "M3_CONFIRM_ONE_SHOT": True,
        "M3_LOSS_CONTRACT_SHA256": contract_hashes["m3_loss_contract.json"],
        "NEXT_STAGE": NEXT_STAGE,
    }
    manifest = "m3_retraining_design.json"
    files[manifest] = encode(
        {
            "schema": "m3_retraining_design.v1",
            "decision": decision,
            "contracts_sha256": contract_hashes,
            "training": training_contract(),
            "claim_limit": "Preregistered methodology after failed real transfer and remediation. "
            "No M3 accuracy, periodicity, or production performance has been established.",
        }
    )
    decision = {**decision, "M3_RETRAINING_DESIGN_SHA256": sha256(files[manifest])}
    files["decision.json"] = encode(decision)
    return files, decision


def verify_package(out, files):
    require(out.resolve() == out, "REDIRECTED_DESIGN_RUN")
    require({path.name for path in out.iterdir()} == files.keys(), "DESIGN_FILE_SET_MISMATCH")
    for name, content in files.items():
        path = out / name
        require(path.resolve() == path, f"REDIRECTED_CONTRACT: {name}")
        require(path.read_bytes() == content, f"DESIGN_CONTENT_MISMATCH: {name}")


def write_package(out, files):
    require(out.resolve() == out, "REDIRECTED_DESIGN_RUN")
    require(not out.exists(), "REFUSE_EXISTING_RUN_USE_VERIFY")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Publish only a complete run. Staging is on the same filesystem as the result.
    with TemporaryDirectory(dir=out.parent) as staging:
        run = Path(staging) / out.name
        run.mkdir()
        for name, content in files.items():
            (run / name).write_bytes(content)
        run.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Create the exclusive run01 package.")
    mode.add_argument("--verify", action="store_true", help="Authenticate the package read-only.")
    args = parser.parse_args()
    try:
        files, decision = package(authenticate())
        if args.write:
            write_package(OUT, files)
        verify_package(OUT, files)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"M3_R0_AUTHENTICATION_FAILED: {error}\n")
    print(encode(decision).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
