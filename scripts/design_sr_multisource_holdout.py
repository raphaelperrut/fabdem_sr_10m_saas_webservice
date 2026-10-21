#!/usr/bin/env python3
"""I13B: preregister balanced sources/stratified resampling; no acquisition or models.

Only metadata, raw validity masks and sealed local identities are authenticated.
Bootstrap execution is exclusively synthetic. No real membership is selected.
"""

from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import rasterio
from affine import Affine

import qualify_sr_new_sources as q
from fathom_values import SCALE_CONTRACT, FathomValues, convert_fathom_raw_to_meters

h = q.h
ROOT = q.ROOT
OUTPUT = ROOT / "outputs/diagnostics/S02-I13B-multisource-holdout-design"
EXPECTED_HEAD = "e0daa4bc20b168326b1dfda7236c3ad864fd0a63"
PROTECTED = "dd292f0060d234f19fc1a9ac9302231aac763d01"
HISTORICAL = "a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4"
I13A_MANIFEST_SHA = "19f4bf0f7dc49f5c48581f547d2780e12ee85f607842499630d2fd05e2c1e8ff"
I13A_DECISION_SHA = "abed572b7e2df96deec8fedff467569d014b15cd9f4526554d4180ef645ae602"
FATHOM_SCALE_SHA = "d65f60f2896c870b8d9dd1f3710b7b018094bcc25137b97610e4f69bb645de8d"
GROUPS = ("FATHOM_AMAPA", "FATHOM_RS")
TILES = {
    "FATHOM_AMAPA": q.GROUPS["FATHOM_AMAPA"] / "n00w052.tif",
    "FATHOM_RS": q.GROUPS["FATHOM_RS"] / "s30w052.tif",
}
TILE_HASHES = {
    "FATHOM_AMAPA": "1003831f4a76f4bee4d64ec76dc2692ba2004db65cc5ad3fdd19b41872148963",
    "FATHOM_RS": "9741b2905853d16669f7935141c5ee2f729498c597b0783b5bf8765324126ed9",
}
EDGES = {"FATHOM_AMAPA": 978, "FATHOM_RS": 1122}
POLICY = "BALANCED_TWO_GEOGRAPHY_10_PLUS_10"
BOOTSTRAP = "STRATIFIED_PAIRED_MACROBLOCK_BOOTSTRAP"
AMENDMENT = "SOURCE_COMPOSITION_AND_STRATIFIED_RESAMPLING_ONLY"
PRODUCT = {
    "INSTITUTE": "Fathom",
    "LAYERID": "TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0",
    "VERTICAL_UNITS": "centimeters",
    "VERTICAL_DATUM": "EGM2008",
    "AREA_OR_POINT": "Point",
}


def check_identity(path, expected):
    record = h.identity(path)
    h.require(record["sha256"] == expected, f"BLOCKED_IDENTITY_MISMATCH: {path}")
    return record


def authenticate_head():
    refs = {
        name: h.cleanup.c.git("rev-parse", name)
        for name in (
            "HEAD",
            "origin/feature/hydrology-sr-v1.1",
            "main",
            "origin/main",
            "v1.0.0^{}",
        )
    }
    h.require(refs["HEAD"] == EXPECTED_HEAD, "BLOCKED_HEAD_MISMATCH")
    h.require(
        refs["origin/feature/hydrology-sr-v1.1"] == EXPECTED_HEAD, "BLOCKED_REMOTE_REF_MISMATCH"
    )
    h.require(
        all(refs[r] == PROTECTED for r in ("main", "origin/main", "v1.0.0^{}")), "protected refs"
    )
    branch = h.cleanup.c.git("branch", "--show-current")
    h.require(branch == "feature/hydrology-sr-v1.1", "branch mismatch")
    h.cleanup.c.git("cat-file", "-e", HISTORICAL + "^{commit}")
    return {
        "refs": refs,
        "branch": branch,
        "SR_BASELINE_S02_V1": HISTORICAL,
        "remote_ref_scope": "local remote-tracking ref; no fetch/network request",
    }


def validate_current_decision(decision):
    h.require(decision["I13A_STATUS"] == q.BLOCKED, "BLOCKED_I13A_STATUS_MISMATCH")
    for group in GROUPS:
        h.require(
            decision[f"ELIGIBLE_COMPLETE_BLOCKS_{group}"] == 9, "BLOCKED_CURRENT_CAPACITY_MISMATCH"
        )
        h.require(decision[f"{group}_FILE_COUNT"] == 1, "current tile count")
    h.require(decision["HOLDOUT_BLOCK_COUNT"] == 0, "unexpected built holdout")
    h.require(decision["M1_RESULT"] == "REJECT_PROXY", "M1 baseline")
    h.require(decision["REFERENCE_VALUES_BLINDED"] is True, "reference blinding")
    h.require(decision["SOURCE_SELECTED_WITH_MODEL_PERFORMANCE"] is False, "performance selection")
    h.require(decision["REFERENCE_VALUES_USED_FOR_SELECTION"] is False, "reference selection")


def authenticate_i13a():
    manifest = check_identity(q.OUTPUT / "manifest_after.json", I13A_MANIFEST_SHA)
    decision = check_identity(q.OUTPUT / "decision.json", I13A_DECISION_SHA)
    q.verify()
    h.cleanup.verify_records(h.read(q.OUTPUT / "final_validation_receipt.json"))
    h.cleanup.verify_records(h.read(q.OUTPUT / "code_validation.json"))
    validate_current_decision(h.read(decision["path"]))
    return {
        "status": "PASS",
        "manifest": manifest,
        "decision": decision,
        "current_blocks": dict.fromkeys(GROUPS, 9),
        "current_total": 18,
        "HOLDOUT_BUILT": False,
        "reference_elevation_band_reads": 0,
    }


def metadata_only(path):
    with rasterio.open(path) as ds:
        return {
            "path": str(Path(path).resolve()),
            "EPSG": ds.crs.to_epsg() if ds.crs else None,
            "CRS": str(ds.crs),
            "CRS_WKT": ds.crs.to_wkt() if ds.crs else None,
            "width": ds.width,
            "height": ds.height,
            "shape": list(ds.shape),
            "bands": ds.count,
            "transform": list(ds.transform)[:6],
            "bounds": list(ds.bounds),
            "dtype": list(ds.dtypes),
            "nodata": list(ds.nodatavals),
            "metadata_scale": list(ds.scales),
            "metadata_offset": list(ds.offsets),
            "tags": q.safe_tags(ds.tags()),
        }


def validate_extension_metadata(tile, anchor=None):
    """Strict accepted v2.0 metadata; changes require an explicit later amendment."""
    t = Affine(*tile["transform"])
    valid = (
        tile["EPSG"] == 4326
        and tile["bands"] == 1
        and tile["dtype"] == ["int32"]
        and tile["nodata"] == [-32768]
        and np.allclose([t.a, -t.e], [1 / 3600] * 2, rtol=1e-12, atol=0)
        and t.b == t.d == 0
        and t.a > 0
        and t.e < 0
        and tile["metadata_scale"] == [1.0]
        and tile["metadata_offset"] == [0.0]
        and all(tile["tags"].get(k) == v for k, v in PRODUCT.items())
    )
    if anchor is not None:
        base = Affine(*anchor["affine"])
        valid = valid and np.allclose([t.a, t.e], [base.a, base.e], rtol=1e-12, atol=0)
        valid = valid and np.allclose(
            (~base) * (t.c, t.f), np.round((~base) * (t.c, t.f)), atol=1e-7, rtol=0
        )
    h.require(valid, "BLOCK_SOURCE_GROUP_EXTENSION_METADATA_MISMATCH")
    return True


def lattice_anchor(group, tile):
    h.require(group in GROUPS, "third/historical source forbidden")
    t = Affine(*tile["transform"])
    return {
        "group_id": group,
        "anchor_tile": tile["path"],
        "anchor_tile_sha256": TILE_HASHES[group],
        "CRS": tile["CRS"],
        "affine": list(tile["transform"]),
        "origin_xy": [t.c, t.f],
        "macroblock_edge_pixels": EDGES[group],
        "index_origin": [0, 0],
        "negative_indices_allowed": True,
        "immutable_after_expansion": True,
        "pixel_bounds_frame": "anchor-relative [col0,row0,col1,row1]; never VRT-relative",
        "macroblock_rule": "max(30km ground,6*160 physical pixels); ceil to multiple of3",
        "expanded_edge_policy": (
            "recompute to confirm same edge; changed edge blocks extension, never retile"
        ),
    }


def anchored_pixel_bounds(anchor, row, col):
    h.require(isinstance(row, int) and isinstance(col, int), "integer lattice indices")
    e = anchor["macroblock_edge_pixels"]
    return [col * e, row * e, (col + 1) * e, (row + 1) * e]


def edge_adjacent(base, neighbor):
    x0, y0, x1, y1 = base
    u0, v0, u1, v1 = neighbor

    def eq(a, b):
        return math.isclose(a, b, abs_tol=1e-10, rel_tol=0)

    return ((eq(x0, u1) or eq(x1, u0)) and min(y1, v1) - max(y0, v0) > 1e-10) or (
        (eq(y0, v1) or eq(y1, v0)) and min(x1, u1) - max(x0, u0) > 1e-10
    )


def acquisition_key(group, bounds):
    h.require(group in GROUPS, "third/historical source forbidden")
    return h.digest([42, group, bounds])


def neighbor_candidates(group, tile, anchor):
    """Shift real bounds one native-tile width/height, retaining half-pixel phase."""
    x0, y0, x1, y1 = tile["bounds"]
    w, height = x1 - x0, y1 - y0
    h.require(
        math.isclose(w, 1, abs_tol=1e-10) and math.isclose(height, 1, abs_tol=1e-10),
        "one-degree tile geometry",
    )
    moves = {"NORTH": (0, height), "SOUTH": (0, -height), "EAST": (w, 0), "WEST": (-w, 0)}
    result = []
    t = Affine(*tile["transform"])
    for direction, (dx, dy) in moves.items():
        bounds = [x0 + dx, y0 + dy, x1 + dx, y1 + dy]
        h.require(edge_adjacent(tile["bounds"], bounds), "diagonal-only expansion forbidden")
        offset = (~t) * (bounds[0], bounds[3])
        h.require(np.allclose(offset, np.round(offset), atol=1e-7, rtol=0), "neighbor pixel phase")
        c, r = (int(round(v)) for v in offset)
        left, top = min(0, c), min(0, r)
        width, nrows = (
            max(tile["width"], c + tile["width"]) - left,
            max(tile["height"], r + tile["height"]) - top,
        )
        expanded = SimpleNamespace(
            crs=tile["CRS"], transform=t * Affine.translation(left, top), width=width, height=nrows
        )
        new_edge = h.corpus.i08.patch_geometry(expanded, {})["macroblock_edge_pixels"]
        # Count full cells on the original anchor, not from the expanded VRT origin.
        e = anchor["macroblock_edge_pixels"]
        counts = [
            math.floor(end / e) - math.ceil(start / e)
            for start, end in (
                (left, left + width),
                (top, top + nrows),
            )
        ]
        lon_hint, lat_hint = round(bounds[0]), round(bounds[1])
        hint = (
            f"{'n' if lat_hint >= 0 else 's'}{abs(lat_hint):02}"
            f"{'e' if lon_hint >= 0 else 'w'}{abs(lon_hint):03}.tif"
        )
        result.append(
            {
                "source_group": group,
                "direction": direction,
                "WGS84_bounds": bounds,
                "footprint_identity": h.digest({"CRS": "EPSG:4326", "bounds": bounds}),
                "acquisition_key": acquisition_key(group, bounds),
                "expected_filename_hint_only": hint,
                "expected_grid_alignment": "COMPATIBLE_INTEGER_OFFSET",
                "expected_anchor_pixel_offset": [c, r],
                "availability": "NOT_QUERIED_DESIGN_ONLY",
                "expanded_edge_expected_pixels": new_edge,
                "expanded_edge_unchanged": new_edge == e,
                "expanded_edge_gate_prediction": (
                    "GEOMETRIC_EXPECTATION_ONLY"
                    if new_edge == e
                    else "BLOCK_EXTENSION_EDGE_CHANGED"
                ),
                "geometric_complete_blocks_on_frozen_lattice": math.prod(counts),
                "capacity_status": "GEOMETRIC_EXPECTATION_ONLY",
                "reference_geometry_used": False,
                "performance_used": False,
            }
        )
    return sorted(result, key=lambda row: (row["acquisition_key"], row["direction"]))


def validate_composition(counts):
    h.require(set(counts) == set(GROUPS), "third/historical source forbidden")
    h.require(
        all(type(counts[g]) is int and counts[g] == 10 for g in GROUPS),
        "balanced 10+10 required; no quota compensation",
    )
    return {
        "total_blocks": 20,
        "source_weights": dict.fromkeys(GROUPS, 0.5),
        "block_weight": 1 / 20,
    }


def require_capacity(counts):
    h.require(set(counts) == set(GROUPS), "third/historical source forbidden")
    h.require(
        all(type(v) is int and v >= 10 for v in counts.values()),
        "BLOCKED_INSUFFICIENT_BALANCED_MULTI_SOURCE_CAPACITY",
    )


def membership_key(group, source_contract_sha, crs, anchor, pixel_bounds):
    h.require(group in GROUPS, "third/historical source forbidden")
    return h.digest([42, group, source_contract_sha, crs, anchor, pixel_bounds])


def select_balanced_membership(universes, source_contracts):
    """Future pure selector for SEALED inputs; this stage calls it only in tests."""
    h.require(
        set(universes) == set(source_contracts) == set(GROUPS), "third/historical source forbidden"
    )
    eligible = {
        g: [
            r
            for r in universes[g]
            if r["eligible"]
            and r["complete"]
            and r["source_valid_geometry"]
            and not r["overlap_exclusions"]
            and r["support_dependency_constraints_pass"]
        ]
        for g in GROUPS
    }
    require_capacity({g: len(rows) for g, rows in eligible.items()})
    chosen = []
    for group in GROUPS:
        source = source_contracts[group]
        h.require(source["sealed"] is True, "source group contract must be sealed")
        h.require(source["universe_sealed"] is True, "candidate universe must be sealed")
        rows = []
        for r in eligible[group]:
            h.require(r["source_group"] == group, "source group mismatch")
            h.require(
                r["pixel_bounds"]
                == anchored_pixel_bounds(source["lattice_anchor"], r["row"], r["col"]),
                "lattice anchor changed",
            )
            rows.append(
                {
                    **r,
                    "selection_key": membership_key(
                        group,
                        source["sha256"],
                        source["CRS"],
                        source["lattice_anchor"],
                        r["pixel_bounds"],
                    ),
                }
            )
        h.require(len({r["qualified_id"] for r in rows}) == len(rows), "duplicate candidates")
        h.require(len({tuple(r["pixel_bounds"]) for r in rows}) == len(rows), "duplicate geometry")
        chosen.extend(sorted(rows, key=lambda r: (r["selection_key"], r["qualified_id"]))[:10])
    validate_composition(dict(Counter(r["source_group"] for r in chosen)))
    return chosen


def stratified_draw_indices(groups, *, replicates=10000, seed=42):
    validate_composition(dict(Counter(groups)))
    h.require(replicates == 10000 and seed == 42, "bootstrap reps/seed frozen")
    labels = np.asarray(groups)
    rng = np.random.Generator(np.random.PCG64(seed))
    return np.concatenate(
        [
            rng.choice(np.flatnonzero(labels == group), size=(replicates, 10), replace=True)
            for group in GROUPS
        ],
        axis=1,
    )


def paired_bootstrap_differences(candidate, baseline, groups):
    """Same block indices for both vectors; future use only after one-shot unlock."""
    a, b = np.asarray(candidate, dtype=np.float64), np.asarray(baseline, dtype=np.float64)
    h.require(a.shape == b.shape == (20,), "paired metric vectors must have20 blocks")
    h.require(np.isfinite(a).all() and np.isfinite(b).all(), "nonfinite block metrics")
    draws = stratified_draw_indices(groups)
    return (a - b)[draws].mean(axis=1, dtype=np.float64)


def bootstrap_contract():
    return {
        "schema": "S02-I13B-STRATIFIED-BOOTSTRAP-v2",
        "policy": BOOTSTRAP,
        "unit": "MACROBLOCK",
        "paired": True,
        "replicates": 10000,
        "seed": 42,
        "CI_percent": 95,
        "percentiles": [2.5, 97.5],
        "percentile_method": "linear",
        "draws_per_source_per_replicate": dict.fromkeys(GROUPS, 10),
        "replacement": True,
        "source_weights": dict.fromkeys(GROUPS, 0.5),
        "block_weight": 0.05,
        "primary": "M2-B0",
        "secondary": "M2-M1",
        "pairing": "same macroblock draw indices for candidate and baseline in every replicate",
        "aggregation": "mean of20 paired block differences; no pixel/area/target weighting",
        "PRNG": "numpy.random.Generator(PCG64(42))",
        "draw_order": "generate10000x10 AMAPA indices, then10000x10 RS; concatenate columns",
        "global_unrestricted_bootstrap": "PROHIBITED",
        "real_metrics_computed_in_I13B": False,
    }


def source_group_schema(group, anchor):
    """Future JSON schema, not a sealed group contract or acquired tile list."""
    digest_schema = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    constants = {
        "group_id": group,
        "anchor_tile": anchor["anchor_tile"],
        "anchor_tile_sha256": anchor["anchor_tile_sha256"],
        "lattice_anchor": anchor,
        "accepted_CRS": "EPSG:4326",
        "accepted_pixel_geometry": {
            "anchor_affine": anchor["affine"],
            "pixel_nominal": "1 arcsec",
            "north_up": True,
            "phase_tolerance_pixels": 1e-7,
            "affine_resolution_relative_tolerance": 1e-12,
            "resampling_allowed": False,
            "edge_pixels": anchor["macroblock_edge_pixels"],
        },
        "accepted_dtype": "int32",
        "accepted_nodata": -32768,
        "Fathom_scale_contract_sha256": FATHOM_SCALE_SHA,
        "accepted_product_metadata": PRODUCT,
    }
    properties = {k: {"const": v} for k, v in constants.items()}
    properties.update(
        {
            "member_tiles": {
                "type": "array",
                "minItems": 2,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 1},
                "contains": {"const": anchor["anchor_tile"]},
            },
            "member_tile_hashes": {
                "type": "object",
                "minProperties": 2,
                "additionalProperties": digest_schema,
            },
            "mosaic_VRT_identity": {
                "type": "object",
                "required": ["path", "sha256", "member_identity_sha256", "resampling"],
                "properties": {
                    "path": {"type": "string"},
                    "sha256": digest_schema,
                    "member_identity_sha256": digest_schema,
                    "resampling": {"const": False},
                },
                "additionalProperties": False,
            },
            "eligible_block_count": {"type": "integer", "minimum": 10},
            "old_overlap_audit": {
                "type": "object",
                "required": ["exclusion_registry_sha256", "all_eligible_blocks_independent"],
                "properties": {
                    "exclusion_registry_sha256": digest_schema,
                    "all_eligible_blocks_independent": {"const": True},
                },
                "additionalProperties": False,
            },
        }
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"{group} future source-group contract; not built",
        "type": "object",
        "required": list(properties),
        "properties": properties,
        "additionalProperties": False,
    }


def multisource_contract(parent, loss, anchors, plan_identity, bootstrap_identity, schemas):
    validate_composition(dict.fromkeys(GROUPS, 10))
    return {
        "schema": "S02-I13B-MULTISOURCE-HOLDOUT-v1",
        "status": "PREREGISTERED_DESIGN_ONLY",
        "parent_contract_sha256": h.cleanup.HOLDOUT_SHA,
        "amendment_scope": AMENDMENT,
        "policy": POLICY,
        "source_group_count": 2,
        "source_groups": list(GROUPS),
        "blocks_per_group": dict.fromkeys(GROUPS, 10),
        "total_blocks": 20,
        "source_weights": dict.fromkeys(GROUPS, 0.5),
        "block_weight": 0.05,
        "lattice_anchors": anchors,
        "source_group_contract_schemas": schemas,
        "selection_rules": {
            "seed": 42,
            "required_eligible_blocks_per_group": 10,
            "insufficient_capacity_status": "BLOCKED_INSUFFICIENT_BALANCED_MULTI_SOURCE_CAPACITY",
            "source_contracts_sealed_before_universes": True,
            "universes_sealed_before_selection": True,
            "canonical_JSON": (
                "sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False; UTF-8"
            ),
            "key": (
                "SHA256(canonical_JSON([42,source_group_id,source_group_contract_sha256,"
                "CRS,lattice_anchor,pixel_bounds]))"
            ),
            "ordering": "ascending digest, qualified ID lexical tie; first10 within each geography",
            "membership_order": list(GROUPS),
            "source_group_field_required": True,
            "lattice_anchor_semantics": (
                "entire sealed lattice_anchor object, pixel_bounds relative to anchor"
            ),
            "allowed": [
                "geometry",
                "raw validity mask",
                "spatial exclusions",
                "support/dependency constraints",
            ],
            "parent_selection_allowed_elevation_attributes_used": False,
            "exclusion_groups": [
                "TRAIN35",
                "DEV8",
                "EVALv2_20",
                "I06+buffer",
                "I01_ROIs",
                "all_M2_influencing_diagnostics",
            ],
        },
        "bootstrap_rules": {**bootstrap_contract(), "contract_identity": bootstrap_identity},
        "acquisition_rules": {
            "plan": plan_identity,
            "order_key": "SHA256(canonical_JSON([42,source_group_id,candidate_neighbor_bounds]))",
            "order": (
                "ascending key; first AVAILABLE then "
                "metadata/grid/edge/mask/exclusions qualification"
            ),
            "availability_in_I13B": "NOT_QUERIED",
            "rejection_state": "REJECTED_MECHANICALLY",
            "stop_per_group": ">=10 complete eligible blocks on frozen lattice",
            "fallback": (
                "next initial edge-neighbor in frozen canonical order; "
                "record availability/rejection evidence"
            ),
            "exhausted_candidates": (
                "BLOCK and require another preregistered expansion plan; no third geography"
            ),
            "metadata_mismatch": "BLOCK_SOURCE_GROUP_EXTENSION_METADATA_MISMATCH",
            "changed_macroblock_edge": "BLOCK_EXTENSION_EDGE_CHANGED; do not alter anchor/edge",
            "product_version": (
                "v2.0 fixed to current local metadata; other version requires explicit amendment"
            ),
            "mosaic": "two independent per-geography VRTs; no conflicting overlap or resampling",
        },
        "prohibited_adaptations": [
            "18 final blocks",
            "9+11",
            "11+9",
            "quota compensation",
            "third geography",
            "historical I09 source or17 edge blocks",
            "lattice shift",
            "edge change to obtain quota",
            "performance/target/terrain/imagery selection",
            "reference values or footprints for selection",
            "loss/normalization/target-scale/model/training/DEV/Sentinel/proxy/gate changes",
        ],
        "preserved_contracts": {
            "loss_contract_sha256": h.cleanup.LOSS_SHA,
            "Fathom_scale_contract_sha256": FATHOM_SCALE_SHA,
            "LOSS_NAME": loss["LOSS_NAME"],
            "LOW_RESIDUAL_THRESHOLD_M": loss["threshold_m"],
            "W_LOW": loss["W_LOW"],
            "W_HIGH": loss["W_HIGH"],
            "P_LOW_TRAIN": loss["P_LOW_TRAIN"],
            "TARGET_SCALE_M": loss["TARGET_SCALE_M"],
            "normalization": parent["normalization"],
            "training": loss["M2_unchanged_settings"],
            "DEV_selection": loss["DEV_checkpoint_selection"],
            "Sentinel": parent["Sentinel"],
            "proxy_task": parent["proxy_task"],
            "geometry": parent["geometry"],
            "gates": parent["gates_unchanged_I08_I10"],
            "proxy_accuracy_M2_vs_B0": parent["proxy_accuracy_M2_vs_B0"],
            "normalization_refit": False,
            "target_scale_refit": False,
            "loss_refit_on_holdout": False,
        },
        "source_reporting": {
            "descriptive_per_group": [
                "macro_MAE",
                "macro_RMSE",
                "fraction_improved",
                "structural_diagnostics",
            ],
            "SOURCE_HETEROGENEITY_DIAGNOSTIC": "REQUIRED",
            "source_specific_new_gates": False,
            "global_improvement_with_source_regression_must_be_reported": True,
            "post_one_shot_tuning": False,
        },
        "reference_blinding": {
            "REFERENCE_VALUES_BLINDED": True,
            "reference_values_or_footprints_used_for_selection": False,
            "truth_lock": q.TRUTH_LOCK,
            "truth_set_separate_from_proxy": True,
            "colocation_required": False,
            "reference_resampling": False,
        },
        "future_unlock_policy": {
            "holdout_lock": "LOCKED_UNTIL_M2_DEV_SELECTION",
            "one_shot_order": [
                "M2 trained",
                "DEV checkpoint frozen",
                "one-shot B0/M1/M2",
                "proxy result frozen",
            ],
            "truth_order": [
                "proxy result frozen",
                "truth protocol preregistered",
                "reference comparison",
            ],
            "truth_stage": "S02_POST_M2_INDEPENDENT_REFERENCE_VALIDATION",
        },
        "future_pipeline": [
            "expand each source group by canonical mechanical acquisition rules",
            "authenticate bytes/metadata/grid and confirm frozen anchor/edge",
            "require>=10 eligible blocks per group with old exclusions and support constraints",
            "seal both source group contracts",
            "seal both candidate universes",
            "select10+10",
            "seal20 membership",
            "D: disk preflight",
            "Sentinel",
            "canonical RAW-mask-/100-round2-D3-B0-residual and shards",
            "patch index",
            "holdout lock",
            "I13C PASS",
            "only then I14 M2 FROM_SCRATCH first optimizer step",
        ],
        "storage": {
            "root": "D:/teste_fathom_SR/S02-I13C/",
            "subdirectories": [
                "fathom_amapa",
                "fathom_rs",
                "sentinel_cache",
                "holdout_shards",
                "tmp",
            ],
            "disk_preflight": (
                "measure current D: free bytes in I13C before downloads; "
                "ceil(estimated_new_bytes*1.25)+2GiB"
            ),
            "I13A_free_space_is_not_current_preflight": True,
        },
        "HOLDOUT_BUILT": False,
        "membership": None,
    }


def authenticate_references():
    lock = h.read(q.OUTPUT / "reference_truth_lock.json")
    reserve = h.read(q.OUTPUT / "independent_reference_holdout_contract_v1.json")
    h.require(
        lock["status"] == q.TRUTH_LOCK and lock["evaluation_unlocked"] is False,
        "reference truth lock",
    )
    h.require(lock["REFERENCE_VALUES_BLINDED"] is True, "reference blinding")
    h.require(len(reserve["files"]) == 17, "17 blinded references")
    h.cleanup.verify_records(lock)
    h.cleanup.verify_records(reserve)
    return {
        "REFERENCE_VALUES_BLINDED": True,
        "REFERENCE_TRUTH_LOCK_STATUS": q.TRUTH_LOCK,
        "lock_identity": h.identity(q.OUTPUT / "reference_truth_lock.json"),
        "reserve_identity": h.identity(q.OUTPUT / "independent_reference_holdout_contract_v1.json"),
        "reference_count": 17,
        "reference_elevation_band_reads": 0,
        "reference_footprints_used_for_acquisition_or_membership": False,
        "REFERENCE_AMAPA_QUALITY_PROVENANCE": "USER_DECLARED_ONLY",
        "REFERENCE_RS_QUALITY_PROVENANCE": "USER_DECLARED_ONLY",
        "REFERENCE_AMAPA_VERTICAL_DATUM": "UNAUTHENTICATED",
        "REFERENCE_RS_VERTICAL_DATUM": "UNAUTHENTICATED",
    }


def synthetic_validation():
    groups = [g for g in GROUPS for _ in range(10)]
    indices = stratified_draw_indices(groups)
    labels = np.asarray(groups)
    h.require((labels[indices[:, :10]] == GROUPS[0]).all(), "AMAPA bootstrap quota")
    h.require((labels[indices[:, 10:]] == GROUPS[1]).all(), "RS bootstrap quota")
    base = np.arange(20, dtype=np.float64) * 100
    differences = paired_bootstrap_differences(base + 2, base, groups)
    h.require((differences == 2).all(), "bootstrap must remain paired")
    converted = convert_fathom_raw_to_meters(FathomValues(np.array([10000]), np.array([True])))
    h.require(converted.values[0] == 100 and converted.application_count == 1, "canonical /100")
    return {
        "synthetic_only": True,
        "replicates_checked": len(indices),
        "draws_per_replicate": 20,
        "every_replicate_10_plus_10": True,
        "paired_identity": True,
        "canonical_Fathom_scale_once": True,
        "synthetic_draws_sha256": h.digest(indices.tolist()),
    }


def run():
    h.require(not OUTPUT.exists(), "exclusive-create I13B outputs; preserve receipts")
    baseline = authenticate_head()
    i13a = authenticate_i13a()
    parent_id = check_identity(h.I12 / "holdout_contract_v1.json", h.cleanup.HOLDOUT_SHA)
    loss_id = check_identity(h.I12 / "loss_contract_m2_v1.json", h.cleanup.LOSS_SHA)
    scale_id = check_identity(q.OUTPUT / "fathom_scale_contract.json", FATHOM_SCALE_SHA)
    h.require(h.read(scale_id["path"]) == SCALE_CONTRACT, "canonical scale contract")
    parent, loss = h.read(parent_id["path"]), h.read(loss_id["path"])
    h.require(
        loss["LOSS_NAME"] == "DOMAIN_BALANCED_WEIGHTED_L1"
        and loss["threshold_m"] == 0.10
        and loss["W_LOW"] == 2.501197263644344
        and loss["W_HIGH"] == 0.6249252157904361
        and loss["TARGET_SCALE_M"] == h.SCALE,
        "frozen loss/target scale",
    )
    h.cleanup.verify_records(parent["normalization"])
    reference_auth = authenticate_references()
    sources = h.read(q.OUTPUT / "source_qualification.json")["sources"]
    old_universes = h.read(q.OUTPUT / "source_candidate_geometry.json")["universes"]
    exclusions = h.exclusion_registry()
    current, anchors, neighbors = {}, {}, {}
    for group in GROUPS:
        record = check_identity(TILES[group], TILE_HASHES[group])
        tile = metadata_only(record["path"])
        validate_extension_metadata(tile)
        h.require(tile["shape"] == [3600, 3600], "current source shape")
        previous = next(s for s in sources if s["group"] == group)
        old = previous["files"][0]
        h.require(
            all(tile[k] == old[k] for k in tile if k != "path"), "current Fathom metadata mismatch"
        )
        rows = h.candidate_universe(previous, exclusions)
        h.require(h.digest(rows) == h.digest(old_universes[group]), "I13A universe mismatch")
        h.require(sum(r["eligible"] for r in rows) == 9, "current capacity not9")
        anchors[group] = lattice_anchor(group, tile)
        validate_extension_metadata(tile, anchors[group])
        neighbors[group] = neighbor_candidates(group, tile, anchors[group])
        current[group] = {
            "identity": record,
            "metadata": tile,
            "eligible_complete_blocks": 9,
            "current_universe_sha256": h.digest(rows),
            "bands_read": False,
            "raw_masks_only": True,
        }
    baseline.update(
        {
            "parent_holdout_contract": parent_id,
            "loss_contract": loss_id,
            "Fathom_scale_contract": scale_id,
            "current_Fathom": current,
            "old_exclusions": h.identity(q.OUTPUT / "old_footprint_exclusions.json"),
        }
    )
    OUTPUT.mkdir(parents=True)
    h.write(OUTPUT / "baseline_authentication.json", baseline)
    h.write(OUTPUT / "i13a_authentication.json", i13a)
    h.write(OUTPUT / "reference_blinding_authentication.json", reference_auth)
    rationale = {
        "facts": [
            "two qualified independent current geographies",
            "nine complete eligible blocks each",
            "minimum20 predates discovery of current18",
        ],
        "design_decision": POLICY,
        "reasons": [
            "preserve N20",
            "equal50/50 geographic weight",
            "avoid tiny third stratum",
            "simple stratified bootstrap",
            "explicit geographic generalization",
            "reuse qualified regions; references reserved separately and never used for selection",
        ],
        "alternatives": [
            {
                "composition": "9+9=18",
                "decision": "REJECT",
                "reason": "would reduce N after availability discovery",
            },
            {
                "composition": "9+9+2 third geography",
                "decision": "REJECT",
                "reason": "tiny third stratum and unnecessary new geography",
            },
            {
                "composition": "11+9 or9+11",
                "decision": "REJECT",
                "reason": "unequal geographic weights",
            },
            {
                "composition": "10+10",
                "decision": "SELECTED",
                "reason": "preserves N20 and geographic balance",
            },
        ],
        "universally_statistically_optimal_claim": False,
        "performance_used": False,
    }
    h.write(OUTPUT / "multisource_design_rationale.json", rationale)
    for group, short in zip(GROUPS, ("amapa", "rs"), strict=True):
        h.write(OUTPUT / f"lattice_anchor_{short}.json", anchors[group])
        h.write(
            OUTPUT / f"neighbor_candidates_{short}.json",
            {"group": group, "ordered_candidates": neighbors[group]},
        )
        h.write(
            OUTPUT / f"source_group_contract_{short}.schema.json",
            source_group_schema(group, anchors[group]),
        )
    plan = {
        "schema": "S02-I13B-FATHOM-EXPANSION-v1",
        "status": "PREREGISTERED_NO_ACQUISITION",
        "groups": {
            g: {
                "current_blocks": 9,
                "required_blocks": 10,
                "deficit_blocks": 1,
                "lattice_anchor": anchors[g],
                "neighbor_candidates_ordered": neighbors[g],
                "initial_permitted_footprints_only": True,
            }
            for g in GROUPS
        },
        "EXPECTED_ADDITIONAL_TILE_COUNT": 2,
        "EXPECTED_MINIMUM_NEW_FATHOM_TILES": 2,
        "MINIMUM_REQUIRED_NEW_ELIGIBLE_BLOCKS": 2,
        "capacity_status": "GEOMETRIC_EXPECTATION_ONLY",
        "two_new_blocks_do_not_mean_two_small_cutouts": True,
        "unanchored_7200x3600_expectations": {"AMAPA": 21, "RS": 18},
        "note": (
            "actual capacity uses frozen anchor, unchanged edge, masks and exclusions; "
            "north/west may have fewer whole blocks than origin-shifted expectations"
        ),
        "availability_checked": False,
        "Fathom_downloads": 0,
        "Sentinel_downloads": 0,
        "reference_footprints_used": False,
        "target_or_performance_used": False,
        "future_storage_root": "D:/teste_fathom_SR/S02-I13C/",
    }
    h.write(OUTPUT / "fathom_expansion_plan_v1.json", plan)
    h.write(OUTPUT / "bootstrap_contract_v2.json", bootstrap_contract())
    schema_ids = {
        g: h.identity(OUTPUT / f"source_group_contract_{s}.schema.json")
        for g, s in zip(GROUPS, ("amapa", "rs"), strict=True)
    }
    contract = multisource_contract(
        parent,
        loss,
        anchors,
        h.identity(OUTPUT / "fathom_expansion_plan_v1.json"),
        h.identity(OUTPUT / "bootstrap_contract_v2.json"),
        schema_ids,
    )
    h.write(OUTPUT / "multi_source_holdout_contract_v1.json", contract)
    contract_sha = h.sha(OUTPUT / "multi_source_holdout_contract_v1.json")
    decision = {
        "BASELINE_HEAD": EXPECTED_HEAD,
        "I13A_STATUS": q.BLOCKED,
        "CURRENT_AMAPA_BLOCKS": 9,
        "CURRENT_RS_BLOCKS": 9,
        "CURRENT_TOTAL_BLOCKS": 18,
        "TARGET_HOLDOUT_BLOCKS": 20,
        "TARGET_AMAPA_BLOCKS": 10,
        "TARGET_RS_BLOCKS": 10,
        "MULTI_SOURCE_POLICY": POLICY,
        "AMENDMENT_SCOPE": AMENDMENT,
        "AMAPA_BLOCK_DEFICIT": 1,
        "RS_BLOCK_DEFICIT": 1,
        "TOTAL_BLOCK_DEFICIT": 2,
        "EXPECTED_MINIMUM_ADDITIONAL_FATHOM_TILES": 2,
        "SOURCE_GROUP_WEIGHT_AMAPA": 0.5,
        "SOURCE_GROUP_WEIGHT_RS": 0.5,
        "BLOCK_WEIGHT": 0.05,
        "BOOTSTRAP_POLICY": BOOTSTRAP,
        "BOOTSTRAP_REPLICATES": 10000,
        "BOOTSTRAP_SEED": 42,
        "PARENT_HOLDOUT_CONTRACT_SHA256": h.cleanup.HOLDOUT_SHA,
        "MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256": contract_sha,
        "FATHOM_SCALE_CONTRACT_SHA256": FATHOM_SCALE_SHA,
        "LOSS_CONTRACT_SHA256": h.cleanup.LOSS_SHA,
        "REFERENCE_VALUES_BLINDED": True,
        "REFERENCE_TRUTH_LOCK_STATUS": q.TRUTH_LOCK,
        "TRAINING_EXECUTED": False,
        "OPTIMIZER_STEPS": 0,
        "M1_FORWARDS": 0,
        "M2_FORWARDS": 0,
        "OLD_EVAL_V2_NEW_FORWARDS": 0,
        "SENTINEL_DOWNLOADS": 0,
        "FATHOM_DOWNLOADS": 0,
        "NEW_CHECKPOINT": False,
        "HOLDOUT_BUILT": False,
        "HOLDOUT_BLOCK_COUNT_CURRENT": 0,
        "I13B_STATUS": "PASS_DESIGN_ONLY",
        "NEXT_STAGE": "S02_I13C_BALANCED_SOURCE_EXPANSION_AND_HOLDOUT_BUILD",
        "CLAIM_SCOPE": "MULTISOURCE_HOLDOUT_PREREGISTRATION_ONLY",
    }
    h.write(OUTPUT / "decision.json", decision)
    # Contracts/data are checked again before any PASS receipt is sealed.
    check_identity(parent_id["path"], parent_id["sha256"])
    check_identity(loss_id["path"], loss_id["sha256"])
    check_identity(scale_id["path"], scale_id["sha256"])
    h.write(
        OUTPUT / "validation.json",
        {
            "status": "PASS",
            "scope": "DESIGN_ONLY",
            "synthetic_checks": synthetic_validation(),
            "parent_contracts_unchanged": True,
            "reference_values_or_footprints_used_for_selection": False,
            "real_targets_computed": False,
            "real_membership_selected": False,
            "new_tiles_downloaded": 0,
            "Sentinel_downloads": 0,
            "model_forwards": 0,
            "training": False,
            "optimizer_steps": 0,
            "code_validation_receipt": str(OUTPUT / "code_validation.json"),
        },
    )
    h.write(
        OUTPUT / "manifest_after.json",
        {
            "BASELINE_HEAD": EXPECTED_HEAD,
            "utc": h.corpus.now(),
            "files": [h.identity(p) for p in sorted(OUTPUT.glob("*.json"))],
            "script": h.identity(__file__),
            "parent_contracts_unchanged": True,
        },
    )
    print(f"I13B_STATUS=PASS_DESIGN_ONLY\nMULTI_SOURCE_HOLDOUT_CONTRACT_SHA256={contract_sha}")


def verify():
    authenticate_head()
    h.cleanup.verify_records(h.read(OUTPUT / "manifest_after.json"))
    baseline = h.read(OUTPUT / "baseline_authentication.json")
    h.cleanup.verify_records(baseline)
    decision = h.read(OUTPUT / "decision.json")
    check_identity(
        OUTPUT / "multi_source_holdout_contract_v1.json",
        decision["MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256"],
    )
    authenticate_references()
    h.require(
        h.read(q.OUTPUT / "holdout_lock.json")["status"] == "NOT_BUILT", "holdout still not built"
    )
    return {
        "status": "PASS",
        "contracts_inputs_and_receipts_authenticated": True,
        "reference_values_blinded": True,
        "model_forwards": 0,
        "holdout_built": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        h.write(OUTPUT / "post_validation_authentication.json", verify())
    else:
        run()


if __name__ == "__main__":
    main()
