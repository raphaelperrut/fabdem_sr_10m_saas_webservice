#!/usr/bin/env python3
"""S02-I08: authenticate and preregister a scale-recursive proxy; never train.

Only diagnostic JSON is written. ``--verify`` checks the preservation manifest
after tests/documentation. Outputs are exclusive-created; no resume/overwrite.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from pyproj import Geod, Transformer  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.warp import reproject  # noqa: E402
from rasterio.windows import Window  # noqa: E402
from rasterio.windows import bounds as window_bounds  # noqa: E402

from fathom_values import FathomValues, convert_fathom_raw_to_meters  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/diagnostics/S02-I08-model-retraining-design"
SOURCE = Path("D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif")
EXPECTED = "1339df9899731b93aa22238437f47946aeebc037"
HISTORICAL = "a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4"
PROTECTED = "dd292f0060d234f19fc1a9ac9302231aac763d01"
CHECKPOINT = "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd"
SOURCE_HASH = "049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b"
ROI_FILE = ROOT / "outputs/diagnostics/S02-I01-scientific-baseline/roi_manifest.json"
ORDER = ("B_proxy", "red", "green", "blue", "nir", "ndvi", "dem_valid_mask")
SPLITS = ("TRAIN", "DEV", "PROXY_EVAL")
SEED = 42
SUPPORT, CORE, HALO = 160, 128, 16
EPSILON = np.float32(1e-6)
# D3 coarse bilinear depends on at most four target cells beyond its target pixel.
DEGRADATION_HALO = 4


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, payload):
    encoded = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(encoded + "\n")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    path = Path(path).resolve()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha(path)}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def authenticate_refs():
    refs = {
        r: git("rev-parse", r)
        for r in ("HEAD", "origin/feature/hydrology-sr-v1.1", "main", "origin/main", "v1.0.0^{}")
    }
    if git("branch", "--show-current") != "feature/hydrology-sr-v1.1":
        raise ValueError("BLOCKED_REFS: wrong branch")
    if refs["HEAD"] != EXPECTED or refs["origin/feature/hydrology-sr-v1.1"] != EXPECTED:
        raise ValueError("BLOCKED_REFS: wrong HEAD/origin feature")
    if any(refs[r] != PROTECTED for r in ("main", "origin/main", "v1.0.0^{}")):
        raise ValueError("BLOCKED_REFS: protected ref changed")
    git("cat-file", "-e", HISTORICAL + "^{commit}")
    if sha(ROOT / "models/deepdem_model.ckpt") != CHECKPOINT:
        raise ValueError("BLOCKED_CHECKPOINT")
    return refs


def validate_grid(transform, shape):
    """North-up square pixel grid with exact integer 3x aggregation."""
    t = transform
    if not all(math.isfinite(v) for v in t):
        raise ValueError("BLOCKED_GRID_GEOMETRY: nonfinite affine")
    if t.a <= 0 or t.e >= 0 or abs(t.b) > 1e-12 or abs(t.d) > 1e-12:
        raise ValueError("BLOCKED_GRID_GEOMETRY: requires north-up grid")
    if not math.isclose(t.a, -t.e, rel_tol=1e-6):
        raise ValueError("BLOCKED_GRID_GEOMETRY: non-square pixels")
    h, w = shape
    hh, ww = h - h % 3, w - w % 3
    if hh < 3 or ww < 3:
        raise ValueError("BLOCKED_GRID_GEOMETRY: no complete 3x3 cell")
    coarse = t * Affine.scale(3, 3)
    if not np.allclose(tuple(coarse * Affine.scale(1 / 3)), tuple(t), rtol=0, atol=1e-8):
        raise ValueError("BLOCKED_GRID_GEOMETRY: unaligned 3x")
    return {
        "native_resolution": [t.a, -t.e],
        "coarse_resolution": [coarse.a, -coarse.e],
        "native_shape": [h, w],
        "target_shape": [hh, ww],
        "coarse_shape": [hh // 3, ww // 3],
        "target_transform": list(t)[:6],
        "coarse_transform": list(coarse)[:6],
        "same_origin": True,
        "discarded_bottom_rows": h % 3,
        "discarded_right_columns": w % 3,
        "discarded_pixels": h * w - hh * ww,
    }


def native_meters(raw, valid):
    """Canonical Fathom conversion for reconstructions; sealed I09 bytes stay fixed."""
    converted = convert_fathom_raw_to_meters(FathomValues(raw, valid))
    return converted.values, converted.valid


def degrade3(target, valid):
    """D3: arithmetic mean, complete 3x3 valid support; never fill holes."""
    x = np.asarray(target)
    mask = np.asarray(valid, dtype=bool) & np.isfinite(x)
    if x.ndim != 2 or x.shape != mask.shape:
        raise ValueError("D3 requires matching 2D arrays")
    h, w = (s - s % 3 for s in x.shape)
    if min(h, w) < 3:
        raise ValueError("D3 requires a complete block")
    cells = x[:h, :w].reshape(h // 3, 3, w // 3, 3)
    support = mask[:h, :w].reshape(h // 3, 3, w // 3, 3).all(axis=(1, 3))
    mean = np.where(np.isfinite(cells), cells, 0).mean(axis=(1, 3), dtype=np.float64)
    return np.where(support, mean, np.nan).astype(np.float32), support


def bilinear_base(coarse, valid, transform, crs, target_shape):
    """Production principle: GDAL bilinear, but strict support forbids hole filling.

    Warp data AND an all-finite binary coarse support field. Data are accepted
    only where interpolated support is one. GDAL's ordinary nodata weight
    renormalization must not silently promote an incomplete 9/9 neighborhood.
    """
    result = np.full(target_shape, np.nan, dtype=np.float32)
    support = np.zeros(target_shape, dtype=np.float32)
    common = {
        "src_transform": transform * Affine.scale(3),
        "src_crs": crs,
        "dst_transform": transform,
        "dst_crs": crs,
        "resampling": Resampling.bilinear,
        "num_threads": 1,
    }
    reproject(
        np.where(valid, coarse, np.nan).astype(np.float32),
        result,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        **common,
    )
    reproject(np.asarray(valid, dtype=np.float32), support, src_nodata=None, dst_nodata=0, **common)
    mask = (support >= np.float32(1 - 1e-7)) & np.isfinite(result)
    return np.where(mask, result, np.nan), mask


def proxy(target, valid, transform, crs):
    coarse, coarse_valid = degrade3(target, valid)
    shape = (coarse.shape[0] * 3, coarse.shape[1] * 3)
    base, base_valid = bilinear_base(coarse, coarse_valid, transform, crs, shape)
    mask = valid[: shape[0], : shape[1]] & base_valid
    residual = np.where(mask, target[: shape[0], : shape[1]] - base, np.nan)
    return coarse, base, residual, mask


def reflectance(dn, valid):
    """Exactly one productive 0.0001 factor, no DN-like boost or clipping."""
    return np.where(valid, np.asarray(dn, dtype=np.float32) * np.float32(0.0001), 0)


def ndvi(red, nir):
    """New contract: float32 (nir-red)/(nir+red+1e-6), target-grid bands."""
    red, nir = np.asarray(red, dtype=np.float32), np.asarray(nir, dtype=np.float32)
    denominator = nir + red + EPSILON
    with np.errstate(divide="ignore", invalid="ignore"):
        value = (nir - red) / denominator
    if not np.isfinite(value).all():
        raise ValueError("nonfinite NDVI: invalid spectral denominator")
    return value.astype(np.float32)


def fit_normalization(records):
    """Only TRAIN records enter the fit; no per-ROI/patch recomputation.

    Each record holds six HWC continuous inputs, residual_m and a joint validity
    mask. This reference routine is for controls; corpus streaming is I09.
    """
    train = [r for r in records if r["split"] == "TRAIN"]
    if not train:
        raise ValueError("TRAIN required")
    x = np.concatenate([r["inputs"][r["valid"]] for r in train]).astype(np.float64)
    y = np.concatenate([r["residual_m"][r["valid"]] for r in train]).astype(np.float64)
    if not x.size or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("empty or nonfinite TRAIN support")
    mean, std, target_scale = x.mean(axis=0), x.std(axis=0), float(y.std())
    if np.any(std <= 0) or target_scale <= 0:
        raise ValueError("degenerate TRAIN std: corpus repair required")
    return {
        "mean": mean.tolist(),
        "std": std.tolist(),
        "TARGET_SCALE_M": target_scale,
        "fit_split": "TRAIN",
        "ddof": 0,
    }


def normalize_inputs(inputs, valid, params):
    continuous = (np.asarray(inputs, dtype=np.float32) - np.array(params["mean"])) / np.array(
        params["std"]
    )
    continuous = np.where(np.asarray(valid)[..., None], continuous, 0).astype(np.float32)
    return np.concatenate((continuous, np.asarray(valid, dtype=np.float32)[..., None]), axis=-1)


def stats(values):
    x = np.asarray(values, dtype=np.float64).ravel()
    x = x[np.isfinite(x)]
    if not x.size:
        return {"n": 0}
    return {
        "n": int(x.size),
        "mean": float(x.mean()),
        "mean_abs": float(abs(x).mean()),
        "std": float(x.std()),
        "rms": float(np.sqrt((x * x).mean())),
        "max_abs": float(abs(x).max()),
        "min": float(x.min()),
        "max": float(x.max()),
        "quantiles": dict(
            zip(
                ("P01", "P05", "P50", "P95", "P99"),
                np.percentile(x, [1, 5, 50, 95, 99]).tolist(),
                strict=True,
            )
        ),
        "positive_fraction": float((x > 0).mean()),
        "negative_fraction": float((x < 0).mean()),
        "zero_fraction": float((x == 0).mean()),
    }


def physical_spacing(crs, transform, col, row):
    to_geo = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    p = [
        to_geo.transform(*(transform * (col + dc, row + dr))) for dc, dr in ((0, 0), (1, 0), (0, 1))
    ]
    geod = Geod(ellps="WGS84")
    return [abs(geod.inv(*p[0], *p[k])[2]) for k in (1, 2)]


def patch_geometry(dataset, grid):
    t = dataset.transform
    spacings = [
        physical_spacing(dataset.crs, t, c, r)
        for c in (0, dataset.width)
        for r in (0, dataset.height)
    ]
    minimum = float(np.min(spacings))
    maximum = float(np.max(spacings))
    # Source Mercator meters are not ground meters. Enforce the 30km floor in
    # ground distance as well as the user's grid-resolution-derived minimum.
    edge_px = math.ceil(max(30000 / minimum, 6 * SUPPORT) / 3) * 3
    # ResNet34: conv7/s2, pool3/s2, [3,4,6,3] two-conv blocks;
    # decoder nearest upsample + two conv3 for each of five levels.
    receptive_field, jump = 7, 2
    receptive_field, jump = receptive_field + 2 * jump, jump * 2
    for stage, count in enumerate((3, 4, 6, 3)):
        for block in range(count):
            receptive_field += 2 * jump
            if stage > 0 and block == 0:
                jump *= 2
            receptive_field += 2 * jump
    for _ in range(5):
        jump //= 2
        receptive_field += 4 * jump
    effective = min(receptive_field, SUPPORT)
    # Symmetric erosion of every block, including same-split neighbors: simpler
    # reproducible policy; opposite supports separated by >= one patch width.
    guard_total = max(SUPPORT, effective)
    margin = math.ceil(guard_total / 2) + DEGRADATION_HALO
    return {
        "support": SUPPORT,
        "core": CORE,
        "halo": HALO,
        "loss_slice": [HALO, HALO + CORE, HALO, HALO + CORE],
        "target_grid_patch_width": SUPPORT * t.a,
        "physical_pixel_spacing_m_range": [minimum, maximum],
        "physical_patch_width_m_range": [SUPPORT * minimum, SUPPORT * maximum],
        "macroblock_edge_pixels": edge_px,
        "macroblock_edge_grid_units": edge_px * t.a,
        "minimum_macroblock_ground_edge_m": edge_px * minimum,
        "theoretical_receptive_field_pixels": receptive_field,
        "effective_receptive_field_pixels": effective,
        "RF_rule": "input limited to 160; padding has no observations beyond support",
        "guard_band_pixels": guard_total,
        "guard_band_grid_units": guard_total * t.a,
        "guard_physical_width_m_range": [guard_total * minimum, guard_total * maximum],
        "block_erosion_per_side_pixels": margin,
        "proxy_dependency_halo_pixels": DEGRADATION_HALO,
        "stride_pixels": CORE,
        "grid": grid,
        "macroblock_rule": "max(30km ground,6*patch width), ceil to 3 native pixels",
    }


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def contains(outer, inner):
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and outer[2] >= inner[2]
        and outer[3] >= inner[3]
    )


def buffer_bounds(bounds, distance):
    return [bounds[0] - distance, bounds[1] - distance, bounds[2] + distance, bounds[3] + distance]


def plan_patches(row):
    """Enumerate a fixed lattice; no prediction/error-dependent selection."""
    c0, r0, c1, r1 = row["usable_pixel_bounds"]
    excluded = row["excluded_pixel_bounds"]
    for r in range(r0, r1 - SUPPORT + 1, CORE):
        for c in range(c0, c1 - SUPPORT + 1, CORE):
            support = [c, r, c + SUPPORT, r + SUPPORT]
            dependency = buffer_bounds(support, DEGRADATION_HALO)
            if contains(row["pixel_bounds"], dependency) and not any(
                intersects(dependency, e) for e in excluded
            ):
                yield support


def terrain_summary(target, valid, spacing):
    z = np.where(valid, target, np.nan).astype(np.float64)
    dx, dy = spacing
    gy, gx = np.gradient(z, dy, dx)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    # Native 3x3 population roughness, complete support, no filling.
    windows = np.lib.stride_tricks.sliding_window_view(z, (3, 3))
    complete = np.isfinite(windows).all(axis=(-1, -2))
    rough = windows[complete].std(axis=(-1, -2))
    good_slope = slope[np.isfinite(slope)]
    return {
        "median_elevation_m": float(np.nanmedian(z)) if valid.any() else None,
        "median_slope_degrees": float(np.median(good_slope)) if good_slope.size else None,
        "roughness_m": float(np.median(rough)) if rough.size else None,
        "zero_fraction": float((target[valid] == 0).mean()) if valid.any() else None,
        "valid_fraction": float(valid.mean()),
        "statistics_support": "all native pixels within block, before assignment",
        "roughness_definition": "median complete native3x3 population std",
        "slope_definition": "central physical gradient, one-sided only at source block edges",
    }


def assign_blocks(blocks, seed=SEED):
    """Rank strata over five pretraining attributes; fixed exact split quotas.

    Five-feature rank-sum defines contiguous strata, each of up to seven blocks.
    A seeded shuffle interleaves strata; a deficit allocator respects both global
    quotas and per-stratum balance. No predictions or target errors enter.
    """
    rows = [dict(b) for b in blocks if b["eligible"]]
    n = len(rows)
    if not n:
        return [], dict.fromkeys(SPLITS, 0)
    values = np.array(
        [
            [
                b[k]
                for k in (
                    "median_elevation_m",
                    "median_slope_degrees",
                    "roughness_m",
                    "zero_fraction",
                    "valid_fraction",
                )
            ]
            for b in rows
        ],
        dtype=float,
    )
    ranks = np.empty_like(values)
    for k in range(values.shape[1]):
        order = np.argsort(values[:, k], kind="stable")
        # Average ties: constant attributes must not inject spatial input order.
        _, start, sizes = np.unique(values[order, k], return_index=True, return_counts=True)
        for first, size in zip(start, sizes, strict=True):
            ranks[order[first : first + size], k] = first + (size - 1) / 2
    ordered = np.argsort(ranks.sum(axis=1), kind="stable")
    quotas = [int(math.floor(n * 0.7)), int(math.floor(n * 0.15)), int(math.floor(n * 0.15))]
    for k in np.argsort(-(np.array([0.7, 0.15, 0.15]) * n - quotas), kind="stable")[
        : n - sum(quotas)
    ]:
        quotas[int(k)] += 1
    rng = np.random.default_rng(seed)
    strata = [ordered[k : k + 7].copy() for k in range(0, n, 7)]
    for indices in strata:
        rng.shuffle(indices)
    assigned = np.zeros(3, dtype=int)
    for s, indices in enumerate(strata):
        local = np.zeros(3, dtype=int)
        for index in indices:
            available = assigned < quotas
            score = np.array([0.7, 0.15, 0.15]) * (local.sum() + 1) - local
            score[~available] = -np.inf
            k = int(np.argmax(score + (np.array(quotas) - assigned) * 1e-6))
            rows[int(index)]["split"] = SPLITS[k]
            rows[int(index)]["terrain_stratum"] = s
            assigned[k] += 1
            local[k] += 1
    return rows, dict(zip(SPLITS, assigned.tolist(), strict=True))


def corpus_status(counts):
    sufficient = sum(counts.values()) >= 30 and all(
        counts[k] >= threshold for k, threshold in zip(SPLITS, (20, 5, 5), strict=True)
    )
    return "SUFFICIENT_BLOCK_DIVERSITY" if sufficient else "INSUFFICIENT_BLOCK_DIVERSITY"


def build_inventory(dataset, geometry, rois):
    t = dataset.transform
    h, w = geometry["grid"]["target_shape"]
    edge, margin = geometry["macroblock_edge_pixels"], geometry["block_erosion_per_side_pixels"]
    excluded = []
    exclusion_records = []
    for roi in rois:
        if roi["crs"] != str(dataset.crs):
            raise ValueError("BLOCKED_I06_EXCLUSION: ROI CRS mismatch")
        bounds = buffer_bounds(roi["bounds"], geometry["guard_band_grid_units"])
        c0, r1 = ~t * (bounds[0], bounds[1])
        c1, r0 = ~t * (bounds[2], bounds[3])
        pixels = [math.floor(c0), math.floor(r0), math.ceil(c1), math.ceil(r1)]
        excluded.append(pixels)
        exclusion_records.append(
            {
                "name": roi["name"],
                "role": "REGRESSION_ONLY",
                "bounds": roi["bounds"],
                "buffered_bounds": bounds,
                "buffer_grid_units": geometry["guard_band_grid_units"],
                "buffered_pixel_bounds": pixels,
            }
        )
    rows = []
    for r in range(0, h, edge):
        for c in range(0, w, edge):
            hh, ww = min(edge, h - r), min(edge, w - c)
            window = Window(c, r, ww, hh)
            target, valid = native_meters(
                dataset.read(1, window=window), dataset.read_masks(1, window=window) > 0
            )
            spacing = physical_spacing(dataset.crs, t, c + ww / 2, r + hh / 2)
            row = {
                "id": f"r{r // edge:03d}_c{c // edge:03d}",
                "pixel_bounds": [c, r, c + ww, r + hh],
                "bounds": list(window_bounds(window, t)),
                "usable_pixel_bounds": [c + margin, r + margin, c + ww - margin, r + hh - margin],
                "excluded_pixel_bounds": [
                    e for e in excluded if intersects(e, [c, r, c + ww, r + hh])
                ],
                "complete_macroblock": hh == edge and ww == edge,
                **terrain_summary(target, valid, spacing),
            }
            # Partial territorial edge blocks cannot satisfy the 30km definition.
            row["eligible"] = row["complete_macroblock"] and row["valid_fraction"] >= 0.95
            patches, supported = list(plan_patches(row)), []
            # Validate joint D3/bilinear support, not merely native target validity.
            coarse, coarse_valid = degrade3(target, valid)
            _, base_valid = bilinear_base(
                coarse,
                coarse_valid,
                dataset.window_transform(window),
                dataset.crs,
                (coarse.shape[0] * 3, coarse.shape[1] * 3),
            )
            proxy_valid = valid[: base_valid.shape[0], : base_valid.shape[1]] & base_valid
            for p in patches:
                cc, rr = p[0] - c, p[1] - r
                if proxy_valid[rr : rr + SUPPORT, cc : cc + SUPPORT].all():
                    supported.append(p)
            row["geometric_patch_count"] = len(patches)
            row["valid_patch_count"] = len(supported)
            row["patches"] = supported
            row["eligible"] &= len(supported) > 0 and all(
                row[k] is not None for k in ("median_slope_degrees", "roughness_m")
            )
            row["exclusion_reason"] = (
                None
                if row["eligible"]
                else "PARTIAL_EDGE_OR_VALID_FRACTION_LT_0.95_OR_NO_VALID_PATCH"
            )
            rows.append(row)
            print("inventory", row["id"], "patches", len(supported), flush=True)
    return rows, exclusion_records


def metadata_schema():
    fields = {
        "model_id": {"const": "deepdem-fabdem-s2-v1.1-proxy3x-m1"},
        "architecture": {"type": "object"},
        "training_commit": {"type": "string"},
        "training_script_hash": {"$ref": "#/$defs/hash"},
        "split_manifest_hash": {"$ref": "#/$defs/hash"},
        "source_dem_hash": {"$ref": "#/$defs/hash"},
        "source_contract": {"type": "object"},
        "sentinel_contract": {"type": "object"},
        "channel_order": {"const": list(ORDER)},
        "spectral_scale": {"const": 0.0001},
        "ndvi_formula": {"const": "float32((nir-red)/(nir+red+1e-6))"},
        "mask_semantics": {"const": "1_VALID_0_INVALID"},
        "input_mean": {"$ref": "#/$defs/six"},
        "input_std": {"$ref": "#/$defs/positive_six"},
        "target_definition": {"const": "NATIVE_TARGET_MINUS_BILINEAR_BASE"},
        "TARGET_SCALE_M": {"type": "number", "exclusiveMinimum": 0},
        "target_unit": {"const": "METERS_BY_CONSTRUCTION"},
        "composition": {"const": "B+R_pred_m"},
        "loss": {"const": "L1_NORMALIZED_RESIDUAL_CORE128"},
        "optimizer": {"const": "Adam"},
        "learning_rate": {"const": 0.0001},
        "epochs": {"type": "integer", "minimum": 1, "maximum": 30},
        "selected_epoch": {"type": "integer", "minimum": 1, "maximum": 30},
        "selected_dev_mae": {"type": "number", "minimum": 0},
        "optimizer_state": {"type": "string", "minLength": 1},
        "training_config": {"type": "object"},
        "seed": {"const": SEED},
        "library_versions": {"type": "object"},
        "train_block_ids": {"$ref": "#/$defs/ids"},
        "dev_block_ids": {"$ref": "#/$defs/ids"},
        "eval_block_ids": {"$ref": "#/$defs/ids"},
        "proxy_metrics": {"type": "object"},
        "known_limitations": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        "training_supervision": {"const": "SCALE_RECURSIVE_3X_PROXY"},
        "eval_claim": {"const": "PROXY_RECONSTRUCTION_ONLY"},
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": list(fields),
        "properties": fields,
        "additionalProperties": False,
        "$defs": {
            "hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "six": {"type": "array", "minItems": 6, "maxItems": 6, "items": {"type": "number"}},
            "positive_six": {
                "type": "array",
                "minItems": 6,
                "maxItems": 6,
                "items": {"type": "number", "exclusiveMinimum": 0},
            },
            "ids": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {"type": "string"},
            },
        },
        "$comment": "I09 additionally checks epoch<=epochs, disjoint IDs and artifact hashes",
    }


def contracts():
    return {
        "proxy_degradation_contract": {
            "supervision": "SCALE_RECURSIVE_3X_PROXY",
            "proxy_task": "SYNTHETIC_90_TO_30_RECONSTRUCTION",
            "proxy_target": "NATIVE_SOURCE_DEM_AT_TARGET_GRID",
            "eval_claim": "PROXY_RECONSTRUCTION_ONLY",
            "D3": "3X3_VALID_MEAN",
            "required_support": "9/9",
            "missing_fill": False,
            "base": "BILINEAR",
            "base_validity": "all weighted coarse support valid",
            "target": "NATIVE_TARGET_MINUS_BILINEAR_BASE",
            "unit": "METERS_BY_CONSTRUCTION",
            "composition_train": "B_proxy + R_pred_norm * TARGET_SCALE_M",
            "composition_transfer": "B_10 + R_pred_norm * TARGET_SCALE_M",
        },
        "normalization_plan": {
            "fit_split": "TRAIN",
            "continuous_channels": list(ORDER[:6]),
            "ddof": 0,
            "fit_support": "unique valid TRAIN target pixels in fixed eligible patch lattice",
            "channel7": "1_VALID_0_INVALID; no standardization",
            "invalid_input_fill": 0,
            "formula": "(x-mean_train)/std_train",
            "target_scale": "std(R_target_m on unique TRAIN valid core pixels); ddof=0",
            "target_inverse": "R_pred_m = R_pred_norm * TARGET_SCALE_M",
            "zero_std": "BLOCK; do not silently invent scale",
            "target_clipping": False,
            "actual_fit_executed": False,
            "mean": None,
            "std": None,
            "TARGET_SCALE_M": None,
            "reason": "I08 is design; spectral corpus not built; sample std is descriptive only",
            "dev_eval": "use saved TRAIN parameters unchanged",
            "per_patch_fit": False,
        },
        "spectral_contract": {
            "domain": "CURRENT_REFLECTANCE_CONTRACT",
            "bands": ["B04", "B03", "B02", "B08"],
            "channel_order": list(ORDER),
            "raw_to_reflectance_factor_once": 0.0001,
            "source": "Earth Search sentinel-2-l2a",
            "endpoint": "https://earth-search.aws.element84.com/v1",
            "scene_interval": ["2026-08-01", "2026-08-31"],
            "scene_cloud_percent_max": 30,
            "per_pixel_SCL_cloud_mask": False,
            "spectral_invalid": "per-band zero; DEM remains valid",
            "resampling": "production bilinear to native proxy target grid; no 10m detour",
            "NDVI": "float32((nir-red)/(nir+red+1e-6))",
            "epsilon": float(EPSILON),
            "NDVI_clip": False,
            "NDVI_grid": "compute from reflectance already on target grid",
            "legacy_NDVI_difference": (
                "legacy uses signed denominator floor and clipping; new formula explicit"
            ),
            "transfer_requirement": (
                "new checkpoint uses this NDVI formula; legacy keeps its original NDVI"
            ),
            "scene_artifacts": (
                "I09 must hash item metadata, assets, masks, versions and resampling"
            ),
            "limitation": (
                "scene cloud percentage only; per-pixel cloud/SCL is separate future hypothesis"
            ),
        },
        "training_config": {
            "model_id": "deepdem-fabdem-s2-v1.1-proxy3x-m1",
            "candidate": "MODEL_I08_A",
            "architecture": "SMP_UNET_RESNET34_7_TO_1",
            "encoder": "resnet34",
            "encoder_weights": None,
            "activation": None,
            "in_channels": 7,
            "out_channels": 1,
            "init": "FROM_SCRATCH",
            "optimizer": "Adam",
            "learning_rate": 1e-4,
            "adam_betas": [0.9, 0.999],
            "adam_eps": 1e-8,
            "weight_decay": 0,
            "scheduler": None,
            "max_epochs": 30,
            "early_stopping_patience": 5,
            "early_stopping_min_delta": 0,
            "seed": SEED,
            "loss": "L1_NORMALIZED_RESIDUAL_CORE128",
            "loss_reduction": "mean valid core pixels",
            "checkpoint_selection": "minimum DEV normalized residual MAE; earliest epoch on tie",
            "DEV_metric": "equal macroblock mean of valid-core normalized residual MAE",
            "batch_size": None,
            "batch_size_status": "I09 must freeze after memory-only dry run before training",
            "augmentation": None,
            "sampling": "fixed spatial lattice; TRAIN-only terrain sampling optional future",
            "DEV_EVAL_sampling": "natural valid spatial distribution; no balancing",
            "save": [
                "best_epoch",
                "DEV_metric",
                "optimizer_state",
                "normalization",
                "target_scale",
                "training_config",
                "metadata",
                "library_versions",
            ],
            "training_executed": False,
        },
        "evaluation_contract": {
            "baselines": {
                "B0": "bilinear coarse->target",
                "B1": "bicubic comparator only",
                "B2": "legacy 3x if compatible; legacy stack unchanged; report incompatibility",
                "M1": "new model",
            },
            "truth": "T_native only within synthetic task",
            "error_definition": "prediction minus native target, meters",
            "metrics": [
                "bias",
                "MAE",
                "RMSE",
                "median_error",
                "NMAD",
                "P01",
                "P05",
                "P50",
                "P95",
                "P99",
                "max_abs",
            ],
            "NMAD": "1.4826*median(abs(e-median(e)))",
            "abs_error_thresholds_m": [0.25, 0.5, 1, 2, 5, 10],
            "aggregation": "per macroblock and terrain stratum, equal macroblock global average",
            "structural_primary": ["slope", "roughness", "curvature", "local_relief"],
            "structural_secondary": ["aspect (circular; target slope>=2deg)", "TPI", "gradient"],
            "structure_error": "MAE/bias versus T_native; same valid support and physical stencils",
            "structure_operators": (
                "S02 terrain_attributes: local90m/intermediate300m physical windows"
            ),
            "hydrology": [
                "strict_pits",
                "downslope_fraction",
                "flat_fraction",
                "robust_local_relationships",
            ],
            "hydrology_claim": "consistency with proxy, never real drainage accuracy",
            "coarse_consistency": (
                "D3(T_pred)-L_coarse: bias,MAE,max_abs; diagnostic, not initial loss"
            ),
            "residuals": "target TRAIN distribution then predicted/target paired by block/terrain",
            "bootstrap": {
                "unit": "MACROBLOCK",
                "seed": SEED,
                "replicates": 10000,
                "CI": "paired percentile95% of equal-block mean M1-B0 MAE and RMSE",
                "min_eval_blocks": 20,
                "small_n": "NOT_ASSESSABLE_SMALL_N; no PASS overall",
                "pixelwise_p_values": False,
            },
            "eval_policy": "one final evaluation after DEV selection; no tuning or reselection",
        },
        "acceptance_gates": {
            "proxy_accuracy": {
                "all_required": True,
                "macro_MAE_M1_lt_B0": True,
                "macro_RMSE_M1_lt_B0": True,
                "median_block_relative_MAE_improvement_min": 0.05,
                "fraction_eval_blocks_improving_MAE_min": 0.7,
                "bootstrap_MAE_difference_CI_upper_max": 0,
                "small_n": "NOT_ASSESSABLE_SMALL_N prevents PASS",
                "thresholds_posthoc_changes": False,
            },
            "relative_improvement": "(MAE_B0-MAE_M1)/MAE_B0; B0=0 requires M1=0, improvement=0",
            "proxy_structural": {
                "max_macro_MAE_regression_fraction": 0.02,
                "primary": ["slope", "roughness", "curvature", "local_relief"],
                "baseline_zero": "candidate error must be zero",
                "unavailable": "NOT_ASSESSABLE prevents PASS",
            },
            "transfer_prerequisite": "DEV finite selected checkpoint AND all proxy gates PASS",
            "transfer_A": (
                "CRS/transform/shape/validity/NoData/nonfinite/determinism/"
                "P1/postguard/COG/readability; any fail REJECT"
            ),
            "transfer_D": (
                "report slope/aspect/curvature/roughness/TPI/relief/gradient; no "
                "legacy equality gate"
            ),
            "transfer_E": (
                "frozen robust new pits and downslope loss; generalized >=3/9 ROIs -> REJECT"
            ),
            "transfer_F": (
                "frozen I04 seam/first/second differences/distance bins/periodicity; imprint REJECT"
            ),
            "ocean": "frozen S02 WATER ceiling; mean_abs correction,pits,flats,slope,roughness,PSD",
            "flat": (
                "frozen I07 control: roughnessP95 > legacyP95+q or robust hydrology "
                "failure -> REJECT"
            ),
            "transfer_pipeline": (
                "same sources/grids/reflectance/mask; COSINE_FEATHER,P1,50m,B+R_pred_m"
            ),
            "normalization_transfer": "exact TRAIN input parameters and target inverse scale",
            "correction_distribution": [
                "P_raw",
                "P_candidate",
                "effective",
                "max",
                "quantiles",
                "sign_fractions",
            ],
            "result_states": ["REJECT_PROXY", "PASS_PROXY_ONLY", "PASS_PROXY_AND_TECHNICAL_10M"],
            "promotion": (
                "only final state permits opening separate production adoption; never automatic"
            ),
            "altitude_accuracy_10m_claim": False,
        },
        "checkpoint_metadata_schema": metadata_schema(),
    }


def seal_split(rows, counts, files, geometry, exclusions):
    sealed = corpus_status(counts) == "SUFFICIENT_BLOCK_DIVERSITY"
    return {
        "schema": "S02-I08-proxy-split.v1",
        "seed": SEED,
        "assignment_unit": "MACROBLOCK",
        "ratio": [0.7, 0.15, 0.15],
        "assignment_algorithm": "5-feature stable rank-sum strata7, seeded shuffle, quota deficit",
        "counts": counts,
        "files": files,
        "geometry": geometry,
        "I06_exclusions": exclusions,
        "PROXY_EVAL_SEALED": sealed,
        "metrics_consumed": False,
        "EVAL_forbidden_uses": [
            "LR",
            "epoch",
            "normalization",
            "architecture",
            "loss",
            "selection",
        ],
        "blocks": rows,
        "membership": {s: [r["id"] for r in rows if r["split"] == s] for s in SPLITS},
        "seal_rule": (
            "exclusive file + SHA256 in decision; future corpus build must authenticate hash"
        ),
    }


def analytic_checks():
    t = Affine(30, 0, 300, 0, -30, 600)
    rr, cc = np.mgrid[:18, :21]
    target, valid = native_meters((rr * rr + cc * 5).astype(np.int32), np.ones(rr.shape, bool))
    coarse, base, residual, mask = proxy(target, valid, t, "EPSG:3857")
    err = float(np.max(abs((base + residual - target)[mask])))
    if err > 1e-5:
        raise ValueError("proxy identity failed")
    return {
        "fixture": "native int32 centi-metric quadratic surface; D3 then GDAL bilinear",
        "coarse_shape": list(coarse.shape),
        "identity_max_abs_m": err,
        "T_equals_B_plus_R": True,
        "tolerance_m": 1e-5,
        "target_meters": True,
        "training_executed": False,
    }


def create_before(out):
    """First-run preservation for independent reproduction on the fixed baseline."""
    out.mkdir(parents=True, exist_ok=False)
    paths = {ROOT / p for p in git("ls-files").splitlines() if (ROOT / p).is_file()}
    for folder in (ROOT / "outputs/diagnostics").iterdir():
        if folder.is_dir() and folder != out and folder.name.startswith(("S01", "S02")):
            paths.update(p for p in folder.rglob("*") if p.is_file())
    paths.add(SOURCE)
    for p in SOURCE.parent.glob(SOURCE.name + ".*"):
        paths.add(p)
    write(
        out / "manifest_before.json",
        {
            "git": authenticate_refs(),
            "initial_status": git("status", "--short"),
            "origin": git("remote", "get-url", "origin"),
            "source": identity(SOURCE),
            "protected_files": [identity(p) for p in sorted(paths)],
            "live_origin": None,
            "live_origin_note": "local refs only; live check required in final validation",
        },
    )


def design(out):
    start = time.perf_counter()
    refs = authenticate_refs()
    if not (out / "manifest_before.json").exists():
        create_before(out)
    if any(p.name != "manifest_before.json" for p in out.iterdir()):
        raise FileExistsError("design output exists; refusing overwrite")
    before = read(out / "manifest_before.json")
    if before["git"] != refs or before["source"]["sha256"] != SOURCE_HASH:
        raise ValueError("BLOCKED_SOURCE_OR_REFS: preservation differs")
    source_id = identity(SOURCE)
    if source_id["sha256"] != SOURCE_HASH:
        raise ValueError("BLOCKED_SOURCE: not the authenticated historical native source")
    files = [source_id, identity(ROI_FILE)]
    for path in SOURCE.parent.glob(SOURCE.name + ".*"):
        files.append(identity(path))
    for name in (
        "S02-I01-scientific-baseline/acceptance_gates.json",
        "S02-I04-tiling-ablation/acceptance.json",
        "S02-I06-residual-composition/decision.json",
        "S02-I07-spectral-domain/intervention_contract.json",
        "S02-I07-spectral-domain/decision.json",
    ):
        p = ROOT / "outputs/diagnostics" / name
        if p.exists():
            files.append(identity(p))
    rois = read(ROI_FILE)["ROIs"]
    if len(rois) != 9:
        raise ValueError("BLOCKED_I06_EXCLUSION: expected nine ROIs")
    payloads = contracts()
    with rasterio.open(SOURCE) as ds:
        if ds.count != 1 or ds.crs is None or ds.scales != (1.0,) or ds.offsets != (0.0,):
            raise ValueError("BLOCKED_SOURCE_CONTRACT: band/CRS/scale/offset differs")
        try:
            grid = validate_grid(ds.transform, ds.shape)
        except ValueError as exc:
            write(
                out / "decision.json",
                {
                    "TRAINING_DESIGN_STATUS": "BLOCKED_GRID_GEOMETRY",
                    "reason": str(exc),
                    "TRAINING_EXECUTED": False,
                    "PRODUCTION_CHANGE": False,
                    "NEXT_STAGE": "PROXY_CORPUS_DESIGN_REPAIR",
                },
            )
            return
        geometry = patch_geometry(ds, grid)
        payloads["patch_geometry"] = geometry
        inventory, exclusions = build_inventory(ds, geometry, rois)
        rows, counts = assign_blocks(inventory)
        # Full source mask audit; no hidden assumption from all_valid metadata.
        valid_count, total_count = 0, 0
        mask_hasher = hashlib.sha256()
        for r in range(0, ds.height, 384):
            window = Window(0, r, ds.width, min(384, ds.height - r))
            raw = ds.read(1, window=window)
            valid = (ds.read_masks(1, window=window) > 0) & np.isfinite(raw)
            valid_count += int(valid.sum())
            total_count += raw.size
            mask_hasher.update(valid.astype(np.uint8).tobytes())
        payloads["source_grid_contract"] = {
            "file": source_id,
            "CRS": str(ds.crs),
            "transform": list(ds.transform)[:6],
            "shape": list(ds.shape),
            "dtype": list(ds.dtypes),
            "nodata": ds.nodata,
            "scales": list(ds.scales),
            "offsets": list(ds.offsets),
            "bounds": list(ds.bounds),
            "mask_flags": [[flag.name for flag in flags] for flags in ds.mask_flag_enums],
            "valid_pixels": valid_count,
            "total_pixels": total_count,
            "valid_fraction": valid_count / total_count,
            "valid_mask_sha256_uint8_row_major": mask_hasher.hexdigest(),
            "valid_mask": "GDAL mask AND finite AND not nodata; zero remains valid",
            "operational_numeric": "raw float32 *0.01 then round(2), native grid only",
            "datum": "UNAUTHENTICATED; no datum invented",
            "grid": grid,
            "physical_spacing": geometry["physical_pixel_spacing_m_range"],
            "warning": "EPSG3857 projected spacing is not ground spacing",
        }
        # Read only TRAIN targets after assignment. EVAL target error/residual is sealed.
        sampled, relations, identities = [], [], []
        train_rows = [b for b in rows if b["split"] == "TRAIN"]
        for row in train_rows:
            # Deterministic first 4 eligible supports per TRAIN block. Take 4px
            # source halo snapped outward to global D3 phase, never another block.
            for p in row["patches"][:4]:
                c0 = (p[0] - DEGRADATION_HALO) // 3 * 3
                r0 = (p[1] - DEGRADATION_HALO) // 3 * 3
                c1 = math.ceil((p[2] + DEGRADATION_HALO) / 3) * 3
                r1 = math.ceil((p[3] + DEGRADATION_HALO) / 3) * 3
                window = Window(c0, r0, c1 - c0, r1 - r0)
                target, valid = native_meters(
                    ds.read(1, window=window), ds.read_masks(1, window=window) > 0
                )
                _, base, residual, good = proxy(target, valid, ds.window_transform(window), ds.crs)
                rr, cc = p[1] - r0 + HALO, p[0] - c0 + HALO
                core = np.s_[rr : rr + CORE, cc : cc + CORE]
                values = residual[core][good[core]]
                sampled.append(values)
                sample_target = target[core]
                dy, dx = np.gradient(sample_target.astype(float))
                gradient = np.hypot(dx, dy) / np.mean(
                    physical_spacing(ds.crs, ds.transform, p[0], p[1])
                )
                windows = np.lib.stride_tricks.sliding_window_view(sample_target, (3, 3))
                rough = windows.std(axis=(-1, -2))
                absolute = abs(residual[core])
                relationships = {}
                for name, x, y in (
                    ("slope_degrees", np.degrees(np.arctan(gradient)), absolute),
                    ("roughness_m", rough, absolute[1:-1, 1:-1]),
                ):
                    ok = np.isfinite(x) & np.isfinite(y)
                    relationships[name] = (
                        float(np.corrcoef(x[ok], y[ok])[0, 1])
                        if ok.sum() > 2 and x[ok].std() > 0 and y[ok].std() > 0
                        else None
                    )
                error = float(abs(target[core] - (base[core] + residual[core]))[good[core]].max())
                identities.append(error)
                relations.append(
                    {
                        "block_id": row["id"],
                        "patch": p,
                        "split": "TRAIN",
                        "n": int(values.size),
                        "pearson_abs_residual": relationships,
                    }
                )
        sample_stats = stats(np.concatenate(sampled)) if sampled else {"n": 0}
    split = seal_split(rows, counts, files, geometry, exclusions)
    payloads.update(
        {
            "macroblock_inventory": {
                "blocks": inventory,
                "valid_fraction_min": 0.95,
                "partial_edge_blocks": "inventory only; never assigned",
                "patch_counts": {
                    s: sum(r["valid_patch_count"] for r in rows if r["split"] == s) for s in SPLITS
                },
            },
            "terrain_block_statistics": {
                "blocks": [
                    {k: v for k, v in b.items() if k not in ("patches", "excluded_pixel_bounds")}
                    for b in inventory
                ],
                "prediction_or_future_error_used": False,
            },
            "proxy_split_manifest": split,
            "proxy_identity_checks": {
                "analytic": analytic_checks(),
                "TRAIN_sample_max_abs_identity_m": max(identities, default=None),
                "sample_count": len(identities),
                "EVAL_residual_read": False,
            },
            "target_residual_statistics": {
                "support": "TRAIN only; first4 eligible cores per block",
                "statistics": sample_stats,
                "samples": relations,
                "TARGET_SCALE_M_fit": False,
                "warning": "sample is descriptive; not normalization fit",
            },
            "compute_plan": {
                "python": platform.python_version(),
                "hardware": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "libraries": {
                    p: importlib.metadata.version(p)
                    for p in ("numpy", "rasterio", "pyproj", "torch", "segmentation-models-pytorch")
                },
                "corpus_native_pixels": math.prod(grid["target_shape"]),
                "estimated_float32_seven_channel_bytes": 4 * 7 * math.prod(grid["target_shape"]),
                "patch_float32_input_bytes": SUPPORT * SUPPORT * 7 * 4,
                "hardware_policy": "I09 memory-only dry run fixes batch size before optimizer",
                "training_runtime": "NOT_MEASURED; CPU capture runtime is not training ETA",
                "design_seconds_before_serialization": time.perf_counter() - start,
                "training_executed": False,
            },
        }
    )
    for name, payload in payloads.items():
        write(out / (name + ".json"), payload)
    sufficient = corpus_status(counts) == "SUFFICIENT_BLOCK_DIVERSITY"
    decision = {
        "TRAINING_DESIGN_STATUS": "READY" if sufficient else "BLOCKED_INSUFFICIENT_BLOCK_DIVERSITY",
        "TRAINING_SUPERVISION": "SCALE_RECURSIVE_3X_PROXY",
        "SOURCE_NATIVE_RESOLUTION": grid["native_resolution"],
        "PROXY_LOW_RESOLUTION": grid["coarse_resolution"],
        "PROXY_TARGET_RESOLUTION": grid["native_resolution"],
        "RESOLUTION_UNIT": "EPSG3857 projected units; physical range in patch_geometry",
        "DEGRADATION_OPERATOR": "3X3_VALID_MEAN",
        "PROXY_BASE_INTERPOLATOR": "BILINEAR",
        "TARGET_SEMANTICS": "NATIVE_TARGET_MINUS_BILINEAR_BASE",
        "TARGET_UNIT": "METERS_BY_CONSTRUCTION",
        "TARGET_SCALE_POLICY": "TRAIN_STD_ONLY",
        "INPUT_DOMAIN": "CURRENT_REFLECTANCE",
        "CHANNEL7": "1_VALID_0_INVALID",
        "MODEL_ARCHITECTURE": "SMP_UNET_RESNET34_7_TO_1",
        "MODEL_INIT": "FROM_SCRATCH",
        "LOSS": "L1_NORMALIZED_RESIDUAL_CORE128",
        "PATCH_SUPPORT": SUPPORT,
        "LOSS_CORE": CORE,
        "HALO": HALO,
        "SPATIAL_SPLIT": "BLOCKED_70_15_15",
        "PROXY_EVAL_SEALED": split["PROXY_EVAL_SEALED"],
        "CORPUS_BLOCK_COUNTS": counts,
        "PROXY_CORPUS_STATUS": corpus_status(counts),
        "INDEPENDENT_10M_TRUTH": "ABSENT",
        "TRAINING_EXECUTED": False,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": (
            "S02_I09_PROXY_CORPUS_BUILD_AND_FIRST_TRAINING"
            if sufficient
            else "PROXY_CORPUS_DESIGN_REPAIR"
        ),
        "NEXT_STAGE_STARTED": False,
        "CLAIM_SCOPE": "TRAINING_DESIGN_AND_SCALE_RECURSIVE_PROXY_ONLY",
        "proxy_split_manifest_sha256": sha(out / "proxy_split_manifest.json"),
        "script": identity(__file__),
        "bootstrap_CI_status": "NOT_MEASURED_NO_TRAINING",
        "bootstrap_CI_design_readiness": (
            "SUFFICIENT_N_FOR_PREREGISTERED_CI"
            if counts["PROXY_EVAL"] >= 20
            else "NOT_ASSESSABLE_SMALL_N"
        ),
        "design_readiness": (
            "DEM corpus feasible; I09 still must build spectra, fit TRAIN stats, freeze batch"
        ),
    }
    write(out / "decision.json", decision)
    print(json.dumps(decision, indent=2), flush=True)


def verify(out):
    before = read(out / "manifest_before.json")
    refs = authenticate_refs()
    changed, missing = [], []
    for record in before["protected_files"]:
        p = Path(record["path"])
        if not p.is_file():
            missing.append(str(p))
        elif sha(p) != record["sha256"]:
            changed.append(str(p))
    if changed or missing:
        raise ValueError({"changed_protected": changed, "missing": missing})
    files = [identity(p) for p in sorted(out.rglob("*")) if p.is_file()]
    write(
        out / "manifest_after.json",
        {
            "git": refs,
            "git_status_short": git("status", "--short"),
            "protected_file_count": len(before["protected_files"]),
            "changed": changed,
            "missing": missing,
            "artifacts": files,
            "script": identity(__file__),
            "report": identity(ROOT / "docs/V1_1_S02_MODEL_RETRAINING_DESIGN.md"),
            "tests": identity(ROOT / "tests/unit/test_sr_retraining_design.py"),
            "training_executed": False,
            "optimizer_steps": 0,
            "new_checkpoints": [],
            "production_change": False,
            "commit_or_push": False,
            "source_now": identity(SOURCE),
        },
    )
    print("preservation verified:", len(before["protected_files"]), "files", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("outputs must remain within workspace diagnostics")
    if args.verify:
        verify(out)
    else:
        design(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
