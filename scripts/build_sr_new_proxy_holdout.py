#!/usr/bin/env python3
"""I13: source discovery and immutable, performance-blind proxy holdout phases.

No model/optimizer is instantiated. Absent compatible source is a valid blocked
outcome, never permission to acquire a different DEM or reuse exposed geometry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from shapely.geometry import Polygon, box
from shapely.ops import transform as geometry_transform

import build_sr_proxy_corpus as corpus
import cleanup_sr_intermediate_checkpoints as cleanup
from fathom_values import FathomValues, convert_fathom_raw_to_meters

ROOT, BASE, HEAD = cleanup.ROOT, cleanup.BASE, cleanup.HEAD
OUTPUT = BASE / "run02"
I09 = ROOT / "outputs/diagnostics/S02-I09-proxy-corpus/run05"
I12 = cleanup.I12
SOURCE = corpus.i08.SOURCE
SOURCE_SHA = corpus.i08.SOURCE_HASH
CHANNELS = ["B_proxy", "red", "green", "blue", "nir", "ndvi", "dem_valid_mask"]
SCALE = 3.276184347757525
CONSUMED = "CONSUMED_BY_M1_ONE_SHOT_EVALUATION"
BLOCKED_SOURCE = "BLOCKED_NEW_COMPATIBLE_SOURCE_REQUIRED"
read, write, sha, identity, require = (
    cleanup.read,
    cleanup.write,
    cleanup.sha,
    cleanup.identity,
    cleanup.require,
)


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def receipt(out, phase, products):
    write(
        out / f"{phase}_receipt.json",
        {"utc": corpus.now(), "phase": phase, "files": [identity(out / p) for p in products]},
    )


def prior(out, phase):
    cleanup.verify_records(read(out / f"{phase}_receipt.json"))


def phase_authenticate(out):
    require(out.parent.resolve() == BASE.resolve() and out.name.startswith("run"), "output root")
    out.mkdir(parents=True, exist_ok=False)
    tombstones = cleanup.load_tombstones()
    auth = cleanup.authenticate(tombstones, full=True)
    write(
        out / "manifest_before.json",
        {
            "HEAD": HEAD,
            "utc": corpus.now(),
            "script": identity(__file__),
            "cleanup_script": identity(cleanup.__file__),
            "preservation_baseline": identity(cleanup.OUTPUT / "protected_manifest_before.json"),
            "cleanup_validation": identity(cleanup.OUTPUT / "cleanup_validation.json"),
            "loss_contract": identity(I12 / "loss_contract_m2_v1.json"),
            "holdout_contract": identity(I12 / "holdout_contract_v1.json"),
        },
    )
    write(out / "baseline_authentication.json", auth)
    write(
        out / "eval_consumption_status.json",
        {
            "PROXY_EVAL_V2_STATUS": CONSUMED,
            "FUTURE_M2_REUSE_OF_EVAL_V2": "PROHIBITED_FOR_UNBIASED_MODEL_SELECTION",
            "M2_INDEPENDENT_EVAL_REQUIREMENT": "NEW_UNSEEN_PROXY_HOLDOUT_REQUIRED",
        },
    )
    receipt(
        out,
        "authenticate",
        ["manifest_before.json", "baseline_authentication.json", "eval_consumption_status.json"],
    )


def provenance_sources():
    """Only explicit local raster source identities in existing provenance.

    Discovery roots are parents of those source records, never generic path
    inventories, model artifacts, imagery, caches or arbitrary drive roots.
    """
    records = [
        {
            "path": str(SOURCE),
            "sha256": SOURCE_SHA,
            "evidence": str(I12 / "holdout_contract_v1.json"),
            "numeric_semantics": "float32(raw)*0.01; round2",
            "source_class": "LOCAL_NATIVE_NOMINAL30M_NUMERIC_CONVENTION",
        }
    ]
    manifests = [I12 / "holdout_contract_v1.json"]
    # Source metadata used in S01/S02 are explicitly named, small provenance files.
    for folder in sorted((ROOT / "outputs/diagnostics").iterdir()):
        if folder == BASE or not folder.is_dir():
            continue
        for p in sorted(folder.rglob("*.json")):
            if (
                any(token in p.name.lower() for token in ("source", "provenance", "baseline"))
                and p.stat().st_size < 2 * 1024**2
                and "sentinel" not in str(p).lower()
                and "tests" not in str(p).lower()
            ):
                manifests.append(p)
    seen = {cleanup.key(SOURCE)}

    def visit(obj, evidence, source_context=False):
        if isinstance(obj, dict):
            local = obj.get("path")
            if (
                source_context
                and isinstance(local, str)
                and Path(local).suffix.lower() in {".tif", ".tiff", ".vrt"}
            ):
                p = Path(local)
                k = cleanup.key(p)
                if p.is_absolute() and p.exists() and "outputs" not in p.parts and k not in seen:
                    seen.add(k)
                    records.append(
                        {
                            "path": str(p),
                            "sha256": obj.get("sha256"),
                            "evidence": str(evidence),
                            "numeric_semantics": obj.get("numeric_semantics"),
                            "source_class": obj.get("source_class"),
                            "resolution_compatibility": obj.get("resolution_compatibility"),
                            "relation_to_old_source": obj.get("relation_to_old_source"),
                        }
                    )
            for k, value in obj.items():
                visit(
                    value,
                    evidence,
                    source_context
                    or k in {"reference_source", "source", "native_source", "DEM_source"},
                )
        elif isinstance(obj, list):
            for v in obj:
                visit(v, evidence, source_context)

    for p in manifests:
        visit(read(p), p, source_context="source" in p.name.lower())
    return records, [identity(p) for p in manifests]


def discover_paths(roots):
    result, ignored = [], []
    forbidden = {
        "outputs",
        "sentinel",
        "sentinel_shared_assets",
        "tmp",
        "temp",
        "targets",
        "fill depressions",
        "findnoflowcells",
    }
    for root in sorted({Path(r).resolve() for r in roots}):
        require(root.parent != root, "whole-drive discovery prohibited")
        if not root.exists():
            continue
        for parent, directories, files in os.walk(root, followlinks=False):
            directories[:] = sorted(
                d
                for d in directories
                if d.casefold() not in forbidden and not cleanup.c.is_link(Path(parent) / d)
            )
            for name in sorted(files):
                p = Path(parent) / name
                if p.suffix.lower() not in {".tif", ".tiff", ".vrt"}:
                    continue
                if cleanup.c.is_link(p) or any(
                    x in name.lower()
                    for x in (
                        "sentinel",
                        "b02",
                        "b03",
                        "b04",
                        "b08",
                        "sr_output",
                        "_sr_",
                        "_interpol_",
                        "_noflow_",
                        "_fill_",
                        "target",
                        "temporary",
                    )
                ):
                    ignored.append({"path": str(p), "reason": "imagery/derived/temporary/link"})
                else:
                    result.append(p)
    return sorted(set(result)), ignored


def source_inventory(path, provenance):
    info = identity(path)
    with rasterio.open(path) as ds:
        require(ds.crs is not None, "source CRS absent")
        geometry = corpus.i08.patch_geometry(ds, {})
        info.update(
            {
                "CRS": str(ds.crs),
                "shape": list(ds.shape),
                "dtype": list(ds.dtypes),
                "bands": ds.count,
                "transform": list(ds.transform)[:6],
                "pixel_spacing_projected": list(ds.res),
                "bounds": list(ds.bounds),
                "nodata": ds.nodata if ds.nodata is None or math.isfinite(ds.nodata) else "NaN",
                "scale": list(ds.scales),
                "offset": list(ds.offsets),
                "ground_spacing_m_range": geometry["physical_pixel_spacing_m_range"],
                "geometry": geometry,
                "VERTICAL_DATUM_STATUS": "UNAUTHENTICATED",
            }
        )
    proofs = [
        p
        for p in provenance
        if cleanup.key(p["path"]) == cleanup.key(path) and p.get("sha256") == info["sha256"]
    ]
    original = info["sha256"] == SOURCE_SHA
    # Authenticated existing numeric conversion is mandatory; metadata scales
    # alone cannot establish the raw source's units or justify a new conversion.
    numeric = next(
        (
            p
            for p in proofs
            if p.get("numeric_semantics") == "float32(raw)*0.01; round2"
            and p.get("source_class") == "LOCAL_NATIVE_NOMINAL30M_NUMERIC_CONVENTION"
        ),
        None,
    )
    info.update(
        {
            "provenance": proofs,
            "source_provenance_status": (
                "LOCAL_BYTES_GRID_AND_OPERATIONAL_CONVENTION_AUTHENTICATED"
                if proofs
                else "UNAUTHENTICATED"
            ),
            "supplier_product_version_lineage": "UNRESOLVED; family suggested by filename only",
            "numeric_semantics": numeric["numeric_semantics"] if numeric else None,
            "relation_to_old_source": "ORIGINAL_SOURCE"
            if original
            else "NEW_REQUIRES_COMPATIBILITY_AUTHENTICATION",
            "priority": 3 if original else 1,
        }
    )
    valid_grid = (
        info["bands"] == 1
        and info["transform"][0] > 0
        and info["transform"][4] < 0
        and info["transform"][1] == info["transform"][3] == 0
    )
    physical_compatibility = original or bool(
        numeric and numeric.get("resolution_compatibility") == "SAME_PHYSICAL_PROXY_TASK"
    )
    info["compatible"] = bool(numeric and valid_grid and physical_compatibility)
    if numeric and not original:
        relation = numeric.get("relation_to_old_source")
        info["relation_to_old_source"] = relation or "NEW_COMPATIBLE_GEOGRAPHY_OR_MOSAIC"
        info["priority"] = 2 if relation == "PROVEN_UNSEEN_EXTENSION" else 1
    info["compatibility_reason"] = (
        "authenticated source/hash/raw semantics and physical proxy task"
        if info["compatible"]
        else "REJECT_SOURCE_CANDIDATE: numeric/source-class/resolution compatibility "
        "not authenticated; "
        "no conversion or physical-resolution tolerance inferred from filename"
    )
    return info


def transformed_polygon(bounds, source_crs, target_crs):
    """Densified boundary then real polygon intersection, including CRS change."""
    x0, y0, x1, y1 = bounds
    ring = []
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    for a, b in zip(corners[:-1], corners[1:], strict=True):
        ring.extend(
            (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            for t in np.linspace(0, 1, 33, endpoint=False)
        )
    polygon = Polygon(ring)
    if source_crs != target_crs:
        fn = Transformer.from_crs(source_crs, target_crs, always_xy=True).transform
        polygon = geometry_transform(fn, polygon)
    require(polygon.is_valid and not polygon.is_empty, "invalid exclusion geometry")
    return polygon


def exclusion_registry():
    contract = read(I12 / "holdout_contract_v1.json")
    cleanup.verify_records(contract["footprint_registry_sources"])
    split = read(I09 / "proxy_split_manifest_v2.json")
    entries = []
    for b in split["blocks"]:
        if b["eligible"]:
            entries.append(
                {
                    "id": b["id"],
                    "group": b["split"],
                    "bounds": b["bounds"],
                    "CRS": "EPSG:3857",
                    "source_sha256": SOURCE_SHA,
                }
            )
    for b in contract["I06_exclusions_and_buffer"]:
        entries.append(
            {
                "id": b["name"],
                "group": "I06_BUFFER",
                "bounds": b["buffered_bounds"],
                "CRS": "EPSG:3857",
                "source_sha256": SOURCE_SHA,
            }
        )
    roi_file = ROOT / "outputs/diagnostics/S02-I01-scientific-baseline/roi_manifest.json"
    for b in read(roi_file)["ROIs"]:
        entries.append(
            {
                "id": b["name"],
                "group": "M2_INFLUENCING_DIAGNOSTICS",
                "bounds": b["bounds"],
                "CRS": b["crs"],
                "source_sha256": SOURCE_SHA,
            }
        )
    return {
        "entries": entries,
        "provenance": contract["footprint_registry_sources"],
        "coverage": "I01 fixed ROIs + I06 buffered ROIs + full I09 TRAIN/DEV/EVAL footprints; "
        "I08-I12 corpus diagnostics use this same full 63-block spatial union",
        "spatial_not_id_exclusion": True,
    }


def candidate_universe(source, exclusions):
    edge = source["geometry"]["macroblock_edge_pixels"]
    h, w = source["shape"]
    t = Affine(*source["transform"])
    projected_exclusions = [
        (r, transformed_polygon(r["bounds"], r["CRS"], source["CRS"]))
        for r in exclusions["entries"]
    ]
    candidates = []
    with rasterio.open(source["path"]) as ds:
        for row in range(math.ceil(h / edge)):
            for col in range(math.ceil(w / edge)):
                c0, r0 = col * edge, row * edge
                c1, r1 = min(c0 + edge, w), min(r0 + edge, h)
                bounds = list(rasterio.windows.bounds(Window(c0, r0, c1 - c0, r1 - r0), t))
                polygon = box(*bounds)
                overlaps = [
                    e["group"] + ":" + e["id"]
                    for e, p in projected_exclusions
                    if polygon.intersection(p).area > 0
                ]
                complete = c1 - c0 == r1 - r0 == edge
                # Only a validity mask is read before membership; no DEM values,
                # target, spectral response or performance statistics are read.
                valid = (
                    bool(ds.read_masks(1, window=Window(c0, r0, c1 - c0, r1 - r0)).all())
                    if complete
                    else False
                )
                candidates.append(
                    {
                        "qualified_id": f"{source['sha256']}:r{row:03}_c{col:03}",
                        "pixel_bounds": [c0, r0, c1, r1],
                        "bounds": bounds,
                        "WGS84_bounds": list(
                            transformed_polygon(bounds, source["CRS"], "EPSG:4326").bounds
                        ),
                        "complete": complete,
                        "source_valid_geometry": valid,
                        "overlap_exclusions": overlaps,
                        "eligible": complete and valid and not overlaps,
                    }
                )
    return candidates


def source_selection(sources):
    eligible = [s for s in sources if s["compatible"] and s["eligible_complete_blocks"] >= 20]
    eligible.sort(
        key=lambda s: (
            s["priority"],
            digest({k: s[k] for k in ("sha256", "CRS", "transform", "shape", "numeric_semantics")}),
        )
    )
    return eligible[0] if eligible else None


def select_twenty(source, rows):
    eligible = []
    for r in rows:
        if (
            r["eligible"]
            and r["complete"]
            and r["source_valid_geometry"]
            and not r["overlap_exclusions"]
        ):
            r = dict(r)
            r["selection_key"] = digest(
                [42, source["sha256"], source["CRS"], source["transform"], r["pixel_bounds"]]
            )
            eligible.append(r)
    require(len({r["qualified_id"] for r in eligible}) == len(eligible), "duplicate candidate IDs")
    require(len(eligible) >= 20, "BLOCKED_INSUFFICIENT_HOLDOUT_BLOCKS")
    return sorted(eligible, key=lambda r: (r["selection_key"], r["qualified_id"]))[:20]


def source_requirement():
    return {
        "source_class": "technically compatible native nominal30m DEM with the same "
        "authenticated operational numeric convention; supplier/product lineage unresolved",
        "numeric_semantics": "float32(raw)*0.01; round2, only with authenticated provenance",
        "minimum_spatial_extent": "at least20 complete independent macroblocks "
        "after all spatial exclusions; each edge >=max(30km ground,6*160 physical pixels), "
        "rounded up to3 pixels; >=18000 km2 before buffers",
        "resolution_tolerance": "small legitimate same-class differences require provenance and "
        "documented projected AND physical spacing; no new numeric percent cutoff inferred here; "
        "substantial task change BLOCK_INCOMPATIBLE_RESOLUTION",
        "reference_projected_spacing_m": 32.13428739056068,
        "reference_ground_spacing_m_range": [28.245413052306876, 28.900735868228978],
        "CRS_constraints": "authenticated CRS, exact transformations to exclusion registry, "
        "north-up D3 phase; EPSG:3857 must document ground spacing by latitude",
        "minimum_complete_eligible_blocks": 20,
        "old_edge_blocks_permitted": False,
        "vertical_datum": "UNAUTHENTICATED allowed for proxy; no absolute altitude accuracy claim",
        "new_source_acquisition_executed": False,
    }


def phase_discover(out):
    prior(out, "authenticate")
    corpus.exclusive([out / "source_candidate_inventory.json"])
    proofs, evidence = provenance_sources()
    roots = sorted({SOURCE.parent, *(Path(p["path"]).parent for p in proofs)})
    paths, ignored = discover_paths(roots)
    exclusions = exclusion_registry()
    write(out / "old_footprint_exclusions.json", exclusions)
    sources, universes = [], {}
    for p in paths:
        try:
            s = source_inventory(p, proofs)
            rows = candidate_universe(s, exclusions) if s["compatible"] else []
            s["eligible_complete_blocks"] = sum(r["eligible"] for r in rows)
            s["complete_blocks_before_exclusions"] = sum(r["complete"] for r in rows)
            s["partial_edge_blocks_excluded"] = sum(not r["complete"] for r in rows)
            if s["sha256"] == SOURCE_SHA:
                s["SOURCE_ORIGINAL_HOLDOUT_ELIGIBILITY"] = (
                    "INSUFFICIENT_NEW_BLOCKS" if s["eligible_complete_blocks"] < 20 else "ELIGIBLE"
                )
            universes[s["sha256"]] = rows
            sources.append(s)
        except (rasterio.errors.RasterioError, ValueError) as exc:
            sources.append(
                {
                    **identity(p),
                    "compatible": False,
                    "eligible_complete_blocks": 0,
                    "rejection": str(exc),
                }
            )
    inventory = {
        "roots": [str(r) for r in roots],
        "root_provenance": evidence,
        "files": sources,
        "ignored": ignored,
        "whole_disk_scan": False,
        "target_arrays_read": False,
        "model_metrics_read_for_selection": False,
    }
    write(out / "source_candidate_inventory.json", inventory)
    write(out / "source_candidate_geometry.json", universes)
    selected = source_selection(sources)
    selection = {
        "selected": selected,
        "status": "FOUND_COMPATIBLE" if selected else BLOCKED_SOURCE,
        "ordering": "priority then SHA256 canonical source identity",
        "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "BLOCKS_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "SENTINEL_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "TARGET_DISTRIBUTION_USED_FOR_SELECTION": False,
    }
    write(out / "source_selection.json", selection)
    if selected is None:
        write(out / "compatible_source_requirement.json", source_requirement())
        write(
            out / "disk_preflight.json",
            {
                "DISK_PREFLIGHT_FOR_HOLDOUT": "BLOCKED",
                "reason": "NOT_REACHED_NO_ELIGIBLE_SOURCE: asset/shard size unknown; "
                "no acquisition",
                "free_bytes": shutil.disk_usage(ROOT).free,
                "required_formula": "estimated_new_bytes*1.25 +2 GiB",
                "downloads": 0,
            },
        )
        write(out / "decision.json", decision(BLOCKED_SOURCE))
    receipt(
        out,
        "discover-source",
        [
            "old_footprint_exclusions.json",
            "source_candidate_inventory.json",
            "source_candidate_geometry.json",
            "source_selection.json",
        ],
    )


def phase_seal(out):
    prior(out, "discover-source")
    corpus.exclusive(
        [out / "new_holdout_source_contract.json", out / "new_proxy_holdout_manifest_v1.json"]
    )
    source = read(out / "source_selection.json")["selected"]
    require(source is not None, BLOCKED_SOURCE)
    write(out / "new_holdout_source_contract.json", source)
    rows = read(out / "source_candidate_geometry.json")[source["sha256"]]
    write(
        out / "holdout_candidate_universe.json",
        {
            "source": identity(out / "new_holdout_source_contract.json"),
            "candidates": rows,
            "geometry": source["geometry"],
        },
    )
    write(
        out / "candidate_universe_seal.json",
        {
            "files": [
                identity(out / p)
                for p in (
                    "new_holdout_source_contract.json",
                    "holdout_candidate_universe.json",
                    "old_footprint_exclusions.json",
                )
            ],
            "loss_contract_sha256": cleanup.LOSS_SHA,
            "holdout_contract_sha256": cleanup.HOLDOUT_SHA,
        },
    )
    chosen = select_twenty(source, rows)
    write(
        out / "new_proxy_holdout_manifest_v1.json",
        {
            "schema": "S02-I13-UNSEEN-PROXY-HOLDOUT-v1",
            "seed": 42,
            "blocks": chosen,
            "source": identity(out / "new_holdout_source_contract.json"),
            "universe_seal": identity(out / "candidate_universe_seal.json"),
            "geometry": source["geometry"],
            "HOLDOUT_BLOCK_COUNT": len(chosen),
            "membership_immutable": True,
            "performance_based_selection": False,
        },
    )
    receipt(
        out,
        "seal-membership",
        ["new_proxy_holdout_manifest_v1.json", "candidate_universe_seal.json"],
    )


def cache_reusable(cached, requested):
    keys = ("item_id", "asset", "ETag", "version_id", "content_length", "sha256")
    return (
        all(cached.get(k) == requested.get(k) for k in keys)
        and all(cached.get(k) is not None for k in ("item_id", "asset", "content_length", "sha256"))
        and bool(cached.get("ETag") or cached.get("version_id"))
    )


def disk_preflight(parts, free):
    require(all(isinstance(v, int) and v >= 0 for v in parts.values()), "invalid disk estimate")
    estimated = sum(parts.values())
    required = math.ceil(estimated * 1.25) + 2 * cleanup.c.GIB
    return {
        "components_bytes": parts,
        "estimated_new_bytes": estimated,
        "required_free_bytes": required,
        "free_bytes": free,
        "DISK_PREFLIGHT_FOR_HOLDOUT": "PASS" if free >= required else "BLOCKED",
    }


def phase_sentinel(out):
    prior(out, "seal-membership")
    corpus.exclusive([out / "new_holdout_sentinel_item_manifest.json"])
    membership = read(out / "new_proxy_holdout_manifest_v1.json")
    cleanup.verify_records(membership["source"])
    items, assets = [], {}
    for b in membership["blocks"]:
        features, query = corpus.search_items(b["WGS84_bounds"])
        item, choices, order = corpus.choose_item(features)
        remotes = {}
        for band, asset in choices.items():
            remote = corpus.remote_identity(asset["href"])
            require(
                remote.get("content_length") and (remote.get("ETag") or remote.get("version_id")),
                "BLOCKED_SEALED_BLOCK_UNAVAILABLE: remote identity incomplete",
            )
            remotes[band] = remote
            assets[remote["url"]] = remote
        items.append(
            {
                "block_id": b["qualified_id"],
                "item_id": item["id"],
                "item": item,
                "query": query,
                "sorted_item_ids": order,
                "assets": choices,
                "remotes": remotes,
            }
        )
    write(
        out / "sentinel_selection_contract.json", read(I12 / "holdout_contract_v1.json")["Sentinel"]
    )
    write(
        out / "new_holdout_sentinel_item_manifest.json",
        {
            "membership": identity(out / "new_proxy_holdout_manifest_v1.json"),
            "items": items,
            "remote_assets": list(assets.values()),
            "sealed_before_spectral_materialization": True,
        },
    )
    source = read(out / "new_holdout_source_contract.json")
    edge = source["geometry"]["macroblock_edge_pixels"]
    # Conservative: budget all raw assets; uncertain reuse never reduces budget.
    estimate = disk_preflight(
        {
            "unique_raw_assets": sum(int(a["content_length"]) for a in assets.values()),
            "aligned_and_shards": 20 * edge**2 * (7 * 4 + 2 * 4 + 1),
            "metadata": 64 * 1024**2,
            "temporary_overhead": 512 * 1024**2,
        },
        shutil.disk_usage(ROOT).free,
    )
    write(out / "disk_preflight.json", estimate)
    receipt(
        out,
        "sentinel",
        [
            "new_holdout_sentinel_item_manifest.json",
            "sentinel_selection_contract.json",
            "disk_preflight.json",
        ],
    )
    if estimate["DISK_PREFLIGHT_FOR_HOLDOUT"] != "PASS":
        write(out / "decision.json", decision("BLOCKED_INSUFFICIENT_DISK"))


def mechanical_arrays(
    raw, dem_valid, spectral_raw, transform, crs, *, nodata=None, scales=(1.0,), offsets=(0.0,)
):
    """Frozen operators; returns arrays + mechanical identity only, no scores."""
    data = raw if isinstance(raw, FathomValues) else FathomValues(raw, dem_valid)
    converted = convert_fathom_raw_to_meters(data, nodata=nodata, scales=scales, offsets=offsets)
    target, dem_valid = converted.values, converted.valid
    coarse, coarse_valid = corpus.i08.degrade3(target, dem_valid)
    base, valid = corpus.i08.bilinear_base(coarse, coarse_valid, transform, crs, target.shape)
    reflectance = [np.asarray(a, dtype=np.float32) * np.float32(0.0001) for a in spectral_raw]
    red, green, blue, nir = reflectance
    ndvi = corpus.i08.ndvi(red, nir)
    residual = (target - base).astype(np.float32)
    inputs = np.stack([base, red, green, blue, nir, ndvi, dem_valid.astype(np.float32)])
    require(inputs.shape == (7, *target.shape), "channel order/shape")
    require(all(np.isfinite(a).all() for a in (inputs, target, residual)), "BLOCKED_NONFINITE")
    require(valid.all(), "BLOCKED_INVALID_SUPPORT")
    error = float(
        np.max(
            np.abs(
                target.astype(np.float64) - base.astype(np.float64) - residual.astype(np.float64)
            )
        )
    )
    require(error <= 1e-5, "BLOCKED_TARGET_IDENTITY")
    return {
        "inputs": inputs,
        "target_native_m": target,
        "residual_m": residual,
        "proxy_valid": valid,
    }, {
        "identity_max_abs_m": error,
        "shape": list(target.shape),
        "channel_order": CHANNELS,
        "finitude": True,
        "FATHOM_SCALE_FACTOR": 0.01,
        "FATHOM_SCALE_APPLICATION_COUNT": converted.application_count,
        "FATHOM_VALUE_DOMAIN": converted.domain,
        "channel7_valid_pixels": int(dem_valid.sum()),
        "channel7_invalid_pixels": int((~dem_valid).sum()),
    }


def patch_index(blocks, source):
    rows, seen = [], set()
    t = Affine(*source["transform"])
    for b in blocks:
        c0, r0, c1, r1 = b["pixel_bounds"]
        for r in range(r0 + 84, r1 - 84 - 160 + 1, 128):
            for c in range(c0 + 84, c1 - 84 - 160 + 1, 128):
                core = [c + 16, r + 16, c + 144, r + 144]
                token = tuple(core)
                require(token not in seen, "duplicate core")
                seen.add(token)
                rows.append(
                    {
                        "block": b["qualified_id"],
                        "id": f"{b['qualified_id']}:{c}:{r}",
                        "support_bounds": [c, r, c + 160, r + 160],
                        "core_bounds": core,
                        "projected_bounds": list(
                            rasterio.windows.bounds(Window(c, r, 160, 160), t)
                        ),
                        "validity": True,
                    }
                )
    return rows


def phase_build(out):
    prior(out, "sentinel")
    require(
        read(out / "disk_preflight.json")["DISK_PREFLIGHT_FOR_HOLDOUT"] == "PASS",
        "BLOCKED_INSUFFICIENT_DISK",
    )
    corpus.exclusive([out / "shards", out / "sentinel_assets", out / "shard_manifest.json"])
    membership = read(out / "new_proxy_holdout_manifest_v1.json")
    sentinel = read(out / "new_holdout_sentinel_item_manifest.json")
    source = read(out / "new_holdout_source_contract.json")
    require(sha(source["path"]) == source["sha256"], "source changed")
    (out / "shards").mkdir()
    (out / "sentinel_assets").mkdir()
    # Exactly identical authenticated remote objects are shared within this run.
    # Existing I09 bytes need item/asset/version/length/SHA proof before reuse.
    old_cache = read(I09 / "sentinel_source_cache_manifest.json")
    old_items = read(I09 / "sentinel_item_manifest.json")
    cache = {}
    for remote in sentinel["remote_assets"]:
        existing = next(
            (
                a
                for a in old_cache["assets"]
                if a["source"]["url"] == remote["url"]
                and all(
                    a["source"].get(k) == remote.get(k)
                    for k in ("ETag", "version_id", "content_length")
                )
            ),
            None,
        )
        usages = [
            (i["item_id"], band)
            for i in sentinel["items"]
            for band, a in i["assets"].items()
            if a["href"] == remote["url"]
        ]
        old_usages = {
            (i["item_id"], band)
            for i in old_items["items"]
            for band, a in i["assets"].items()
            if a["href"] == remote["url"]
        }
        if existing and set(usages).issubset(old_usages):
            cleanup.verify_records(existing["file"])
            cache[remote["url"]] = {**existing, "reused_I09": True}
        else:
            cache[remote["url"]] = corpus.download_asset(remote, out / "sentinel_assets")
    write(
        out / "sentinel_source_cache_manifest.json",
        {"assets": list(cache.values()), "normalization_refit": False},
    )
    records, validations = [], []
    with rasterio.open(source["path"]) as ds:
        for b in membership["blocks"]:
            item = next(i for i in sentinel["items"] if i["block_id"] == b["qualified_id"])
            c, r, c1, r1 = b["pixel_bounds"]
            transform = ds.transform * Affine.translation(c, r)
            window = Window(c, r, c1 - c, r1 - r)
            spectral, warp_records = [], []
            for band in corpus.BANDS:
                path = cache[item["remotes"][band]["url"]]["file"]["path"]
                with rasterio.open(path) as src:
                    with WarpedVRT(
                        src,
                        crs=ds.crs,
                        transform=transform,
                        width=c1 - c,
                        height=r1 - r,
                        dtype="float32",
                        nodata=np.nan,
                        resampling=Resampling.bilinear,
                    ) as vrt:
                        spectral.append(vrt.read(1, masked=True).filled(np.nan).astype(np.float32))
                    warp_records.append(
                        {
                            "asset": path,
                            "source_crs": str(src.crs),
                            "source_transform": list(src.transform)[:6],
                            "source_shape": list(src.shape),
                            "source_overviews": src.overviews(1),
                            "overview_behavior": "GDAL WarpedVRT AUTO, I09 bilinear operator; "
                            "no10m intermediate",
                        }
                    )
            arrays, validation = mechanical_arrays(
                ds.read(1, window=window),
                ds.read_masks(1, window=window) > 0,
                spectral,
                transform,
                ds.crs,
                nodata=ds.nodata,
                scales=ds.scales,
                offsets=ds.offsets,
            )
            folder = out / "shards" / b["qualified_id"].split(":")[-1]
            folder.mkdir()
            grid = {
                "CRS": str(ds.crs),
                "transform": list(transform)[:6],
                "shape": list(arrays["proxy_valid"].shape),
                "channel_order": CHANNELS,
                "warps": warp_records,
                "FATHOM_SCALE_FACTOR": 0.01,
                "FATHOM_SCALE_APPLICATION_COUNT": 1,
                "FATHOM_VALUE_DOMAIN": "METERS",
            }
            write(folder / "grid.json", grid)
            records.append(
                {
                    "block_id": b["qualified_id"],
                    "grid": identity(folder / "grid.json"),
                    "files": {
                        k: corpus.save_array(folder / f"{k}.npy", a) for k, a in arrays.items()
                    },
                }
            )
            validations.append({"block": b["qualified_id"], **validation})
    require(len(records) == 20, "exact20 shards")
    write(out / "shard_manifest.json", {"shards": records})
    write(
        out / "new_holdout_patch_index.json", {"patches": patch_index(membership["blocks"], source)}
    )
    write(
        out / "mechanical_validation.json",
        {
            "blocks": validations,
            "target_distribution_computed": False,
            "performance_metrics_computed": False,
        },
    )
    receipt(
        out,
        "build",
        [
            "sentinel_source_cache_manifest.json",
            "shard_manifest.json",
            "new_holdout_patch_index.json",
            "mechanical_validation.json",
        ],
    )


def phase_lock(out):
    prior(out, "build")
    cleanup.verify_records(read(out / "shard_manifest.json"))
    files = [
        "new_proxy_holdout_manifest_v1.json",
        "new_holdout_source_contract.json",
        "new_holdout_sentinel_item_manifest.json",
        "shard_manifest.json",
        "new_holdout_patch_index.json",
    ]
    write(
        out / "holdout_lock.json",
        {
            "status": "LOCKED_UNTIL_M2_DEV_SELECTION",
            "evaluation_unlocked": False,
            "files": [identity(out / p) for p in files],
            "MODEL_FORWARD_COUNT": 0,
            "loss_contract_sha256": cleanup.LOSS_SHA,
            "holdout_contract_sha256": cleanup.HOLDOUT_SHA,
        },
    )
    receipt(out, "lock", ["holdout_lock.json"])
    write(out / "decision.json", decision("PASS", out))


class LockedHoldoutDataset:
    """I13 has no unlock path. Future I14 must authenticate DEV selection first."""

    def __init__(self, lock, reader):
        self.lock, self.reader = lock, reader

    def __getitem__(self, index):
        require(
            self.lock.get("evaluation_unlocked") is True
            and self.lock.get("M2_DEV_SELECTION_AUTHENTICATED") is True,
            "HOLDOUT_LOCKED",
        )
        return self.reader(index)


def mechanical_read(path):
    """Separate, explicitly non-model mmap reader; never calls a model loader."""
    return np.load(path, mmap_mode="r", allow_pickle=False)


def decision(status, out=None):
    plan = read(cleanup.OUTPUT / "intermediate_checkpoint_cleanup_plan.json")
    deletion = read(cleanup.OUTPUT / "intermediate_checkpoint_deletion_manifest.json")
    built = status == "PASS"
    selected = read(out / "source_selection.json")["selected"] if built else None
    result = {
        "BASELINE_HEAD": HEAD,
        "CHECKPOINT_CLEANUP_STATUS": "PASS",
        "M1_RESULT": "REJECT_PROXY",
        "I12_REPORTED_INTERMEDIATE_CHECKPOINT_GIB": 6.01724468357861,
        "USER_ESTIMATED_CHECKPOINT_GIB": 6.92,
        "CHECKPOINT_FILES_ELIGIBLE": plan["CHECKPOINT_FILES_ELIGIBLE"],
        "CHECKPOINT_FILES_DELETED": deletion["CHECKPOINT_FILES_DELETED"],
        "CHECKPOINT_GIB_DELETED": deletion["CHECKPOINT_GIB_DELETED"],
        "SELECTED_M1_CHECKPOINT_PRESERVED": True,
        "DISK_FREE_BEFORE_GIB": plan["disk_free_before_bytes"] / cleanup.c.GIB,
        "DISK_FREE_AFTER_CHECKPOINT_CLEANUP_GIB": deletion[
            "disk_free_after_checkpoint_cleanup_bytes"
        ]
        / cleanup.c.GIB,
        "DISK_PREFLIGHT_FOR_HOLDOUT": "PASS" if built else "BLOCKED",
        "LOSS_CONTRACT_AUTHENTICATED": True,
        "HOLDOUT_CONTRACT_AUTHENTICATED": True,
        "NEW_SOURCE_STATUS": "FOUND_COMPATIBLE" if selected else BLOCKED_SOURCE,
        "NEW_SOURCE_SHA256": selected["sha256"] if selected else None,
        "NEW_SOURCE_CRS": selected["CRS"] if selected else None,
        "NEW_SOURCE_PIXEL_SIZE": selected["pixel_spacing_projected"] if selected else None,
        "NEW_SOURCE_VERTICAL_DATUM_STATUS": selected["VERTICAL_DATUM_STATUS"] if selected else None,
        "ELIGIBLE_COMPLETE_BLOCKS": selected["eligible_complete_blocks"] if selected else 0,
        "HOLDOUT_BLOCK_COUNT": 20 if built else 0,
        "SPATIAL_OVERLAP_TRAIN": 0 if built else None,
        "SPATIAL_OVERLAP_DEV": 0 if built else None,
        "SPATIAL_OVERLAP_EVAL_V2": 0 if built else None,
        "SPATIAL_OVERLAP_I06_BUFFER": 0 if built else None,
        "SPATIAL_OVERLAP_M2_INFLUENCING_DIAGNOSTICS": 0 if built else None,
        "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "BLOCKS_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "SENTINEL_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "TARGET_DISTRIBUTION_USED_FOR_SELECTION": False,
        "HOLDOUT_LOCK_STATUS": "LOCKED_UNTIL_M2_DEV_SELECTION" if built else "NOT_BUILT",
        "M1_NEW_HOLDOUT_FORWARDS": 0,
        "M2_NEW_HOLDOUT_FORWARDS": 0,
        "OLD_EVAL_V2_NEW_FORWARDS": 0,
        "PROXY_EVAL_V2_STATUS": CONSUMED,
        "TRAINING_EXECUTED": False,
        "OPTIMIZER_STEPS": 0,
        "NEW_CHECKPOINT": False,
        "PRODUCTION_CHANGE": False,
        "I13_STATUS": status,
        "NEXT_STAGE": "S02_I14_FIRST_M2_WEIGHTED_LOSS_TRAINING"
        if built
        else (
            "S02_I13_STORAGE_REMEDIATION_REQUIRED"
            if status == "BLOCKED_INSUFFICIENT_DISK"
            else "S02_I13_SOURCE_ACQUISITION_REQUIRED"
        ),
        "CLAIM_SCOPE": "NEW_UNSEEN_PROXY_HOLDOUT_BUILD_AND_SEAL_ONLY",
    }
    for field, name in (
        ("MANIFEST", "new_proxy_holdout_manifest_v1.json"),
        ("SOURCE_CONTRACT", "new_holdout_source_contract.json"),
        ("SENTINEL_MANIFEST", "new_holdout_sentinel_item_manifest.json"),
        ("SHARD_MANIFEST", "shard_manifest.json"),
        ("PATCH_INDEX", "new_holdout_patch_index.json"),
    ):
        result[f"NEW_HOLDOUT_{field}_SHA256"] = sha(out / name) if built else None
    return result


def phase_verify(out):
    corpus.exclusive([out / "artifact_audit.json", out / "manifest_after.json"])
    prior(out, "authenticate")
    prior(out, "discover-source")
    d = read(out / "decision.json")
    tombstones = cleanup.load_tombstones()
    auth = cleanup.authenticate(tombstones, full=True)
    snapshot = read(cleanup.OUTPUT / "protected_manifest_before.json")
    cleanup.verify_records(snapshot, tombstones)
    for p in sorted(out.glob("*_receipt.json")):
        cleanup.verify_records(read(p))
    if d["I13_STATUS"] == "PASS":
        prior(out, "lock")
        cleanup.verify_records(read(out / "holdout_lock.json"))
        cleanup.verify_records(read(out / "shard_manifest.json"))
    else:
        require(
            not (out / "new_proxy_holdout_manifest_v1.json").exists(),
            "unexpected membership on blocked source",
        )
    write(
        out / "independence_audit.json",
        {
            "status": "PASS" if d["I13_STATUS"] == "PASS" else "NOT_BUILT_NOT_ASSESSABLE",
            "new_holdout_overlap_asserted": d["I13_STATUS"] == "PASS",
            "exclusion_registry": identity(out / "old_footprint_exclusions.json"),
            "M1_NEW_HOLDOUT_FORWARDS": 0,
            "M2_NEW_HOLDOUT_FORWARDS": 0,
            "OLD_EVAL_V2_NEW_FORWARDS": 0,
        },
    )
    write(
        out / "artifact_audit.json",
        {
            "PRESERVATION_AUDIT": "PASS",
            "authentication": auth,
            "protected_files_verified": len(snapshot["files"]),
            "authorized_checkpoint_tombstones": len(tombstones),
            "old_manifests_modified": False,
            "I13_STATUS": d["I13_STATUS"],
            "disk_free_final_bytes": shutil.disk_usage(ROOT).free,
            "TRAINING_EXECUTED": False,
            "OPTIMIZER_STEPS": 0,
            "MODEL_FORWARD_COUNT": 0,
        },
    )
    deliverables = [
        ROOT / "scripts/build_sr_new_proxy_holdout.py",
        ROOT / "scripts/cleanup_sr_intermediate_checkpoints.py",
        ROOT / "tests/unit/test_sr_new_proxy_holdout.py",
        ROOT / "docs/V1_1_S02_NEW_UNSEEN_PROXY_HOLDOUT.md",
    ]
    write(
        out / "manifest_after.json",
        {
            "files": [identity(p) for p in sorted(out.rglob("*")) if p.is_file()],
            "deliverables": [identity(p) for p in deliverables],
            "HEAD": HEAD,
            "I13_STATUS": d["I13_STATUS"],
        },
    )
    print(json.dumps(d, indent=2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    phases = (
        "authenticate",
        "discover-source",
        "seal-membership",
        "sentinel",
        "build",
        "lock",
        "verify",
    )
    p.add_argument("--phase", required=True, choices=(*phases, "all"))
    p.add_argument("--out", type=Path, default=OUTPUT)
    args = p.parse_args()
    require(args.out.resolve().parent == BASE.resolve(), "output outside I13")
    functions = (
        phase_authenticate,
        phase_discover,
        phase_seal,
        phase_sentinel,
        phase_build,
        phase_lock,
        phase_verify,
    )
    for phase, function in zip(phases, functions, strict=True):
        if args.phase not in (phase, "all"):
            continue
        if args.phase == "all" and (args.out / "decision.json").exists() and phase != "verify":
            continue
        function(args.out)


if __name__ == "__main__":
    main()
