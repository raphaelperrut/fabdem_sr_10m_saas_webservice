#!/usr/bin/env python3
"""S02-I09: immutable proxy corpus phases and discarded backward memory probes.

No optimizer, epoch loop, model evaluation or checkpoint serialization exists.
Each completed phase is exclusive-created and authenticated by the next phase.
Use a new output root after a failed/incorrect sealed phase; never rewrite evidence.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

sys.dont_write_bytecode = True
os.environ["GDAL_PAM_ENABLED"] = "NO"
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "GDAL_NUM_THREADS"):
    os.environ[_key] = "1"

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from affine import Affine  # noqa: E402
from pyproj import Transformer  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.vrt import WarpedVRT  # noqa: E402
from rasterio.windows import Window  # noqa: E402
from shapely.geometry import box, shape  # noqa: E402
from shapely.ops import transform as transform_geometry  # noqa: E402

import design_sr_retraining as i08  # noqa: E402

ROOT = i08.ROOT
OUTPUT = ROOT / "outputs/diagnostics/S02-I09-proxy-corpus"
EXPECTED = "52ce2215fb06d97d2528a24f0b6442c01d8b375d"
V1 = i08.OUTPUT / "proxy_split_manifest.json"
V1_HASH = "0f3679a7d43798eb268e107f117c66cf6c2d458199ae53540df3f991b67ef047"
QUOTAS = {"TRAIN": 35, "DEV": 8, "PROXY_EVAL": 20}
FEATURES = (
    "median_elevation_m",
    "median_slope_degrees",
    "roughness_m",
    "zero_fraction",
    "valid_fraction",
)
BANDS = ("B04", "B03", "B02", "B08")
ALIASES = ("red", "green", "blue", "nir")
API = "https://earth-search.aws.element84.com/v1"
INTERVAL = "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
IDENTITY_ATOL_M = 1e-5
MOMENT_RTOL, MOMENT_ATOL = 1e-12, 1e-10
MASK_LIMITATION = (
    "channel7 was constant one on proxy TRAIN corpus; behavior for mask=0 was "
    "not learned from empirical TRAIN examples and is guarded operationally."
)
read, write, sha, identity, git = i08.read, i08.write, i08.sha, i08.identity, i08.git


class CorpusBlockedError(ValueError):
    """A sealed corpus is incomplete/invalid; never replace a block."""


def now():
    return datetime.now(UTC).isoformat()


def exclusive(paths):
    for p in paths:
        if p.exists():
            raise FileExistsError(f"refusing overwrite: {p}")


def authenticate():
    refs = {
        r: git("rev-parse", r)
        for r in ("HEAD", "origin/feature/hydrology-sr-v1.1", "main", "origin/main", "v1.0.0^{}")
    }
    if git("branch", "--show-current") != "feature/hydrology-sr-v1.1":
        raise CorpusBlockedError("BLOCKED_REFS")
    if any(refs[r] != EXPECTED for r in ("HEAD", "origin/feature/hydrology-sr-v1.1")):
        raise CorpusBlockedError("BLOCKED_REFS")
    if any(refs[r] != i08.PROTECTED for r in ("main", "origin/main", "v1.0.0^{}")):
        raise CorpusBlockedError("BLOCKED_PROTECTED_REFS")
    git("cat-file", "-e", i08.HISTORICAL + "^{commit}")
    if sha(i08.SOURCE) != i08.SOURCE_HASH:
        raise CorpusBlockedError("BLOCKED_SOURCE_HASH")
    if sha(ROOT / "models/deepdem_model.ckpt") != i08.CHECKPOINT:
        raise CorpusBlockedError("BLOCKED_LEGACY_CHECKPOINT")
    authenticate_v1()
    return refs


def authenticate_v1(path=V1):
    if sha(path) != V1_HASH:
        raise CorpusBlockedError("BLOCKED_V1_HASH")
    manifest = read(path)
    rows = manifest["blocks"]
    if (
        len(rows) != 63
        or len({r["id"] for r in rows}) != 63
        or not all(r["eligible"] for r in rows)
    ):
        raise CorpusBlockedError("BLOCKED_ELIGIBLE_BLOCK_IDS")
    return manifest


def assign_v2(blocks, quotas=None, seed=42):
    """I08 algorithm with only quotas/proportions changed; membership ignored."""
    quotas = QUOTAS if quotas is None else quotas
    rows = [{k: v for k, v in b.items() if k not in ("split", "terrain_stratum")} for b in blocks]
    if len(rows) != sum(quotas.values()) or len({r["id"] for r in rows}) != len(rows):
        raise CorpusBlockedError("BLOCKED_V2_QUOTAS")
    n = len(rows)
    values = np.array([[b[k] for k in FEATURES] for b in rows], dtype=float)
    if not np.isfinite(values).all():
        raise CorpusBlockedError("BLOCKED_PRETRAINING_FEATURES")
    ranks = np.empty_like(values)
    for k in range(values.shape[1]):
        order = np.argsort(values[:, k], kind="stable")
        _, starts, sizes = np.unique(values[order, k], return_index=True, return_counts=True)
        for first, size in zip(starts, sizes, strict=True):
            ranks[order[first : first + size], k] = first + (size - 1) / 2
    ordered = np.argsort(ranks.sum(axis=1), kind="stable")
    rng = np.random.default_rng(seed)
    strata = [ordered[k : k + 7].copy() for k in range(0, n, 7)]
    for indices in strata:
        rng.shuffle(indices)
    limits = np.array([quotas[s] for s in i08.SPLITS])
    proportions = limits / n
    assigned = np.zeros(3, dtype=int)
    for stratum, indices in enumerate(strata):
        local = np.zeros(3, dtype=int)
        for index in indices:
            score = proportions * (local.sum() + 1) - local
            score[assigned >= limits] = -np.inf
            chosen = int(np.argmax(score + (limits - assigned) * 1e-6))
            rows[int(index)]["split"] = i08.SPLITS[chosen]
            rows[int(index)]["terrain_stratum"] = stratum
            assigned[chosen] += 1
            local[chosen] += 1
    if assigned.tolist() != limits.tolist():
        raise CorpusBlockedError("BLOCKED_V2_COUNTS")
    return rows


def patch_index(rows, transform):
    records = []
    for row in rows:
        c0, r0, _, _ = row["pixel_bounds"]
        for number, p in enumerate(row["patches"]):
            c, r, c1, r1 = p
            core = [c + 16, r + 16, c1 - 16, r1 - 16]
            bounds = rasterio.windows.bounds(Window(c, r, 160, 160), transform)
            records.append(
                {
                    "id": f"{row['id']}_p{number:03d}",
                    "block_id": row["id"],
                    "split": row["split"],
                    "support_pixel_bounds": p,
                    "core_pixel_bounds": core,
                    "global_bounds": list(bounds),
                    "local_support": [c - c0, r - r0, c1 - c0, r1 - r0],
                    "local_core": [core[0] - c0, core[1] - r0, core[2] - c0, core[3] - r0],
                    "validity": "FULL_DEM_D3_BILINEAR_SUPPORT",
                }
            )
    return records


def leakage_audit(rows, geometry):
    if len({r["id"] for r in rows}) != len(rows):
        raise CorpusBlockedError("BLOCKED_MEMBERSHIP_OVERLAP")
    margin = geometry["block_erosion_per_side_pixels"]
    if margin * 2 - 2 * i08.DEGRADATION_HALO < geometry["guard_band_pixels"]:
        raise CorpusBlockedError("BLOCKED_GUARD_BAND")
    count = 0
    for row in rows:
        for p in row["patches"]:
            dependency = i08.buffer_bounds(p, 4)
            if (
                p[2] - p[0] != 160
                or p[3] - p[1] != 160
                or not i08.contains(row["usable_pixel_bounds"], p)
                or not i08.contains(row["pixel_bounds"], dependency)
            ):
                raise CorpusBlockedError("BLOCKED_PATCH_CROSSES_BLOCK")
            if any(i08.intersects(dependency, e) for e in row["excluded_pixel_bounds"]):
                raise CorpusBlockedError("BLOCKED_I06_LEAKAGE")
            count += 1
    for index, left in enumerate(rows):
        for right in rows[index + 1 :]:
            if i08.intersects(left["pixel_bounds"], right["pixel_bounds"]):
                raise CorpusBlockedError("BLOCKED_BLOCK_OVERLAP")
    return {
        "LEAKAGE_CHECK": "PASS",
        "blocks": len(rows),
        "patches": count,
        "membership_overlap": 0,
        "I06_dependency_intersections": 0,
        "cross_block_supports": 0,
        "guard_band_pixels": geometry["guard_band_pixels"],
    }


def selection_contract():
    return {
        "schema": "S02-I09-sentinel-selection.v1",
        "endpoint": API,
        "collection": "sentinel-2-l2a",
        "interval": INTERVAL,
        "cloud_lte": 30,
        "bands": list(BANDS),
        "aliases": list(ALIASES),
        "productive_call_graph": [
            "real_pipeline -> StacSentinelProvider.fetch_sentinel2(SceneQuery WGS84 bbox)",
            "_build_search_payload: POST /search, collection/bbox/datetime/cloud<=30, limit10",
            "_search_with_retry:4 attempts, delays2/4/8 capped20 seconds",
            "sort returned page by cloud only (stable ties retain API order)",
            "first candidate with all bands; asset keys configured band,band,alias",
            "align_sentinel2_scene -> _align_sentinel_asset -> _reproject_dataset_band bilinear",
            "StackBuilder scales raw *0.0001 once; invalid per-band zero; no scene mosaic",
        ],
        "deterministic_difference": (
            "fetch complete paginated query (limit100); local sort cloud/datetime/id; "
            "freeze first all-band item; API cloud sort unsupported; no API page-order tie"
        ),
        "sort": ["eo:cloud_cover asc", "datetime asc", "id asc"],
        "selection": "first locally valid cloud/date/all-four-band candidate; no coverage ranking",
        "bbox": "transform macroblock bounds EPSG3857->4326, densify21",
        "mosaic": False,
        "cloud_SCL_mask": False,
        "multitemporal_composition": False,
        "resampling": "GDAL WarpedVRT bilinear directly on native target grid",
        "overview_policy": "GDAL automatic COG overview selection; no 10m intermediate raster",
        "cache_strategy": "shared full asset bytes with frozen ETag and SHA256; then local windows",
        "spectral_factor": 0.0001,
        "offset_applied": 0,
        "clip": False,
        "invalid_fill": "0 per spectral channel; DEM validity unchanged",
        "NDVI": "float32((nir-red)/(nir+red+float32(1e-6))) without clipping",
        "failure": "retry same request/asset3 times; block entire phase; never replace block/item",
        "source_code": [
            identity(ROOT / p)
            for p in (
                "src/dtm_sr/infrastructure/providers/stac_sentinel_provider.py",
                "src/dtm_sr/infrastructure/raster/real_input_alignment.py",
                "src/dtm_sr/application/processing/stack_builder.py",
            )
        ],
    }


def phase_split(out):
    names = [
        "split_v1_identity",
        "proxy_split_manifest_v2",
        "patch_index",
        "split_v2_audit",
        "sentinel_selection_contract",
        "corpus_build_contract",
    ]
    exclusive([out / (n + ".json") for n in names])
    previous = authenticate_v1()
    rows = assign_v2(previous["blocks"])
    if rows != assign_v2(previous["blocks"]):
        raise CorpusBlockedError("BLOCKED_NONDETERMINISTIC_ASSIGNMENT")
    geometry = previous["geometry"]
    audit = leakage_audit(rows, geometry)
    to_geo = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
    for row in rows:
        row["geographic_bounds"] = list(to_geo.transform_bounds(*row["bounds"], densify_pts=21))
    v1_id = {**identity(V1), "status": "PRESERVED_SUPERSEDED_FOR_TRAINING"}
    membership = {s: [r["id"] for r in rows if r["split"] == s] for s in i08.SPLITS}
    forbidden = [
        "normalization",
        "TARGET_SCALE_M",
        "batch_size",
        "learning_rate",
        "epoch",
        "early_stopping",
        "architecture",
        "loss",
        "scheduler",
        "augmentation",
        "checkpoint_selection",
        "threshold_tuning",
        "performance_debugging",
        "retraining",
    ]
    split = {
        "schema": "S02-I09-proxy-split.v2",
        "seed": 42,
        "SPATIAL_SPLIT_V2": "BLOCKED_35_8_20",
        "quotas": QUOTAS,
        "ratios": {s: QUOTAS[s] / 63 for s in i08.SPLITS},
        "assignment_algorithm": "I08 average-rank/rank-sum strata7 seed42 deficit; quotas35/8/20",
        "assignment_features_only": list(FEATURES),
        "v1": v1_id,
        "blocks": rows,
        "membership": membership,
        "geometry": geometry,
        "I06_exclusions": previous["I06_exclusions"],
        "files": previous["files"],
        "PROXY_EVAL_V2_SEALED": True,
        "EVAL_forbidden_uses": forbidden,
        "BOOTSTRAP_CI_DESIGN_READINESS": "SUFFICIENT_N_FOR_PREREGISTERED_CI",
        "created_utc": now(),
        "prior_attempt": read(out / "manifest_before.json").get("prior_attempt"),
        "script": identity(__file__),
    }
    index = patch_index(rows, Affine(*geometry["grid"]["target_transform"]))
    diversity = {}
    for s in i08.SPLITS:
        selected = [r for r in rows if r["split"] == s]
        diversity[s] = {
            "block_count": len(selected),
            "patch_count": sum(len(r["patches"]) for r in selected),
            **{f: i08.stats([r[f] for r in selected]) for f in FEATURES},
        }
        if (
            len({r["median_elevation_m"] for r in selected}) < 2
            or len({r["median_slope_degrees"] for r in selected}) < 2
        ):
            raise CorpusBlockedError("BLOCKED_TERRAIN_DIVERSITY; do not alter assignment")
    write(out / "split_v1_identity.json", v1_id)
    write(out / "proxy_split_manifest_v2.json", split)
    write(
        out / "patch_index.json",
        {
            "split": identity(out / "proxy_split_manifest_v2.json"),
            "support": 160,
            "core": 128,
            "halo": 16,
            "stride": 128,
            "patches": index,
        },
    )
    write(
        out / "split_v2_audit.json",
        {
            **audit,
            "diversity": diversity,
            "deterministic_two_runs": True,
            "no_metrics_used": True,
            "split": identity(out / "proxy_split_manifest_v2.json"),
        },
    )
    write(out / "sentinel_selection_contract.json", selection_contract())
    write(
        out / "corpus_build_contract.json",
        {
            "D3": i08.contracts()["proxy_degradation_contract"],
            "order": list(i08.ORDER),
            "source": identity(i08.SOURCE),
            "numeric": "float32 raw*0.01 round2; zero valid",
            "datum": "UNAUTHENTICATED",
            "identity_atol_m": IDENTITY_ATOL_M,
            "dtype": "float32",
            "storage": "one directory shard per macroblock; NPY mmap arrays",
            "missing_sealed_block": "BLOCKED_SEALED_BLOCK_UNAVAILABLE; stop, no rebalance",
            "invalid_shard": "BLOCKED_INVALID_SHARD; stop",
            "normalization_input_support": "unique union of TRAIN support160, proxy-valid",
            "target_scale_support": "unique union of TRAIN core128, proxy-valid",
            "statistics": "streaming Chan float64; ddof0",
            "moment_rtol": MOMENT_RTOL,
            "moment_atol": MOMENT_ATOL,
            "memory_candidates": [1, 2, 4, 8, 16],
            "memory_headroom": 0.8,
            "memory_no_reliable_capacity": "next smaller than first failure",
            "memory_preflight": (
                "stop if prior incremental peak extrapolation*1.25 exceeds80% capacity"
            ),
            "parameter_updates": 0,
            "training_epochs": 0,
            "checkpoint_saves": 0,
        },
    )
    print("split sealed", {s: len(membership[s]) for s in i08.SPLITS}, flush=True)


def checked_split(out):
    split = read(out / "proxy_split_manifest_v2.json")
    verify_identity(split["script"])
    receipt = read(out / "split_v2_audit.json")["split"]
    if sha(receipt["path"]) != receipt["sha256"] or sha(V1) != V1_HASH:
        raise CorpusBlockedError("BLOCKED_SPLIT_HASH")
    if split["quotas"] != QUOTAS or not split["PROXY_EVAL_V2_SEALED"]:
        raise CorpusBlockedError("BLOCKED_SPLIT")
    leakage_audit(split["blocks"], split["geometry"])
    return split


def fetch_json(url, payload=None):
    headers = {
        "Accept": "application/geo+json, application/json",
        "Content-Type": "application/json",
    }
    for attempt in range(3):
        try:
            request = Request(
                url,
                data=None if payload is None else json.dumps(payload).encode(),
                headers=headers,
                method="GET" if payload is None else "POST",
            )
            with urlopen(request, timeout=45) as response:
                return json.load(response)
        except (URLError, TimeoutError, OSError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def search_items(bounds):
    payload = {
        "collections": ["sentinel-2-l2a"],
        "bbox": bounds,
        "datetime": INTERVAL,
        "limit": 100,
        "query": {"eo:cloud_cover": {"lte": 30}},
    }
    result, url, body, pages = [], API + "/search", payload, []
    visited = set()
    while url:
        marker = json.dumps([url, body], sort_keys=True)
        if marker in visited:
            raise CorpusBlockedError("BLOCKED_SENTINEL_PAGINATION_LOOP")
        visited.add(marker)
        response = fetch_json(url, body)
        pages.append(response)
        result.extend(response.get("features", []))
        link = next((x for x in response.get("links", []) if x.get("rel") == "next"), None)
        if link:
            url = link["href"]
            if not url.startswith(API + "/"):
                raise CorpusBlockedError("BLOCKED_SENTINEL_PAGINATION_ORIGIN")
            body = link.get("body", payload) if link.get("method", "GET") == "POST" else None
        else:
            url = None
    return result, {"payload": payload, "pages": pages}


def asset_choices(item):
    chosen = {}
    for band, alias in zip(BANDS, ALIASES, strict=True):
        assets = item.get("assets", {})
        key = next((k for k in (band, alias) if k in assets), None)
        if key is None or not assets[key].get("href", "").startswith("https://"):
            raise CorpusBlockedError("missing required public HTTPS band")
        chosen[band] = {"asset_key": key, "band": band, "channel": alias, **assets[key]}
    return chosen


def choose_item(features):
    candidates = []
    for item in features:
        properties = item.get("properties", {})
        cloud, date = properties.get("eo:cloud_cover"), properties.get("datetime", "")
        if (
            not isinstance(cloud, int | float)
            or not math.isfinite(cloud)
            or cloud > 30
            or not "2026-08-01" <= date[:10] <= "2026-08-31"
            or item.get("collection") != "sentinel-2-l2a"
        ):
            continue
        try:
            assets = asset_choices(item)
        except CorpusBlockedError:
            continue
        candidates.append((float(cloud), date, item["id"], item, assets))
    candidates.sort(key=lambda c: c[:3])
    if not candidates:
        raise CorpusBlockedError("BLOCKED_SEALED_BLOCK_UNAVAILABLE: no valid Sentinel item")
    return candidates[0][3], candidates[0][4], [c[2] for c in candidates]


def remote_identity(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, method="HEAD"), timeout=45) as response:
                return {
                    "url": url,
                    "content_length": response.headers.get("Content-Length"),
                    "ETag": response.headers.get("ETag"),
                    "last_modified": response.headers.get("Last-Modified"),
                    "version_id": response.headers.get("x-amz-version-id"),
                    "captured_utc": now(),
                    "full_remote_bytes_materialized": False,
                }
        except (URLError, TimeoutError, OSError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)

    raise AssertionError("unreachable remote identity")


def phase_sentinel(out):
    exclusive([out / "sentinel_item_manifest.json", out / "sentinel_queries"])
    split = checked_split(out)
    prior = read(out / "manifest_before.json").get("prior_attempt", {})
    if prior.get("sentinel"):
        verify_identity(prior["sentinel"])
        frozen = read(prior["sentinel"]["path"])
        require_blocks(split["blocks"], frozen["items"])
        for row in frozen["items"]:
            verify_identity(row["item_metadata"])
            verify_identity(row["query"])
            if row["split"] != next(
                b["split"] for b in split["blocks"] if b["id"] == row["block_id"]
            ):
                raise CorpusBlockedError("BLOCKED_REUSED_SENTINEL_MEMBERSHIP")
        write(
            out / "sentinel_item_manifest.json",
            {
                **frozen,
                "split": identity(out / "proxy_split_manifest_v2.json"),
                "selection_contract": identity(out / "sentinel_selection_contract.json"),
                "reused_sealed_items": prior["sentinel"],
                "script": identity(__file__),
            },
        )
        print("reused all63 sealed Sentinel item IDs; no requery/reselection", flush=True)
        return
    folder = out / "sentinel_queries"
    folder.mkdir()
    records, remote = [], {}
    to_geo = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    for row in split["blocks"]:
        features, response = search_items(row["geographic_bounds"])
        item, assets, order = choose_item(features)
        query_file = folder / (row["id"] + ".json")
        write(query_file, response)
        item_file = folder / (row["id"] + "_selected.json")
        write(item_file, item)
        projected = transform_geometry(to_geo.transform, shape(item["geometry"]))
        footprint = box(*row["bounds"])
        coverage = float(projected.intersection(footprint).area / footprint.area)
        for asset in assets.values():
            url = asset["href"]
            if url not in remote:
                remote[url] = remote_identity(url)
        properties = item["properties"]
        records.append(
            {
                "block_id": row["id"],
                "split": row["split"],
                "item_id": item["id"],
                "collection": item["collection"],
                "datetime": properties["datetime"],
                "bbox": item["bbox"],
                "cloud": properties["eo:cloud_cover"],
                "assets": assets,
                "projection": {k: v for k, v in properties.items() if k.startswith("proj:")},
                "item_metadata": identity(item_file),
                "query": identity(query_file),
                "selection_order": order,
                "selected_rank": 0,
                "coverage": coverage,
            }
        )
        print("Sentinel frozen", row["id"], item["id"], flush=True)
    write(
        out / "sentinel_item_manifest.json",
        {
            "schema": "S02-I09-sentinel-items.v1",
            "split": identity(out / "proxy_split_manifest_v2.json"),
            "selection_contract": identity(out / "sentinel_selection_contract.json"),
            "items": records,
            "remote_assets": list(remote.values()),
            "SENTINEL_ITEM_MANIFEST_SEALED": True,
            "script": identity(__file__),
        },
    )


def logical_hash(array):
    a = np.asarray(array)
    header = json.dumps({"shape": list(a.shape), "dtype": a.dtype.str}, sort_keys=True).encode()
    digest = hashlib.sha256(header)
    for row in a:
        digest.update(np.ascontiguousarray(row).tobytes())
    return digest.hexdigest()


def download_asset(remote, folder):
    """Persist one shared full asset under the ETag frozen with its item manifest."""
    url = remote["url"]
    filename = hashlib.sha256(url.encode()).hexdigest() + ".tif"
    final = folder / filename
    exclusive([final])
    expected = int(remote["content_length"])
    for attempt in range(3):
        partial = folder / (filename + f".attempt{attempt}.partial")
        exclusive([partial])
        headers = {"If-Match": remote["ETag"]} if remote.get("ETag") else {}
        try:
            digest, size = hashlib.sha256(), 0
            with urlopen(Request(url, headers=headers), timeout=60) as response:
                observed_etag = response.headers.get("ETag")
                if remote.get("ETag") and observed_etag != remote["ETag"]:
                    raise CorpusBlockedError("BLOCKED_FROZEN_ASSET_ETAG_CHANGED")
                with partial.open("xb") as stream:
                    while chunk := response.read(1024 * 1024):
                        stream.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
            if size != expected:
                raise CorpusBlockedError("BLOCKED_SEALED_BLOCK_UNAVAILABLE: asset size")
            partial.rename(final)
            print("shared asset cached", filename[:12], size, flush=True)
            return {
                "source": remote,
                "file": {"path": str(final.resolve()), "bytes": size, "sha256": digest.hexdigest()},
                "acquired_utc": now(),
                "ETag_verified": bool(remote.get("ETag")),
                "failed_partial_attempts": [
                    identity(p) for p in folder.glob(filename + ".attempt*.partial")
                ],
            }
        except (URLError, TimeoutError, OSError):
            if attempt == 2:
                raise CorpusBlockedError("BLOCKED_SEALED_BLOCK_UNAVAILABLE: " + url) from None
    raise AssertionError("unreachable download")


def shared_asset_cache(out, sentinel):
    folder = out / "sentinel_shared_assets"
    exclusive([folder, out / "sentinel_source_cache_manifest.json"])
    required = sum(int(r["content_length"]) for r in sentinel["remote_assets"])
    if required + 4 * 1024**3 > 0.8 * shutil.disk_usage(out).free:
        raise CorpusBlockedError("BLOCKED_INSUFFICIENT_CACHE_DISK")
    folder.mkdir()
    with ThreadPoolExecutor(max_workers=52) as executor:
        assets = list(executor.map(lambda r: download_asset(r, folder), sentinel["remote_assets"]))
    write(
        out / "sentinel_source_cache_manifest.json",
        {
            "sentinel_items": identity(out / "sentinel_item_manifest.json"),
            "assets": assets,
            "strategy": "one full immutable byte cache per shared asset; local window warps",
            "download_workers": 52,
            "source_items": {
                r["url"]: sorted(
                    {
                        item["item_id"]
                        for item in sentinel["items"]
                        if any(a["href"] == r["url"] for a in item["assets"].values())
                    }
                )
                for r in sentinel["remote_assets"]
            },
            "total_source_bytes": sum(a["file"]["bytes"] for a in assets),
        },
    )
    return {a["source"]["url"]: a["file"] for a in assets}


def save_array(path, array):
    with path.open("xb") as stream:
        np.save(stream, array, allow_pickle=False)
    return {
        **identity(path),
        "shape": list(array.shape),
        "dtype": array.dtype.str,
        "logical_sha256": logical_hash(array),
    }


def grid_for(row, transform):
    c, r, c1, r1 = row["pixel_bounds"]
    return {
        "crs": "EPSG:3857",
        "transform": list(transform * Affine.translation(c, r))[:6],
        "shape": [r1 - r, c1 - c],
        "global_pixel_bounds": row["pixel_bounds"],
    }


def warp_raw(asset, grid, path):
    """Window-read shared remote COG, persist only aligned block, never per patch."""
    exclusive([path])
    for attempt in range(3):
        try:
            with (
                rasterio.Env(
                    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                    GDAL_HTTP_TIMEOUT="60",
                    GDAL_HTTP_MAX_RETRY="2",
                    GDAL_HTTP_RETRY_DELAY="1",
                    VSI_CACHE=True,
                    VSI_CACHE_SIZE=32 * 1024 * 1024,
                ),
                rasterio.open(asset["href"]) as source,
            ):
                source_grid = {
                    "crs": str(source.crs),
                    "transform": list(source.transform)[:6],
                    "shape": list(source.shape),
                    "dtype": source.dtypes[0],
                    "nodata": source.nodata,
                    "overviews": source.overviews(1),
                }
                with WarpedVRT(
                    source,
                    crs=grid["crs"],
                    transform=Affine(*grid["transform"]),
                    width=grid["shape"][1],
                    height=grid["shape"][0],
                    dtype="float32",
                    src_nodata=source.nodata,
                    nodata=np.nan,
                    resampling=Resampling.bilinear,
                ) as vrt:
                    raw = vrt.read(1, masked=True).filled(np.nan).astype(np.float32)
            break
        except (rasterio.errors.RasterioError, OSError):
            if attempt == 2:
                raise CorpusBlockedError(
                    "BLOCKED_SEALED_BLOCK_UNAVAILABLE: " + asset["href"]
                ) from None
            time.sleep(2**attempt)
    valid = np.isfinite(raw)
    reflectance = i08.reflectance(raw, valid).astype(np.float32)
    # A single materialized aligned raw cache per block/band has its own hash.
    cached = save_array(path, np.where(valid, raw, 0).astype(np.float32))
    return reflectance, {
        "cache": cached,
        "source_item_asset": asset,
        "source_grid": source_grid,
        "target_grid": grid,
        "acquired_utc": now(),
        "resampling": "bilinear",
        "invalid_fraction": float((~valid).mean()),
        "reflectance_factor_once": 0.0001,
    }


def check_shard(arrays, grid):
    x, target, residual, valid = (arrays[k] for k in ("inputs", "target", "residual", "valid"))
    h, w = grid["shape"]
    if (
        x.shape != (7, h, w)
        or any(a.dtype != np.float32 for a in (x, target, residual))
        or target.shape != (h, w)
        or residual.shape != (h, w)
        or valid.shape != (h, w)
        or valid.dtype != np.bool_
        or not np.isfinite(x).all()
        or not np.isfinite(target[valid]).all()
        or not np.isfinite(residual[valid]).all()
        or not np.isin(x[6], [0, 1]).all()
        or not np.array_equal(x[6] > 0, arrays["dem_valid"])
    ):
        raise CorpusBlockedError("BLOCKED_INVALID_SHARD: shape/dtype/mask/finitude")
    if not np.array_equal(x[5], i08.ndvi(x[1], x[4])):
        raise CorpusBlockedError("BLOCKED_INVALID_SHARD: NDVI formula")
    coarse, base, expected, good = i08.proxy(
        target, arrays["dem_valid"], Affine(*grid["transform"]), grid["crs"]
    )
    if not np.array_equal(coarse, arrays["coarse"], equal_nan=True) or (
        not np.array_equal(good, valid)
        or not np.array_equal(base[valid], x[0][valid])
        or not (np.array_equal(expected[valid], residual[valid]))
    ):
        raise CorpusBlockedError("BLOCKED_INVALID_SHARD: DEM/D3/bilinear/residual")
    error = float(abs(target[valid] - (x[0][valid] + residual[valid])).max())
    if error > IDENTITY_ATOL_M:
        raise CorpusBlockedError("BLOCKED_INVALID_SHARD: identity float32")
    return {
        "identity_max_abs_m": error,
        "finite_inputs": True,
        "D3_bilinear_exact": True,
        "channel_order": list(i08.ORDER),
        "valid_pixels": int(valid.sum()),
    }


def require_blocks(rows, records):
    if {r["id"] for r in rows} != {r["block_id"] for r in records} or len(records) != len(rows):
        raise CorpusBlockedError("BLOCKED_SEALED_BLOCK_UNAVAILABLE")


def phase_build(out):
    exclusive(
        [
            out / "shards",
            out / "sentinel_cache",
            out / "shard_manifest.json",
            out / "sentinel_asset_manifest.json",
            out / "channel7_support.json",
            out / "sentinel_shared_assets",
            out / "sentinel_source_cache_manifest.json",
        ]
    )
    split = checked_split(out)
    sentinel = read(out / "sentinel_item_manifest.json")
    if not sentinel["SENTINEL_ITEM_MANIFEST_SEALED"]:
        raise CorpusBlockedError("BLOCKED_UNSEALED_SENTINEL")
    verify_identity(sentinel["split"])
    verify_identity(sentinel["selection_contract"])
    require_blocks(split["blocks"], sentinel["items"])
    for item in sentinel["items"]:
        verify_identity(item["item_metadata"])
    shared = shared_asset_cache(out, sentinel)
    (out / "shards").mkdir()
    (out / "sentinel_cache").mkdir()
    items = {r["block_id"]: r for r in sentinel["items"]}
    transform = Affine(*split["geometry"]["grid"]["target_transform"])
    records, caches, channel = [], [], {s: {"zero_count": 0, "pixel_count": 0} for s in i08.SPLITS}
    with rasterio.open(i08.SOURCE) as source:
        i08.validate_grid(source.transform, source.shape)
        if (
            source.shape != (7777, 10393)
            or source.dtypes != ("int32",)
            or source.nodata is not None
            or source.scales != (1.0,)
            or source.offsets != (0.0,)
            or str(source.crs) != "EPSG:3857"
            or source.transform != transform
        ):
            raise CorpusBlockedError("BLOCKED_SOURCE_CONTRACT")
        for row in split["blocks"]:
            folder, cache = out / "shards" / row["id"], out / "sentinel_cache" / row["id"]
            folder.mkdir()
            cache.mkdir()
            grid = grid_for(row, transform)
            c, r, c1, r1 = row["pixel_bounds"]
            window = Window(c, r, c1 - c, r1 - r)
            target, dem_valid = i08.native_meters(
                source.read(1, window=window), source.read_masks(1, window=window) > 0
            )
            coarse, base, residual, valid = i08.proxy(
                target, dem_valid, Affine(*grid["transform"]), source.crs
            )
            bands, band_records = [], []
            for band in BANDS:
                asset = items[row["id"]]["assets"][band]
                local = {
                    **asset,
                    "href": shared[asset["href"]]["path"],
                    "frozen_remote_href": asset["href"],
                    "shared_cache": shared[asset["href"]],
                }
                reflectance, record = warp_raw(local, grid, cache / (band + ".npy"))
                bands.append(reflectance)
                record.update(block_id=row["id"], item_id=items[row["id"]]["item_id"])
                band_records.append(record)
            x = np.stack(
                [
                    np.where(valid, base, 0),
                    *bands,
                    i08.ndvi(bands[0], bands[3]),
                    dem_valid.astype(np.float32),
                ]
            ).astype(np.float32)
            arrays = {
                "inputs": x,
                "target": target,
                "residual": residual,
                "valid": valid,
                "dem_valid": dem_valid,
                "coarse": coarse,
            }
            checks = check_shard(arrays, grid)
            files = {k: save_array(folder / (k + ".npy"), v) for k, v in arrays.items()}
            write(folder / "grid.json", {**grid, "channel_order": list(i08.ORDER)})
            zero = {
                f"fraction_zero_{alias}": float((x[k + 1] == 0).mean())
                for k, alias in enumerate(ALIASES)
            }
            zero["fraction_all_spectral_zero"] = float((x[1:5] == 0).all(axis=0).mean())
            records.append(
                {
                    "block_id": row["id"],
                    "split": row["split"],
                    "grid": grid,
                    "files": files,
                    "grid_file": identity(folder / "grid.json"),
                    "checks": checks,
                    "spectral_zero_audit": zero,
                }
            )
            caches.extend(band_records)
            counter = channel[row["split"]]
            counter["zero_count"] += int((x[6][valid] == 0).sum())
            counter["pixel_count"] += int(valid.sum())
            print("built shard", row["id"], flush=True)
    write(
        out / "sentinel_asset_manifest.json",
        {
            "sentinel_items": identity(out / "sentinel_item_manifest.json"),
            "windows": caches,
            "raw_remote_full_assets_downloaded": True,
            "source_cache": identity(out / "sentinel_source_cache_manifest.json"),
            "HTTP_reads": "shared full assets with byte SHA256, then local window warps",
        },
    )
    write(
        out / "shard_manifest.json",
        {
            "split": identity(out / "proxy_split_manifest_v2.json"),
            "sentinel": identity(out / "sentinel_item_manifest.json"),
            "shards": records,
            "source": identity(i08.SOURCE),
            "script": identity(__file__),
        },
    )
    write(
        out / "channel7_support.json",
        {
            "counts": channel,
            "support": "all proxy-valid shard pixels, by sealed split",
            "CHANNEL7_TRAIN_SUPPORT": (
                "DEGENERATE_ALL_VALID" if channel["TRAIN"]["zero_count"] == 0 else "VARIABLE"
            ),
            "limitation": MASK_LIMITATION,
            "synthetic_NoData": False,
            "standardized": False,
        },
    )


def verify_identity(record):
    if sha(record["path"]) != record["sha256"]:
        raise CorpusBlockedError("BLOCKED_ARTIFACT_HASH: " + record["path"])


def load_shard(record, check_hash=True):
    if check_hash:
        verify_identity(record["grid_file"])
    grid = read(record["grid_file"]["path"])
    if grid.get("channel_order") != list(i08.ORDER) or any(
        grid.get(k) != v for k, v in record["grid"].items()
    ):
        raise CorpusBlockedError("BLOCKED_INVALID_SHARD: grid/channel order")
    arrays = {}
    for k, item in record["files"].items():
        if check_hash:
            verify_identity(item)
        a = np.load(item["path"], mmap_mode="r", allow_pickle=False)
        if list(a.shape) != item["shape"] or a.dtype.str != item["dtype"]:
            raise CorpusBlockedError("BLOCKED_INVALID_SHARD: array metadata")
        arrays[k] = a
    return arrays


def union_mask(shape_, patches, field):
    union = np.zeros(shape_, bool)
    for p in patches:
        c, r, c1, r1 = p[field]
        if c < 0 or r < 0 or c1 > shape_[1] or r1 > shape_[0]:
            raise CorpusBlockedError("BLOCKED_PATCH_UNION")
        union[r:r1, c:c1] = True
    return union


class Moments:
    """Chan parallel population moments; bounded per-shard batches, float64."""

    def __init__(self, channels):
        self.n = 0
        self.mean = np.zeros(channels, np.float64)
        self.m2 = np.zeros(channels, np.float64)

    def update(self, values):
        x = np.asarray(values, dtype=np.float64)
        if not x.size:
            return
        if x.ndim != 2 or x.shape[1] != self.mean.size or not np.isfinite(x).all():
            raise CorpusBlockedError("BLOCKED_NONFINITE_NORMALIZATION")
        count = x.shape[0]
        mean = x.mean(axis=0)
        m2 = ((x - mean) ** 2).sum(axis=0)
        delta = mean - self.mean
        total = self.n + count
        self.m2 += m2 + delta**2 * self.n * count / total
        self.mean += delta * count / total
        self.n = total

    def finish(self):
        if not self.n:
            raise CorpusBlockedError("BLOCKED_EMPTY_NORMALIZATION")
        std = np.sqrt(self.m2 / self.n)
        if not np.isfinite(std).all() or (std <= 0).any():
            raise CorpusBlockedError("BLOCKED_ZERO_STD_OR_TARGET_SCALE")
        return self.mean.tolist(), std.tolist()


def fit_training(records, patches, loader=load_shard):
    inputs, target = Moments(6), Moments(1)
    counts = []
    for record in records:
        # Do not even open DEV/EVAL in the fitting pass.
        if record["split"] != "TRAIN":
            continue
        arrays = loader(record)
        selected = [p for p in patches if p["block_id"] == record["block_id"]]
        support = union_mask(arrays["valid"].shape, selected, "local_support") & arrays["valid"]
        core = union_mask(arrays["valid"].shape, selected, "local_core") & arrays["valid"]
        # Striping bounds temporary memory independently of block size.
        for r in range(0, support.shape[0], 64):
            valid = support[r : r + 64]
            inputs.update(arrays["inputs"][:6, r : r + 64][:, valid].T)
            target.update(arrays["residual"][r : r + 64][core[r : r + 64]][:, None])
        counts.append(
            {
                "block_id": record["block_id"],
                "input_unique_pixels": int(support.sum()),
                "target_unique_core_pixels": int(core.sum()),
            }
        )
    mean, std = inputs.finish()
    _, scale = target.finish()
    return {
        "input_mean": mean,
        "input_std": std,
        "TARGET_SCALE_M": scale[0],
        "input_normalization_unique_pixel_count": inputs.n,
        "target_scale_unique_core_pixel_count": target.n,
        "pixel_counts_by_block": counts,
    }


def normalized_patch(arrays, patch, normalization):
    c, r, c1, r1 = patch["local_support"]
    x = np.array(arrays["inputs"][:, r:r1, c:c1], dtype=np.float32, copy=True)
    valid = np.array(arrays["valid"][r:r1, c:c1], dtype=bool)
    mean = np.array(normalization["input_mean"], dtype=np.float32)[:, None, None]
    std = np.array(normalization["input_std"], dtype=np.float32)[:, None, None]
    x[:6] = np.where(valid[None], (x[:6] - mean) / std, 0)
    y = np.array(arrays["residual"][r:r1, c:c1], dtype=np.float32)
    y /= np.float32(normalization["TARGET_SCALE_M"])
    if x.shape != (7, 160, 160) or not np.isfinite(x).all() or not np.isfinite(y[valid]).all():
        raise CorpusBlockedError("BLOCKED_NORMALIZED_PATCH")
    if not np.isin(x[6], [0, 1]).all():
        raise CorpusBlockedError("BLOCKED_MASK_STANDARDIZATION")
    return x, y, valid


def phase_normalize(out):
    exclusive(
        [
            out / "normalization_v1.json",
            out / "proxy_corpus_manifest.json",
            out / "loader_integrity.json",
        ]
    )
    split = checked_split(out)
    shards = read(out / "shard_manifest.json")
    verify_identity(shards["split"])
    verify_identity(shards["sentinel"])
    require_blocks(split["blocks"], shards["shards"])
    index = read(out / "patch_index.json")
    verify_identity(index["split"])
    fitted = fit_training(shards["shards"], index["patches"])
    reverse = fit_training(list(reversed(shards["shards"])), index["patches"])
    for k in ("input_mean", "input_std", "TARGET_SCALE_M"):
        if not np.allclose(fitted[k], reverse[k], rtol=MOMENT_RTOL, atol=MOMENT_ATOL):
            raise CorpusBlockedError("BLOCKED_STREAMING_ORDER_DEPENDENCE")
    normalization = {
        **fitted,
        "ddof": 0,
        "algorithm": "Chan parallel moments; strips64 rows",
        "accumulator_dtype": "float64",
        "normalization_dtype": "float32",
        "fit_split": "TRAIN_ONLY",
        "channel7_standardized": False,
        "TRAIN_block_ids": split["membership"]["TRAIN"],
        "split_manifest": identity(out / "proxy_split_manifest_v2.json"),
        "script": identity(__file__),
        "shard_order_check": "PASS",
        "order_rtol": MOMENT_RTOL,
        "order_atol": MOMENT_ATOL,
    }
    loader_checks = []
    for record in shards["shards"]:
        arrays = load_shard(record)
        selected = [p for p in index["patches"] if p["block_id"] == record["block_id"]]
        for p in selected:
            _, target, valid = normalized_patch(arrays, p, normalization)
            # Invertibility only; no EVAL residual distributions or model errors.
            c, r, c1, r1 = p["local_support"]
            original = arrays["residual"][r:r1, c:c1]
            if not np.allclose(
                (target * np.float32(normalization["TARGET_SCALE_M"]))[valid],
                original[valid],
                rtol=2e-7,
                atol=1e-5,
            ):
                raise CorpusBlockedError("BLOCKED_TARGET_INVERSE_TRANSFORM")
        loader_checks.append(
            {
                "block_id": record["block_id"],
                "split": record["split"],
                "patches": len(selected),
                "finite": True,
                "inverse_scale": "PASS",
            }
        )
    write(out / "normalization_v1.json", normalization)
    write(
        out / "loader_integrity.json",
        {
            "checks": loader_checks,
            "model_executed": False,
            "EVAL_residual_statistics_published": False,
        },
    )
    write(
        out / "proxy_corpus_manifest.json",
        {
            "schema": "S02-I09-proxy-corpus.v1",
            "split": identity(out / "proxy_split_manifest_v2.json"),
            "source": identity(i08.SOURCE),
            "sentinel": identity(out / "sentinel_item_manifest.json"),
            "sentinel_assets": identity(out / "sentinel_asset_manifest.json"),
            "shared_source_assets": identity(out / "sentinel_source_cache_manifest.json"),
            "shard_manifest": identity(out / "shard_manifest.json"),
            "patch_index": identity(out / "patch_index.json"),
            "normalization": identity(out / "normalization_v1.json"),
            "build_contract": identity(out / "corpus_build_contract.json"),
            "spectral_contract": identity(out / "sentinel_selection_contract.json"),
            "channel7": identity(out / "channel7_support.json"),
            "script": identity(__file__),
            "CORPUS_BUILD_STATUS": "READY",
            "EVAL_model_inference": False,
        },
    )


def memory_snapshot():
    """Windows process lifetime peak and available physical/commit; no packages."""
    if os.name != "nt":
        return {
            "available_bytes": None,
            "rss_bytes": None,
            "peak_rss_bytes": None,
            "measurement": "unavailable; failure-boundary policy required",
        }

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong),
            ("load", ctypes.c_ulong),
            *[
                (k, ctypes.c_ulonglong)
                for k in (
                    "total_phys",
                    "avail_phys",
                    "total_pagefile",
                    "avail_pagefile",
                    "total_virtual",
                    "avail_virtual",
                    "extended",
                )
            ],
        ]

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong),
            ("faults", ctypes.c_ulong),
            *[
                (k, ctypes.c_size_t)
                for k in (
                    "peak_working",
                    "working",
                    "peak_pool_paged",
                    "pool_paged",
                    "peak_pool_nonpaged",
                    "pool_nonpaged",
                    "pagefile",
                    "peak_pagefile",
                )
            ],
        ]

    status, counters = MemoryStatus(), Counters()
    status.length, counters.cb = ctypes.sizeof(status), ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    if not kernel.GlobalMemoryStatusEx(ctypes.byref(status)) or not psapi.GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        raise CorpusBlockedError("BLOCKED_MEMORY_MEASUREMENT")
    return {
        "available_bytes": min(status.avail_phys, status.avail_pagefile),
        "available_physical_bytes": status.avail_phys,
        "available_commit_bytes": status.avail_pagefile,
        "rss_bytes": counters.working,
        "peak_rss_bytes": counters.peak_working,
        "measurement": (
            "GlobalMemoryStatusEx min(available physical,commit); process peak working set"
        ),
    }


def choose_batch(results, reliable=True):
    selected = None
    for result in results:
        if not result.get("stable"):
            break
        if reliable and result["peak_bytes"] > 0.8 * result["capacity_bytes"]:
            break
        selected = result["batch_size"]
    if selected is None:
        raise CorpusBlockedError("BLOCKED_NO_STABLE_BATCH")
    if not reliable and all(r.get("stable") for r in results):
        raise CorpusBlockedError("BLOCKED_UNMEASURED_HEADROOM_NO_FAILURE_BOUNDARY")
    return selected


def probe_worker(out, batch, result_path):
    """Only this disposable worker imports ML; gradients, zero parameter updates."""
    import segmentation_models_pytorch as smp
    import torch

    torch.set_num_threads(1)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)
    device = (
        "cuda"
        if torch.cuda.is_available()
        else ("mps" if torch.backends.mps.is_available() else "cpu")
    )
    baseline = memory_snapshot()
    gpu_available = None
    if device == "cuda":
        gpu_available = torch.cuda.mem_get_info()[0]
        torch.cuda.reset_peak_memory_stats()
    capacity = gpu_available if gpu_available is not None else baseline["available_bytes"]
    corpus = read(out / "proxy_corpus_manifest.json")
    for key in ("split", "shard_manifest", "patch_index", "normalization"):
        verify_identity(corpus[key])
    shard_manifest = read(corpus["shard_manifest"]["path"])
    patches = read(corpus["patch_index"]["path"])["patches"]
    normalization = read(corpus["normalization"]["path"])
    selected = [p for p in patches if p["split"] == "TRAIN"][:batch]
    if len(selected) != batch:
        raise CorpusBlockedError("BLOCKED_MEMORY_PROBE_TRAIN_PATCHES")
    records = {r["block_id"]: r for r in shard_manifest["shards"]}
    cache, xs, ys, masks = {}, [], [], []
    for p in selected:
        key = p["block_id"]
        if key not in cache:
            if records[key]["split"] != "TRAIN":
                raise CorpusBlockedError("BLOCKED_EVAL_MEMORY_PROBE")
            cache[key] = load_shard(records[key])
        x, y, valid = normalized_patch(cache[key], p, normalization)
        xs.append(x)
        ys.append(y)
        masks.append(valid)
    model = smp.Unet(
        encoder_name="resnet34", encoder_weights=None, in_channels=7, classes=1, activation=None
    ).to(device)
    model.train()
    before = hashlib.sha256()
    for parameter in model.parameters():
        before.update(parameter.detach().cpu().numpy().tobytes())
    x = torch.as_tensor(np.stack(xs), device=device)
    y = torch.as_tensor(np.stack(ys), device=device)
    valid = torch.as_tensor(np.stack(masks), device=device)
    result = {
        "batch_size": batch,
        "device": device,
        "baseline_memory": baseline,
        "capacity_bytes": capacity,
        "seed": 42,
        "TRAIN_patch_ids": [p["id"] for p in selected],
        "torch": torch.__version__,
        "smp": smp.__version__,
        "optimizer_steps": 0,
        "checkpoint_saves": 0,
        "epochs": 0,
        "metrics": "NOT_USED",
        "weights_discarded": True,
        "cuda_available": torch.cuda.is_available(),
        "mps_available": torch.backends.mps.is_available(),
    }
    try:
        output = model(x)[:, 0]
        losses = abs(output[:, 16:144, 16:144] - y[:, 16:144, 16:144])
        loss = losses[valid[:, 16:144, 16:144]].mean()
        loss.backward()
        finite = bool(
            torch.isfinite(output).all()
            and torch.isfinite(loss)
            and all(p.grad is None or torch.isfinite(p.grad).all() for p in model.parameters())
        )
        after = hashlib.sha256()
        for parameter in model.parameters():
            after.update(parameter.detach().cpu().numpy().tobytes())
        if before.hexdigest() != after.hexdigest():
            raise CorpusBlockedError("BLOCKED_PARAMETER_UPDATE")
        memory = memory_snapshot()
        peak = torch.cuda.max_memory_reserved() if device == "cuda" else memory["peak_rss_bytes"]
        result.update(
            stable=finite,
            peak_bytes=peak,
            end_memory=memory,
            parameter_hash_before=before.hexdigest(),
            parameter_hash_after=after.hexdigest(),
            parameters_unchanged=True,
        )
    except (torch.OutOfMemoryError, MemoryError) as exc:
        result.update(stable=False, failure=type(exc).__name__, peak_bytes=None)
    write(result_path, result)


def phase_memory(out):
    exclusive(
        [
            out / "memory_probes",
            out / "memory_probe.json",
            out / "training_config_frozen.json",
            out / "evaluation_contract_frozen.json",
            out / "checkpoint_metadata_template.json",
        ]
    )
    corpus = read(out / "proxy_corpus_manifest.json")
    for record in corpus.values():
        if isinstance(record, dict) and "path" in record and "sha256" in record:
            verify_identity(record)
    (out / "memory_probes").mkdir()
    results = []
    for batch in (1, 2, 4, 8, 16):
        if results and results[-1].get("stable"):
            previous = results[-1]
            current = memory_snapshot()
            available = current["available_bytes"]
            if previous["device"] == "cpu" and available is not None:
                baseline = previous["baseline_memory"]["rss_bytes"]
                estimate = baseline + (previous["peak_bytes"] - baseline) * 2 * 1.25
                if estimate > 0.8 * available:
                    results.append(
                        {
                            "batch_size": batch,
                            "stable": False,
                            "failure": "SKIPPED_PREDICTED_MEMORY_BUDGET",
                            "estimate_bytes": estimate,
                            "available_bytes": available,
                        }
                    )
                    break
        path = out / "memory_probes" / f"batch{batch}.json"
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "--output-dir",
            str(out),
            "--probe-batch",
            str(batch),
            "--probe-result",
            str(path),
        ]
        completed = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=180
        )
        if completed.returncode:
            write(
                out / "memory_probes" / f"batch{batch}_failure.json",
                {"returncode": completed.returncode, "stderr": completed.stderr[-6000:]},
            )
            results.append({"batch_size": batch, "stable": False, "failure": "WORKER_FAILURE"})
            break
        record = read(path)
        results.append(record)
        if not record["stable"] or (
            record["capacity_bytes"] is not None
            and record["peak_bytes"] > 0.8 * record["capacity_bytes"]
        ):
            break
        print("memory probe", batch, "peak bytes", record["peak_bytes"], flush=True)
    reliable = all(r.get("capacity_bytes") is not None for r in results if r.get("stable"))
    batch = choose_batch(results, reliable)
    selected = next(r for r in results if r["batch_size"] == batch)
    write(
        out / "memory_probe.json",
        {
            "results": results,
            "selected_batch": batch,
            "device": selected["device"],
            "rule": (
                "largest stable measured <=80% available physical/commit/device memory; "
                "conservative preflight"
            ),
            "reliable_capacity": reliable,
            "BACKWARD_MEMORY_PROBE_ONLY": True,
            "PARAMETER_UPDATE_STEPS": 0,
            "TRAINING_EXECUTED": False,
            "checkpoint_saves": 0,
            "PROXY_EVAL_inference": 0,
            "corpus": identity(out / "proxy_corpus_manifest.json"),
        },
    )
    config = i08.contracts()["training_config"]
    config.update(
        batch_size=batch,
        batch_size_status="FROZEN_MEMORY_ONLY",
        training_device=selected["device"],
        torch_threads=1,
        corpus_manifest=identity(out / "proxy_corpus_manifest.json"),
        normalization=identity(out / "normalization_v1.json"),
        split_v2=identity(out / "proxy_split_manifest_v2.json"),
        memory_probe=identity(out / "memory_probe.json"),
        epoch_semantics="one pass over every TRAIN index patch; epoch-seeded shuffle",
        oversampling=False,
        augmentation=None,
        channel7_limitation=MASK_LIMITATION,
        no_training_after_eval=True,
        configuration_changes="new experiment version required; frozen in I10",
        script=identity(__file__),
    )
    write(out / "training_config_frozen.json", config)
    evaluation = i08.contracts()["evaluation_contract"]
    evaluation.update(
        gates=i08.contracts()["acceptance_gates"],
        EVAL_block_count=20,
        EVAL_execution="once on DEV-selected checkpoint only",
        retraining_after_EVAL="prohibited for M1; new experiment ID required",
        EVAL_every_epoch=False,
        EVAL_checkpoint_reselection=False,
        split=identity(out / "proxy_split_manifest_v2.json"),
    )
    write(out / "evaluation_contract_frozen.json", evaluation)
    write(
        out / "checkpoint_metadata_template.json",
        {
            "status": "TEMPLATE_ONLY_NOT_A_CHECKPOINT",
            "model_id": config["model_id"],
            "schema": i08.metadata_schema(),
            "training_config": identity(out / "training_config_frozen.json"),
            "split": identity(out / "proxy_split_manifest_v2.json"),
            "normalization": identity(out / "normalization_v1.json"),
            "known_limitations": [
                MASK_LIMITATION,
                "no independent10m truth; proxy reconstruction only",
            ],
            "I10_must_supply": [
                "training_commit",
                "training_script_hash",
                "optimizer_state",
                "selected_epoch",
                "DEV_metric",
                "one_final_proxy_EVAL_result",
            ],
        },
    )


def decisions(out, blocked=None):
    def optional(name):
        p = out / name
        return read(p) if p.exists() else {}

    split = optional("proxy_split_manifest_v2.json")
    norm = optional("normalization_v1.json")
    channel = optional("channel7_support.json")
    memory = optional("memory_probe.json")
    index = optional("patch_index.json")
    corpus = out / "proxy_corpus_manifest.json"
    return {
        "SPLIT_V1_STATUS": "PRESERVED_SUPERSEDED_FOR_TRAINING",
        "SPLIT_V1_SHA256": V1_HASH,
        "SPLIT_V2_STATUS": "SEALED" if split else "BLOCKED",
        "SPLIT_V2_SHA256": sha(out / "proxy_split_manifest_v2.json") if split else None,
        "SPLIT_V2_COUNTS": split.get("quotas"),
        "BOOTSTRAP_CI_DESIGN_READINESS": split.get("BOOTSTRAP_CI_DESIGN_READINESS"),
        "LEAKAGE_CHECK": optional("split_v2_audit.json").get("LEAKAGE_CHECK"),
        "SENTINEL_SELECTION_CONTRACT": "DETERMINISTIC_CLOUD_DATETIME_ID_PAGINATED",
        "SENTINEL_ITEM_MANIFEST_SEALED": optional("sentinel_item_manifest.json").get(
            "SENTINEL_ITEM_MANIFEST_SEALED", False
        ),
        "CORPUS_BUILD_STATUS": blocked or ("READY" if corpus.exists() else "NOT_BUILT"),
        "CORPUS_MANIFEST_SHA256": sha(corpus) if corpus.exists() else None,
        "PATCH_COUNTS": {
            s: sum(p["split"] == s for p in index.get("patches", [])) for s in i08.SPLITS
        },
        "CHANNEL7_TRAIN_SUPPORT": channel.get("CHANNEL7_TRAIN_SUPPORT"),
        "INPUT_MEAN": norm.get("input_mean"),
        "INPUT_STD": norm.get("input_std"),
        "TARGET_SCALE_M": norm.get("TARGET_SCALE_M"),
        "NORMALIZATION_FIT_SPLIT": "TRAIN_ONLY" if norm else "NOT_FITTED",
        "DEV_CONSUMED_FOR_TUNING": False,
        "EVAL_CONSUMED_FOR_TUNING": False,
        "PROXY_EVAL_V2_SEALED": split.get("PROXY_EVAL_V2_SEALED", False),
        "TRAINING_DEVICE": memory.get("device"),
        "MEMORY_PROBE": "BACKWARD_MEMORY_PROBE_ONLY" if memory else "NOT_EXECUTED",
        "BATCH_SIZE": memory.get("selected_batch"),
        "PARAMETER_UPDATE_STEPS": 0,
        "TRAINING_EXECUTED": False,
        "NEW_CHECKPOINT": False,
        "PRODUCTION_CHANGE": False,
        "NEXT_STAGE": (
            "S02_I10_FIRST_PROXY_TRAINING"
            if memory and not blocked
            else "S02_I09_CORPUS_REPAIR_REQUIRED"
        ),
        "NEXT_STAGE_STARTED": False,
        "CLAIM_SCOPE": "PROXY_CORPUS_FINALIZATION_AND_TRAINING_PREREGISTRATION_ONLY",
        "training_epochs": 0,
        "PROXY_EVAL_model_evaluations": 0,
    }


def phase_verify(out):
    exclusive([out / "artifact_audit.json", out / "decision.json", out / "manifest_after.json"])
    authenticate()
    split = checked_split(out)
    if (out / "blocked.json").exists():
        blocked = read(out / "blocked.json")
        finish_verification(
            out,
            {
                **leakage_audit(split["blocks"], split["geometry"]),
                "corpus_status": "BLOCKED",
                "blocked_phase": blocked["phase"],
                "block_reason": blocked["reason"],
                "logical_hashes": "NOT_APPLICABLE_INCOMPLETE_CORPUS",
            },
            blocked=blocked["reason"],
        )
        return
    for name in (
        "proxy_corpus_manifest.json",
        "training_config_frozen.json",
        "evaluation_contract_frozen.json",
        "normalization_v1.json",
        "shard_manifest.json",
    ):
        payload = read(out / name)
        for item in payload.values():
            if isinstance(item, dict) and "path" in item and "sha256" in item:
                verify_identity(item)
    shards = read(out / "shard_manifest.json")["shards"]
    require_blocks(split["blocks"], shards)
    for record in shards:
        arrays = load_shard(record)
        check_shard(arrays, record["grid"])
        for key, a in arrays.items():
            if logical_hash(a) != record["files"][key]["logical_sha256"]:
                raise CorpusBlockedError("BLOCKED_LOGICAL_HASH")
    assets = read(out / "sentinel_asset_manifest.json")
    for window in assets["windows"]:
        verify_identity(window["cache"])
    for item in read(out / "sentinel_source_cache_manifest.json")["assets"]:
        verify_identity(item["file"])
    audit = {
        **leakage_audit(split["blocks"], split["geometry"]),
        "shards": len(shards),
        "cache_windows": len(assets["windows"]),
        "logical_hashes": "PASS",
    }
    finish_verification(out, audit)


def finish_verification(out, audit, blocked=None):
    before = read(out / "manifest_before.json")
    for record in before["protected_files"]:
        verify_identity(record)
    audit.update(
        {
            "protected_files_unchanged": len(before["protected_files"]),
            "source_hash": sha(i08.SOURCE),
            "v1_hash": sha(V1),
            "parameter_update_steps": 0,
            "training_epochs": 0,
            "new_trained_checkpoints": 0,
            "PROXY_EVAL_model_evaluations": 0,
            "production_changes": 0,
        }
    )
    write(out / "artifact_audit.json", audit)
    write(out / "decision.json", decisions(out, blocked=blocked))
    write(
        out / "manifest_after.json",
        {
            "git": authenticate(),
            "git_status_short": git("status", "--short"),
            "protected_files_verified": len(before["protected_files"]),
            "changed": [],
            "files": [identity(p) for p in sorted(out.rglob("*")) if p.is_file()],
            "deliverables": [
                identity(ROOT / p)
                for p in (
                    "scripts/build_sr_proxy_corpus.py",
                    "tests/unit/test_sr_proxy_corpus_build.py",
                    "docs/V1_1_S02_PROXY_CORPUS_FINALIZATION.md",
                )
            ],
        },
    )


PHASES = {
    "split": phase_split,
    "sentinel": phase_sentinel,
    "build": phase_build,
    "normalize": phase_normalize,
    "memory-probe": phase_memory,
    "verify": phase_verify,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--phase", choices=(*PHASES, "all"), default="all")
    parser.add_argument("--probe-batch", type=int, choices=(1, 2, 4, 8, 16))
    parser.add_argument("--probe-result", type=Path)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("output root must remain within workspace diagnostics")
    if args.probe_batch:
        if (out / "blocked.json").exists():
            parser.error("blocked sealed corpus; probes forbidden")
        if args.probe_result is None or not args.probe_result.resolve().is_relative_to(out):
            parser.error("probe result must remain within output root")
        exclusive([args.probe_result])
        probe_worker(out, args.probe_batch, args.probe_result)
        return 0
    authenticate()
    if not (out / "manifest_before.json").exists():
        parser.error("requires preserved baseline manifest_before.json before first phase")
    phases = list(PHASES) if args.phase == "all" else [args.phase]
    if (out / "blocked.json").exists() and phases != ["verify"]:
        parser.error(
            "blocked sealed corpus; only preservation verify allowed; use new output version"
        )
    try:
        for phase in phases:
            PHASES[phase](out)
    except (CorpusBlockedError, URLError, HTTPError, rasterio.errors.RasterioError) as exc:
        failure = out / "blocked.json"
        exclusive([failure])
        write(
            failure,
            {
                "phase": phase,
                "reason": str(exc),
                "created_utc": now(),
                "decision": decisions(out, str(exc)),
            },
        )
        print(json.dumps(read(failure), indent=2), flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
