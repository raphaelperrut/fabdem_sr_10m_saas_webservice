#!/usr/bin/env python3
"""I13C: receipt-gated acquisition/build; no models or reference elevation reads.

First run exclusive-creates small evidence. --verify is read-only, including on
blocked/partial runs. New inputs require a new --attempt, never overwritten seals.
An optional origin manifest supplies real HTTPS tile URLs; no URL is guessed.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request, urlopen

import numpy as np
import rasterio
from affine import Affine
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from shapely.geometry import box

import design_sr_multisource_holdout as d

h, q, corpus = d.h, d.q, d.h.corpus
ROOT = d.ROOT
DATA = q.DATA
STORAGE = DATA / "S02-I13C"
OUTPUT = ROOT / "outputs/diagnostics/S02-I13C-balanced-multisource-holdout"
EXPECTED_HEAD = "672dba78141357eeff9adb8fd44c955c18c3e03b"
MULTI_SHA = "75919c7975dbccc6266ae78d17057de63369f6a5c8587a02ed0d03e8da80cdac"
I13B_MANIFEST_SHA = "f70cc291340813b2ea49be89c71644aa5804d21e855a6116828e2a03be05d8ce"
I13B_DECISION_SHA = "57a0c20b855e0e665a20a214c13aa257ae8865f9202c53d2e659efd4669f50d5"
M1_SHA = "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e"
BLOCK_ACQUISITION = "BLOCKED_ADDITIONAL_FATHOM_ACQUISITION_REQUIRED"
BLOCK_CAPACITY = "BLOCKED_INSUFFICIENT_BALANCED_MULTI_SOURCE_CAPACITY"
PHASES = (
    "authenticate",
    "discover_local",
    "acquire_sources",
    "qualify_sources",
    "build_source_groups",
    "candidate_universes",
    "seal_membership",
    "disk_preflight",
    "sentinel",
    "build_proxy",
    "build_shards",
    "patch_index",
    "lock",
)
SHORT = dict(zip(d.GROUPS, ("amapa", "rs"), strict=True))
ARRAY_NAMES = [
    "B_proxy",
    "red",
    "green",
    "blue",
    "nir",
    "ndvi",
    "dem_valid_mask",
    "T_native",
    "R_target_m",
    "proxy_valid",
]


class BuildBlockedError(ValueError):
    pass


def external_path(path):
    path = Path(path).resolve()
    h.require(
        path.is_relative_to(STORAGE.resolve()), "large artifact outside D:/teste_fathom_SR/S02-I13C"
    )
    return path


def same_sealed_bytes(record, path):
    """An append-only continuation may copy evidence; its bytes cannot change."""
    h.cleanup.verify_records(record)
    actual = h.identity(path)
    return all(record[k] == actual[k] for k in ("sha256", "bytes"))


def emit(out, name, value):
    h.write(out / name, value)
    return h.identity(out / name)


def receipt(out, phase, products):
    index = PHASES.index(phase)
    previous = h.identity(out / f"{PHASES[index - 1]}_receipt.json") if index else None
    return emit(
        out,
        f"{phase}_receipt.json",
        {
            "phase": phase,
            "completed_utc": corpus.now(),
            "previous": previous,
            "files": [h.identity(out / name) for name in products],
        },
    )


def prior(out, phase):
    path = out / f"{phase}_receipt.json"
    checked, seen = {}, set()
    while path:
        h.require(str(path) not in seen, "receipt chain cycle")
        seen.add(str(path))
        record = h.read(path)
        h.cleanup.verify_records(record, checked=checked)
        for item in record["files"]:
            h.cleanup.verify_records(h.read(item["path"]), checked=checked)
        path = Path(record["previous"]["path"]) if record["previous"] else None


def check_head():
    refs = {
        r: h.cleanup.c.git("rev-parse", r)
        for r in (
            "HEAD",
            "origin/feature/hydrology-sr-v1.1",
            "main",
            "origin/main",
            "v1.0.0^{}",
        )
    }
    h.require(
        refs["HEAD"] == refs["origin/feature/hydrology-sr-v1.1"] == EXPECTED_HEAD,
        "BLOCK_CONTRACT_MISMATCH: HEAD/ref",
    )
    h.require(
        all(refs[r] == d.PROTECTED for r in ("main", "origin/main", "v1.0.0^{}")),
        "BLOCK_CONTRACT_MISMATCH: protected refs",
    )
    h.require(h.cleanup.c.git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "branch")
    h.cleanup.c.git("cat-file", "-e", d.HISTORICAL + "^{commit}")
    return refs


def phase_authenticate(out):
    refs = check_head()
    for p, digest in (
        (d.OUTPUT / "manifest_after.json", I13B_MANIFEST_SHA),
        (d.OUTPUT / "decision.json", I13B_DECISION_SHA),
        (d.OUTPUT / "multi_source_holdout_contract_v1.json", MULTI_SHA),
        (h.I12 / "holdout_contract_v1.json", h.cleanup.HOLDOUT_SHA),
        (h.I12 / "loss_contract_m2_v1.json", h.cleanup.LOSS_SHA),
        (q.OUTPUT / "fathom_scale_contract.json", d.FATHOM_SCALE_SHA),
    ):
        d.check_identity(p, digest)
    for name in ("manifest_after.json", "final_validation_receipt.json", "code_validation.json"):
        h.cleanup.verify_records(h.read(d.OUTPUT / name))
    h.require(
        h.read(d.OUTPUT / "decision.json")["I13B_STATUS"] == "PASS_DESIGN_ONLY", "I13B status"
    )
    anchors, neighbors, current = {}, {}, {}
    for group, short in SHORT.items():
        identity = d.check_identity(d.TILES[group], d.TILE_HASHES[group])
        tile = d.metadata_only(identity["path"])
        anchors[group] = h.read(d.OUTPUT / f"lattice_anchor_{short}.json")
        h.require(
            anchors[group] == d.lattice_anchor(group, tile), "BLOCK_CONTRACT_MISMATCH: anchor"
        )
        d.validate_extension_metadata(tile, anchors[group])
        neighbors[group] = h.read(d.OUTPUT / f"neighbor_candidates_{short}.json")[
            "ordered_candidates"
        ]
        h.require(
            neighbors[group] == d.neighbor_candidates(group, tile, anchors[group]),
            "BLOCK_CONTRACT_MISMATCH: neighbors/keys",
        )
        current[group] = {"identity": identity, "metadata": tile}
    reference_auth = d.authenticate_references()
    m1 = d.check_identity(h.cleanup.M1 / "selected_checkpoint.pt", M1_SHA)
    normalization = h.read(h.I12 / "holdout_contract_v1.json")["normalization"]
    h.cleanup.verify_records(normalization)
    h.require(not out.exists(), "exclusive-create output; choose a new attempt")
    out.mkdir(parents=True)
    emit(
        out,
        "baseline_authentication.json",
        {
            "refs": refs,
            "contracts": [
                h.identity(p)
                for p in (
                    d.OUTPUT / "multi_source_holdout_contract_v1.json",
                    h.I12 / "holdout_contract_v1.json",
                    h.I12 / "loss_contract_m2_v1.json",
                    q.OUTPUT / "fathom_scale_contract.json",
                )
            ],
            "current_sources": current,
            "anchors": anchors,
            "neighbors": neighbors,
            "M1_checkpoint": m1,
            "M1_status": "EXPERIMENTAL_PROXY_ONLY; REJECT_PROXY",
            "normalization": normalization,
            "TARGET_SCALE_M": h.SCALE,
            "bootstrap": h.identity(d.OUTPUT / "bootstrap_contract_v2.json"),
        },
    )
    emit(out, "reference_blinding_authentication.json", reference_auth)
    receipt(
        out,
        "authenticate",
        ["baseline_authentication.json", "reference_blinding_authentication.json"],
    )


def discover_local(root):
    """Read metadata only. Never traverse the reference reserve or links/junctions."""
    rows, errors = [], []
    for parent, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            n
            for n in dirs
            if n.casefold()
            not in {
                "referencias",
                "sentinel_cache",
                "holdout_shards",
                "tmp",
            }
            and not (Path(parent) / n).is_symlink()
            and not (Path(parent) / n).is_junction()
        )
        for name in sorted(names):
            p = Path(parent) / name
            if p.suffix.lower() not in q.RASTER_EXTENSIONS or p.is_symlink():
                continue
            try:
                row = d.metadata_only(p)
                row["WGS84_bounds"] = list(
                    h.transformed_polygon(row["bounds"], row["CRS"], "EPSG:4326").bounds
                )
                rows.append(row)
            except (rasterio.errors.RasterioError, ValueError) as exc:
                errors.append({"path": str(p), "error": type(exc).__name__})
    return {
        "root": str(Path(root).resolve()),
        "rasters": rows,
        "errors": errors,
        "reference_directories_excluded": True,
        "raster_bands_read": False,
    }


def phase_discover_local(out):
    prior(out, "authenticate")
    emit(out, "local_discovery.json", discover_local(DATA))
    receipt(out, "discover_local", ["local_discovery.json"])


def matches(candidate, row):
    # Discovery tolerance does not grant grid acceptance; phase is checked later.
    return bool(np.allclose(row["WGS84_bounds"], candidate["WGS84_bounds"], atol=1e-9, rtol=0))


def group_geometry(members, anchor):
    alignment = q.grid_alignment(members)
    h.require(
        alignment["GRID_ALIGNMENT"] != "INCOMPATIBLE",
        "BLOCK_GRID_ALIGNMENT: " + alignment.get("reason", ""),
    )
    t = Affine(*anchor["affine"])
    offsets = [(~t) * (r["transform"][2], r["transform"][5]) for r in members]
    h.require(np.allclose(offsets, np.round(offsets), rtol=0, atol=1e-7), "BLOCK_PIXEL_PHASE")
    offsets = [[int(round(v)) for v in pair] for pair in offsets]
    c0, r0 = min(v[0] for v in offsets), min(v[1] for v in offsets)
    c1 = max(v[0] + m["width"] for v, m in zip(offsets, members, strict=True))
    r1 = max(v[1] + m["height"] for v, m in zip(offsets, members, strict=True))
    ds = SimpleNamespace(
        crs=anchor["CRS"], transform=t * Affine.translation(c0, r0), width=c1 - c0, height=r1 - r0
    )
    geometry = corpus.i08.patch_geometry(ds, {})
    return {
        "anchor_pixel_bounds": [c0, r0, c1, r1],
        "offsets": offsets,
        "transform": list(ds.transform)[:6],
        "CRS": anchor["CRS"],
        "shape": [ds.height, ds.width],
        "geometry": geometry,
        "alignment": alignment,
    }


def phase_qualify_sources(group, members, candidate, row, anchor):
    d.validate_extension_metadata(row, anchor)
    h.require(matches(candidate, row), "BLOCK_CANDIDATE_BOUNDS")
    h.require(d.edge_adjacent(members[0]["bounds"], row["bounds"]), "BLOCK_DIAGONAL_ONLY_EXPANSION")
    geometry = group_geometry([*members, row], anchor)
    edge = geometry["geometry"]["macroblock_edge_pixels"]
    if edge != anchor["macroblock_edge_pixels"]:
        raise BuildBlockedError(f"BLOCK_EXTENSION_EDGE_CHANGED:{edge}")
    return geometry


def candidate_universe(group, members, anchor, exclusions):
    """Enumerate cells in frozen anchor coordinates; read raw masks only."""
    info = group_geometry(members, anchor)
    left, top, right, bottom = info["anchor_pixel_bounds"]
    e = anchor["macroblock_edge_pixels"]
    t = Affine(*anchor["affine"])
    forbidden = [
        (r, h.transformed_polygon(r["bounds"], r["CRS"], anchor["CRS"]))
        for r in exclusions["entries"]
    ]
    rows = []
    for r in range(math.floor(top / e), math.ceil(bottom / e)):
        for c in range(math.floor(left / e), math.ceil(right / e)):
            c0, r0, c1, r1 = d.anchored_pixel_bounds(anchor, r, c)
            complete = left <= c0 and c1 <= right and top <= r0 and r1 <= bottom
            bounds = list(rasterio.windows.bounds(Window(c0, r0, e, e), t))
            overlaps = [
                x["group"] + ":" + x["id"]
                for x, p in forbidden
                if box(*bounds).intersection(p).area > 0
            ]
            valid = False
            if complete:
                mask = np.zeros((e, e), bool)
                for m, (mc, mr) in zip(members, info["offsets"], strict=True):
                    x0, y0, x1, y1 = (
                        max(c0, mc),
                        max(r0, mr),
                        min(c1, mc + m["width"]),
                        min(r1, mr + m["height"]),
                    )
                    if x1 <= x0 or y1 <= y0:
                        continue
                    with rasterio.open(m["path"]) as ds:
                        patch = (
                            ds.read_masks(1, window=Window(x0 - mc, y0 - mr, x1 - x0, y1 - y0)) > 0
                        )
                    mask[y0 - r0 : y1 - r0, x0 - c0 : x1 - c0] = patch
                valid = bool(mask.all())
            support = complete and e % 3 == 0 and e >= 2 * 84 + 160
            rows.append(
                {
                    "source_group": group,
                    "row": r,
                    "col": c,
                    "qualified_id": f"{group}:r{r:+05d}_c{c:+05d}",
                    "pixel_bounds": [c0, r0, c1, r1],
                    "geographic_bounds": bounds,
                    "complete": complete,
                    "source_valid_geometry": valid,
                    "overlap_exclusions": overlaps,
                    "support_dependency_constraints_pass": support,
                    "eligible": complete and valid and not overlaps and support,
                }
            )
    return rows


def download_complete(remote, destination, validator):
    """A .part is never a cache entry; validate complete bytes before promotion."""
    destination = external_path(destination)
    partial = destination.with_suffix(destination.suffix + ".part")
    h.require(
        not destination.exists() and not partial.exists(),
        "existing data/partial; explicit new attempt required",
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    expected = int(remote["content_length"])
    h.require(expected > 0, "asset size required")
    h.require(
        h.disk_preflight({"download_bytes": expected}, shutil.disk_usage(destination.parent).free)[
            "DISK_PREFLIGHT_FOR_HOLDOUT"
        ]
        == "PASS",
        "BLOCKED_INSUFFICIENT_DISK",
    )
    headers = {"If-Match": remote["ETag"]} if remote.get("ETag") else {}
    with urlopen(Request(remote["url"], headers=headers), timeout=60) as response:
        h.require(
            not remote.get("ETag") or response.headers.get("ETag") == remote["ETag"],
            "asset ETag changed",
        )
        with partial.open("xb") as stream:
            while chunk := response.read(1024**2):
                stream.write(chunk)
    h.require(partial.stat().st_size == expected, "incomplete asset bytes")
    digest = h.sha(partial)
    h.require(not remote.get("sha256") or remote["sha256"] == digest, "asset hash mismatch")
    validator(partial)
    partial.rename(destination)
    return {"file": h.identity(destination), "source": remote, "acquired_utc": corpus.now()}


def phase_acquire_sources(out, origins=None):
    prior(out, "discover_local")
    baseline = h.read(out / "baseline_authentication.json")
    inventory = h.read(out / "local_discovery.json")["rasters"]
    origins = [] if origins is None else origins
    exclusions = h.exclusion_registry()
    accepted, attempts, capacity = {}, [], {}
    for group in d.GROUPS:
        anchor = baseline["anchors"][group]
        members = [baseline["current_sources"][group]["metadata"]]
        capacity[group] = sum(
            r["eligible"] for r in candidate_universe(group, members, anchor, exclusions)
        )
        for candidate in baseline["neighbors"][group]:
            attempt = {
                "source_group": group,
                "direction": candidate["direction"],
                "candidate_id": candidate["footprint_identity"],
                "acquisition_key": candidate["acquisition_key"],
                "expected_bounds": candidate["WGS84_bounds"],
                "filename_hint": candidate["expected_filename_hint_only"],
                "local_availability": False,
                "external_availability": "NOT_QUERIED_NO_CONFIGURED_ORIGIN",
                "acquisition_source": None,
                "actual_path": None,
                "actual_bounds": None,
                "bytes": None,
                "sha256": None,
                "edge_recalculation": None,
                "predicted_edge_I13B": candidate["expanded_edge_expected_pixels"],
                "status": "NOT_ATTEMPTED_AFTER_CAPACITY_REACHED",
                "reject_reason": None,
                "attempted_utc": corpus.now(),
            }
            if capacity[group] >= 10:
                attempts.append(attempt)
                continue
            local = [r for r in inventory if matches(candidate, r)]
            downloaded = None
            if not local:
                origin = next(
                    (
                        o
                        for o in origins
                        if o["candidate_id"] == candidate["footprint_identity"]
                        and o["source_group"] == group
                    ),
                    None,
                )
                if origin:
                    h.require(
                        origin["url"].startswith("https://")
                        and origin["layer_id"] == d.PRODUCT["LAYERID"],
                        "unauthenticated acquisition origin",
                    )
                    destination = external_path(
                        STORAGE
                        / f"fathom_{SHORT[group]}"
                        / (candidate["footprint_identity"] + ".tif")
                    )
                    attempt["acquisition_source"] = {
                        "origin": origin["url"],
                        "layer_id": origin["layer_id"],
                    }
                    try:
                        remote = corpus.remote_identity(origin["url"])
                        downloaded = download_complete(
                            remote,
                            destination,
                            lambda p, frozen_anchor=anchor: d.validate_extension_metadata(
                                d.metadata_only(p), frozen_anchor
                            ),
                        )
                    except (ValueError, OSError) as exc:
                        reason = str(exc)
                        partial = destination.with_suffix(".tif.part")
                        attempt.update(
                            {
                                "status": "REJECTED_MECHANICALLY"
                                if "METADATA_MISMATCH" in reason
                                else "NOT_AVAILABLE",
                                "external_availability": "ACQUISITION_FAILED",
                                "reason": reason,
                                "reject_reason": reason if "METADATA_MISMATCH" in reason else None,
                                "partial_file": h.identity(partial) if partial.exists() else None,
                                "partial_is_valid_cache": False,
                            }
                        )
                        attempts.append(attempt)
                        continue
                    row = d.metadata_only(destination)
                    row["WGS84_bounds"] = list(row["bounds"])
                    local = [row]
                    attempt["external_availability"] = "ACQUIRED"
                    attempt["acquisition_source"] = downloaded
            attempt["local_availability"] = bool(local) and downloaded is None
            if not local:
                attempt.update(
                    {
                        "status": "NOT_AVAILABLE",
                        "reason": (
                            "not available to this run: no local footprint match "
                            "and no authenticated product origin"
                        ),
                    }
                )
                attempts.append(attempt)
                continue
            identities = [h.identity(r["path"]) for r in local]
            attempt["matching_file_identities"] = identities
            row = sorted(local, key=lambda r: r["path"].casefold())[0]
            attempt.update(
                {
                    "actual_path": row["path"],
                    "actual_bounds": row["bounds"],
                    "bytes": Path(row["path"]).stat().st_size,
                    "sha256": h.sha(row["path"]),
                }
            )
            try:
                h.require(
                    len({i["sha256"] for i in identities}) == 1, "BLOCK_AMBIGUOUS_LOCAL_IDENTITIES"
                )
                info = phase_qualify_sources(group, members, candidate, row, anchor)
                attempt["edge_recalculation"] = info["geometry"]["macroblock_edge_pixels"]
                attempt["metadata_qualification"] = "PASS"
                trial = [*members, row]
                new_capacity = sum(
                    r["eligible"] for r in candidate_universe(group, trial, anchor, exclusions)
                )
                members = trial
                capacity[group] = new_capacity
                attempt.update(
                    {
                        "status": "ACQUIRED_AND_AUTHENTICATED" if downloaded else "AVAILABLE_LOCAL",
                        "eligible_group_capacity_after": new_capacity,
                        "provenance": (
                            "LOCAL_METADATA_AUTHENTICATED; "
                            "EXTERNAL_VENDOR_AUTHENTICATION_UNRESOLVED"
                        ),
                    }
                )
            except ValueError as exc:
                reason = str(exc)
                if reason.startswith("BLOCK_EXTENSION_EDGE_CHANGED:"):
                    attempt["edge_recalculation"] = int(reason.rsplit(":", 1)[1])
                    reason = "BLOCK_EXTENSION_EDGE_CHANGED"
                attempt.update({"status": "REJECTED_MECHANICALLY", "reject_reason": reason})
            attempts.append(attempt)
        accepted[group] = members
    emit(
        out,
        "fathom_acquisition_manifest_v1.json",
        {
            "attempts": attempts,
            "accepted_members": accepted,
            "eligible_capacity": capacity,
            "external_origins_configured": len(origins),
            "NOT_AVAILABLE_scope": (
                "unavailable to this run; external vendor tile existence not asserted"
            ),
            "public_documentation_review": {
                "authentication_required": True,
                "source": "https://api-docs.fathom.global/usage.html",
                "layer_identity_reference": "https://api-docs.fathom.global/data/overview_layers.html",
                "public_docs_are_not_authenticated_download_origins": True,
            },
        },
    )
    receipt(out, "acquire_sources", ["fathom_acquisition_manifest_v1.json"])
    emit(
        out,
        "source_qualification.json",
        {
            "capacity": capacity,
            "members": accepted,
            "anchors": baseline["anchors"],
            "exclusions": exclusions,
            "eligible_for_balanced_build": all(v >= 10 for v in capacity.values()),
            "source_values_read_for_selection": False,
        },
    )
    receipt(out, "qualify_sources", ["source_qualification.json"])
    return all(v >= 10 for v in capacity.values())


def write_raw_vrt(members, anchor, destination):
    destination = external_path(destination)
    info = group_geometry(members, anchor)
    height, width = info["shape"]
    node = ET.Element("VRTDataset", rasterXSize=str(width), rasterYSize=str(height))
    ET.SubElement(node, "SRS").text = anchor["CRS"]
    ET.SubElement(node, "GeoTransform").text = ",".join(
        map(str, Affine(*info["transform"]).to_gdal())
    )
    band = ET.SubElement(node, "VRTRasterBand", dataType="Int32", band="1")
    ET.SubElement(band, "NoDataValue").text = "-32768"
    left, top = info["anchor_pixel_bounds"][:2]
    for m, (c, r) in zip(members, info["offsets"], strict=True):
        source = ET.SubElement(band, "ComplexSource")
        ET.SubElement(source, "SourceFilename", relativeToVRT="0").text = m["path"]
        ET.SubElement(source, "SourceBand").text = "1"
        rect = {"xOff": "0", "yOff": "0", "xSize": str(m["width"]), "ySize": str(m["height"])}
        ET.SubElement(source, "SrcRect", **rect)
        ET.SubElement(source, "DstRect", **{**rect, "xOff": str(c - left), "yOff": str(r - top)})
        ET.SubElement(source, "NODATA").text = "-32768"
        ET.SubElement(source, "UseMaskBand").text = "true"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(ET.tostring(node, encoding="utf-8", xml_declaration=True))
    return info


def validate_source_contract(value, schema):
    h.require(set(value) == set(schema["required"]), "source group schema fields")
    for name, rule in schema["properties"].items():
        h.require(
            "const" not in rule or value[name] == rule["const"], "source group schema constant"
        )
    members, hashes = value["member_tiles"], value["member_tile_hashes"]
    h.require(len(members) >= 2 and len(set(members)) == len(members), "source group members")
    h.require(set(members) == set(hashes), "source group hash/member sets")
    h.require(
        value["anchor_tile"] in members
        and hashes[value["anchor_tile"]] == value["anchor_tile_sha256"],
        "source group anchor identity",
    )
    h.require(
        all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in hashes.values()),
        "source group hashes",
    )
    h.require(
        value["eligible_block_count"] >= 10
        and value["old_overlap_audit"]["all_eligible_blocks_independent"] is True,
        "source group capacity/independence",
    )
    h.require(value["mosaic_VRT_identity"]["resampling"] is False, "VRT resampling")


def phase_build_source_groups(out):
    prior(out, "qualify_sources")
    qualification = h.read(out / "source_qualification.json")
    d.require_capacity(qualification["capacity"])
    names = []
    for group, short in SHORT.items():
        members, anchor = qualification["members"][group], qualification["anchors"][group]
        vrt = STORAGE / "source_groups" / f"{group}.vrt"
        info = write_raw_vrt(members, anchor, vrt)
        schema = h.read(d.OUTPUT / f"source_group_contract_{short}.schema.json")
        value = {k: v["const"] for k, v in schema["properties"].items() if "const" in v}
        identities = [h.identity(m["path"]) for m in members]
        value.update(
            {
                "member_tiles": [i["path"] for i in identities],
                "member_tile_hashes": {i["path"]: i["sha256"] for i in identities},
                "mosaic_VRT_identity": {
                    "path": str(vrt.resolve()),
                    "sha256": h.sha(vrt),
                    "member_identity_sha256": h.digest(identities),
                    "resampling": False,
                },
                "eligible_block_count": qualification["capacity"][group],
                "old_overlap_audit": {
                    "exclusion_registry_sha256": h.digest(qualification["exclusions"]),
                    "all_eligible_blocks_independent": True,
                },
            }
        )
        # Exact constant fields, required member set/hashes and capacity are checked
        # without introducing a schema dependency into the scientific runtime.
        validate_source_contract(value, schema)
        name = f"source_group_contract_{short}.json"
        emit(out, name, value)
        descriptor = f"source_group_geometry_{short}.json"
        emit(
            out,
            descriptor,
            {
                **info,
                "members": members,
                "anchor": anchor,
                "identities": identities,
                "VRT": h.identity(vrt),
            },
        )
        names.extend([name, descriptor])
    receipt(out, "build_source_groups", names)


def phase_candidate_universes(out):
    prior(out, "build_source_groups")
    qualification = h.read(out / "source_qualification.json")
    names = []
    for group, short in SHORT.items():
        rows = candidate_universe(
            group,
            qualification["members"][group],
            qualification["anchors"][group],
            qualification["exclusions"],
        )
        contract = h.identity(out / f"source_group_contract_{short}.json")
        h.require(
            sum(r["eligible"] for r in rows) == h.read(contract["path"])["eligible_block_count"],
            "capacity changed",
        )
        name = f"candidate_universe_{short}.json"
        emit(out, name, {"source_group_contract": contract, "rows": rows})
        names.append(name)
    receipt(out, "candidate_universes", names)


def phase_seal_membership(out):
    prior(out, "candidate_universes")
    universes, sources = {}, {}
    for group, short in SHORT.items():
        source = h.read(out / f"source_group_contract_{short}.json")
        universes[group] = h.read(out / f"candidate_universe_{short}.json")["rows"]
        sources[group] = {
            "sha256": h.sha(out / f"source_group_contract_{short}.json"),
            "CRS": source["accepted_CRS"],
            "lattice_anchor": source["lattice_anchor"],
            "sealed": True,
            "universe_sealed": True,
        }
    blocks = d.select_balanced_membership(universes, sources)
    for b in blocks:
        b["source_group_contract_sha256"] = sources[b["source_group"]]["sha256"]
    emit(
        out,
        "balanced_holdout_membership_v1.json",
        {
            "blocks": blocks,
            "HOLDOUT_BLOCK_COUNT": 20,
            "AMAPA_BLOCK_COUNT": 10,
            "RS_BLOCK_COUNT": 10,
            "sealed_utc": corpus.now(),
            "multi_source_contract_sha256": MULTI_SHA,
            "sources": [
                h.identity(out / f"source_group_contract_{s}.json") for s in SHORT.values()
            ],
            "universes": [h.identity(out / f"candidate_universe_{s}.json") for s in SHORT.values()],
        },
    )
    receipt(out, "seal_membership", ["balanced_holdout_membership_v1.json"])


def phase_disk_preflight(out):
    prior(out, "seal_membership")
    blocks = h.read(out / "balanced_holdout_membership_v1.json")["blocks"]
    pixels = sum((b["pixel_bounds"][2] - b["pixel_bounds"][0]) ** 2 for b in blocks)
    # Before any Sentinel query, conservatively allow four uncompressed full
    # 10980-square uint16 scenes per block (shared assets only reduce actual use).
    parts = {
        "Fathom_remaining_tiles": 0,
        "Sentinel_assets_upper_bound": 20 * 4 * 10980**2 * 2,
        "warped_spectral": pixels * 4 * 4,
        "T_native_B0_R": pixels * 3 * 4,
        "shards_and_masks": pixels * (9 * 4 + 1),
        "temporaries": pixels * 10 * 4,
        "metadata": 64 * 1024**2,
    }
    external_path(STORAGE).mkdir(parents=True, exist_ok=True)
    result = h.disk_preflight(parts, shutil.disk_usage(STORAGE).free)
    emit(
        out,
        "disk_preflight.json",
        {
            **result,
            "volume": "D:",
            "path": str(STORAGE),
            "membership": h.identity(out / "balanced_holdout_membership_v1.json"),
        },
    )
    receipt(out, "disk_preflight", ["disk_preflight.json"])
    if result["DISK_PREFLIGHT_FOR_HOLDOUT"] != "PASS":
        raise BuildBlockedError("BLOCKED_INSUFFICIENT_DISK")


def old_cached_asset(remote, item_id, band):
    cache_file = h.I09 / "sentinel_source_cache_manifest.json"
    item_file = h.I09 / "sentinel_item_manifest.json"
    if not cache_file.exists() or not item_file.exists():
        return None
    items = h.read(item_file)["items"]
    if not any(
        i["item_id"] == item_id and i["assets"].get(band, {}).get("href") == remote["url"]
        for i in items
    ):
        return None
    for entry in h.read(cache_file)["assets"]:
        source = entry["source"]
        if source["url"] == remote["url"] and all(
            source.get(k) == remote.get(k) for k in ("ETag", "version_id", "content_length")
        ):
            h.require(
                bool(source.get("ETag") or source.get("version_id")), "old cache version missing"
            )
            h.cleanup.verify_records(entry["file"])
            h.require(entry["file"]["bytes"] == int(remote["content_length"]), "old cache bytes")
            return {**entry, "reused_I09": True, "authenticated_item_id": item_id, "band": band}
    return None


def phase_sentinel(out):
    prior(out, "disk_preflight")
    h.require(
        h.read(out / "disk_preflight.json")["DISK_PREFLIGHT_FOR_HOLDOUT"] == "PASS",
        "BLOCKED_INSUFFICIENT_DISK",
    )
    membership = h.identity(out / "balanced_holdout_membership_v1.json")
    seal = h.identity(out / "seal_membership_receipt.json")
    query_folder = external_path(STORAGE / "sentinel_cache/queries")
    query_folder.mkdir(parents=True, exist_ok=True)
    items, assets = [], {}
    started = corpus.now()
    for b in h.read(membership["path"])["blocks"]:
        features, query = corpus.search_items(b["geographic_bounds"])
        item, choices, order = corpus.choose_item(features)
        query_path = query_folder / (h.digest(b["qualified_id"]) + ".json")
        h.write(query_path, query)
        remotes = {}
        for band, asset in choices.items():
            remote = corpus.remote_identity(asset["href"])
            h.require(
                remote.get("content_length") and (remote.get("ETag") or remote.get("version_id")),
                "BLOCKED_SENTINEL_ACQUISITION: identity",
            )
            remotes[band] = remote
            assets[remote["url"]] = remote
        items.append(
            {
                "qualified_id": b["qualified_id"],
                "source_group": b["source_group"],
                "item_id": item["id"],
                "datetime": item["properties"]["datetime"],
                "cloud": item["properties"]["eo:cloud_cover"],
                "bands": list(corpus.BANDS),
                "assets": choices,
                "remotes": remotes,
                "query": h.identity(query_path),
                "selection_rank": 0,
                "sorted_item_ids": order,
            }
        )
    emit(
        out,
        "sentinel_selection_seal.json",
        {
            "membership": membership,
            "membership_seal": seal,
            "started_utc": started,
            "items": items,
            "assets": list(assets.values()),
            "selection_contract": h.read(h.I12 / "holdout_contract_v1.json")["Sentinel"],
        },
    )
    # Actual HEAD lengths replace the conservative budget before the first GET.
    parts = dict(h.read(out / "disk_preflight.json")["components_bytes"])
    parts.pop("Sentinel_assets_upper_bound")
    parts["Sentinel_actual_unique_asset_bytes"] = sum(
        int(r["content_length"]) for r in assets.values()
    )
    disk = h.disk_preflight(parts, shutil.disk_usage(STORAGE).free)
    emit(out, "sentinel_disk_preflight.json", {**disk, "volume": "D:"})
    h.require(disk["DISK_PREFLIGHT_FOR_HOLDOUT"] == "PASS", "BLOCKED_INSUFFICIENT_DISK")
    materialize_selected_sentinel(out)


def materialize_selected_sentinel(out):
    """Continue only the sealed choices; every complete asset gets its own receipt."""
    prior(out, "disk_preflight")
    selected = h.read(out / "sentinel_selection_seal.json")
    h.cleanup.verify_records(selected)
    h.require(
        h.read(out / "sentinel_disk_preflight.json")["DISK_PREFLIGHT_FOR_HOLDOUT"] == "PASS",
        "BLOCKED_INSUFFICIENT_DISK",
    )
    membership = h.identity(out / "balanced_holdout_membership_v1.json")
    h.require(
        same_sealed_bytes(selected["membership"], membership["path"]), "sealed membership changed"
    )
    items = selected["items"]
    assets = {r["url"]: r for r in selected["assets"]}
    interrupted = out / "technical_interruption_receipt.json"
    promoted = {}
    if interrupted.exists():
        evidence = h.read(interrupted)
        h.cleanup.verify_records(evidence)
        h.require(
            same_sealed_bytes(evidence["membership"], membership["path"]),
            "interruption membership changed",
        )
        promoted = {r["path"]: r for r in evidence["completed_promoted_files"]}
    receipts = external_path(STORAGE / "sentinel_cache/download_receipts")
    receipts.mkdir(parents=True, exist_ok=True)

    def one_asset(url, remote):
        token = h.digest([url, remote.get("ETag"), remote.get("version_id")])
        progress = receipts / (token + ".json")
        if progress.exists():
            cached = h.read(progress)
            h.cleanup.verify_records(cached)
            h.require(
                all(
                    cached["source"].get(k) == remote.get(k)
                    for k in ("url", "ETag", "version_id", "content_length")
                ),
                "cache sealed source changed",
            )
            return url, cached
        usages = [
            (i["item_id"], band)
            for i in items
            for band, asset in i["assets"].items()
            if asset["href"] == url
        ]
        reusable = [old_cached_asset(remote, item_id, band) for item_id, band in usages]
        if all(reusable):
            cached = reusable[0]
        else:
            dest = external_path(STORAGE / "sentinel_cache" / (token + ".tif"))

            def valid_raster(p):
                with rasterio.open(p) as ds:
                    h.require(ds.count >= 1 and ds.crs is not None, "invalid Sentinel raster")

            if dest.exists():
                # Only atomic promotions from the explicitly recorded prior execution
                # can be adopted without redownload; arbitrary local files are refused.
                identity = h.identity(dest)
                h.require(promoted.get(str(dest.resolve())) == identity, "unreceipted cache file")
                h.require(identity["bytes"] == int(remote["content_length"]), "cache bytes")
                fresh = corpus.remote_identity(url)
                h.require(
                    all(
                        fresh.get(k) == remote.get(k)
                        for k in ("ETag", "version_id", "content_length")
                    ),
                    "remote changed after selection",
                )
                valid_raster(dest)
                cached = {
                    "file": identity,
                    "source": remote,
                    "adopted_atomic_promotion": h.identity(interrupted),
                    "authenticated_utc": corpus.now(),
                }
            else:
                # Preserve partial bytes and their evidence. Restart into a new path;
                # a partial is never reused as a complete asset.
                retry = 0
                while dest.exists() or dest.with_suffix(dest.suffix + ".part").exists():
                    retry += 1
                    dest = external_path(
                        STORAGE / "sentinel_cache" / f"{token}.retry{retry:02d}.tif"
                    )
                for transport_attempt in range(3):
                    try:
                        cached = download_complete(remote, dest, valid_raster)
                        break
                    except OSError as exc:
                        partial = dest.with_suffix(dest.suffix + ".part")
                        failure = receipts / (h.digest([token, corpus.now()]) + ".failure.json")
                        h.write(
                            failure,
                            {
                                "source": remote,
                                "error": str(exc),
                                "partial": h.identity(partial) if partial.exists() else None,
                                "partial_is_valid_cache": False,
                                "transport_attempt": transport_attempt + 1,
                            },
                        )
                        if transport_attempt == 2:
                            raise
                        while dest.exists() or dest.with_suffix(dest.suffix + ".part").exists():
                            retry += 1
                            dest = external_path(
                                STORAGE / "sentinel_cache" / f"{token}.retry{retry:02d}.tif"
                            )
                        time.sleep(2**transport_attempt)
        h.write(progress, cached)
        return url, cached

    cache = {}
    with ThreadPoolExecutor(max_workers=4) as workers:
        pending = [workers.submit(one_asset, url, remote) for url, remote in assets.items()]
        for future in as_completed(pending):
            url, cached = future.result()
            cache[url] = cached
            print(f"Sentinel complete assets: {len(cache)}/{len(assets)}", flush=True)
    cache = {url: cache[url] for url in assets}
    emit(
        out,
        "balanced_holdout_sentinel_item_manifest_v1.json",
        {
            "membership": membership,
            "selection_seal": h.identity(out / "sentinel_selection_seal.json"),
            "items": items,
            "cache": cache,
            "new_download_count": sum(not r.get("reused_I09", False) for r in cache.values()),
        },
    )
    receipt(
        out,
        "sentinel",
        [
            "sentinel_selection_seal.json",
            "sentinel_disk_preflight.json",
            "balanced_holdout_sentinel_item_manifest_v1.json",
        ],
    )


def mechanical_proxy(
    raw, mask, spectral, transform, crs, *, nodata=-32768, scales=(1.0,), offsets=(0.0,)
):
    arrays, validation = h.mechanical_arrays(
        raw, mask, spectral, transform, crs, nodata=nodata, scales=scales, offsets=offsets
    )
    inputs = arrays["inputs"]
    result = dict(zip(ARRAY_NAMES[:7], inputs, strict=True))
    result.update(
        {
            "T_native": arrays["target_native_m"],
            "R_target_m": arrays["residual_m"],
            "proxy_valid": arrays["proxy_valid"],
        }
    )
    # Mechanical identity only; no holdout distribution or performance statistics.
    return result, validation


def phase_build_proxy(out):
    prior(out, "sentinel")
    membership = h.identity(out / "balanced_holdout_membership_v1.json")
    selected = h.read(membership["path"])["blocks"]
    sentinel = h.read(out / "balanced_holdout_sentinel_item_manifest_v1.json")
    h.cleanup.verify_records(sentinel)
    records = []
    for b in selected:
        short = SHORT[b["source_group"]]
        contract = h.read(out / f"source_group_contract_{short}.json")
        anchor = contract["lattice_anchor"]
        desc = h.read(out / f"source_group_geometry_{short}.json")
        left, top = desc["anchor_pixel_bounds"][:2]
        c, r, c1, r1 = b["pixel_bounds"]
        transform = Affine(*anchor["affine"]) * Affine.translation(c, r)
        item = next(i for i in sentinel["items"] if i["qualified_id"] == b["qualified_id"])
        spectral = []
        for band in corpus.BANDS:
            path = sentinel["cache"][item["remotes"][band]["url"]]["file"]["path"]
            with (
                rasterio.open(path) as src,
                WarpedVRT(
                    src,
                    crs=anchor["CRS"],
                    transform=transform,
                    width=c1 - c,
                    height=r1 - r,
                    dtype="float32",
                    src_nodata=src.nodata,
                    nodata=np.nan,
                    resampling=Resampling.bilinear,
                ) as vrt,
            ):
                raw_band = vrt.read(1, masked=True).filled(np.nan).astype(np.float32)
            spectral.append(np.where(np.isfinite(raw_band), raw_band, 0).astype(np.float32))
        with rasterio.open(contract["mosaic_VRT_identity"]["path"]) as ds:
            window = Window(c - left, r - top, c1 - c, r1 - r)
            arrays, validation = mechanical_proxy(
                ds.read(1, window=window),
                ds.read_masks(1, window=window) > 0,
                spectral,
                transform,
                anchor["CRS"],
                nodata=ds.nodata,
                scales=ds.scales,
                offsets=ds.offsets,
            )
        folder = external_path(STORAGE / "holdout_shards" / h.digest(b["qualified_id"]))
        folder.mkdir(parents=True, exist_ok=False)
        files = {
            name: corpus.save_array(folder / f"{name}.npy", array) for name, array in arrays.items()
        }
        grid_path = folder / "grid.json"
        h.write(
            grid_path,
            {
                "source_group": b["source_group"],
                "qualified_id": b["qualified_id"],
                "source_group_contract_sha256": b["source_group_contract_sha256"],
                "membership_sha256": membership["sha256"],
                "FATHOM_SCALE_FACTOR": 0.01,
                "FATHOM_SCALE_APPLICATION_COUNT": 1,
                "FATHOM_VALUE_DOMAIN": "METERS",
                "channel_order": h.CHANNELS,
                "CRS": anchor["CRS"],
                "transform": list(transform)[:6],
                "shape": [r1 - r, c1 - c],
                "Sentinel_item_id": item["item_id"],
                "Sentinel_assets": {
                    k: sentinel["cache"][v["url"]]["file"] for k, v in item["remotes"].items()
                },
                "Sentinel_scale_once": 0.0001,
                "Sentinel_warp": (
                    "GDAL WarpedVRT bilinear AUTO overviews; invalid raw filled0 before reflectance"
                ),
            },
        )
        records.append(
            {
                "source_group": b["source_group"],
                "qualified_id": b["qualified_id"],
                "folder": str(folder),
                "grid": h.identity(grid_path),
                "files": files,
                "mechanical_validation": validation,
            }
        )
    h.require(len(records) == 20, "twenty proxy blocks required")
    emit(
        out,
        "proxy_build_manifest.json",
        {
            "blocks": records,
            "membership": membership,
            "TARGET_SEMANTICS": "METERS_BY_CONSTRUCTION",
            "target_statistics_exported": False,
        },
    )
    receipt(out, "build_proxy", ["proxy_build_manifest.json"])


def phase_build_shards(out):
    prior(out, "build_proxy")
    proxy = h.read(out / "proxy_build_manifest.json")
    h.cleanup.verify_records(proxy)
    records = []
    for b in proxy["blocks"]:
        h.require(set(b["files"]) == set(ARRAY_NAMES), "shard channels")
        path = external_path(Path(b["folder"]) / "shard.json")
        h.write(
            path,
            {
                "source_group": b["source_group"],
                "qualified_id": b["qualified_id"],
                "grid": b["grid"],
                "files": b["files"],
            },
        )
        records.append(
            {
                "source_group": b["source_group"],
                "qualified_id": b["qualified_id"],
                "shard": h.identity(path),
                "grid": b["grid"],
                "files": b["files"],
            }
        )
    h.require(len(records) == 20, "twenty shards required")
    emit(
        out,
        "balanced_holdout_shard_manifest_v1.json",
        {"shards": records, "membership": proxy["membership"]},
    )
    receipt(out, "build_shards", ["balanced_holdout_shard_manifest_v1.json"])


def phase_patch_index(out):
    prior(out, "build_shards")
    blocks = h.read(out / "balanced_holdout_membership_v1.json")["blocks"]
    shards = h.read(out / "balanced_holdout_shard_manifest_v1.json")["shards"]
    rows = []
    for group, short in SHORT.items():
        contract = h.read(out / f"source_group_contract_{short}.json")
        patches = h.patch_index(
            [b for b in blocks if b["source_group"] == group],
            {"transform": contract["lattice_anchor"]["affine"]},
        )
        for p in patches:
            shard = next(s for s in shards if s["qualified_id"] == p["block"])
            rows.append({**p, "source_group": group, "shard": shard["shard"]})
    h.require(len({(r["source_group"], r["id"]) for r in rows}) == len(rows), "duplicate patch")
    emit(
        out,
        "balanced_holdout_patch_index_v1.json",
        {
            "patches": rows,
            "support": 160,
            "core": 128,
            "halo": 16,
            "stride": 128,
            "shards": h.identity(out / "balanced_holdout_shard_manifest_v1.json"),
        },
    )
    receipt(out, "patch_index", ["balanced_holdout_patch_index_v1.json"])


def phase_lock(out):
    prior(out, "patch_index")
    names = [
        "balanced_holdout_membership_v1.json",
        "balanced_holdout_sentinel_item_manifest_v1.json",
        "balanced_holdout_shard_manifest_v1.json",
        "balanced_holdout_patch_index_v1.json",
    ]
    names += [
        f"{prefix}_{short}.json"
        for prefix in ("source_group_contract", "candidate_universe")
        for short in SHORT.values()
    ]
    for name in names:
        h.cleanup.verify_records(h.read(out / name))
    baseline = h.read(out / "baseline_authentication.json")
    emit(
        out,
        "balanced_proxy_holdout_manifest_v1.json",
        {
            "files": [h.identity(out / n) for n in names],
            "multi_source_contract_sha256": MULTI_SHA,
            "normalization": baseline["normalization"],
            "TARGET_SCALE_M": h.SCALE,
            "Fathom_scale_contract_sha256": d.FATHOM_SCALE_SHA,
            "HOLDOUT_BLOCK_COUNT": 20,
            "AMAPA_BLOCK_COUNT": 10,
            "RS_BLOCK_COUNT": 10,
        },
    )
    emit(
        out,
        "holdout_lock.json",
        {
            "status": "LOCKED_UNTIL_M2_DEV_SELECTION",
            "evaluation_unlocked": False,
            "HOLDOUT_BLOCK_COUNT": 20,
            "AMAPA_BLOCK_COUNT": 10,
            "RS_BLOCK_COUNT": 10,
            "M1_NEW_HOLDOUT_FORWARDS": 0,
            "M2_NEW_HOLDOUT_FORWARDS": 0,
            "OLD_EVAL_V2_NEW_FORWARDS": 0,
            "TRAINING_EXECUTED": False,
            "OPTIMIZER_STEPS": 0,
            "membership": h.identity(out / "balanced_holdout_membership_v1.json"),
            "holdout_manifest": h.identity(out / "balanced_proxy_holdout_manifest_v1.json"),
            "multi_source_contract_sha256": MULTI_SHA,
        },
    )
    receipt(out, "lock", ["balanced_proxy_holdout_manifest_v1.json", "holdout_lock.json"])


def finalize(out, status):
    acquisition = h.read(out / "fathom_acquisition_manifest_v1.json")
    attempts, capacity = acquisition["attempts"], acquisition["eligible_capacity"]
    built = status == "PASS"
    h.require(not built or (out / "lock_receipt.json").is_file(), "PASS requires real lock receipt")
    decision = {
        "I13C_STATUS": status,
        "BASELINE_HEAD": EXPECTED_HEAD,
        "MULTI_SOURCE_HOLDOUT_CONTRACT_SHA256": MULTI_SHA,
        "MULTI_SOURCE_POLICY": d.POLICY,
        "ELIGIBLE_COMPLETE_BLOCKS_AMAPA": capacity[d.GROUPS[0]],
        "ELIGIBLE_COMPLETE_BLOCKS_RS": capacity[d.GROUPS[1]],
        "BALANCED_CAPACITY_PASS": all(v >= 10 for v in capacity.values()),
        "HOLDOUT_BLOCK_COUNT": 20 if built else 0,
        "HOLDOUT_AMAPA_BLOCKS": 10 if built else 0,
        "HOLDOUT_RS_BLOCKS": 10 if built else 0,
        "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "REFERENCE_VALUES_USED_FOR_SELECTION": False,
        "REFERENCE_VALUES_BLINDED": True,
        "REFERENCE_TRUTH_LOCK_STATUS": q.TRUTH_LOCK,
        "HOLDOUT_LOCK_STATUS": "LOCKED_UNTIL_M2_DEV_SELECTION" if built else "NOT_BUILT",
        "M1_NEW_HOLDOUT_FORWARDS": 0,
        "M2_NEW_HOLDOUT_FORWARDS": 0,
        "OLD_EVAL_V2_NEW_FORWARDS": 0,
        "TRAINING_EXECUTED": False,
        "M2_TRAINING_EXECUTED": False,
        "OPTIMIZER_STEPS": 0,
        "FATHOM_SCALE_POLICY": "USER_CONFIRMED_DIVIDE_BY_100",
        "FATHOM_SCALE_APPLICATION_COUNT": 1,
        "FATHOM_SCALE_COUNT_SCOPE": (
            "contract; actual source materialization only if proxy phase reached"
        ),
        "TARGET_SEMANTICS": "METERS_BY_CONSTRUCTION" if built else "NOT_MATERIALIZED",
        "TARGET_RECONSTRUCTION_MAX_ABS_ERROR_M": None,
        "SHARD_COUNT": 0,
        "PATCH_COUNT": 0,
        "SENTINEL_DOWNLOAD_COUNT": 0,
        "SENTINEL_UNIQUE_ITEM_COUNT": 0,
        "SENTINEL_UNIQUE_ASSET_COUNT": 0,
        "SOURCE_HETEROGENEITY_DIAGNOSTIC": "REQUIRED_AT_ONE_SHOT",
        "FREE_D_BYTES": shutil.disk_usage(DATA).free,
        "ESTIMATED_NEW_BYTES": None,
        "REQUIRED_FREE_BYTES": None,
        "DISK_PREFLIGHT_STATUS": "NOT_REACHED_SOURCE_CAPACITY_BLOCKED",
        "NEXT_STAGE": "S02_I14_FIRST_M2_WEIGHTED_LOSS_TRAINING"
        if built
        else "S02_I13C_AUTHENTICATED_FATHOM_SUPPLY_REQUIRED",
        "CLAIM_SCOPE": "BALANCED_MULTISOURCE_PROXY_HOLDOUT_BUILT_AND_LOCKED"
        if built
        else "SOURCE_ACQUISITION_AUDIT_ONLY",
    }
    for group, label in zip(d.GROUPS, ("AMAPA", "RS"), strict=True):
        rows = [a for a in attempts if a["source_group"] == group]
        decision[f"{label}_CANDIDATE_ATTEMPTS"] = rows
        decision[f"{label}_ACCEPTED_NEW_TILES"] = [
            r["actual_path"]
            for r in rows
            if r["status"] in {"AVAILABLE_LOCAL", "ACQUIRED_AND_AUTHENTICATED"}
        ]
        decision[f"{label}_SOURCE_GROUP_MEMBER_COUNT"] = len(acquisition["accepted_members"][group])
        decision[f"NEXT_CANONICAL_CANDIDATE_{label}"] = next(
            (r for r in rows if r["status"] == "NOT_AVAILABLE"), None
        )
    south = next(
        a for a in attempts if a["source_group"] == "FATHOM_RS" and a["direction"] == "SOUTH"
    )
    decision.update(
        {
            "RS_SOUTH_STATUS": south["status"],
            "RS_SOUTH_RECALCULATED_EDGE": south["edge_recalculation"],
            "RS_SOUTH_REJECTION_REASON": south["reject_reason"],
        }
    )
    if (out / "disk_preflight.json").exists():
        disk = h.read(
            out
            / (
                "sentinel_disk_preflight.json"
                if (out / "sentinel_disk_preflight.json").exists()
                else "disk_preflight.json"
            )
        )
        decision.update(
            {
                "FREE_D_BYTES": disk["free_bytes"],
                "ESTIMATED_NEW_BYTES": disk["estimated_new_bytes"],
                "REQUIRED_FREE_BYTES": disk["required_free_bytes"],
                "DISK_PREFLIGHT_STATUS": disk["DISK_PREFLIGHT_FOR_HOLDOUT"],
            }
        )
    for name, field in (
        ("source_group_contract_amapa.json", "SOURCE_GROUP_AMAPA_CONTRACT_SHA256"),
        ("source_group_contract_rs.json", "SOURCE_GROUP_RS_CONTRACT_SHA256"),
        ("candidate_universe_amapa.json", "CANDIDATE_UNIVERSE_AMAPA_SHA256"),
        ("candidate_universe_rs.json", "CANDIDATE_UNIVERSE_RS_SHA256"),
        ("balanced_holdout_membership_v1.json", "BALANCED_HOLDOUT_MEMBERSHIP_SHA256"),
        (
            "balanced_holdout_sentinel_item_manifest_v1.json",
            "BALANCED_HOLDOUT_SENTINEL_MANIFEST_SHA256",
        ),
        ("balanced_holdout_shard_manifest_v1.json", "BALANCED_HOLDOUT_SHARD_MANIFEST_SHA256"),
        ("balanced_holdout_patch_index_v1.json", "BALANCED_HOLDOUT_PATCH_INDEX_SHA256"),
        ("balanced_proxy_holdout_manifest_v1.json", "BALANCED_PROXY_HOLDOUT_MANIFEST_SHA256"),
    ):
        decision[field] = h.sha(out / name) if (out / name).exists() else None
    if (out / "balanced_holdout_membership_v1.json").exists():
        blocks = h.read(out / "balanced_holdout_membership_v1.json")["blocks"]
        decision.update(
            {
                "HOLDOUT_BLOCK_COUNT": len(blocks),
                "HOLDOUT_AMAPA_BLOCKS": sum(b["source_group"] == d.GROUPS[0] for b in blocks),
                "HOLDOUT_RS_BLOCKS": sum(b["source_group"] == d.GROUPS[1] for b in blocks),
                "HOLDOUT_LOCK_STATUS": "LOCKED_UNTIL_M2_DEV_SELECTION"
                if built
                else "MEMBERSHIP_SEALED_BUILD_INCOMPLETE",
            }
        )
    if (out / "balanced_holdout_sentinel_item_manifest_v1.json").exists():
        sentinel = h.read(out / "balanced_holdout_sentinel_item_manifest_v1.json")
        decision.update(
            {
                "SENTINEL_DOWNLOAD_COUNT": sentinel["new_download_count"],
                "SENTINEL_UNIQUE_ITEM_COUNT": len({i["item_id"] for i in sentinel["items"]}),
                "SENTINEL_UNIQUE_ASSET_COUNT": len(sentinel["cache"]),
            }
        )
    if built:
        decision["SHARD_COUNT"] = len(
            h.read(out / "balanced_holdout_shard_manifest_v1.json")["shards"]
        )
        decision["PATCH_COUNT"] = len(
            h.read(out / "balanced_holdout_patch_index_v1.json")["patches"]
        )
        decision["TARGET_RECONSTRUCTION_MAX_ABS_ERROR_M"] = max(
            b["mechanical_validation"]["identity_max_abs_m"]
            for b in h.read(out / "proxy_build_manifest.json")["blocks"]
        )
    emit(out, "decision.json", decision)
    emit(
        out,
        "validation.json",
        {
            "execution_status": status,
            "integration_real_complete": built,
            "real_membership_built": built,
            "reference_elevation_band_reads": 0,
            "model_forwards": 0,
            "training": False,
            "optimizer_steps": 0,
            "target_statistics_exported": False,
            "phases": {
                p: "RECEIPT_PRESENT" if (out / f"{p}_receipt.json").exists() else "NOT_REACHED"
                for p in PHASES
            },
            "code_validation_receipt": str(out / "code_validation.json"),
        },
    )
    emit(
        out,
        "manifest_after.json",
        {
            "files": [h.identity(p) for p in sorted(out.glob("*.json"))],
            "script": h.identity(__file__),
            "status": status,
            "HEAD": EXPECTED_HEAD,
        },
    )
    return decision


def phase_verify(out):
    """Read-only even for a blocked/partial run: no new files or receipt rewrites."""
    check_head()
    h.cleanup.verify_records(h.read(out / "manifest_after.json"))
    for p in sorted(out.glob("*.json")):
        h.cleanup.verify_records(h.read(p))
    d.authenticate_references()
    decision = h.read(out / "decision.json")
    h.require(
        decision["M1_NEW_HOLDOUT_FORWARDS"] == decision["M2_NEW_HOLDOUT_FORWARDS"] == 0, "forwards"
    )
    if decision["I13C_STATUS"] == "PASS":
        h.require(
            h.read(out / "holdout_lock.json")["status"] == "LOCKED_UNTIL_M2_DEV_SELECTION", "lock"
        )
        prior(out, "lock")
    return {
        "verification": "PASS",
        "I13C_STATUS": decision["I13C_STATUS"],
        "reference_values_blinded": True,
        "model_forwards": 0,
        "mutation_performed": False,
        "real_integration_complete": decision["I13C_STATUS"] == "PASS",
    }


def run(out=OUTPUT, origins=None):
    phase_authenticate(out)
    phase_discover_local(out)
    enough = phase_acquire_sources(out, origins)
    if not enough:
        attempts = h.read(out / "fathom_acquisition_manifest_v1.json")["attempts"]
        status = (
            "BLOCKED_INSUFFICIENT_DISK"
            if any("INSUFFICIENT_DISK" in r.get("reason", "") for r in attempts)
            else (
                BLOCK_ACQUISITION
                if any(r["status"] == "NOT_AVAILABLE" for r in attempts)
                else BLOCK_CAPACITY
            )
        )
    else:
        status = "PASS"
        try:
            phase_build_source_groups(out)
            phase_candidate_universes(out)
            phase_seal_membership(out)
            phase_disk_preflight(out)
            phase_sentinel(out)
            phase_build_proxy(out)
            phase_build_shards(out)
            phase_patch_index(out)
            phase_lock(out)
        except (ValueError, OSError) as exc:
            status = (
                "BLOCKED_INSUFFICIENT_DISK"
                if "INSUFFICIENT_DISK" in str(exc)
                else (
                    "BLOCKED_SENTINEL_ACQUISITION"
                    if not (out / "sentinel_receipt.json").exists()
                    and (out / "seal_membership_receipt.json").exists()
                    else "BLOCKED_PROXY_BUILD_TECHNICAL_FAILURE"
                )
            )
            emit(
                out,
                "failure_receipt.json",
                {
                    "status": status,
                    "error_type": type(exc).__name__,
                    "reason": str(exc),
                    "membership_reselection": False,
                    "utc": corpus.now(),
                },
            )
    result = finalize(out, status)
    emit(out, "verify_receipt.json", phase_verify(out))
    print(f"I13C_STATUS={result['I13C_STATUS']}")
    return result


def resume_sealed(out):
    """No acquisition, enumeration, selection, or Sentinel requery on continuation."""
    check_head()
    h.require(not (out / "manifest_after.json").exists(), "finalized run is verify-only")
    prior(out, "disk_preflight")
    d.authenticate_references()
    evidence = h.read(out / "technical_interruption_receipt.json")
    h.cleanup.verify_records(evidence)
    for key, name in (
        ("membership", "balanced_holdout_membership_v1.json"),
        ("sentinel_selection", "sentinel_selection_seal.json"),
        ("sentinel_disk_preflight", "sentinel_disk_preflight.json"),
    ):
        h.require(same_sealed_bytes(evidence[key], out / name), "interrupted seal changed")
    emit(
        out,
        "technical_continuation_receipt.json",
        {
            "utc": corpus.now(),
            "interruption": h.identity(out / "technical_interruption_receipt.json"),
            "continuation_script": h.identity(__file__),
            "membership_reselection": False,
            "Sentinel_requery_or_reselection": False,
            "parallel_complete_download_workers": 4,
            "partial_is_valid_cache": False,
        },
    )
    status = "PASS"
    try:
        for phase, action in (
            ("sentinel", materialize_selected_sentinel),
            ("build_proxy", phase_build_proxy),
            ("build_shards", phase_build_shards),
            ("patch_index", phase_patch_index),
            ("lock", phase_lock),
        ):
            if (out / f"{phase}_receipt.json").exists():
                prior(out, phase)
            else:
                action(out)
    except (ValueError, OSError) as exc:
        status = (
            "BLOCKED_INSUFFICIENT_DISK"
            if "INSUFFICIENT_DISK" in str(exc)
            else (
                "BLOCKED_SENTINEL_ACQUISITION"
                if not (out / "sentinel_receipt.json").exists()
                else "BLOCKED_PROXY_BUILD_TECHNICAL_FAILURE"
            )
        )
        emit(
            out,
            "failure_receipt.json",
            {"status": status, "reason": str(exc), "membership_reselection": False},
        )
    result = finalize(out, status)
    emit(out, "verify_receipt.json", phase_verify(out))
    print(f"I13C_STATUS={result['I13C_STATUS']}", flush=True)
    return result


def copy_sealed_attempt(source, out, snapshot):
    """New technical evidence directory; copy seals byte-for-byte, never select."""
    check_head()
    h.require(not out.exists(), "exclusive continuation directory")
    h.require(
        h.read(source / "decision.json")["I13C_STATUS"] == "BLOCKED_SENTINEL_ACQUISITION",
        "only an interrupted Sentinel acquisition can continue here",
    )
    prior(source, "disk_preflight")
    old_script = h.read(source / "manifest_after.json")["script"]
    snapshot_identity = h.identity(snapshot)
    h.require(
        old_script["path"] == str(Path(__file__).resolve())
        and all(old_script[k] == snapshot_identity[k] for k in ("sha256", "bytes")),
        "prior execution snapshot mismatch",
    )

    def recorded(value):
        if isinstance(value, dict):
            if value.get("path") == str(Path(__file__).resolve()) and "sha256" in value:
                h.require(value == old_script, "unrecognized historical script identity")
                return h.identity(snapshot)
            return {k: recorded(v) for k, v in value.items()}
        if isinstance(value, list):
            return [recorded(v) for v in value]
        return value

    checked = {}
    for path in source.glob("*.json"):
        h.cleanup.verify_records(recorded(h.read(path)), checked=checked)
    excluded = {
        "decision.json",
        "validation.json",
        "manifest_after.json",
        "verify_receipt.json",
        "failure_receipt.json",
        "technical_continuation_receipt.json",
        "code_validation.json",
        "final_validation_receipt.json",
    }
    out.mkdir(parents=True)
    copies = []
    for path in sorted(source.glob("*.json")):
        if path.name in excluded:
            continue
        target = out / path.name
        with target.open("xb") as stream:
            stream.write(path.read_bytes())
        h.require(same_sealed_bytes(h.identity(path), target), "continuation copy changed")
        copies.append({"source": h.identity(path), "copy": h.identity(target)})
    emit(
        out,
        "technical_prior_attempt.json",
        {
            "utc": corpus.now(),
            "prior_manifest": h.identity(source / "manifest_after.json"),
            "prior_executed_script_snapshot": h.identity(snapshot),
            "copies": copies,
            "membership_reselection": False,
            "Sentinel_requery_or_reselection": False,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--resume", action="store_true", help="continue an interrupted sealed run")
    parser.add_argument("--continue-from", help="copy byte-identical seals from a blocked attempt")
    parser.add_argument("--prior-script-snapshot", type=Path)
    parser.add_argument("--attempt", help="new exclusive evidence subdirectory, e.g. run02")
    parser.add_argument(
        "--fathom-origins",
        type=Path,
        help="JSON origin list with real HTTPS URLs and candidate IDs",
    )
    args = parser.parse_args()
    h.require(
        not args.attempt or (args.attempt.startswith("run") and args.attempt[3:].isdigit()),
        "invalid attempt name",
    )
    out = OUTPUT / args.attempt if args.attempt else OUTPUT
    h.require(not (args.resume and args.verify), "choose resume or verify")
    h.require(
        not args.continue_from
        or (
            args.attempt
            and args.prior_script_snapshot
            and not args.verify
            and not args.resume
            and args.continue_from.startswith("run")
            and args.continue_from[3:].isdigit()
        ),
        "continuation requires new attempt and exact prior script snapshot",
    )
    if args.attempt and not args.verify and not args.resume and not args.continue_from:
        h.require(
            not any(OUTPUT.rglob("balanced_holdout_membership_v1.json")),
            "MEMBERSHIP_ALREADY_SEALED: technical continuation must preserve existing seals",
        )
    if args.verify:
        print(phase_verify(out))
    elif args.continue_from:
        copy_sealed_attempt(OUTPUT / args.continue_from, out, args.prior_script_snapshot)
        resume_sealed(out)
    elif args.resume:
        resume_sealed(out)
    else:
        run(out, h.read(args.fathom_origins) if args.fathom_origins else None)


if __name__ == "__main__":
    main()
