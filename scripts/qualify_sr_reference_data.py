#!/usr/bin/env python3
"""Offline reference qualification diagnostics; no production/model execution.

The output root must have an authenticated phase-0 manifest. Each phase writes
new files exclusively; an existing phase output is refused. External evidence
is collected separately and never downloaded implicitly by this script.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

os.environ["GDAL_PAM_ENABLED"] = "NO"
os.environ["PROJ_NETWORK"] = "OFF"

import numpy as np  # noqa: E402
import pyproj  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
from pyproj import Geod, Transformer  # noqa: E402
from shapely.geometry import (  # noqa: E402
    box,
    mapping,
    shape,  # noqa: E402
)
from shapely.ops import transform, unary_union  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HEAD = "9e7723cf7c9fa5e6bffde4b8592f98700a2b6111"
PIPELINE = "a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4"
CHECKPOINT = "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd"
I01 = ROOT / "outputs/diagnostics/S02-I01-scientific-baseline"
I08 = ROOT / "outputs/diagnostics/S01-I08-historical-lineage"
RASTERS = {".tif", ".tiff", ".vrt", ".img", ".asc", ".dem"}
POINTS = {".las", ".laz", ".h5", ".hdf5", ".nc", ".gpkg", ".shp", ".csv", ".xyz"}
SKIP = {".git", ".venv", "node_modules", "__pycache__", "archived_git_objects"}
TERMS = re.compile(
    r"lidar|aerolev|fotogram|photogram|orthophoto|ortofoto|ground|gnss|icesat|gedi|"
    r"altim|benchmark|referenc|(?:^|[_\W])(?:dtm|mdt)(?:$|[_\W])",
    re.I,
)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": sha(path), "bytes": path.stat().st_size}


def write(path, obj):
    payload = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def initialize(out):
    if out.exists():
        raise FileExistsError("Existing output root; refusing overwrite")
    refs = {
        r: git("rev-parse", r)
        for r in ("HEAD", "origin/feature/hydrology-sr-v1.1", "main", "v1.0.0^{}")
    }
    if (
        git("branch", "--show-current") != "feature/hydrology-sr-v1.1"
        or refs["HEAD"] != HEAD
        or refs["origin/feature/hydrology-sr-v1.1"] != HEAD
        or refs["main"] != "dd292f0060d234f19fc1a9ac9302231aac763d01"
        or refs["v1.0.0^{}"] != refs["main"]
    ):
        raise ValueError("Initial Git preservation gate failed")
    if sha(ROOT / "models/deepdem_model.ckpt") != CHECKPOINT:
        raise ValueError("Initial checkpoint gate failed")
    if git("diff", "--name-only", PIPELINE, HEAD, "--", "src", "models"):
        raise ValueError("Documentary commit changed production baseline")
    protected = {ROOT / p for p in git("ls-files").splitlines()}
    for directory in (ROOT / "outputs/diagnostics").iterdir():
        if directory.name.startswith(("S01-", "S02-I01-")):
            protected.update(p for p in directory.rglob("*") if p.is_file())
    out.mkdir(parents=True, exist_ok=False)
    write(
        out / "manifest_before.json",
        {
            "schema": "S02-I02-preservation.v1",
            "started_utc": datetime.now(UTC).isoformat(),
            "branch": git("branch", "--show-current"),
            "refs": refs,
            "SR_BASELINE_S02_V1_pipeline_SHA": PIPELINE,
            "checkpoint_SHA256": CHECKPOINT,
            "git_status_initial": git("status", "--short"),
            "protected": [identity(p) for p in sorted(protected)],
            "S02_I01_report_SHA256": sha(ROOT / "docs/V1_1_S02_SCIENTIFIC_BASELINE.md"),
            "S02_I01_script_SHA256": sha(ROOT / "scripts/establish_sr_scientific_baseline.py"),
            "scope": "phase 0 before external discovery or download",
            "script": identity(__file__),
        },
    )


def authenticate(out):
    manifest = read(out / "manifest_before.json")
    if manifest["refs"]["HEAD"] != HEAD or manifest["SR_BASELINE_S02_V1_pipeline_SHA"] != PIPELINE:
        raise ValueError("Wrong phase-0 baseline")
    if git("branch", "--show-current") != "feature/hydrology-sr-v1.1":
        raise ValueError("Wrong branch")
    for ref, expected in manifest["refs"].items():
        if git("rev-parse", ref) != expected:
            raise ValueError(f"Protected ref changed: {ref}")
    if sha(ROOT / "models/deepdem_model.ckpt") != CHECKPOINT:
        raise ValueError("Checkpoint changed")
    return manifest


def area_m2(geometry):
    if geometry.geom_type in {"MultiPolygon", "GeometryCollection"}:
        return sum(area_m2(g) for g in geometry.geoms if g.geom_type in {"Polygon", "MultiPolygon"})
    return abs(Geod(ellps="WGS84").geometry_area_perimeter(geometry)[0])


def study_area(out):
    inverse = Transformer.from_crs(3857, 4326, always_xy=True)
    roi_manifest = read(I01 / "roi_manifest.json")
    rois, polygons = [], []
    for selected in roi_manifest["ROIs"]:
        roi = read(I01 / (selected["name"] + ".json"))
        bounds = roi["effective_bbox"]
        polygon = box(*bounds)
        geographic = transform(inverse.transform, shapely.segmentize(polygon, 1000))
        polygons.append(polygon)
        rois.append(
            {
                "id": selected["name"],
                "bounds_3857": bounds,
                "bounds_4326": list(geographic.bounds),
                "grid": roi["grid"],
                "area_geodesic_m2": area_m2(geographic),
                "role": "TECHNICAL_REGRESSION_ONLY",
                "geometry_4326": mapping(geographic),
            }
        )
    union = unary_union(polygons)
    geo_union = transform(inverse.transform, shapely.segmentize(union, 1000))
    source_path = read(I01 / "manifest_before.json")["input_paths"]["source_dem"]["path"]
    with rasterio.open(source_path) as source:
        source_box = box(*source.bounds)
        source_geo = transform(inverse.transform, shapely.segmentize(source_box, 1000))
        metadata = {
            "identity": identity(source_path),
            "crs_wkt": source.crs.to_wkt(),
            "horizontal_crs": str(source.crs),
            "bounds_3857": list(source.bounds),
            "bounds_4326": list(source_geo.bounds),
            "width": source.width,
            "height": source.height,
            "resolution_projected_units": list(source.res),
            "band_tags": source.tags(1),
            "dataset_tags": source.tags(),
            "units": list(source.units),
            "scales": list(source.scales),
            "offsets": list(source.offsets),
            "nodata": source.nodata,
            "vertical_scale_operational": 0.01,
            "vertical_datum": "UNKNOWN",
            "vertical_epoch": "UNKNOWN",
            "surface_semantics": "supplied as terrain, not independently authenticated",
            "approximate_geometry_4326": mapping(source_geo),
            "approximate_area_geodesic_m2": area_m2(source_geo),
        }
    write(
        out / "study_area.json",
        {
            "ROIs": rois,
            "union_geometry_3857": mapping(union),
            "union_geometry_4326": mapping(geo_union),
            "union_bounds_4326": list(geo_union.bounds),
            "union_area_geodesic_m2": area_m2(geo_union),
            "source": metadata,
            "footprint_method": (
                "rectangular effective grid extents; source envelope, not polygonized validity"
            ),
            "geodesy": {
                "operation": inverse.description,
                "definition": inverse.definition,
                "pyproj": pyproj.__version__,
                "PROJ": pyproj.proj_version_str,
                "densification_projected_units": 1000,
            },
            "municipalities_states": "NOT_ASSIGNED_WITHOUT_AUTHORITATIVE_BOUNDARY_OVERLAY",
            "land_ocean_area": (
                "UNAVAILABLE_NO_VALIDATED_MASK; source zeros are not general water truth"
            ),
        },
    )


def local_inventory(out):
    previous = read(I01 / "data_inventory.json")
    known = {str(Path(r["path"]).resolve()): r for r in previous["records"]}
    roots = read(I08 / "local_inventory.json")["roots"]
    datasets, metadata, access = set(), set(), []
    for root in roots:
        root = Path(root)
        access.append({"root": str(root), "exists": root.exists()})
        if not root.exists():
            continue
        for folder, dirs, files in os.walk(root):
            dirs[:] = sorted(
                d for d in dirs if d not in SKIP and not (Path(folder) / d).is_relative_to(out)
            )
            for name in files:
                path = (Path(folder) / name).resolve()
                ext = path.suffix.lower()
                if ext in RASTERS | POINTS:
                    datasets.add(path)
                elif ext in {".xml", ".json", ".pdf", ".txt", ".md", ".html"} and TERMS.search(
                    name
                ):
                    metadata.add(path)
    candidates = []
    for i, path in enumerate(sorted(datasets)):
        if i % 100 == 0:
            print(f"local datasets {i}/{len(datasets)}", flush=True)
        item = identity(path)
        old = known.get(str(path), {})
        category = old.get("category", "UNKNOWN")
        item.update(
            category_I01=category,
            classification="REJECTED_LOCAL_REFERENCE",
            SOURCE_INDEPENDENCE="UNKNOWN",
            TRAINING_INDEPENDENCE="UNKNOWN",
            origin="local existing file; no promotion by filename",
            horizontal_datum=None,
            vertical_datum=None,
            vertical_unit=None,
            epoch=None,
            surface_type=None,
            ground_classification=None,
            nominal_resolution=None,
            uncertainty=None,
            independence_Fathom_FABDEM="not authenticated",
            metadata_available=[],
            reason="Unqualified provenance/semantics/datum; no valid independent target",
        )
        if category in {"SOURCE_DEM", "SR_OUTPUT", "INTERPOLATION_BASELINE", "HISTORICAL_ARTIFACT"}:
            item.update(
                SOURCE_INDEPENDENCE="NOT_INDEPENDENT",
                reason=(
                    "Source, model output, interpolation or historical artifact; "
                    "cannot be elevation truth"
                ),
            )
        if category == "ANCILLARY_DATA":
            item["reason"] = (
                "Derived hydrology/diagnostic/synthetic artifact; no independent terrain provenance"
            )
        if path.suffix.lower() in RASTERS:
            try:
                with rasterio.open(path) as ds:
                    item.update(
                        crs=str(ds.crs),
                        crs_wkt=ds.crs.to_wkt() if ds.crs else None,
                        transform=list(ds.transform)[:6],
                        bounds=list(ds.bounds),
                        width=ds.width,
                        height=ds.height,
                        resolution=list(ds.res),
                        dtype=list(ds.dtypes),
                        nodata=str(ds.nodata),
                        scales=list(ds.scales),
                        offsets=list(ds.offsets),
                        units=list(ds.units),
                        dataset_tags=ds.tags(),
                        band_tags=ds.tags(1),
                    )
                    if ds.crs:
                        item["horizontal_datum"] = pyproj.CRS(ds.crs).datum.name
            except (OSError, ValueError, rasterio.errors.RasterioError) as exc:
                item["metadata_read_error"] = str(exc)
        for sidecar in (
            Path(str(path) + ".aux.xml"),
            path.with_suffix(".xml"),
            path.with_suffix(".prj"),
        ):
            if sidecar.is_file():
                item["metadata_available"].append(identity(sidecar))
        if path.suffix.lower() in {".las", ".laz"}:
            item.update(
                classification="LOCAL_CANDIDATE",
                reason="Point cloud requires header/class/provenance validation",
            )
        candidates.append(item)
    write(
        out / "local_reference_candidates.json",
        {
            "roots": access,
            "datasets": candidates,
            "metadata_candidates": [identity(p) for p in sorted(metadata)],
            "fresh_SHA256": True,
            "discovery": (
                "all rasters and point/vector extensions; keyword search only for "
                "associated metadata"
            ),
            "no_filename_promotion": True,
        },
    )


def terrain_autocorrelation(out):
    """Source-only descriptive transects; never an effective independent N."""
    path = read(I01 / "manifest_before.json")["input_paths"]["source_dem"]["path"]
    lags = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024]
    rows = []
    geod = Geod(ellps="WGS84")
    with rasterio.open(path) as ds:
        to_geo = Transformer.from_crs(ds.crs, 4326, always_xy=True)
        for axis, length, across in (("x", ds.width, ds.height), ("y", ds.height, ds.width)):
            for position in np.linspace(0.1, 0.9, 9):
                index = min(across - 1, int(position * across))
                win = (
                    ((index, index + 1), (0, length))
                    if axis == "x"
                    else ((0, length), (index, index + 1))
                )
                raw = ds.read(1, window=win).ravel().astype(np.float64) * 0.01
                valid = (ds.read_masks(1, window=win).ravel() > 0) & np.isfinite(raw) & (raw != 0)
                distances = []
                for lag in lags:
                    a, b = raw[:-lag], raw[lag:]
                    support = valid[:-lag] & valid[lag:]
                    aa, bb = a[support], b[support]
                    col, row = (
                        (length / 2, index + 0.5) if axis == "x" else (index + 0.5, length / 2)
                    )
                    lon0, lat0 = to_geo.transform(*(ds.transform * (col, row)))
                    lon1, lat1 = to_geo.transform(
                        *(
                            ds.transform
                            * (col + (lag if axis == "x" else 0), row + (lag if axis == "y" else 0))
                        )
                    )
                    distances.append(
                        {
                            "lag_pixels": lag,
                            "lag_geodesic_m_at_midpoint": geod.inv(lon0, lat0, lon1, lat1)[2],
                            "pairs": int(support.sum()),
                            "correlation": float(np.corrcoef(aa, bb)[0, 1])
                            if aa.size > 2 and aa.std() > 0 and bb.std() > 0
                            else None,
                            "semivariance_operational_m2": float(np.mean((aa - bb) ** 2) / 2)
                            if aa.size
                            else None,
                        }
                    )
                rows.append({"axis": axis, "index": index, "lags": distances})
    write(
        out / "spatial_independence.json",
        {
            "method": (
                "18 deterministic native source transects; raw elevation nonzero "
                "finite pairs; no detrending"
            ),
            "transects": rows,
            "source_autocorrelation_range": "NOT_ROBUSTLY_IDENTIFIED_NONSTATIONARY_TERRAIN",
            "baseline_reference_error_range": "UNAVAILABLE_NO_QUALIFIED_PAIRED_REFERENCE",
            "model_context": "128 core + 2*16 halo = up to 160 projected 10-unit pixels per axis",
            "chunk_overlap": "45 arcseconds; geodesic size latitude-dependent",
            "buffer_rule": (
                "strictly exceed actual model context, overlap and identified "
                "relevant autocorrelation range"
            ),
            "buffer_final_m": None,
            "effective_independent_N": None,
            "limitation": (
                "terrain correlation is not SR error correlation; no spatial holdout "
                "inferred from pixels"
            ),
        },
    )


def cached_json(path):
    raw = Path(path).read_bytes()
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def geojson_geometry(data):
    if data["type"] == "FeatureCollection":
        return unary_union([shape(f["geometry"]) for f in data["features"]])
    return shape(data.get("geometry", data))


def classify_checks(criteria):
    fundamental = ("provenance", "surface", "vertical_frame", "units", "independence", "license")
    if any(criteria.get(k) is not True for k in fundamental):
        return "REJECTED"
    required = (
        *fundamental,
        "horizontal_frame",
        "quality",
        "epoch",
        "nodata",
        "support",
        "coverage",
    )
    return "QUALIFIED" if all(criteria.get(k) is True for k in required) else "PARTIALLY_QUALIFIED"


def assess(out):
    if (out / "reference_qualification.json").exists():
        raise FileExistsError("Existing qualification; refusing overwrite")
    candidates_file = out / "external_reference_candidates.json"
    candidates = read(candidates_file)["candidates"]
    study = read(out / "study_area.json")
    source = shape(study["source"]["approximate_geometry_4326"])
    union = shape(study["union_geometry_4326"])
    write(
        out / "assessment_execution.json",
        {
            "started_utc": datetime.now(UTC).isoformat(),
            "script": identity(__file__),
            "evidence_register": identity(candidates_file),
            "metadata": [identity(p) for p in sorted((out / "metadata").iterdir()) if p.is_file()],
            "policy": (
                "UNKNOWN is not independent; no elevation samples, no model, no empirical fitting"
            ),
        },
    )
    overlays = []
    for name in ("dunes_boundary.geojson", "ibge_SC_boundary.geojson", "ibge_PR_boundary.geojson"):
        geometry = geojson_geometry(cached_json(out / "metadata" / name))
        intersection = geometry.intersection(source)
        overlays.append(
            {
                "dataset": name,
                "identity": identity(out / "metadata" / name),
                "bounds_4326": list(geometry.bounds),
                "source_intersection_geometry_4326": mapping(intersection),
                "source_intersection_geodesic_m2": area_m2(intersection),
                "ROI_union_intersection_geodesic_m2": area_m2(geometry.intersection(union)),
                "overlapping_ROIs": [
                    r["id"] for r in study["ROIs"] if shape(r["geometry_4326"]).intersects(geometry)
                ],
            }
        )
    municipal = cached_json(out / "metadata/sbs_mdt_service.json")
    ext = municipal["fullExtent"]
    inv = Transformer.from_crs(3857, 4326, always_xy=True)
    municipal_geo = transform(
        inv.transform,
        shapely.segmentize(box(ext["xmin"], ext["ymin"], ext["xmax"], ext["ymax"]), 1000),
    )
    overlays.append(
        {
            "dataset": "SBS_service_envelope_only",
            "bounds_4326": list(municipal_geo.bounds),
            "source_intersection_geodesic_m2": area_m2(municipal_geo.intersection(source)),
            "overlapping_ROIs": [
                r["id"]
                for r in study["ROIs"]
                if shape(r["geometry_4326"]).intersects(municipal_geo)
            ],
        }
    )
    write(
        out / "footprint_overlays.json",
        {
            "overlays": overlays,
            "geometry_not_elevation": True,
            "administrative_context": (
                "IBGE states 42/41, qualidade=minima; coarse intersection only"
            ),
            "source_state_context": ["Santa Catarina", "Paraná"],
            "ROI_state_context": ["Santa Catarina"],
            "municipality_assignment": None,
            "land_ocean_area": None,
            "warning": (
                "coarse state boundary is not a high-resolution coastline/water mask "
                "or maritime jurisdiction"
            ),
        },
    )
    criteria = []
    for candidate in candidates:
        evidence = dict.fromkeys(
            (
                "provenance",
                "surface",
                "horizontal_frame",
                "vertical_frame",
                "units",
                "independence",
                "license",
                "quality",
                "epoch",
                "nodata",
                "support",
                "coverage",
            ),
            False,
        )
        if candidate["id"] in {"EXT_SIGSC_MDT_2010_2012", "EXT_DUNES_BRA_2010"}:
            evidence.update(provenance=True, surface=True, horizontal_frame=True, epoch=True)
        if candidate["id"] == "EXT_DUNES_BRA_2010":
            evidence["units"] = True
        status = classify_checks(evidence)
        if status != candidate["current_qualification"]:
            raise ValueError("Candidate register and qualification checks disagree")
        criteria.append(
            {
                "id": candidate["id"],
                "criteria_confirmed": evidence,
                "qualification": status,
                "gaps": candidate["gaps"],
                "meaning": (
                    "current paired scientific evaluation rejected, not a judgment of "
                    "original survey quality"
                ),
            }
        )
    decision = {
        "REFERENCE_QUALIFICATION": "NOT_AVAILABLE_OR_NOT_QUALIFIABLE",
        "EVALUATION_CORPUS": "INSUFFICIENT",
        "GATE_C": "NOT_ASSESSABLE",
        "NEXT_STAGE": "REFERENCE_ACQUISITION_REQUIRED",
        "MINIMUM_DETECTABLE_EFFECT": "NOT_CALIBRATABLE_YET",
        "qualified_references": [],
        "partially_qualified_for_pilot": [],
        "promising_acquisition_leads": [
            "EXT_SIGSC_MDT_2010_2012",
            "EXT_DUNES_BRA_2010",
            "EXT_SBS_MDT_SERVICE",
        ],
        "candidate_checks": criteria,
        "rationale": (
            "No current reference passes common vertical frame, independence, "
            "license and quality qualification"
        ),
    }
    write(out / "reference_qualification.json", decision)
    write(
        out / "reference_manifest.json",
        {
            "accepted_references": [],
            "candidate_register": identity(candidates_file),
            "elevation_downloads": 0,
            "reference_pixel_or_point_hashes": [],
            "metadata_only": True,
            "baseline_pipeline_SHA": PIPELINE,
            "documentary_HEAD": HEAD,
        },
    )
    write(
        out / "vertical_datum.json",
        {
            "VERTICAL_DATUM_STATUS": "UNRESOLVED",
            "baseline": {
                "horizontal_CRS": "EPSG:3857, 2D; no vertical CRS",
                "vertical_scale": 0.01,
                "unit": "operational metre after scale, not datum authentication",
                "datum": None,
                "geoid": None,
                "epoch": None,
                "warning": (
                    "published FABDEM EGM2008 does not authenticate the supplied local "
                    "Fathom mosaic"
                ),
            },
            "references": [
                {
                    "id": c["id"],
                    "declaration": c.get("vertical_datum", "UNKNOWN"),
                    "units": c.get("vertical_unit", "UNKNOWN"),
                }
                for c in candidates
            ],
            "vertical_operation": None,
            "PROJ_grid_used": None,
            "grid_SHA256": None,
            "operation_area_of_validity": None,
            "PROJ_version": pyproj.proj_version_str,
            "dz_estimated": None,
            "bias_removed": False,
            "formal_transform_policy": (
                "resolve both frames and epochs, select formal PROJ/EPSG operation "
                "and grid with area/version/hash; never fit offset on EVAL"
            ),
        },
    )
    write(
        out / "coregistration.json",
        {
            "status": "NOT_EXECUTED",
            "dx": None,
            "dy": None,
            "dz": None,
            "method": None,
            "objective": None,
            "uncertainty": None,
            "before_after": None,
            "REFERENCE_DEV": [],
            "EVAL_used_for_fitting": False,
            "declared_horizontal_operations": study["geodesy"],
            "warning": (
                "3857 inverse used for footprints only; not empirical co-registration"
                " or vertical transformation"
            ),
            "future_policy": (
                "formal CRS first; empirical registration on REFERENCE_DEV or "
                "separate calibration only; RAW and COREGISTERED both reported"
            ),
        },
    )
    write(
        out / "spatial_support.json",
        {
            "status": "DESIGN_ONLY_NOT_EXECUTED",
            "resampling_performed": False,
            "raster_kernel": (
                "area-overlap-weighted mean of validated finer area samples within "
                "physical SR cell footprint"
            ),
            "minimum_coverage_fraction_primary": 1.0,
            "nodata": "exclude any incompletely supported primary cell; report loss",
            "edges": (
                "full footprint for height, full stencil and ancillary context for "
                "derivatives; do not invent padding"
            ),
            "point_method": (
                "qualified ground point to SR continuous surface at measured XY; "
                "fixed bilinear surface interpolation; block-based statistics"
            ),
            "point_notes": (
                "class 2 only after survey QA, withheld/overlap/return/density "
                "review; class 8 not included automatically; no silent 10m "
                "rasterization"
            ),
            "units": "10 EPSG:3857 units are not 10 physical metres here",
            "WCS_caveat": (
                "SIGSC MDT DescribeCoverage GRAY_INDEX uom W.m-2.Sr-1; require "
                "verified original numeric height product"
            ),
        },
    )
    corpus = {
        "schema": "S02-I02-corpus.v1",
        "baseline_pipeline_SHA": PIPELINE,
        "regression_sites": [
            {
                "id": r["id"],
                "geometry_4326": r["geometry_4326"],
                "bounds_3857": r["bounds_3857"],
                "role": "REGRESSION_ONLY",
            }
            for r in study["ROIs"]
        ],
        "new_active_sites": [],
        "TRAIN_ELIGIBLE": [],
        "DEV": [],
        "EVAL_HOLDOUT": [],
        "candidate_footprints_only": identity(out / "footprint_overlays.json"),
        "EVALUATION_CORPUS": "INSUFFICIENT",
        "reference_heights_available": False,
    }
    write(out / "corpus_manifest.json", corpus)
    split = {
        "EVALUATION_CORPUS": "INSUFFICIENT",
        "EVAL_HOLDOUT_IS_SEALED": True,
        "seal_meaning": "empty reserved holdout; no actual independent EVAL claimed",
        "TRAIN_ELIGIBLE": [],
        "DEV": [],
        "EVAL_HOLDOUT": [],
        "corpus_manifest_SHA256": sha(out / "corpus_manifest.json"),
        "geographic_buffer_m": None,
        "error_autocorrelation_range": None,
        "reason": (
            "no paired qualified reference, no error range, no independent sites/power analysis"
        ),
        "forbidden_EVAL_uses": [
            "tuning",
            "gain",
            "checkpoint",
            "loss",
            "preprocessing",
            "architecture",
            "threshold",
            "empirical_coregistration",
            "ROI_selection",
        ],
    }
    split["split_manifest_canonical_SHA256"] = hashlib.sha256(
        json.dumps(split, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    write(out / "evaluation_split.json", split)
    write(
        out / "holdout_consumption.json",
        {
            "EVAL_HOLDOUT_IS_SEALED": True,
            "entries": [],
            "required_entry_fields": ["candidate_id", "timestamp", "git_SHA", "reason", "result"],
            "policy": (
                "first qualify actual independent holdout; first formal evaluation "
                "requires explicit authorization; no interim tuning queries"
            ),
        },
    )
    write(
        out / "baseline_reference_scorecard.json",
        {
            "status": "NOT_EXECUTED_NO_DEFENSIBLE_QUALIFIED_REFERENCE",
            "baseline_pipeline_SHA": PIPELINE,
            "new_forwards": 0,
            "candidates_SR": 0,
            "reference_observations": 0,
            "metrics": dict.fromkeys(
                (
                    "bias",
                    "MAE",
                    "RMSE",
                    "median",
                    "NMAD",
                    "P01",
                    "P05",
                    "P50",
                    "P95",
                    "P99",
                    "max_abs",
                    "abs_gt_0.25",
                    "abs_gt_0.50",
                    "abs_gt_1",
                    "abs_gt_2",
                    "abs_gt_5",
                    "abs_gt_10",
                )
            ),
            "coverage": None,
            "missing_reference": None,
            "edge_exclusion": None,
            "RAW": None,
            "COREGISTERED": None,
            "strata": [
                "site",
                "slope",
                "roughness",
                "curvature",
                "elevation",
                "terrain_position",
                "validated_land_water",
            ],
            "comparators": [
                "SR_BASELINE_S02_V1",
                "B_current",
                "bilinear",
                "matching_existing_B_spline",
            ],
            "reason": "No metrics or ranking fabricated; no datum/bias fitting on EVAL",
        },
    )
    write(
        out / "uncertainty.json",
        {
            "MINIMUM_DETECTABLE_EFFECT": "NOT_CALIBRATABLE_YET",
            "quantization_baseline_m": 0.01,
            "quantization_is_accuracy": False,
            "SIGSC_declared_altimetric_precision_m": 1.0,
            "SIGSC_precision_is_known_standard_deviation_or_RMSE": False,
            "vertical_accuracy_reference": None,
            "horizontal_accuracy_reference": None,
            "aggregation_uncertainty": None,
            "coregistration_uncertainty": None,
            "temporal_mismatch": (
                "source epoch unknown; reference 2010-2012 or 2019 vs Sentinel Aug 2026"
            ),
            "independent_sample_size": None,
            "policy": (
                "characterize components/covariance with paired sites before "
                "power/block CI; no arbitrary uncertainty subtraction or "
                "sqrt(pixel_N)"
            ),
        },
    )
    write(out / "stop_decision.json", {k: v for k, v in decision.items() if k.isupper()})
    with (out / "qualification.md").open("x", encoding="utf-8") as stream:
        stream.write(
            "# Reference qualification\n\n"
            + "\n".join(f"- {k} = {v}" for k, v in decision.items() if k.isupper())
            + "\n\nNo elevation sample or baseline-reference pilot executed. "
            "See repository report.\n"
        )


def checks():
    a, b = box(0, 0, 2, 2), box(1, 0, 3, 2)
    assert unary_union([a, b]).area == 6
    t = Transformer.from_crs(4326, 3857, always_xy=True)
    inv = Transformer.from_crs(3857, 4326, always_xy=True)
    assert np.allclose(inv.transform(*t.transform(-49, -27)), [-49, -27], atol=1e-9)
    constant = np.ones(100)
    assert constant.std() == 0
    assert PIPELINE != HEAD
    assert classify_checks({"provenance": True, "independence": None}) == "REJECTED"
    assert (
        classify_checks(
            dict.fromkeys(
                (
                    "provenance",
                    "surface",
                    "vertical_frame",
                    "units",
                    "independence",
                    "license",
                    "horizontal_frame",
                    "quality",
                    "epoch",
                    "nodata",
                    "support",
                    "coverage",
                ),
                True,
            )
        )
        == "QUALIFIED"
    )
    return {
        "overlap_union_not_sum": "PASS",
        "CRS_roundtrip": "PASS",
        "constant_has_undefined_correlation": "PASS",
        "documentary_SHA_distinct_pipeline": "PASS",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--phase", choices=("init", "local", "assess", "preserve"), required=True)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / "outputs/diagnostics"):
        parser.error("Only workspace outputs/diagnostics are permitted")
    if args.phase == "init":
        initialize(out)
        return 0
    manifest = authenticate(out)
    if args.phase == "local":
        for filename in (
            "study_area.json",
            "local_reference_candidates.json",
            "spatial_independence.json",
        ):
            if (out / filename).exists():
                parser.error("Existing phase output; refusing overwrite")
        write(
            out / "local_execution.json",
            {
                "started_utc": datetime.now(UTC).isoformat(),
                "script": identity(__file__),
                "software": {
                    "Python": platform.python_version(),
                    "NumPy": np.__version__,
                    "Rasterio": rasterio.__version__,
                    "GDAL": rasterio.__gdal_version__,
                    "pyproj": pyproj.__version__,
                    "PROJ": pyproj.proj_version_str,
                },
                "network": "OFFLINE",
                "seed": "not used; deterministic lattice",
                "resampling": "NONE",
            },
        )
        write(out / "analytic_checks.json", checks())
        study_area(out)
        local_inventory(out)
        terrain_autocorrelation(out)
    elif args.phase == "assess":
        assess(out)
    else:
        if (out / "manifest_after.json").exists():
            parser.error("Existing preservation result; refusing overwrite")
        changed = [r["path"] for r in manifest["protected"] if sha(r["path"]) != r["sha256"]]
        result = {
            "finished_utc": datetime.now(UTC).isoformat(),
            "protected_files": len(manifest["protected"]),
            "changed_protected": changed,
            "refs_match": True,
            "checkpoint_match": True,
            "script": identity(__file__),
            "git_status": git("status", "--short"),
            "outputs": [identity(p) for p in sorted(out.rglob("*")) if p.is_file()],
        }
        write(out / "manifest_after.json", result)
        if changed:
            raise ValueError("Preservation failed")
    print("Phase completed: " + args.phase)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
