#!/usr/bin/env python3
"""Freeze the I16A-R0 design. This module has no model or real-raster reader."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from statistics import fmean

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTICS = ROOT / "outputs/diagnostics"
I16A = DIAGNOSTICS / "S02-I16A-real-30-to-10-transfer/run01"
DIAG = DIAGNOSTICS / "S02-I16A-transfer-failure-diagnosis/run01"
OUT = DIAGNOSTICS / "S02-I16A-R0-tile-context-remediation-design/run01"
REPORT = ROOT / "docs/V1_1_S02_TILE_CONTEXT_REMEDIATION_DESIGN.md"
CONTRACT = "tile_context_remediation_contract.json"
HEAD = "190d112075929ee24e0317192c9ef8eacdf3bf96"
PARENT = "d789909305bb9a2803cd5fc5cb2fb4df2f55e784"
I16A_PARENT = "6eb279e20443618d338adeb5fa10d332dc0abb82"
BRANCH = "feature/hydrology-sr-v1.1"
CHECKPOINT = Path("D:/teste_fathom_SR/S02-I14B/run01/selected_checkpoint.pt")
M2_SHA = "1d12f853222cbf5783c7efc054df9adce8bf444f08b84abd957744651a73ae5f"
TARGET_SCALE = 3.276184347757525
NEXT_STAGE = "S02_I16A_R1_TILE_CONTEXT_REMEDIATION_EVALUATION"
PRIMARY = "TILE_CONTEXT_DEPENDENCE"
SECONDARY = "INTRINSIC_RESIDUAL_GEOMORPHOLOGY"
SEALS = {
    I16A: "7cff99940c7257eb6f6e4f4c00bf30ae0a7de85910df334dd8c124ab195b4ecb",
    DIAG: "6913f3267ada97ace01ff487e3845248a7bdb3f9df326c38c89dd7dac5a10137",
}
HYPOTHESES = {
    "H1_SCALE_EXTRAPOLATION_FAILURE": "PARTIALLY_SUPPORTED",
    "H2_TILE_CONTEXT_FAILURE": "SUPPORTED",
    "H3_INTRINSIC_RESIDUAL_GEOMORPHOLOGY_FAILURE": "SUPPORTED",
    "H4_INPUT_DOMAIN_SHIFT": "PARTIALLY_SUPPORTED",
    "H5_ADAPTER_COMPOSITION_MISMATCH": "NOT_SUPPORTED",
}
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
HYDRO = {
    "TOTAL_NEW_ROBUST_PITS": 757,
    "TOTAL_ROBUST_DOWNSLOPE_LOSSES": 757,
    "INTERIOR_NEW_ROBUST_PITS": 148,
    "INTERIOR_ROBUST_DOWNSLOPE_LOSSES": 148,
}
TECHNICAL = {
    "NONFINITE_VALID_OUTPUT_COUNT": 0,
    "NODATA_MISMATCH_PIXELS": 0,
    "DETERMINISM_STATUS": "PASS",
    "MODEL_CHECKPOINT_SHA": M2_SHA,
    "PRODUCTION_CHANGE": False,
    "REFERENCES_BLINDED": True,
}
ISOLATION = {
    "REAL_MODEL_FORWARDS": 0,
    "I15_NEW_FORWARDS": 0,
    "OPTIMIZER_STEPS": 0,
    "REFERENCE_VALUES_BLINDED": True,
    "REFERENCE_USED": False,
    "PRODUCTION_CHANGE": False,
    "TRAINING_EXECUTED": False,
    "I15_DATA_ACCESS": False,
    "CANDIDATE_SELECTED": False,
    "I16B_WATERBODY_LEVELING": "BLOCKED",
    "I16C_DRAINAGE_CONDITIONING": "BLOCKED",
}
RULE = [
    "equal_ROI_macro_max_supported_seam",
    "equal_ROI_macro_mean_paired_seam_increase_vs_LEGACY",
    "total_pits_plus_downslope_loss",
    "interior_pits_plus_downslope_loss",
    "relative_compute_cost",
    "absolute_support_delta_plus_absolute_core_delta_vs_C0",
]
OPERATOR_FILES = (
    "scripts/evaluate_sr_real_transfer.py",
    "scripts/diagnose_sr_real_transfer_failure.py",
    "scripts/ablate_sr_tiling_merge.py",
    "scripts/establish_sr_scientific_baseline.py",
    "scripts/train_sr_proxy_m1.py",
    "scripts/build_sr_proxy_corpus.py",
    "src/dtm_sr/application/processing/tiling.py",
    "src/dtm_sr/application/processing/residual_acceptance.py",
)


@dataclass(frozen=True)
class Geometry:
    name: str
    support: int
    core: int

    @property
    def margin(self):
        return (self.support - self.core) // 2

    @property
    def area_ratio(self):
        return Fraction(self.support**2, self.core**2)

    @property
    def cost(self):
        return self.area_ratio / GEOMETRIES[0].area_ratio

    @property
    def distance(self):
        base = GEOMETRIES[0]
        return abs(self.support - base.support) + abs(self.core - base.core)

    def record(self, feasible):
        return {
            "id": self.name,
            "family": self.name[0],
            "support": self.support,
            "core": self.core,
            "stride": self.core,
            "context_margin": self.margin,
            "support_overlap": 2 * self.margin,
            "support_area_over_core_area": float(self.area_ratio),
            "relative_cost_vs_C0": float(self.cost),
            "exact_relative_cost": str(self.cost),
            "geometry_delta_vs_C0": self.distance,
            "technical_status": "FEASIBLE" if feasible else "TECHNICALLY_INFEASIBLE",
        }


GEOMETRIES = (
    Geometry("C0_CURRENT", 160, 128),
    Geometry("A1_CORE96", 160, 96),
    Geometry("A2_CORE64", 160, 64),
    Geometry("B1_SUPPORT192", 192, 128),
    Geometry("B2_SUPPORT256", 256, 128),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def write(path, value):
    with path.open("xb") as stream:
        stream.write(encode(value))


def git(*args):
    safe = f"safe.directory={ROOT.as_posix()}"
    return subprocess.check_output(["git", "-c", safe, *args], cwd=ROOT, text=True).strip()


def authenticate_head():
    require(git("branch", "--show-current") == BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(git("rev-parse", "HEAD^") == PARENT, "WRONG_PARENT")
    require(not git("diff", "HEAD", "--name-only"), "TRACKED_MUTATION")
    require(not git("diff", "--cached", "--name-only"), "INDEX_MUTATION")


def sealed_metadata(root, names):
    """Read only the allowlisted JSONs after checking them against the pinned seal."""
    seal = root / "final_seal.json"
    require(sha(seal) == SEALS[root], f"SEAL_CHANGED: {root.name}")
    items = {Path(item["path"]).resolve(): item for item in read(seal)["files"]}
    result = {}
    for name in names:
        require(
            name
            in (
                "decision",
                "preregistration",
                "model_audit_before",
                "execution",
                "authentication",
                *ROI_NAMES,
            ),
            "FORBIDDEN_HISTORICAL_READ",
        )
        path = (root / f"{name}.json").resolve()
        require(path.parent == root.resolve() and path in items, "UNSEALED_METADATA")
        item = items[path]
        require(
            path.stat().st_size == item["bytes"] and sha(path) == item["sha256"],
            f"HISTORICAL_METADATA_CHANGED: {name}",
        )
        result[name] = read(path)
    return result


def authenticate_baseline():
    authenticate_head()
    real = sealed_metadata(I16A, ("decision", "model_audit_before", "preregistration", *ROI_NAMES))
    diag = sealed_metadata(DIAG, ("decision", "execution", "authentication", "preregistration"))
    i, d = real["decision"], diag["decision"]
    expected = {
        "I16A_STATUS": "FAIL",
        "BASELINE_HEAD": I16A_PARENT,
        "TRANSFER_STATUS": "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID",
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "COMPLETED_ROI_COUNT": 9,
        "NONFINITE_VALID_OUTPUT_COUNT": 0,
        "NODATA_MISMATCH_PIXELS": 0,
        "DETERMINISM_STATUS": "PASS",
        "REFERENCE_VALUES_BLINDED": True,
        "PRODUCTION_CHANGE": False,
    }
    require(all(i.get(k) == v for k, v in expected.items()), "I16A_BASELINE_MISMATCH")
    expected_diag = {
        **HYPOTHESES,
        "I16A_DIAG_STATUS": "PASS",
        "I16A_STATUS": "FAIL",
        "PRIMARY_FAILURE_MECHANISM": "TILE_CONTEXT",
        "SECONDARY_FAILURE_MECHANISM": SECONDARY,
        "REFERENCE_VALUES_BLINDED": True,
        "REFERENCE_USED": False,
        "PRODUCTION_CHANGE": False,
    }
    require(all(d.get(k) == v for k, v in expected_diag.items()), "DIAG_BASELINE_MISMATCH")
    require(diag["authentication"]["refs"]["HEAD"] == PARENT, "DIAG_WRONG_HEAD")
    require(real["preregistration"]["ROI_names"] == list(ROI_NAMES), "I16A_ROI_SET")
    require(diag["preregistration"]["ROI_names"] == list(ROI_NAMES), "DIAG_ROI_SET")
    prereg = real["preregistration"]
    require(
        (
            prereg["tile_core"],
            prereg["halo"],
            prereg["merge"],
            prereg["raw_contribution_rejection_m"],
            prereg["M1_M2_target_scale_m"],
        )
        == (128, 16, "COSINE_FEATHER", 50, TARGET_SCALE),
        "I16A_OPERATORS_MISMATCH",
    )
    model = real["model_audit_before"]["M2"]
    require(model == diag["execution"]["model"], "MODEL_AUDITS_DIFFER")
    require((model["epoch"], model["global_step"]) == (49, 3724), "M2_POSITION")
    require(sha(CHECKPOINT) == M2_SHA, "M2_CHECKPOINT_SHA")
    rows = [real[name] for name in ROI_NAMES]
    seam_fails = sum(r["seams"]["M2"]["status"] == "FAIL" for r in rows)
    hydro_fails = sum(r["hydrology"]["M2"]["status"] == "FAIL" for r in rows)
    require((seam_fails, hydro_fails) == (9, 8), "I16A_GATE_COUNTS")
    pits = sum(r["hydrology"]["M2"]["new_robust_pits"] for r in rows)
    down = sum(r["hydrology"]["M2"]["robust_downslope_loss"] for r in rows)
    endpoint = d["evidence"]["dose_pooled"][-1]
    require(endpoint["alpha"] == 1 and (pits, down) == (757, 757), "BASELINE_HYDRO_COUNTS")
    require(endpoint["TOTAL"] == {"new_pits": pits, "downloss": down}, "DIAG_HYDRO_COUNTS")
    require(endpoint["INTERIOR"] == {"new_pits": 148, "downloss": 148}, "DIAG_INTERIOR_COUNTS")
    return {
        "I16A_STATUS": i["I16A_STATUS"],
        "I16A_DIAG_STATUS": d["I16A_DIAG_STATUS"],
        "I16A_HEAD": PARENT,
        "I16A_EVALUATION_BASELINE": I16A_PARENT,
        "BASELINE_GATE_F_FAIL_ROIS": seam_fails,
        "BASELINE_GATE_E_FAIL_ROIS": hydro_fails,
        "BASELINE_NEW_PITS": pits,
        "BASELINE_DOWNSLOPE_LOSSES": down,
        "BASELINE_INTERIOR_PITS": endpoint["INTERIOR"]["new_pits"],
        "BASELINE_INTERIOR_DOWNSLOPE": endpoint["INTERIOR"]["downloss"],
        "NONFINITE_VALID_OUTPUT_COUNT": 0,
        "NODATA_MISMATCH_PIXELS": 0,
        "DETERMINISM_STATUS": "PASS",
        "HISTORICAL_PRIMARY_FAILURE_MECHANISM": "TILE_CONTEXT",
        "historical_seal_hashes": {str(p.relative_to(ROOT)): h for p, h in SEALS.items()},
        "parameters_sha256": model["parameters_sha256"],
        **HYPOTHESES,
    }


def architecture():
    """Check the installed shape contract without importing SMP or loading weights."""
    package = ROOT / ".venv/Lib/site-packages/segmentation_models_pytorch"
    markers = {
        "base/model.py": ("if not self.requires_divisible_input_shape:",),
        "encoders/resnet.py": ("features = [x]", '"resnet34":'),
        "decoders/unet/model.py": (
            "requires_divisible_input_shape = False",
            "encoder_depth: int = 5",
            "n_blocks=encoder_depth",
            "kernel_size=3",
        ),
        "decoders/unet/decoder.py": (
            "spatial_shapes = [feature.shape[2:] for feature in features]",
            "spatial_shapes = spatial_shapes[::-1]",
            "spatial_shapes[i + 1]",
            "size=(target_height, target_width)",
        ),
        "base/heads.py": ("padding=kernel_size // 2", "upsampling=1"),
    }
    identities = {}
    for name, snippets in markers.items():
        source = package / name
        code = source.read_text(encoding="utf-8")
        require(all(s in code for s in snippets), f"UNRECOGNIZED_ARCHITECTURE_SOURCE: {name}")
        identities[name] = sha(source)
    return {
        "model": "SMP U-Net ResNet34",
        "in_channels": 7,
        "out_channels": 1,
        "encoder_depth": 5,
        "nominal_output_stride": 32,
        "requires_divisible_input_shape": False,
        "proof": "Encoder retains input extent as feature 0; five decoder blocks explicitly "
        "resize to saved feature shapes through input H,W; head 3x3 pad1 and upsampling1 "
        "preserve extent. In eval all positive clipped H,W retain a nonempty deepest map.",
        "nominal_shapes": {
            str(n): {"input": [1, 7, n, n], "deepest": [n // 32, n // 32], "output": [1, 1, n, n]}
            for n in (160, 192, 256)
        },
        "implementation_sha256": identities,
    }


def synthetics():
    import numpy as np
    from affine import Affine

    from dtm_sr.application.processing.tiling import (
        TileMergeStrategy,
        TilePlanner,
        TilePlannerConfig,
        _finalize_merge,
        _merge_tile_output,
    )

    h, w = 429, 451
    rr, cc = np.indices((h, w))
    surface = (rr - 2 * cc) / 64
    valid = (rr + 3 * cc) % 19 != 0
    affine = Affine(10, 0, 321000, 0, -10, 875000)
    residual = np.where(valid, surface, 0)
    result = {}
    for candidate in GEOMETRIES:
        require(candidate.support == candidate.core + 2 * candidate.margin, "GEOMETRY_PARITY")
        require(candidate.support % 32 == 0, "NOMINAL_SUPPORT_STRIDE")
        planner = TilePlanner(TilePlannerConfig(tile_size=candidate.core, overlap=candidate.margin))
        plan = planner.plan(channel_count=7, height=h, width=w)
        require(
            plan.windows == planner.plan(channel_count=7, height=h, width=w).windows,
            "NONDETERMINISTIC_GEOMETRY",
        )
        cores = np.zeros((h, w), np.int8)
        sums = [[0.0] * w for _ in range(h)]
        weights = [[0.0] * w for _ in range(h)]
        positions = [
            (r, c) for r in range(0, h, candidate.core) for c in range(0, w, candidate.core)
        ]
        supports = {}
        for index, (tile, (r, c)) in enumerate(zip(plan.windows, positions, strict=True)):
            r1, c1 = min(h, r + candidate.core), min(w, c + candidate.core)
            a, b = max(0, r - candidate.margin), min(h, r1 + candidate.margin)
            x, y = max(0, c - candidate.margin), min(w, c1 + candidate.margin)
            require(
                (
                    tile.index,
                    tile.core_row_start,
                    tile.core_row_end,
                    tile.core_col_start,
                    tile.core_col_end,
                )
                == (index, r, r1, c, c1),
                "CORE",
            )
            require(
                (tile.input_row_start, tile.input_row_end, tile.input_col_start, tile.input_col_end)
                == (a, b, x, y),
                "SUPPORT",
            )
            supports[r, c] = (a, b, x, y)
            cores[r:r1, c:c1] += 1
            sub = residual[a:b, x:y]
            require(sub.shape == (tile.input_height, tile.input_width), "CROP")
            require(
                (affine * Affine.translation(x, a)) * (0.5, 0.5) == affine * (x + 0.5, a + 0.5),
                "PIXEL_CENTERS",
            )
            require(
                _merge_tile_output(
                    sums,
                    weights,
                    sub.tolist(),
                    tile,
                    TileMergeStrategy.COSINE_FEATHER,
                    max_abs_residual_m=50,
                )
                == 0,
                "SYNTHETIC_REJECTION",
            )
        require(np.all(cores == 1) and np.all(np.asarray(weights) >= 1), "COVERAGE")
        stride = candidate.core
        margin = candidate.margin
        first, second = supports[stride, stride], supports[stride, 2 * stride]
        require(first[3] - second[2] == 2 * margin, "ADJACENT_SUPPORT_OVERLAP")
        merged = np.asarray(_finalize_merge(sums, weights, empty_as_zero=True))
        restored = np.where(valid, surface + merged, np.nan)
        require(
            restored.shape == (h, w) and np.array_equal(np.isfinite(restored), valid),
            "EXTENT_OR_NODATA",
        )
        error = float(np.max(np.abs(merged - residual)))
        require(error <= 1e-12, "UNNORMALIZED_OVERLAP")
        result[candidate.name] = {
            "status": "PASS",
            "windows": len(plan.windows),
            "grid": [h, w],
            "first_support": supports[0, 0],
            "last_support": supports[positions[-1]],
            "one_core_per_pixel": True,
            "same_pixel_centers": True,
            "same_nodata": True,
            "normalized_reconstruction_max_abs_m": error,
        }
    return result


def eligible(metrics, *, feasible=True):
    if not feasible:
        return False
    if any(type(metrics.get(k)) is not type(v) or metrics[k] != v for k, v in TECHNICAL.items()):
        return False
    gates = metrics.get("gate_f_by_roi", {})
    if gates != dict.fromkeys(ROI_NAMES, "PASS"):
        return False
    return all(
        type(metrics.get(k)) is int and 0 <= metrics[k] <= limit for k, limit in HYDRO.items()
    )


def seam_rank(seams):
    """Each ROI supplies a deduplicated list of matched (candidate, LEGACY) scores."""
    require(set(seams) == set(ROI_NAMES), "RANK_REQUIRES_NINE_ROIS")
    maxima, increases = [], []
    for name in ROI_NAMES:
        pairs = seams[name]
        require(
            pairs
            and all(math.isfinite(a) and math.isfinite(b) and a >= 0 and b >= 0 for a, b in pairs),
            "RANK_REQUIRES_SUPPORTED_PAIRS",
        )
        maxima.append(max(a for a, _ in pairs))
        increases.append(fmean(a - b for a, b in pairs))
    return fmean(maxima), fmean(increases)


def select(results, feasible_ids):
    """Apply the frozen selector to fictitious or future complete R1 receipts."""
    known = {c.name for c in GEOMETRIES}
    require(set(results) == known and set(feasible_ids) <= known, "WRONG_CANDIDATE_SET")
    qualified = [
        (c, results[c.name])
        for c in GEOMETRIES
        if eligible(results[c.name], feasible=c.name in feasible_ids)
    ]
    if not qualified:
        return {
            "decision": "NO_ACCEPTABLE_CANDIDATE",
            "outcome": "NO_ACCEPTABLE_TILE_CONTEXT_REMEDIATION",
            "next_stage": "S02_I16A_TILE_CONTEXT_REMEDIATION_REDESIGN",
        }
    if len(qualified) == 1:
        winner = qualified[0][0]
    else:

        def rank(item):
            geometry, m = item
            return (
                *seam_rank(m["matched_supported_seam_scores"]),
                m["TOTAL_NEW_ROBUST_PITS"] + m["TOTAL_ROBUST_DOWNSLOPE_LOSSES"],
                m["INTERIOR_NEW_ROBUST_PITS"] + m["INTERIOR_ROBUST_DOWNSLOPE_LOSSES"],
                geometry.cost,
                geometry.distance,
            )

        winner = min(qualified, key=rank)[0]
    return {
        "decision": "TILE_CONTEXT_REMEDIATION_SELECTED_ON_DEVELOPMENT_ROIS",
        "candidate": winner.name,
    }


def make_contract(baseline, arch, synthetic):
    return {
        "schema_version": 1,
        "I16A_R0_STATUS": "PASS_DESIGN_ONLY",
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN_TRACKING_HEAD": HEAD,
        "branch": BRANCH,
        "baseline": baseline,
        "PRIMARY_FAILURE_MECHANISM": PRIMARY,
        "SECONDARY_FAILURE_MECHANISM": SECONDARY,
        "M2_CHECKPOINT": str(CHECKPOINT.as_posix()),
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "M2_SELECTED_EPOCH": 49,
        "M2_GLOBAL_STEP": 3724,
        "candidates": [c.record(str(c.support) in arch["nominal_shapes"]) for c in GEOMETRIES],
        "architecture": arch,
        "synthetic_controls_sha256": hashlib.sha256(encode(synthetic)).hexdigest(),
        "design_script_sha256": sha(Path(__file__)),
        "operator_source_sha256": {p: sha(ROOT / p) for p in OPERATOR_FILES},
        "allowed_intervention": [
            "support",
            "core",
            "stride",
            "derived_context_margin",
            "derived_support_overlap",
        ],
        "geometry": {
            "origin_row_col": [0, 0],
            "order": "row-major, zero-based, half-open",
            "core_interval": "[k*stride, min((k+1)*stride, N)) per axis",
            "support_interval": "[max(0, core_start-margin), min(N, core_end+margin)) per axis",
            "input_padding": "NONE; clipped input at exterior; existing network padding preserved",
            "output_crop": "output[0,0,:input_height,:input_width] on original support grid",
            "blend_footprint": "full clipped support; unit core weight; frozen cosine",
            "normalization": "sum(w*p)/sum(w) in original row-major float accumulation order; "
            "zero residual on all-rejected cells; original mask restored by composition",
            "grid": "preserve original affine, pixel centers, width, height, CRS and DEM validity",
        },
        "invariants": {
            "merge": "COSINE_FEATHER",
            "tile_accumulation": "I16A Python float binary64",
            "rejection": "PREMERGE_DROP_50_PLUS_POST_50",
            "absolute_rejection_threshold_m": 50,
            "TARGET_SCALE_M": TARGET_SCALE,
            "device": "CPU",
            "deterministic_algorithms": True,
            "eval": True,
            "no_grad": True,
            "MODEL_ARCHITECTURE": "SMP U-Net ResNet34",
            "immutable_inputs": ["B_real", "Red", "Green", "Blue", "NIR", "NDVI", "validity_mask"],
            "input_identity_rule": "Authenticate I16A caches and use byte-identical physical and "
            "normalized arrays, CRS, affine and mask across C0 and all candidates for each ROI.",
            "immutable_pipeline": [
                "Sentinel",
                "normalization",
                "NDVI",
                "B_real",
                "state_dict",
                "target_scale",
                "residual_rejection",
                "feather",
                "accumulator",
                "B_real_plus_residual",
                "NoData",
                "production_defaults",
            ],
        },
        "ROI_SUITE_ROLE": "DEVELOPMENT_DIAGNOSTIC_ONLY",
        "ROI_NAMES": ROI_NAMES,
        "independent_confirmation": "Freeze selected geometry before independent real/PEC; "
        "no geometry adaptation after PEC access; no pseudo-holdout within the nine ROIs.",
        "GATE_F_REQUIRED_PASS_ROIS": len(ROI_NAMES),
        "GATE_F": {
            "baseline": "authenticated I16A LEGACY residual",
            "quantum_m": 0.01,
            "seam_increment_limit_m_per_pixel": 0.02,
            "derivative_increment_limit_m_per_pixel": 0.04,
            "frequency_mode_increment_limit_m": 0.01,
            "periods_px": [128, 160, 32, 16],
            "operators": ["boundary_metrics", "seam_comparison", "periodicity"],
            "boundary_coordinates": "Use candidate stride for x/y core boundaries. Keep "
            "chunk and legacy_tile coordinates for multichunk. Compare LEGACY at identical "
            "coordinates. Run both grouped and individual comparisons; use I16A coordinate filter.",
            "ROI_rule": "I16A executed aggregate: FAIL if any grouped, individual or periodicity "
            "status is FAIL. Preserve each unavailable/partial component explicitly; never replace "
            "missing scores with zero. Reproduce C0 statuses before selection.",
            "fixed_grid_diagnostic": "Report canonical C0-boundary scores as a diagnostic for "
            "all treatments; no additional Gate F threshold.",
            "unavailable": "Keep I16A unsupported component semantics. In particular, stride64 "
            "can lack the >32 px control for a grouped score. Preserve individual tests and "
            "report support counts with every status.",
        },
        "HYDRO_GUARDRAIL": HYDRO,
        "hydro_domain": "Frozen Gate E paired 3x3 with B0 and q=.01. Apply the interior caps "
        "on the same fixed C0 mask (>=32 px from canonical internal lines and exterior edges). "
        "Also report candidate-native near-seam/interior counts at 32 px as descriptive.",
        "hydro_status_scope": "DO_NOT_WORSEN_WHILE_FIXING_CONTEXT; Gate E remains open.",
        "technical_eligibility": TECHNICAL,
        "CANDIDATE_ELIGIBLE": "feasible AND technical PASS AND Gate F PASS on exactly the nine "
        "ROIs AND all four inclusive hydro caps",
        "SELECTION_RULE": RULE,
        "selection": {
            "direction": "ascending lexicographic, no composite and no tolerance",
            "pair_population": "All jointly supported grouped-axis and individual comparisons "
            "from the frozen Gate F comparison, deduplicated by axis and coordinate set per ROI. "
            "Do not impute missing support. For ranking multiple eligible candidates require "
            "at least one matched score pair in each of the nine ROIs.",
            "seam_max": "For each ROI take max candidate score among matched pairs; mean the nine.",
            "seam_increase": "For each ROI average signed candidate-minus-LEGACY over the same "
            "paired scores; mean the nine ROI means.",
            "compute_cost": "(support/core)^2 divided by (160/128)^2; exact rational ordering",
            "geometry_delta": "abs(support-160) + abs(core-128); stride is redundant with core",
            "if_one": "select sole eligible candidate",
            "if_none": "NO_ACCEPTABLE_CANDIDATE",
            "if_none_outcome": "NO_ACCEPTABLE_TILE_CONTEXT_REMEDIATION",
            "if_none_next_stage": "S02_I16A_TILE_CONTEXT_REMEDIATION_REDESIGN",
            "claim_ceiling": "TILE_CONTEXT_REMEDIATION_SELECTED_ON_DEVELOPMENT_ROIS",
            "excluded_candidates": ["monolithic", "tile_phase_shift", "residual_alpha", "M1"],
        },
        "mechanism_diagnostics": {
            "raw_overlap": [
                "OVERLAP_MEAN_ABS_DIFF",
                "OVERLAP_P95_ABS_DIFF",
                "OVERLAP_MAX_ABS_DIFF",
            ],
            "edge_bins_px_inclusive": [[0, 3], [4, 7], [8, 15], [16, 31], [32, None]],
            "edge_distance": "same-pixel pairs; report distances to support and core edges",
            "predicted_direction": "greater context margin -> less overlap disagreement -> "
            "lower seam metrics -> better Gate F; descriptive, monotonicity is not a gate",
            "monolithic_role": "CONTEXT_ORACLE_DIAGNOSTIC",
            "M1": "historical context only",
        },
        **ISOLATION,
        "NEXT_STAGE": NEXT_STAGE,
    }


def make_decision(contract, digest):
    baseline = contract["baseline"]
    return {
        "I16A_R0_STATUS": contract["I16A_R0_STATUS"],
        "BASELINE_HEAD": HEAD,
        "M2_CHECKPOINT_SHA256": M2_SHA,
        "PRIMARY_FAILURE_MECHANISM": PRIMARY,
        "SECONDARY_FAILURE_MECHANISM": SECONDARY,
        "CANDIDATE_COUNT": len(contract["candidates"]),
        "CANDIDATES": contract["candidates"],
        **{key: value for key, value in baseline.items() if key.startswith("BASELINE_")},
        "GATE_F_REQUIRED_PASS_ROIS": len(ROI_NAMES),
        "HYDRO_GUARDRAIL": HYDRO,
        "SELECTION_RULE": RULE,
        "TILE_CONTEXT_REMEDIATION_CONTRACT_SHA256": digest,
        **ISOLATION,
        "NEXT_STAGE": NEXT_STAGE,
    }


def build():
    require(not OUT.exists(), "REFUSE_EXISTING_R0_RUN")
    baseline = authenticate_baseline()
    arch = architecture()
    synthetic = synthetics()
    contract = make_contract(baseline, arch, synthetic)
    digest = hashlib.sha256(encode(contract)).hexdigest()
    OUT.mkdir(parents=True)
    write(OUT / CONTRACT, contract)
    write(OUT / "synthetic_controls.json", synthetic)
    write(OUT / "decision.json", make_decision(contract, digest))
    print(f"TILE_CONTEXT_REMEDIATION_CONTRACT_SHA256={digest}")


def verify():
    baseline = authenticate_baseline()
    arch = architecture()
    synthetic_path = OUT / "synthetic_controls.json"
    synthetic = read(synthetic_path)
    require(set(synthetic) == {c.name for c in GEOMETRIES}, "SYNTHETIC_SET_MISMATCH")
    require(all(row["status"] == "PASS" for row in synthetic.values()), "SYNTHETIC_FAILURE")
    expected = make_contract(baseline, arch, synthetic)
    require(sha(synthetic_path) == expected["synthetic_controls_sha256"], "SYNTHETIC_BYTES_CHANGED")
    path = OUT / CONTRACT
    require(path.read_bytes() == encode(expected), "CONTRACT_CHANGED")
    digest = sha(path)
    require(
        (OUT / "decision.json").read_bytes() == encode(make_decision(expected, digest)),
        "DECISION_CHANGED",
    )
    require(digest in REPORT.read_text(encoding="utf-8"), "REPORT_CONTRACT_DIGEST_MISSING")
    print(f"VERIFY PASS (read-only) {digest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--verify", action="store_true")
    if parser.parse_args().verify:
        verify()
    else:
        build()


if __name__ == "__main__":
    main()
