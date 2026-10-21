#!/usr/bin/env python3
"""I13A: local metadata/mask qualification, no truth comparison or model execution.

Exclusive-create audit products. Large data and VRTs stay on D:. The existing
I13 operators supply exclusions, macroblocks, deterministic membership and proxy
mechanics. A blocked source never triggers downloads or a partial holdout.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from pyproj import CRS
from shapely.geometry import box
from shapely.ops import unary_union

import build_sr_new_proxy_holdout as h
from fathom_values import (
    SCALE_CONTRACT,
    FathomValues,
    convert_fathom_raw_to_meters,
    metadata_scale_conflict,
)

ROOT = h.ROOT
EXPECTED_HEAD = "e4d62c3af80f28c022a7fe47c13ba5215ca9e46f"
DATA = Path("D:/teste_fathom_SR")
STORAGE = DATA / "S02-I13A"
OUTPUT = ROOT / "outputs/diagnostics/S02-I13A-source-acquisition"
GROUPS = {
    "FATHOM_AMAPA": DATA / "fathom_treinamento/fathom_amapa",
    "FATHOM_RS": DATA / "fathom_treinamento/fathom_rs",
    "REFERENCE_AMAPA": DATA / "referencias/amapa",
    "REFERENCE_RS": DATA / "referencias/rio_grande_do_sul",
}
RASTER_EXTENSIONS = {".tif", ".tiff", ".vrt", ".img", ".asc", ".dem", ".bil", ".nc"}
DOCUMENT_EXTENSIONS = {".xml", ".txt", ".pdf", ".prj", ".qmd", ".md", ".json"}
REFERENCE_POLICY = "FROM_REFERENCE_METADATA_OR_EXPLICIT_CONTRACT"
BLOCKED = "BLOCKED_MULTI_SOURCE_HOLDOUT_DESIGN_REQUIRED"
TRUTH_LOCK = "LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION"


def storage_path(path):
    path = Path(path).resolve()
    h.require(path.is_relative_to(STORAGE.resolve()), "new large artifacts must stay in D:/")
    return path


def json_number(value):
    if value is None or math.isfinite(value):
        return value
    return str(value)


def safe_tags(tags):
    # Existing histogram/altitude summaries are not emitted or used.
    return {
        k: v for k, v in tags.items() if not any(t in k.upper() for t in ("STATISTIC", "HISTOGRAM"))
    }


def documentary_inventory(root):
    rows = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and (p.suffix.lower() in DOCUMENT_EXTENSIONS or "README" in p.name.upper()):
            row = {**h.identity(p), "metadata_evidence": {}}
            if p.suffix.lower() == ".xml":
                tree = ET.parse(p)
                row["metadata_evidence"] = safe_tags(
                    {e.attrib.get("key", ""): e.text for e in tree.iter("MDI")}
                )
            row["quality_class_authentication"] = "NO_CLASS_CERTIFICATION_EXTRACTED"
            rows.append(row)
    return rows


def ground_spacing(crs, transform, width, height):
    """Geodesic pixel vectors at corners, edge midpoints and centre; not CRS units."""
    samples = [
        {
            "pixel": [c, r],
            "xy_m": h.corpus.i08.physical_spacing(crs, transform, c, r),
        }
        for c in (0, width / 2, width)
        for r in (0, height / 2, height)
    ]
    xy = np.array([r["xy_m"] for r in samples])
    return {
        "method": "WGS84 ellipsoid inverse geodesic; nine locations; approximate range",
        "samples": samples,
        "x_m_range": [float(xy[:, 0].min()), float(xy[:, 0].max())],
        "y_m_range": [float(xy[:, 1].min()), float(xy[:, 1].max())],
        "m_range": [float(xy.min()), float(xy.max())],
    }


def vertical_metadata(crs, tags, band_units):
    tags = {k.upper(): v for k, v in tags.items()}
    vertical = [c for c in crs.sub_crs_list if c.is_vertical] if crs else []
    if crs and crs.is_vertical:
        vertical.append(crs)
    datum = tags.get("VERTICAL_DATUM") or (vertical[0].datum.name if vertical else None)
    unit = tags.get("VERTICAL_UNITS") or tags.get("VERTICAL_UNIT")
    unit = unit or next((u for u in band_units if u), None)
    unit = unit or (vertical[0].axis_info[0].unit_name if vertical else None)
    return {
        "vertical_CRS_WKT": [c.to_wkt() for c in vertical],
        "vertical_datum": datum,
        "vertical_datum_status": "AUTHENTICATED_LOCAL_METADATA" if datum else "UNAUTHENTICATED",
        "vertical_unit": unit,
        "vertical_unit_status": "AUTHENTICATED_LOCAL_METADATA" if unit else "UNAUTHENTICATED",
        "geoid": tags.get("GEOID"),
        "height_type": tags.get("HEIGHT_TYPE", "UNAUTHENTICATED"),
    }


def raster_inventory(path, group, root):
    """Only metadata and validity mask; never read a reference's elevation band."""
    info = {**h.identity(path), "relative_path": str(path.relative_to(root)), "group": group}
    with rasterio.open(path) as ds:
        crs = CRS.from_user_input(ds.crs) if ds.crs else None
        t = ds.transform
        epsg = ds.crs.to_epsg() if ds.crs else None
        tags = safe_tags(ds.tags())
        bands = [safe_tags(ds.tags(i)) for i in range(1, ds.count + 1)]
        horizontal = next((c for c in crs.sub_crs_list if not c.is_vertical), crs) if crs else None
        units = [a.unit_name for a in horizontal.axis_info[:2]] if horizontal else []
        masks = {"valid_pixels_per_band": [], "total_pixels": ds.width * ds.height}
        for band in range(1, ds.count + 1):
            count = sum(
                int(np.count_nonzero(ds.read_masks(band, window=w)))
                for _, w in ds.block_windows(band)
            )
            masks["valid_pixels_per_band"].append(count)
        spacing = ground_spacing(ds.crs, t, ds.width, ds.height) if crs else None
        info.update(
            {
                "driver": ds.driver,
                "bands": ds.count,
                "width": ds.width,
                "height": ds.height,
                "shape": list(ds.shape),
                "dtype": list(ds.dtypes),
                "CRS": str(ds.crs) if ds.crs else None,
                "CRS_WKT": ds.crs.to_wkt() if ds.crs else None,
                "EPSG": epsg,
                "EPSG_RESOLUTION": "EXACT" if epsg is not None else "UNRESOLVED",
                "CRS_kind": "GEOGRAPHIC" if crs and crs.is_geographic else "PROJECTED",
                "horizontal_units": units,
                "horizontal_unit_factors_to_SI": [
                    a.unit_conversion_factor for a in horizontal.axis_info[:2]
                ]
                if horizontal
                else [],
                "transform": list(t)[:6],
                "transform_a": t.a,
                "transform_e": t.e,
                "pixel_size_x": abs(t.a),
                "pixel_size_y": abs(t.e),
                "pixel_vector_lengths_native": [math.hypot(t.a, t.d), math.hypot(t.b, t.e)],
                "square_native_pixels": math.isclose(abs(t.a), abs(t.e), rel_tol=1e-12),
                "rotation_skew": [t.b, t.d],
                "bounds": list(ds.bounds),
                "bounds_WGS84": list(h.transformed_polygon(ds.bounds, ds.crs, "EPSG:4326").bounds)
                if crs
                else None,
                "ground_spacing": spacing,
                "nodata": [json_number(v) for v in ds.nodatavals],
                "mask_flags": [[flag.name for flag in flags] for flags in ds.mask_flag_enums],
                "validity": masks,
                "validity_limitation": (
                    "GDAL masks only; unflagged sentinels/nonfinite reference values not inspected"
                ),
                "metadata_scale": list(ds.scales),
                "metadata_offset": list(ds.offsets),
                "unit_metadata": list(ds.units),
                "tags": tags,
                "band_tags": bands,
                "vertical": vertical_metadata(crs, tags, ds.units),
                "compression": ds.compression.name if ds.compression else None,
                "block_shapes": [list(s) for s in ds.block_shapes],
                "tiled": ds.profile.get("tiled", False),
                "overviews": [ds.overviews(i) for i in range(1, ds.count + 1)],
                "dependencies": [
                    h.identity(p) for p in ds.files if Path(p).resolve() != path.resolve()
                ],
            }
        )
    if group.startswith("FATHOM"):
        info.update(
            {
                "FATHOM_SCALE_POLICY": SCALE_CONTRACT["policy"],
                "FATHOM_SCALE_RULE_SOURCE": SCALE_CONTRACT["rule_source"],
                "FATHOM_SCALE_FACTOR": 0.01,
                "FATHOM_SCALE_APPLICATION_COUNT": "1_WHEN_MATERIALIZED; inventory remains RAW",
                "FATHOM_VALUE_DOMAIN": "RAW",
                "FATHOM_NUMERIC_SEMANTICS": "USER_CONFIRMED_RAW_DIVIDE_BY_100",
                "FATHOM_METADATA_SCALE_CONFLICT": metadata_scale_conflict(
                    info["metadata_scale"], info["metadata_offset"]
                ),
                "SOURCE_IDENTITY_CONTEXT": "USER_CONFIRMED_FATHOM",
                "SOURCE_PROVENANCE": "AUTHENTICATED"
                if tags.get("INSTITUTE") == "Fathom" and tags.get("LAYERID")
                else "USER_CONFIRMED_FATHOM",
                "supplier_product_identity": tags.get("LAYERID"),
                "acquisition_date": None,
            }
        )
    else:
        info.update(
            {
                "REFERENCE_RAW_TO_METERS_POLICY": REFERENCE_POLICY,
                "REFERENCE_VERTICAL_UNIT_STATUS": info["vertical"]["vertical_unit_status"],
                "USER_DECLARED_REFERENCE_CLASS": "PEC A, 1:25.000, ET-CQDG",
                "REFERENCE_QUALITY_PROVENANCE": "USER_DECLARED_ONLY",
                "REFERENCE_VALUES_BLINDED": True,
                "REFERENCE_NATIVE_RESOLUTION_CLASS": {
                    "native_xy": [info["pixel_size_x"], info["pixel_size_y"]],
                    "horizontal_units": units,
                    "ground_m": spacing["m_range"] if spacing else None,
                },
                "automatic_fathom_scale_applied": False,
                "elevation_band_read": False,
            }
        )
    return info


def discover(root):
    h.require(root.is_dir(), f"missing data folder: {root}")
    rasters, rejected = [], []
    for p in sorted(root.rglob("*")):
        if (
            not p.is_file()
            or p.suffix.lower() in DOCUMENT_EXTENSIONS
            or p.suffix.lower() in {".ovr", ".msk"}
        ):
            continue
        try:
            with rasterio.open(p):
                pass
            rasters.append(p)
        except rasterio.errors.RasterioError as exc:
            h.require(p.suffix.lower() not in RASTER_EXTENSIONS, f"unreadable raster {p}: {exc}")
            rejected.append({"path": str(p), "reason": "not recognized by GDAL"})
    return rasters, rejected


def grid_alignment(rows):
    """Reject any overlap (including unverified duplicates), phase shift or gap."""
    if not rows:
        return {"GRID_ALIGNMENT": "INCOMPATIBLE", "reason": "empty group"}
    base = rows[0]
    t0 = Affine(*base["transform"])
    offsets, polygons = [], []
    for row in rows:
        t = Affine(*row["transform"])
        if (
            not row["CRS"]
            or CRS.from_user_input(row["CRS_WKT"]) != CRS.from_user_input(base["CRS_WKT"])
            or any(row[k] != base[k] for k in ("dtype", "nodata", "bands"))
            or not np.allclose(
                [t.a, t.b, t.d, t.e], [t0.a, t0.b, t0.d, t0.e], rtol=1e-12, atol=1e-14
            )
            or t.a <= 0
            or t.e >= 0
            or t.b != 0
            or t.d != 0
        ):
            return {"GRID_ALIGNMENT": "INCOMPATIBLE", "reason": "CRS/grid/dtype/NoData mismatch"}
        offset = (~t0) * (t.c, t.f)
        if not np.allclose(offset, np.round(offset), atol=1e-7, rtol=0):
            return {"GRID_ALIGNMENT": "INCOMPATIBLE", "reason": "noninteger pixel phase"}
        offsets.append([int(round(x)) for x in offset])
        c, r = offsets[-1]
        polygons.append(box(c, r, c + row["width"], r + row["height"]))
    union = unary_union(polygons)
    overlap = sum(p.area for p in polygons) - union.area
    gaps = box(*union.bounds).area - union.area
    if overlap > 0 or gaps > 0:
        return {
            "GRID_ALIGNMENT": "INCOMPATIBLE",
            "reason": "overlap unverified or gaps in rectangular mosaic",
            "overlap_pixels": overlap,
            "gap_pixels": gaps,
        }
    return {
        "GRID_ALIGNMENT": "EXACT" if len(rows) == 1 else "COMPATIBLE_INTEGER_OFFSET",
        "offsets": offsets,
        "pixel_bounds": list(union.bounds),
        "overlap_pixels": 0,
        "gap_pixels": 0,
    }


def logical_source(rows, alignment, destination):
    """Native-grid VRT with no warp, scale or resampling. Identity pins all dependencies."""
    h.require(alignment["GRID_ALIGNMENT"] != "INCOMPATIBLE", "incompatible mosaic")
    if len(rows) == 1:
        return Path(rows[0]["path"]), rows[0]["sha256"]
    destination = storage_path(destination)
    left, top, right, bottom = map(int, alignment["pixel_bounds"])
    base = rows[0]
    transform = Affine(*base["transform"]) * Affine.translation(left, top)
    dtype = {"int32": "Int32", "int16": "Int16", "float32": "Float32"}[base["dtype"][0]]
    tree = ET.Element("VRTDataset", rasterXSize=str(right - left), rasterYSize=str(bottom - top))
    ET.SubElement(tree, "SRS").text = base["CRS_WKT"]
    ET.SubElement(tree, "GeoTransform").text = ",".join(map(str, transform.to_gdal()))
    band = ET.SubElement(tree, "VRTRasterBand", dataType=dtype, band="1")
    if base["nodata"][0] is not None:
        ET.SubElement(band, "NoDataValue").text = str(base["nodata"][0])
    for row, (c, r) in zip(rows, alignment["offsets"], strict=True):
        node = ET.SubElement(band, "ComplexSource")
        ET.SubElement(node, "SourceFilename", relativeToVRT="0").text = row["path"]
        ET.SubElement(node, "SourceBand").text = "1"
        attrs = {"xOff": "0", "yOff": "0", "xSize": str(row["width"]), "ySize": str(row["height"])}
        ET.SubElement(node, "SrcRect", **attrs)
        ET.SubElement(node, "DstRect", **{**attrs, "xOff": str(c - left), "yOff": str(r - top)})
        if base["nodata"][0] is not None:
            ET.SubElement(node, "NODATA").text = str(base["nodata"][0])
        ET.SubElement(node, "UseMaskBand").text = "true"
    with destination.open("xb") as stream:
        stream.write(ET.tostring(tree, encoding="utf-8", xml_declaration=True))
    identity = h.digest({"files": rows, "VRT": h.identity(destination), "resampling": False})
    return destination, identity


def qualify_group(group, rows, exclusions, storage):
    alignment = grid_alignment(rows)
    result = {
        "group": group,
        "files": rows,
        **alignment,
        "compatible": False,
        "eligible_complete_blocks": 0,
        "priority": 1,
        "numeric_semantics": "USER_CONFIRMED_RAW_DIVIDE_BY_100",
        "FATHOM_SCALE_POLICY": SCALE_CONTRACT["policy"],
        "FATHOM_SCALE_RULE_SOURCE": SCALE_CONTRACT["rule_source"],
        "FATHOM_SCALE_FACTOR": 0.01,
        "FATHOM_SCALE_APPLICATION_COUNT": 1,
        "FATHOM_SCALE_APPLICATION_SCOPE": (
            "required transform; no actual source materialization in inventory"
        ),
        "conversion_formula": SCALE_CONTRACT["formula"],
        "conversion_before_D3": True,
        "vertical_datum_status": [r["vertical"] for r in rows],
    }
    if alignment["GRID_ALIGNMENT"] == "INCOMPATIBLE":
        return result, []
    path, source_id = logical_source(rows, alignment, storage / "source_inventory" / f"{group}.vrt")
    with rasterio.open(path) as ds:
        geometry = h.corpus.i08.patch_geometry(ds, {})
        result.update(
            {
                "path": str(path),
                "sha256": source_id,
                "mosaic_identity": source_id,
                "CRS": str(ds.crs),
                "CRS_WKT": ds.crs.to_wkt(),
                "EPSG": ds.crs.to_epsg(),
                "transform": list(ds.transform)[:6],
                "shape": list(ds.shape),
                "dtype": list(ds.dtypes),
                "nodata": [json_number(v) for v in ds.nodatavals],
                "metadata_scale": [r["metadata_scale"] for r in rows],
                "metadata_offset": [r["metadata_offset"] for r in rows],
                "pixel_size_native": [abs(ds.transform.a), abs(ds.transform.e)],
                "projected_pixel_spacing_m": None if ds.crs.is_geographic else list(ds.res),
                "geometry": geometry,
                "ground_spacing_m": geometry["physical_pixel_spacing_m_range"],
            }
        )
    conflict = any(r["FATHOM_METADATA_SCALE_CONFLICT"] for r in rows)
    # I12 has no numeric percent cutoff. Authenticate the same nominal native
    # one-arcsec Fathom class via metadata, and document geodesic differences.
    same_class = all(
        "1ARCSEC" in (r["supplier_product_identity"] or "")
        and r["SOURCE_PROVENANCE"] == "AUTHENTICATED"
        for r in rows
    )
    one_arcsec_grid = all(
        r["EPSG"] == 4326
        and np.allclose(
            [r["pixel_size_x"], r["pixel_size_y"]], [1 / 3600, 1 / 3600], rtol=1e-9, atol=0
        )
        for r in rows
    )
    result["compatible"] = same_class and one_arcsec_grid and not conflict
    result["compatibility_reason"] = (
        "Same metadata-authenticated Fathom native 1ARCSEC class and raw/100 operation; "
        "native geographic grid retained; D3 origin/3x and bilinear B0 unchanged. "
        "Ground X/Y differ by latitude; no claim of equal isotropic support or new tolerance."
        if result["compatible"]
        else "BLOCKED: physical class/grid not authenticated or metadata scale conflict"
    )
    result["historical_ground_spacing_m"] = [28.245413052306876, 28.900735868228978]
    # Count geometry even if an independent compatibility gate fails, never select it.
    candidates = h.candidate_universe(result, exclusions)
    result["eligible_complete_blocks"] = sum(r["eligible"] for r in candidates)
    result["complete_blocks_before_exclusions"] = sum(r["complete"] for r in candidates)
    result["partial_edge_blocks_excluded"] = sum(not r["complete"] for r in candidates)
    result["source_exclusion_overlap"] = old_overlap(result, exclusions)
    result["spatial_independence"] = {
        "method": "densified boundary polygons transformed into native source CRS",
        "source_overlap": any(v["intersects"] for v in result["source_exclusion_overlap"].values()),
        "eligible_blocks_have_zero_exclusion_intersection": True,
    }
    return result, candidates


def old_overlap(source, exclusions):
    with rasterio.open(source["path"]) as ds:
        footprint = box(*ds.bounds)
    result = {}
    for group in sorted({r["group"] for r in exclusions["entries"]}):
        shapes = [
            h.transformed_polygon(r["bounds"], r["CRS"], source["CRS"])
            for r in exclusions["entries"]
            if r["group"] == group
        ]
        area = footprint.intersection(unary_union(shapes)).area
        result[group] = {"intersects": area > 0, "source_bounds_fraction": area / footprint.area}
    return result


def reference_overlap(sources, references):
    """Geometric footprints only; no raster value reads or altitude differences."""
    rows = []
    for source in sources:
        for ref in references:
            with rasterio.open(source["path"]) as ds:
                # Area fractions in local equal-area projection, independent of truth values.
                lon0 = sum(ref["bounds_WGS84"][::2]) / 2
                lat0 = sum(ref["bounds_WGS84"][1::2]) / 2
                equal_area = f"+proj=laea +lat_0={lat0} +lon_0={lon0} +datum=WGS84 +units=m"
                sp = h.transformed_polygon(ds.bounds, ds.crs, equal_area)
            rp = h.transformed_polygon(ref["bounds"], ref["CRS"], equal_area)
            area = sp.intersection(rp).area
            rows.append(
                {
                    "source_group": source["group"],
                    "reference_path": ref["path"],
                    "reference_sha256": ref["sha256"],
                    "transformable": True,
                    "intersects": area > 0,
                    "intersection_area_m2_approx": area,
                    "reference_bounds_coverage_fraction": area / rp.area,
                    "source_bounds_coverage_fraction": area / sp.area,
                    "pixel_grid_relation": "different CRS; no resampling performed",
                    "coverage_basis": "densified raster bounds, not valid-mask polygon",
                }
            )
    return {"geometry_only": True, "reference_values_read": False, "pairs": rows}


def reference_contract(rows):
    return {
        "schema": "S02-I13A-INDEPENDENT-REFERENCE-RESERVE-v1",
        "files": [{k: r[k] for k in ("path", "bytes", "sha256", "group")} for r in rows],
        "REFERENCE_VALUES_BLINDED": True,
        "REFERENCE_USED_FOR_M2_TRAINING": False,
        "REFERENCE_USED_FOR_M2_DEV_SELECTION": False,
        "REFERENCE_USED_FOR_PROXY_HOLDOUT_SELECTION": False,
        "REFERENCE_USED_FOR_LOSS_DESIGN": False,
        "REFERENCE_RAW_TO_METERS_POLICY": REFERENCE_POLICY,
        "objective": "INDEPENDENT_30_TO_10_ALTIMETRIC_VALIDATION",
        "future_stage": "S02_POST_M2_INDEPENDENT_REFERENCE_VALIDATION",
        "sequence": [
            "M2 trained",
            "DEV checkpoint sealed",
            "proxy holdout one-shot frozen",
            "truth comparison operator preregistered",
            "only then compare references",
        ],
        "INDEPENDENT_ELEVATION_REFERENCE_AVAILABLE": "POTENTIALLY_YES",
        "absolute_accuracy_claims_blocked_until": [
            "vertical unit",
            "vertical datum",
            "quality documentation",
        ],
        "references_resampled": False,
    }


def synthetic_scale_validation():
    raw = np.full((9, 9), 10000, np.int32)
    valid = np.ones_like(raw, bool)
    converted = convert_fathom_raw_to_meters(FathomValues(raw, valid))
    coarse, mask = h.corpus.i08.degrade3(converted.values, converted.valid)
    h.require((coarse == 100).all() and mask.all(), "BLOCKED_SCALE_ONCE")
    arrays, receipt = h.mechanical_arrays(
        raw,
        valid,
        [np.full(raw.shape, 1000, np.int32) for _ in range(4)],
        Affine(30, 0, 0, 0, -30, 300),
        "EPSG:3857",
    )
    h.require((arrays["target_native_m"] == 100).all(), "BLOCKED_SCALE_ONCE")
    h.require((arrays["inputs"][0] == 100).all(), "BLOCKED_SCALE_ONCE")
    h.require((arrays["residual_m"] == 0).all(), "BLOCKED_SCALE_ONCE")
    return {
        "synthetic_constant_raw": 10000,
        "T_native_m": 100,
        "D3_m": 100,
        "B0_m": 100,
        "R_target_m": 0,
        "PASS": True,
        **receipt,
    }


def authenticate_baseline():
    auth = h.cleanup.authenticate(
        h.cleanup.load_tombstones(), full=True, expected_head=EXPECTED_HEAD
    )
    prior = h.BASE / "run02"
    manifest = h.read(prior / "manifest_after.json")
    h.cleanup.verify_records(manifest["files"], h.cleanup.load_tombstones())
    # Historical code identities refer to the published I13 commit. Working
    # sources deliberately change in I13A; authenticate their Git blobs instead.
    for record in manifest["deliverables"]:
        relative = Path(record["path"]).relative_to(ROOT).as_posix()
        content = subprocess.check_output(["git", "show", f"{EXPECTED_HEAD}:{relative}"], cwd=ROOT)
        h.require(hashlib.sha256(content).hexdigest() == record["sha256"], "I13 published code SHA")
    auth["I13_published_deliverables_authenticated_from_git"] = True
    decision = h.read(prior / "decision.json")
    h.require(decision["I13_STATUS"] == h.BLOCKED_SOURCE, "I13 baseline status")
    auth["I13"] = h.identity(prior / "decision.json")
    auth["I13_STATUS"] = decision["I13_STATUS"]
    auth["M1_RESULT"] = decision["M1_RESULT"]
    return auth


def run(out=OUTPUT):
    h.require(
        out.resolve() == OUTPUT.resolve(), "small audit products must use prescribed repo path"
    )
    h.require(not out.exists(), "exclusive-create I13A output; preserve previous receipts")
    auth = authenticate_baseline()
    storage_path(STORAGE).mkdir(parents=True, exist_ok=True)
    for name in (
        "source_inventory",
        "reference_inventory",
        "sentinel_cache",
        "holdout_shards",
        "tmp",
    ):
        storage_path(STORAGE / name).mkdir(exist_ok=True)
    out.mkdir(parents=True)
    h.write(out / "baseline_authentication.json", auth)
    h.write(
        out / "manifest_before.json",
        {"HEAD": EXPECTED_HEAD, "utc": h.corpus.now(), "baseline": auth},
    )
    h.write(out / "fathom_scale_contract.json", SCALE_CONTRACT)
    scale_sha = h.sha(out / "fathom_scale_contract.json")
    exclusions = h.exclusion_registry()
    h.write(out / "old_footprint_exclusions.json", exclusions)
    inventory, documents, ignored = [], {}, {}
    for group, root in GROUPS.items():
        paths, ignored[group] = discover(root)
        documents[group] = documentary_inventory(root)
        for p in paths:
            inventory.append(raster_inventory(p, group, root))
            print(f"inventoried {group}: {p.name}", flush=True)
    h.write(
        out / "raster_inventory.json",
        {"files": inventory, "sidecars": documents, "ignored": ignored},
    )
    sources, universes = [], {}
    for group in ("FATHOM_AMAPA", "FATHOM_RS"):
        source, candidates = qualify_group(
            group, [r for r in inventory if r["group"] == group], exclusions, STORAGE
        )
        sources.append(source)
        universes[group] = candidates
    h.write(out / "source_qualification.json", {"sources": sources})
    h.write(out / "source_candidate_geometry.json", {"universes": universes, "values_used": False})
    references = [r for r in inventory if r["group"].startswith("REFERENCE")]
    h.write(
        out / "reference_qualification.json",
        {"files": references, "REFERENCE_VALUES_BLINDED": True},
    )
    overlap = reference_overlap([s for s in sources if "path" in s], references)
    h.write(out / "reference_fathom_geometry_overlap.json", overlap)
    contract = reference_contract(references)
    h.write(out / "independent_reference_holdout_contract_v1.json", contract)
    h.write(
        out / "reference_truth_lock.json",
        {
            "status": TRUTH_LOCK,
            "REFERENCE_VALUES_BLINDED": True,
            "evaluation_unlocked": False,
            "contract": h.identity(out / "independent_reference_holdout_contract_v1.json"),
            "reference_altimetric_comparisons": 0,
            "reference_elevation_band_reads": 0,
        },
    )
    selected = h.source_selection(sources)
    h.write(
        out / "source_selection.json",
        {
            "selected": selected,
            "status": "FOUND_COMPATIBLE" if selected else BLOCKED,
            "ordering": "I12 geography priority then SHA256 canonical source identity",
            "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": False,
            "REFERENCE_VALUES_USED_FOR_SELECTION": False,
            "automatic_multi_source_merge": False,
        },
    )
    # For these local sources there are fewer than twenty full blocks even
    # before masks/exclusions. Do not fabricate a membership, lock or shards.
    h.require(
        selected is None, "eligible source requires continuation of sealed I13 acquisition phases"
    )
    h.write(
        out / "disk_preflight.json",
        {
            "volume": "D:",
            "path": str(STORAGE),
            "free_bytes": shutil.disk_usage(STORAGE).free,
            "DISK_PREFLIGHT_FOR_HOLDOUT": "NOT_REACHED_NO_SINGLE_SOURCE_WITH_20_BLOCKS",
            "required_formula": "estimated_new_bytes * 1.25 + 2 GiB",
            "estimated_new_bytes": None,
            "required_free_bytes": None,
            "components_pending": [
                "raw Sentinel",
                "shared cache",
                "aligned arrays",
                "shards",
                "temporaries",
                "metadata",
            ],
            "downloads": 0,
            "new_shard_bytes": 0,
        },
    )
    for name in (
        "new_holdout_source_contract.json",
        "new_proxy_holdout_manifest_v1.json",
        "new_holdout_sentinel_item_manifest.json",
        "shard_manifest.json",
        "new_holdout_patch_index.json",
    ):
        h.write(out / name, {"status": "NOT_BUILT", "reason": BLOCKED, "artifact_created": False})
    h.write(
        out / "holdout_lock.json",
        {
            "status": "NOT_BUILT",
            "required_status_when_built": "LOCKED_UNTIL_M2_DEV_SELECTION",
            "evaluation_unlocked": False,
            "HOLDOUT_BLOCK_COUNT": 0,
            "M1_NEW_HOLDOUT_FORWARDS": 0,
            "M2_NEW_HOLDOUT_FORWARDS": 0,
            "OLD_EVAL_V2_NEW_FORWARDS": 0,
        },
    )
    decision = {
        "I13A_STATUS": BLOCKED,
        "SOURCE_ACQUISITION_STATUS": "INVENTORIED_SINGLE_SOURCE_EXTENT_INSUFFICIENT",
        "NEXT_STAGE": "S02_I13B_MULTI_SOURCE_HOLDOUT_DESIGN",
        "M1_RESULT": "REJECT_PROXY",
        "SELECTED_SOURCE_GROUP": "NONE",
        "SELECTED_SOURCE_SHA256_OR_MOSAIC_ID": None,
        "SOURCE_SELECTED_WITH_MODEL_PERFORMANCE": False,
        "REFERENCE_VALUES_USED_FOR_SELECTION": False,
        "REFERENCE_VALUES_BLINDED": True,
        "INDEPENDENT_ELEVATION_REFERENCE_AVAILABLE": "POTENTIALLY_YES",
        "FATHOM_SCALE_POLICY": SCALE_CONTRACT["policy"],
        "FATHOM_SCALE_FACTOR": 0.01,
        "FATHOM_SCALE_DIVISOR": 100,
        "FATHOM_SCALE_APPLICATION_COUNT": 1,
        "FATHOM_SCALE_COUNT_SCOPE": (
            "conversion contract and synthetic validation; real source arrays not materialized"
        ),
        "FATHOM_SCALE_RULE_SOURCE": SCALE_CONTRACT["rule_source"],
        "FATHOM_SCALE_CONTRACT_SHA256": scale_sha,
        "HOLDOUT_BLOCK_COUNT": 0,
        "HOLDOUT_LOCK_STATUS": "NOT_BUILT",
        "REFERENCE_TRUTH_LOCK_STATUS": TRUTH_LOCK,
        "M1_NEW_HOLDOUT_FORWARDS": 0,
        "M2_NEW_HOLDOUT_FORWARDS": 0,
        "OLD_EVAL_V2_NEW_FORWARDS": 0,
        "TRAINING_EXECUTED": False,
        "TARGET_SCALE_M": h.SCALE,
        "normalization_refit": False,
        "LOSS_CONTRACT_SHA256": h.cleanup.LOSS_SHA,
        "HOLDOUT_CONTRACT_SHA256": h.cleanup.HOLDOUT_SHA,
        "OLD_EXPERIMENT_SPATIAL_OVERLAP_SELECTED_SOURCE": None,
        "NEW_HOLDOUT_MANIFEST_SHA256": None,
        "NEW_HOLDOUT_SENTINEL_MANIFEST_SHA256": None,
        "NEW_HOLDOUT_SHARD_MANIFEST_SHA256": None,
        "NEW_HOLDOUT_PATCH_INDEX_SHA256": None,
    }
    for group in GROUPS:
        rows = [r for r in inventory if r["group"] == group]
        decision[f"{group}_FILE_COUNT"] = len(rows)
        decision[f"{group}_EPSGS"] = sorted({r["EPSG"] for r in rows if r["EPSG"] is not None})
        decision[f"{group}_PIXEL_SIZES"] = sorted(
            {(r["pixel_size_x"], r["pixel_size_y"]) for r in rows}
        )
    for source in sources:
        group = source["group"]
        decision[f"ELIGIBLE_COMPLETE_BLOCKS_{group}"] = source["eligible_complete_blocks"]
        decision[f"{group}_GRID_ALIGNMENT"] = source["GRID_ALIGNMENT"]
        decision[f"{group}_EPSG"] = source.get("EPSG")
        decision[f"{group}_PIXEL_SIZE"] = source.get("pixel_size_native")
        decision[f"{group}_GROUND_SPACING_M"] = source.get("ground_spacing_m")
        decision[f"{group}_METADATA_SCALE"] = source.get("metadata_scale")
        decision[f"{group}_METADATA_SCALE_CONFLICT"] = any(
            r["FATHOM_METADATA_SCALE_CONFLICT"] for r in source["files"]
        )
        decision[f"{group}_NUMERIC_SEMANTICS"] = source["numeric_semantics"]
        decision[f"{group}_SOURCE_PROVENANCE"] = sorted(
            {r["SOURCE_PROVENANCE"] for r in source["files"]}
        )
        decision[f"{group}_REFERENCE_OVERLAP"] = [
            r for r in overlap["pairs"] if r["source_group"] == group and r["intersects"]
        ]
    for group in ("REFERENCE_AMAPA", "REFERENCE_RS"):
        rows = [r for r in references if r["group"] == group]
        decision[f"{group}_QUALITY_PROVENANCE"] = sorted(
            {r["REFERENCE_QUALITY_PROVENANCE"] for r in rows}
        )
        decision[f"{group}_VERTICAL_DATUM"] = sorted(
            {r["vertical"]["vertical_datum"] or "UNAUTHENTICATED" for r in rows}
        )
    h.write(out / "decision.json", decision)
    h.write(
        out / "validation.json",
        {
            "mechanical_qualification": "PASS",
            "scientific_outcome": BLOCKED,
            "synthetic_scale_once": synthetic_scale_validation(),
            "reference_values_blinded": True,
            "references_resampled": False,
            "reference_scale_applied": False,
            "model_forwards": 0,
            "downloads": 0,
            "Sentinel_contract": h.read(h.I12 / "holdout_contract_v1.json")["Sentinel"],
            "disk_formula_boundary_test_required": True,
            "code_validation_receipt": str(out / "code_validation.json"),
        },
    )
    h.write(
        out / "manifest_after.json",
        {
            "HEAD": EXPECTED_HEAD,
            "utc": h.corpus.now(),
            "deliverables": [h.identity(p) for p in sorted(out.glob("*.json"))],
            "scripts": [
                h.identity(p)
                for p in (Path(__file__), Path(h.__file__), ROOT / "scripts/fathom_values.py")
            ],
            "external_data_unchanged": True,
            "reference_truth_locked": True,
        },
    )
    print(f"I13A_STATUS={BLOCKED}", flush=True)
    return decision


def verify():
    """Re-hash seals and input bytes after code validation; no elevation reads."""
    h.cleanup.verify_records(h.read(OUTPUT / "manifest_after.json"), h.cleanup.load_tombstones())
    inventory = h.read(OUTPUT / "raster_inventory.json")
    h.cleanup.verify_records(inventory)
    h.cleanup.verify_records(
        h.read(OUTPUT / "baseline_authentication.json"), h.cleanup.load_tombstones()
    )
    h.require(
        h.read(OUTPUT / "reference_truth_lock.json")["status"] == TRUTH_LOCK, "reference truth lock"
    )
    h.require(
        h.read(OUTPUT / "holdout_lock.json")["HOLDOUT_BLOCK_COUNT"] == 0, "no fabricated holdout"
    )
    return {
        "status": "PASS",
        "all_receipts_and_input_bytes_authenticated": True,
        "reference_values_blinded": True,
        "model_forwards": 0,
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
