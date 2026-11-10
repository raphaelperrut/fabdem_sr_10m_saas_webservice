"""Audit exact Fathom lineage and seal the M3-R2 provenance decision."""

from __future__ import annotations

import argparse
import os
import re
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import qualify_sr_m3_sources as r1  # noqa: E402

r0 = r1.r0
ROOT = r1.ROOT
HEAD = "d0872a85cb13f43d6ffac65558a6d1ce94c5beef"
DATA = Path("D:/teste_fathom_SR")
FATHOM = r1.FATHOM
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R2-source-expansion-or-datum-resolution/run01"
REPORT = ROOT / "docs/V1_1_S02_M3_SOURCE_EXPANSION_OR_DATUM_RESOLUTION.md"
I03 = r0.DIAGNOSTICS / "S02-I03-reference-acquisition"
ACCESS_DATE = "2026-11-10"
VERTICAL_EGM2008 = "EPSG:3855"
HORIZONTAL_WEB_MERCATOR = "EPSG:3857"
V1_RECORD = "https://api.datacite.org/dois/10.5281/zenodo.14523356"
LAYERS = "https://api-docs.fathom.global/data/static_layers.html"
BRISTOL = "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/"
COPDEM = "https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM"
ISOLATION = {
    **r1.ISOLATION,
    "REFERENCE_VALUES_BLINDED": True,
    "PEC_REFERENCE_ELEVATION_READS": 0,
    "SYNTHETIC_MEMORY_PROBE_FORWARDS": 0,
    "SYNTHETIC_OPTIMIZER_STEPS": 0,
    "R_TARGET_CONSTRUCTED": False,
    "VERTICAL_OFFSETS_FITTED": False,
    "PRODUCTION_SOURCE_REPLACED": False,
}
GRADE = {
    "P0": "P0_UNRESOLVED",
    "P1": "P1_PRODUCT_COMPATIBLE",
    "P2": "P2_LOCAL_LINEAGE_PARTIAL",
    "P3": "P3_REPRODUCIBLE_LINEAGE",
    "P3S": "P3_SUPPLIER_AUTHENTICATED",
}
STATE = {
    "CURRENT": (
        "PASS_CURRENT_FATHOM_DATUM_RESOLVED",
        "S02_I16A_M3_SOURCE_REQUALIFICATION_WITH_RESOLVED_DATUM",
    ),
    "REPLACEMENT": (
        "PASS_AUTHENTICATED_REPLACEMENT_AVAILABLE",
        "S02_I16A_M3_BASE_TERRAIN_MIGRATION_DESIGN",
    ),
    "SUPPLIER": (
        "BLOCKED_PENDING_SUPPLIER_EVIDENCE",
        "S02_I16A_M3_AWAIT_OR_INGEST_FATHOM_PROVENANCE_EVIDENCE",
    ),
    "BLOCKED": ("BLOCKED_VERTICAL_REFERENCE", "S02_I16A_M3_EXTERNAL_SOURCE_OR_PROVIDER_RESOLUTION"),
}
LOCAL_FILES = {
    "source_lineage_history": I03 / "source_lineage.json",
    "unlinked_tiles_history": I03 / "unlinked_original_tiles.json",
    "derived_delivery": DATA / "tiles/metadata(4).json",
    "rs_proxy_vrt": DATA / "S02-I13C/source_groups/FATHOM_RS.vrt",
    "amapa_proxy_vrt": DATA / "S02-I13C/source_groups/FATHOM_AMAPA.vrt",
    "operational_decoder": ROOT / "scripts/fathom_values.py",
}
R1_SHA = r1.EXPECTED_RESULT_SHA
DESIGN_SHA = r1.DESIGN_SHA
require = r1.require
encode = r1.encode
digest = r1.digest
read = r1.read
receipt = r1.receipt


def authenticate_head():
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not r0.git("diff", "--name-only", "HEAD", "--"), "TRACKED_WORKTREE_MUTATION")
    require(not r0.git("diff", "--cached", "--name-only", "HEAD", "--"), "TRACKED_INDEX_MUTATION")


def authenticate():
    authenticate_head()
    manifest_path = r0.OUT / "m3_retraining_design.json"
    inputs = {"R0_DESIGN": r1.authenticated_file(manifest_path, DESIGN_SHA)}
    design = read(manifest_path)
    r0_decision = design["decision"]
    require(r0_decision["M3_R0_STATUS"] == "PASS_DESIGN_ONLY", "WRONG_R0_STATUS")
    require(
        read(r0.OUT / "decision.json")
        == {**r0_decision, "M3_RETRAINING_DESIGN_SHA256": DESIGN_SHA},
        "R0_DECISION_MISMATCH",
    )
    inputs["R0_DECISION"] = receipt(r0.OUT / "decision.json")
    for name in (
        "m3_data_requirements.json",
        "m3_architecture_contract.json",
        "m3_loss_contract.json",
        "m3_selection_contract.json",
    ):
        inputs[name] = r1.authenticated_file(r0.OUT / name, design["contracts_sha256"][name])
    inputs["R2_RESULT"] = r1.authenticated_file(
        r0.DIAGNOSTICS / r0.R2 / "result_manifest.json",
        r0.R2_SHA,
    )
    inputs["M2_CHECKPOINT"] = r1.authenticated_file(r0.CHECKPOINT, r0.M2_SHA)
    inputs["FATHOM"] = r1.authenticated_file(FATHOM, r1.FATHOM_SHA)
    inputs["FATHOM_PAM"] = r1.authenticated_file(
        FATHOM.with_suffix(".tif.aux.xml"),
        "bb0c0edf63c2a5584d25ecc9f90e99557681df7230f32d84676296e4ff843ba9",
    )
    for filename, expected in r1.GEOMETRY_INPUTS.values():
        inputs[filename] = r1.authenticated_file(r1.METADATA / filename, expected)
    r1.verify(r1.OUT, R1_SHA, inputs)
    previous = read(r1.OUT / "decision.json")
    require(previous["M3_R1_STATUS"] == "BLOCKED_VERTICAL_REFERENCE", "WRONG_R1_STATUS")
    require(all(previous[key] == value for key, value in r0.CLOSURE.items()), "M2_CLOSURE")
    inputs["M3_R1_MANIFEST"] = r1.authenticated_file(r1.OUT / r1.RESULT_MANIFEST, R1_SHA)
    inputs.update({name: receipt(path) for name, path in LOCAL_FILES.items()})
    return inputs


def populated(value):
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value.upper()
        not in {
            "UNKNOWN",
            "UNRESOLVED",
            "LATEST",
            "PENDING",
            "UNSPECIFIED",
        }
    )


def exact_version(value):
    return populated(value) and re.fullmatch(r"v?\d+(?:[._-]\d+)+", value, re.I) is not None


def valid_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def exact_raster(reconstruction):
    return (
        all(
            reconstruction.get(key) is True
            for key in (
                "same_dimensions",
                "same_crs",
                "same_transform",
                "same_nodata_mask",
            )
        )
        and type(reconstruction.get("max_abs_valid_raw_difference")) in {int, float}
        and reconstruction["max_abs_valid_raw_difference"] == 0
    )


def resolve_lineage(
    product, local_sha, *, compatible=False, partial=False, reconstruction=None, supplier=None
):
    """Resolve only evidence already authenticated by the provenance custodian."""
    grade = GRADE["P2"] if partial else GRADE["P1"] if compatible else GRADE["P0"]
    result = {"grade": grade, "resolved": False, "identity": None}
    if not product or not product.get("authoritative") or not exact_version(product.get("version")):
        return result
    required = (
        "family",
        "horizontal_crs",
        "vertical_reference",
        "vertical_crs",
        "stored_unit",
        "physical_unit",
        "nodata_semantics",
    )
    if not all(populated(product.get(key)) for key in required):
        return result
    if product["vertical_crs"] == HORIZONTAL_WEB_MERCATOR:
        return result
    for evidence, path in ((supplier, "P3S"), (reconstruction, "P3")):
        if not evidence or any(evidence.get(key) != product[key] for key in ("family", "version")):
            continue
        ids = evidence.get("tile_ids", [])
        delivered = {
            "horizontal_crs": evidence.get("local_horizontal_crs"),
            "stored_unit": evidence.get("local_stored_unit"),
            "physical_unit": evidence.get("local_physical_unit"),
            "nodata_semantics": evidence.get("local_nodata_semantics"),
        }
        if not all(map(populated, delivered.values())):
            continue
        if evidence.get("local_vertical_crs") != product["vertical_crs"] or (
            evidence.get("local_vertical_reference") != product["vertical_reference"]
        ):
            continue
        if path == "P3S":
            linked = evidence.get("local_sha256") == local_sha or (
                evidence.get("custody_local_sha256") == local_sha
                and populated(evidence.get("delivery_id"))
                and evidence.get("custody_delivery_id") == evidence["delivery_id"]
            )
            authenticated = (
                evidence.get("authority_verified") is True
                and linked
                and evidence.get("source_horizontal_crs") == product["horizontal_crs"]
                and (ids or populated(evidence.get("delivery_id")))
            )
        else:
            source_hashes = evidence.get("authenticated_tile_sha256", {})
            authenticated = (
                evidence.get("official_manifest_authenticated") is True
                and evidence.get("historical_process_authenticated") is True
                and evidence.get("vertical_reference_preserved") is True
                and evidence.get("target_local_sha256") == local_sha
                and valid_sha(evidence.get("frozen_contract_sha256"))
                and ids
                and set(ids) == source_hashes.keys()
                and all(map(valid_sha, source_hashes.values()))
                and (evidence.get("reconstructed_sha256") == local_sha or exact_raster(evidence))
            )
        if authenticated:
            return {
                "grade": GRADE[path],
                "resolved": True,
                "identity": {**product, **delivered, "tile_ids": ids},
            }
    return result


def replacement_ready(record):
    resolution = record.get("resolution_m")
    return (
        record.get("official_release") is True
        and exact_version(record.get("version"))
        and record.get("bare_earth") is True
        and record.get("license_allows_proposed_research") is True
        and record.get("coverage_and_tile_identity_authenticated") is True
        and type(resolution) in {int, float}
        and 25 <= resolution <= 35
        and all(
            populated(record.get(key))
            for key in (
                "id",
                "horizontal_crs",
                "vertical_reference",
                "stored_unit",
                "physical_unit",
                "nodata_semantics",
            )
        )
    )


def decide(lineage, alternatives):
    replacement = next((row["id"] for row in alternatives if replacement_ready(row)), None)
    current = lineage["resolved"]
    if current:
        key = "CURRENT"
    elif replacement:
        key = "REPLACEMENT"
    elif lineage["grade"] == GRADE["P2"]:
        key = "SUPPLIER"
    else:
        key = "BLOCKED"
    status, next_stage = STATE[key]
    return {
        "M3_R2_STATUS": status,
        "NEXT_STAGE": next_stage,
        "CURRENT_FATHOM_USABLE_FOR_M3": current,
        "AUTHENTICATED_REPLACEMENT_AVAILABLE": replacement is not None,
        "AUTHENTICATED_REPLACEMENT_ID": replacement,
        "DEPLOYMENT_INPUT_MATCH": current,
        "MIGRATION_REQUIRED_FOR_REPLACEMENT": replacement is not None,
        "FATHOM_VERTICAL_REFERENCE_STATUS": "RESOLVED" if current else "UNRESOLVED",
    }


def geotiff_keys(path):
    """Read tag IDs and the standard short-valued GeoKeyDirectory of this classic TIFF."""
    with r1.unlocked(path).open("rb") as stream:
        header = stream.read(8)
        endian = {b"II": "<", b"MM": ">"}[header[:2]]
        version, offset = struct.unpack(f"{endian}HI", header[2:])
        require(version == 42, "EXPECTED_CLASSIC_TIFF")
        stream.seek(offset)
        size = struct.unpack(f"{endian}H", stream.read(2))[0]
        require(size <= 256, "UNEXPECTED_IFD_SIZE")
        tags = {}
        for _ in range(size):
            entry = stream.read(12)
            tag, kind, count = struct.unpack(f"{endian}HHI", entry[:8])
            tags[tag] = (kind, count, entry[8:])
        kind, count, location = tags[34735]
        require(kind == 3 and 4 <= count <= 512, "UNEXPECTED_GEOKEY_DIRECTORY")
        stream.seek(struct.unpack(f"{endian}I", location)[0])
        keys = struct.unpack(f"{endian}{count}H", stream.read(2 * count))
        require(count == 4 + keys[3] * 4, "GEOKEY_LENGTH")
        software = None
        if 305 in tags:
            kind, count, location = tags[305]
            require(kind == 2 and 0 < count <= 1024, "UNEXPECTED_TIFF_SOFTWARE_FIELD")
            if count > 4:
                stream.seek(struct.unpack(f"{endian}I", location)[0])
                location = stream.read(count)
            software = location[:count].rstrip(b"\0").decode("ascii", errors="replace")
    return {
        "tag_ids": sorted(tags),
        "creation_software": software,
        "geo_keys": [list(keys[i : i + 4]) for i in range(4, len(keys), 4)],
    }


def mosaic_metadata():
    import numpy as np
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window

    from fathom_values import SCALE_CONTRACT, FathomValues, convert_fathom_raw_to_meters

    rows = []
    with rasterio.Env(GDAL_PAM_ENABLED="NO"), rasterio.open(r1.unlocked(FATHOM)) as src:
        for row, col in ((32, 32), (1944, 2598), (3888, 5196), (5832, 7794), (7743, 10359)):
            window = Window(col, row, 3, 3)
            raw = src.read(1, window=window)
            valid = src.read_masks(1, window=window) > 0
            decoded = convert_fathom_raw_to_meters(
                FathomValues(raw, valid),
                nodata=src.nodata,
                scales=src.scales,
                offsets=src.offsets,
            )
            values = raw[decoded.valid]
            rows.append(
                {
                    "row_col": [row, col],
                    "window_shape": [3, 3],
                    "valid_count": int(values.size),
                    "valid_integer_valued_count": int(np.count_nonzero(values == np.trunc(values))),
                    "representative_valid_raw": values[:3].tolist(),
                    "zero_valid_count": int(np.count_nonzero(values == 0)),
                    "scale_applications": decoded.application_count,
                }
            )
        metadata = {
            "driver": src.driver,
            "dtypes": list(src.dtypes),
            "band_count": src.count,
            "horizontal_crs": src.crs.to_string(),
            "crs_wkt": src.crs.to_wkt(),
            "transform": list(src.transform)[:6],
            "pixel_size": list(src.res),
            "dimensions": [src.width, src.height],
            "nodata": list(src.nodatavals),
            "scales": list(src.scales),
            "offsets": list(src.offsets),
            "units": list(src.units),
            "area_or_point": src.tags().get("AREA_OR_POINT"),
            "metadata_domains": sorted(src.tag_namespaces()),
            "band_metadata_domains": sorted(src.tag_namespaces(1)),
            "dataset_tags": src.tags(),
            "compression": src.compression.name if src.compression else None,
            "block_shapes": [list(shape) for shape in src.block_shapes],
            "mask_flags": [[flag.name for flag in band] for band in src.mask_flag_enums],
            "bounds": list(src.bounds),
            "bounds_wgs84": list(transform_bounds(src.crs, "EPSG:4326", *src.bounds)),
            "raw_storage_probe": rows,
            "operational_value_policy": SCALE_CONTRACT,
            "official_stored_unit": None,
            "official_physical_unit": None,
            "technical_integer_precision_is_not_product_identity": True,
        }
    valid_count = sum(row["valid_count"] for row in rows)
    metadata["technical_integer_valued_fraction"] = (
        sum(row["valid_integer_valued_count"] for row in rows) / valid_count
    )
    return {**metadata, "tiff_ifd": geotiff_keys(FATHOM)}


SEARCH_REGEX = (
    r"mosaico_fathom|FABDEM|FathomDEM|/ *100|3857|gdalwarp|gdal_merge|gdal_translate|"
    r"gdalbuildvrt|rio merge|rasterio\.merge|\.zip|[ns][0-9]{2}[ew][0-9]{3}\.tif"
)
SAFE_SUFFIXES = {
    ".xml",
    ".json",
    ".csv",
    ".vrt",
    ".zip",
    ".tif",
    ".tiff",
    ".py",
    ".ps1",
    ".bat",
    ".cmd",
    ".md",
    ".txt",
    ".model3",
    ".qgz",
    ".log",
    ".sha256",
    ".geojson",
    ".yml",
    ".yaml",
}
PRIVATE_NAMES = re.compile(r"credential|password|secret|token|\.env|history|ssh", re.I)
PROVENANCE_NAMES = re.compile(
    r"fathom|fabdem|terrain|mosaico|mosaic|warp|merge|download|manifest|checksum|"
    r"readme|metadata|source|lineage|[ns]\d{2}[ew]\d{3}",
    re.I,
)


def eligible_path(path):
    parts = path.parts
    return not any(
        PRIVATE_NAMES.search(part)
        or part.casefold() in {"referencias", "sentinel_cache", "confirm", "m3_confirm"}
        or part.casefold().startswith("s02-i15")
        for part in parts
    )


def file_inventory():
    """Index only candidate paths. Never follow raster dependencies or directory junctions."""
    discovered, skipped = [], []
    for directory, dirs, files in os.walk(DATA):
        folder = Path(directory)
        allowed = []
        for name in sorted(dirs):
            path = folder / name
            if eligible_path(path) and not path.is_symlink() and path.resolve() == path:
                allowed.append(name)
            else:
                skipped.append(path.relative_to(DATA).as_posix())
        dirs[:] = allowed
        for name in sorted(files):
            path = folder / name
            if (
                (
                    eligible_path(path)
                    and path.suffix.casefold() in SAFE_SUFFIXES
                    and (
                        PROVENANCE_NAMES.search(name)
                        or path.suffix.casefold() in {".vrt", ".model3", ".zip"}
                    )
                )
                and not path.is_symlink()
                and path.resolve() == path
            ):
                discovered.append(path.relative_to(DATA).as_posix())
    return discovered, skipped


def local_audit(inputs):
    files, skipped = file_inventory()
    code_paths = r0.git(
        "grep",
        "-I",
        "-l",
        "-i",
        "-E",
        SEARCH_REGEX,
        "HEAD",
        "--",
        "docs",
        "scripts",
        "src",
    ).splitlines()
    code_paths = [path for path in code_paths if eligible_path(Path(path))]
    history = {
        "literal_mosaic": r0.git("log", "--all", "--format=%H", "-S" + FATHOM.name).splitlines(),
        "tool_and_product": r0.git(
            "log",
            "--all",
            "--format=%H",
            "-G",
            r"gdalwarp|gdal_merge|gdal_translate|gdalbuildvrt|rio merge|rasterio\.merge|FathomDEM",
            "--",
            "docs",
            "scripts",
            "src",
        ).splitlines(),
    }
    initial = history["literal_mosaic"][-1]
    original_log = subprocess.check_output(
        ["git", "--no-optional-locks", "show", f"{initial}:docs/V1_1_S01_ANALYSIS_LOG.md"],
        cwd=ROOT,
        encoding="utf-8",
    )
    first_matches = [
        {"line": index, "kind": "LOCAL_FILENAME_MENTION"}
        for index, line in enumerate(original_log.splitlines(), 1)
        if FATHOM.name in line
    ]
    artifacts = [
        {
            "path": FATHOM.as_posix(),
            **inputs["FATHOM"],
            "kind": "OPERATIONAL_RASTER",
            "finding": "Local byte identity and technical grid. No originating product ID.",
        },
        {
            "path": FATHOM.with_suffix(".tif.aux.xml").as_posix(),
            **inputs["FATHOM_PAM"],
            "kind": "PAM_SIDECAR",
            "finding": "Statistics/histogram only; no delivery identity.",
        },
    ]
    for key, path in LOCAL_FILES.items():
        artifacts.append({"path": path.as_posix(), **inputs[key], "kind": key})
    pam = ElementTree.parse(r1.unlocked(FATHOM.with_suffix(".tif.aux.xml")))
    pam_keys = sorted(node.attrib.get("key", "") for node in pam.findall(".//MDI"))
    consumer = read(LOCAL_FILES["derived_delivery"])
    output_name = consumer["artifact"]["filename"]
    derived = {
        "output": output_name,
        "output_sha256_reported": consumer["checksums"][output_name],
        "generated_at": consumer["generated_at"],
        "relationship": "SR export receipt; no authenticated linkage to the 30m mosaic generator",
    }
    vrt = {}
    for name in ("rs_proxy_vrt", "amapa_proxy_vrt"):
        tree = ElementTree.parse(r1.unlocked(LOCAL_FILES[name]))
        vrt[name] = {
            "sources_by_basename": sorted(
                {Path(node.text).name for node in tree.findall(".//SourceFilename") if node.text}
            ),
            "relationship": "I13C proxy-source VRT; no source files dereferenced",
        }
    earlier = read(LOCAL_FILES["source_lineage_history"])
    unlinked = read(LOCAL_FILES["unlinked_tiles_history"])
    require(
        earlier["unlinked_tiles"]["sha256"] == inputs["unlinked_tiles_history"]["sha256"],
        "I03_TILE_RECEIPT_DRIFT",
    )
    for candidate in unlinked["candidates"]:
        candidate["official_name_match_only"] = "FABDEM V1-2 filename convention"
        candidate["official_bytes_verified_in_r2"] = False
        candidate["intersects_operational_bounds"] = False
    return {
        "searched_roots": [ROOT.as_posix(), DATA.as_posix()],
        "local_inventory": files,
        "excluded_directories": skipped,
        "repo_query": SEARCH_REGEX,
        "repo_tracked_candidate_paths": code_paths,
        "git_history": history,
        "earliest_consumer_record": {
            "commit": initial,
            "path": "docs/V1_1_S01_ANALYSIS_LOG.md",
            "matches": first_matches,
        },
        "artifacts": artifacts,
        "operational_pam_metadata_keys": pam_keys,
        "downstream_sr_receipt": derived,
        "proxy_vrt": vrt,
        "i03_historical_candidates_not_reopened": unlinked["candidates"],
        "historical_source_chain": earlier["chain"],
        "official_product_family": None,
        "official_product_version": None,
        "official_source_tile_ids": [],
        "delivery_id": None,
        "reconstruction_commands_authenticated": [],
        "reconstruction": {
            "status": "UNRESOLVED",
            "attempted": False,
            "contract_frozen": False,
            "reason": "No overlapping original tiles bound to this mosaic and no historical "
            "order, warp, resampler, alignment, scale, mask or creation recipe.",
            "required_contract": [
                "ordered exact source files and hashes",
                "source and target CRS",
                "extent, resolution, alignment, resampling",
                "NoData and mask",
                "dtype, scale and offset",
                "software version and creation options",
            ],
            "target_sha256": r1.FATHOM_SHA,
            "reconstructed_sha256": None,
            "byte_identity": "NOT_TESTED",
            "scientific_identity": "NOT_TESTED",
        },
    }


def public_products():
    snapshot = {"access_date": ACCESS_DATE, "scope": "PUBLIC_PRODUCT_METADATA_ONLY"}
    return [
        {
            **snapshot,
            "id": "FATHOMDEM_AMERICAS_V1_0",
            "family": "FathomDEM",
            "version": "v1.0",
            "title": "FathomDEM v1-0 Americas",
            "publisher": "Fathom / Zenodo",
            "doi": "10.5281/zenodo.14523356",
            "issued": "2025-02-11",
            "metadata_urls": [V1_RECORD, "https://zenodo.org/records/14523356"],
            "authoritative": True,
            "official_release": True,
            "horizontal_crs": "EPSG:4326",
            "vertical_reference": "EGM2008",
            "vertical_crs": VERTICAL_EGM2008,
            "stored_unit": "cm",
            "physical_unit": "m",
            "physical_unit_note": "SI conversion of declared cm; decode exactly once.",
            "pixel_registration": "Point",
            "resolution_m": 30,
            "bare_earth": True,
            "product_type": "Terrain estimate derived from Copernicus DSM",
            "coverage": "West of 30°W and from 60°S north; geographically compatible by record.",
            "package": "GeoTIFF 1° tiles with southwest IDs in 30°×30° archives",
            "nodata_semantics": None,
            "license": "CC BY-NC-SA 4.0",
            "license_allows_proposed_research": True,
            "license_scope": "Noncommercial research subject to terms; "
            "production rights unverified.",
            "coverage_and_tile_identity_authenticated": False,
            "metadata_transport": "DataCite DOI registration HTTP 200; "
            "Zenodo direct API timed out.",
            "deployment_input_match": False,
        },
        {
            **snapshot,
            "id": "FATHOMDEM_API_V2_0",
            "family": "FathomDEM",
            "version": "v2.0",
            "title": "Global Terrain Data static layer FATHOMDEM",
            "publisher": "Fathom",
            "metadata_urls": [LAYERS, "https://api-docs.fathom.global/usage.html"],
            "authoritative": True,
            "official_release": True,
            "layer_id": "TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0",
            "horizontal_crs": None,
            "vertical_reference": None,
            "vertical_crs": None,
            "stored_unit": None,
            "physical_unit": None,
            "nodata_semantics": None,
            "product_type": "Terrain API",
            "bare_earth": True,
            "resolution_m": 30,
            "coverage": "Global terrain catalog; exact delivery not authenticated.",
            "license": "Subject to provider license",
            "access": "ACCESS_REQUIRES_CREDENTIALS",
            "coverage_and_tile_identity_authenticated": False,
            "deployment_input_match": False,
            "note": "Generic API sentinel codes and historical v2 receipts elsewhere do not "
            "authenticate the operational mosaic or the exact future delivery.",
        },
        {
            **snapshot,
            "id": "FATHOMDEM_PLUS_API_V2_0",
            "family": "FathomDEM+",
            "version": "v2.0",
            "title": "Global Terrain Data static layer FATHOMDEM_PLUS",
            "publisher": "Fathom",
            "metadata_urls": [
                LAYERS,
                "https://www.fathom.global/newsroom/fathom-launches-fathomdem/",
            ],
            "authoritative": True,
            "official_release": True,
            "layer_id": "TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM_PLUS-ELEVATION-v2.0",
            "horizontal_crs": None,
            "vertical_reference": None,
            "vertical_crs": None,
            "stored_unit": None,
            "physical_unit": None,
            "nodata_semantics": None,
            "product_type": "Terrain API with local high-resolution source fusion",
            "bare_earth": True,
            "resolution_m": 30,
            "coverage": "Global terrain catalog",
            "license": "Subject to provider license",
            "access": "ACCESS_REQUIRES_CREDENTIALS",
            "coverage_and_tile_identity_authenticated": False,
            "deployment_input_match": False,
        },
        {
            **snapshot,
            "id": "FABDEM_BRISTOL_V1_2",
            "family": "FABDEM",
            "version": "V1-2",
            "title": "FABDEM V1-2",
            "publisher": "University of Bristol",
            "doi": "10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn",
            "issued": "2023-01-17",
            "metadata_urls": [
                "https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/",
                BRISTOL,
                BRISTOL + "FABDEM-V1-2%20Changelog.pdf",
                BRISTOL + "FABDEM_v1-2_tiles.geojson",
            ],
            "authoritative": True,
            "official_release": True,
            "horizontal_crs": "EPSG:4326",
            "vertical_reference": None,
            "vertical_crs": None,
            "stored_unit": None,
            "physical_unit": None,
            "nodata_semantics": None,
            "note": "Release catalog and changelog authenticate product and Copernicus 2021_1 "
            "upstream. Exact release-specific vertical/encoding/NoData receipt still required.",
            "bare_earth": True,
            "resolution_m": 30,
            "pixel_registration": "Point",
            "coverage": "Global land, 1 arc-second; relevant archives are listed by Bristol.",
            "product_type": "Terrain estimate with forest/building bias corrections",
            "license": "CC BY-NC-SA 4.0",
            "license_allows_proposed_research": True,
            "coverage_and_tile_identity_authenticated": False,
            "regional_archive_names_and_catalog_bytes": {
                "S30W050-S20W040_FABDEM_V1-2.zip": 1097127704,
                "S30W060-S20W050_FABDEM_V1-2.zip": 2135111799,
            },
            "published_index_screen": {
                "entries": 19011,
                "metadata_response_bytes": 5704630,
                "metadata_response_sha256": (
                    "1a624cd20fc888f38903c253c1a845c538cd2906bac82f812e040a4f08ed3f00"
                ),
                "intersecting_polygon_ids": [
                    f"S{lat:03}W{lon:03}" for lat in (26, 27, 28) for lon in (52, 51, 50, 49)
                ],
                "interpretation": "Positive polygon intersection with operational WGS84 bounds. "
                "Catalog geometry does not authenticate pixel support or tile bytes.",
                "archive_alias_note": "GeoJSON zipfile_name has S-20 where Bristol directory "
                "listing has S20. Preserve directory names as published without treating "
                "this as a verified delivery checksum.",
            },
            "deployment_input_match": False,
        },
        {
            **snapshot,
            "id": "COPDEM_GLO30_DGED_2022_1",
            "family": "Copernicus DEM",
            "version": "2022_1",
            "title": "Copernicus DEM GLO-30 DGED",
            "publisher": "Copernicus / ESA / Airbus",
            "metadata_urls": [
                COPDEM,
                "https://dataspace.copernicus.eu/sites/default/files/media/files/2024-06/geo1988-copernicusdem-spe-002_producthandbook_i5.0.pdf",
                "https://land.copernicus.eu/en/technical-library/algorithm-theoretical-basis-document-high-resolution-ice-products-europe/%40%40download/file",
            ],
            "authoritative": True,
            "official_release": True,
            "horizontal_crs": "WGS84-G1150 / EPSG:4326",
            "vertical_reference": "EGM2008",
            "vertical_crs": VERTICAL_EGM2008,
            "stored_unit": "m",
            "physical_unit": "m",
            "nodata_semantics": None,
            "coverage": "Global product; exact DGED delivery coverage and masks not tested.",
            "product_type": "DSM with vegetation and structures, explicit control only",
            "bare_earth": False,
            "resolution_m": 30,
            "license": "Copernicus DEM GLO-30 license with attribution requirements",
            "coverage_and_tile_identity_authenticated": False,
            "deployment_input_match": False,
        },
    ]


def hardware_audit():
    import platform
    import shutil

    import torch

    nvidia = shutil.which("nvidia-smi")
    devices = r1.gpu_inventory()
    cuda_driver = None
    if nvidia:
        summary = subprocess.run([nvidia], capture_output=True, text=True, check=False, timeout=10)
        match = re.search(r"CUDA Version:\s*(\d+\.\d+)", summary.stdout)
        cuda_driver = match[1] if match else None
    candidates = []
    for base in (ROOT, DATA):
        for path in sorted(base.iterdir()):
            if (
                path.is_dir()
                and path.resolve() == path
                and re.search(
                    r"venv|conda|cuda",
                    path.name,
                    re.I,
                )
                and path.name != ".venv"
            ):
                candidates.append(path.as_posix())
    for key in ("CONDA_PREFIX", "UV_PROJECT_ENVIRONMENT", "VIRTUAL_ENV"):
        value = os.environ.get(key)
        if value:
            path = Path(value).resolve()
            if (
                path != (ROOT / ".venv").resolve()
                and (path.is_relative_to(ROOT) or path.is_relative_to(DATA))
                and eligible_path(path)
            ):
                candidates.append(path.as_posix())
    previous = read(r1.OUT / "a1_memory_probe.json")
    row = previous["rows"][0]
    checks = []
    for name in sorted(set(candidates)):
        python = Path(name) / "Scripts/python.exe"
        if not python.is_file():
            python = Path(name) / "python.exe"
        if python.is_file():
            probe = subprocess.run(
                [
                    str(r1.unlocked(python)),
                    "-B",
                    "-c",
                    "import torch; print(torch.__version__); print(torch.cuda.is_available())",
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
            checks.append(
                {
                    "path": name,
                    "torch_check_exit": probe.returncode,
                    "torch_check_stdout": probe.stdout.splitlines(),
                }
            )
    return {
        "system_architecture": platform.machine(),
        "os": platform.system(),
        "gpu_inventory": devices,
        "driver_reported_cuda_compatibility": cuda_driver,
        "project_python": platform.python_version(),
        "project_torch": torch.__version__,
        "project_torch_cuda_build": torch.version.cuda,
        "project_torch_cuda_available": torch.cuda.is_available(),
        "isolated_env_search_scope": [ROOT.as_posix(), DATA.as_posix()],
        "isolated_env_candidate_paths": sorted(set(candidates)),
        "isolated_env_checks": checks,
        "isolated_cuda_environment_found": any(
            check["torch_check_stdout"][-1:] == ["True"] for check in checks
        ),
        "gpu_memory_probe_status": "PENDING_ISOLATED_ENVIRONMENT",
        "a1_paired_memory_status": "PENDING",
        "probe_performed": False,
        "r1_a1_cpu_fp32_batch1": {
            "width": previous["width"],
            "blocks": previous["blocks"],
            "parameters": previous["parameter_count"],
            "shape": row["shape"],
            "forward": row["forward"],
            "backward": row["backward"],
            "optimizer_allocation": row["optimizer_allocation"],
        },
        "packages_installed_or_modified": False,
    }


def execution_contract():
    return {
        "BASELINE_HEAD": HEAD,
        "M3_R1_RESULT_SHA256": R1_SHA,
        "M3_RETRAINING_DESIGN_SHA256": DESIGN_SHA,
        "LOCAL_FATHOM_SHA256": r1.FATHOM_SHA,
        "allowed_search_roots": [ROOT.as_posix(), DATA.as_posix(), "repository git refs"],
        "excluded": [
            "PEC values and folders",
            "I15 targets",
            "M3_CONFIRM",
            "credentials and private history",
            "unrelated user files",
        ],
        "hypotheses": ["H_FATHOM_V1", "H_FATHOM_V2", "H_FABDEM", "OTHER"],
        "evidence_grading": GRADE,
        "reconstruction_policy": "Authenticate official exact tiles and recover/freeze the "
        "historical process before any attempt. Require exact byte or raster identity. "
        "No fitting of offsets, resamplers or alignment.",
        "download_policy": {
            "official_rasters_or_archives_downloaded": [],
            "metadata_only_web_discovery": True,
            "eligible_future_location": (DATA / "S02-I16A-M3-R2/provenance").as_posix(),
            "require_concrete_test_and_license": True,
            "bulk_download_permitted": False,
        },
        **ISOLATION,
    }


def build_result(inputs, execution):
    local = local_audit(inputs)
    local["mosaic_metadata"] = mosaic_metadata()
    hardware = hardware_audit()
    products = public_products()
    lineage = resolve_lineage(products[0], r1.FATHOM_SHA, compatible=True)
    local["provenance_grade"] = lineage["grade"]
    audit = {
        "public_record_scope": "Separate product documentation from byte lineage.",
        "hypotheses": {
            "H_FATHOM_V1": {
                "status": "PARTIALLY_SUPPORTED",
                "for": "Product cm encoding, 30m class and coverage are compatible with local "
                "raw integer storage, numerical convention and footprint.",
                "against": "No delivery, tile hashes or recipe. Local Area, CRS and grid describe "
                "a possible derived mosaic rather than a published native tile.",
            },
            "H_FATHOM_V2": {
                "status": "UNRESOLVED",
                "for": "Exact v2.0 layer is published. I13C has separate proxy-source v2 records.",
                "against": "Proxy VRTs are other regions and do not link to this operational file.",
            },
            "H_FABDEM": {
                "status": "UNRESOLVED",
                "for": "Public Bristol release and retained I03 FABDEM-like filenames.",
                "against": "I03 named samples have no geographic overlap and no delivery link.",
            },
            "OTHER": {
                "status": "UNRESOLVED",
                "for": "Derived grid and integer encoding do not uniquely identify a supplier.",
                "against": "No evidence identifying an alternative original source.",
            },
        },
        "supplier_confirmation": "PENDING",
        "supplier_request_sent": False,
        "vertical_datum_estimation_from_values": False,
        "operational_raw_probe_only": True,
        "sentinel_joint_validity": "UNMEASURED",
        "high_resolution_targets_requalified": False,
        "downloaded_provenance_artifacts": [],
    }
    alternatives = [
        {
            **row,
            "replacement_ready": replacement_ready(row),
            "migration_required_if_adopted": True,
            "blocker": {
                "FATHOMDEM_AMERICAS_V1_0": "Exact needed tile/NoData receipts unavailable; Zenodo "
                "object catalog API timed out. DataCite confirms release metadata.",
                "FATHOMDEM_API_V2_0": "Requires authorized delivery and exact raster metadata.",
                "FATHOMDEM_PLUS_API_V2_0": "Requires authorized delivery "
                "and source-fusion lineage.",
                "FABDEM_BRISTOL_V1_2": "Archive/footprint catalog identified; exact tile hashes, "
                "release-specific vertical encoding and NoData not authenticated.",
                "COPDEM_GLO30_DGED_2022_1": "DSM control only; different terrain semantics.",
            }[row["id"]],
        }
        for row in products
    ]
    gpu = hardware["gpu_inventory"]["devices"]
    gpu = gpu[0] if gpu else {}
    decision = {
        **r0.CLOSURE,
        **ISOLATION,
        **decide(lineage, alternatives),
        "BASELINE_HEAD": HEAD,
        "ORIGIN_TRACKING_HEAD": HEAD,
        "M3_RETRAINING_DESIGN_SHA256": DESIGN_SHA,
        "M3_R1_RESULT_SHA256": R1_SHA,
        "R2_RESULT_SHA256": r0.R2_SHA,
        "LOCAL_FATHOM_SHA256": r1.FATHOM_SHA,
        "LOCAL_FATHOM_PROVENANCE_GRADE": lineage["grade"],
        "LOCAL_FATHOM_PRODUCT_FAMILY": local["official_product_family"],
        "LOCAL_FATHOM_PRODUCT_VERSION": local["official_product_version"],
        "LOCAL_FATHOM_SOURCE_TILE_IDS": local["official_source_tile_ids"],
        "CURRENT_LOCAL_HORIZONTAL_CRS": local["mosaic_metadata"]["horizontal_crs"],
        "FATHOM_VERTICAL_REFERENCE": None,
        "FATHOM_VERTICAL_CRS": None,
        "FATHOM_STORED_VERTICAL_UNIT": None,
        "FATHOM_PHYSICAL_VERTICAL_UNIT": None,
        "OPERATIONAL_DECODED_VALUE_DOMAIN": "METERS_OPERATIONAL",
        "FATHOM_LINEAGE_RECONSTRUCTION_STATUS": local["reconstruction"]["status"],
        "BYTE_IDENTICAL_RECONSTRUCTION": "NOT_TESTED",
        "SCIENTIFIC_RASTER_IDENTITY": "NOT_TESTED",
        **{key: row["status"] for key, row in audit["hypotheses"].items()},
        "SUPPLIER_CONFIRMATION": audit["supplier_confirmation"],
        "A1_CPU_MEMORY_STATUS": "PASS_R1_FP32_BATCH1",
        "GPU_MODEL": gpu.get("name"),
        "GPU_VRAM": gpu.get("vram_bytes"),
        "PROJECT_TORCH_CUDA_AVAILABLE": hardware["project_torch_cuda_available"],
        "GPU_MEMORY_PROBE_STATUS": hardware["gpu_memory_probe_status"],
        "A1_PAIRED_MEMORY_STATUS": hardware["a1_paired_memory_status"],
    }
    return {
        "execution_receipt.json": execution,
        "fathom_provenance_audit.json": audit,
        "local_fathom_lineage.json": local,
        "authoritative_fathom_metadata.json": {"products": products},
        "authenticated_replacement_inventory.json": {"candidates": alternatives},
        "a1_hardware_environment_audit.json": hardware,
    }, decision


RESULT_MANIFEST = "result_manifest.json"
RESULT_SHA = "f44e660e22154c4449686866f0a0afe2514e5df79778c117dad47d12c8cbf3b8"
REPORT_SHA = "77fa7247c70c89e315118c580ebca05c26868ed6137ecc7bac4ccad83a826b0e"
ARTIFACT_NAMES = {
    "execution_receipt.json",
    "fathom_provenance_audit.json",
    "local_fathom_lineage.json",
    "authoritative_fathom_metadata.json",
    "authenticated_replacement_inventory.json",
    "a1_hardware_environment_audit.json",
}


def seal(out, inputs):
    require(out.resolve() == out and not out.exists(), "REFUSE_EXISTING_OR_REDIRECTED_RUN")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as staging:
        run = Path(staging).resolve() / out.name
        run.mkdir()
        execution = execution_contract()
        r1.write_once(run / "execution_receipt.json", execution)
        artifacts, decision = build_result(inputs, execution)
        require(set(artifacts) == ARTIFACT_NAMES, "ARTIFACT_SET_DRIFT")
        for name, payload in artifacts.items():
            if name != "execution_receipt.json":
                r1.write_once(run / name, payload)
        manifest = {
            "schema": "m3_datum_resolution_result.v1",
            "authenticated_inputs": inputs,
            "artifacts": {name: receipt(run / name) for name in ARTIFACT_NAMES},
            "decision": decision,
        }
        r1.write_once(run / RESULT_MANIFEST, manifest)
        decision = {**decision, "M3_DATUM_RESOLUTION_RESULT_SHA256": digest(encode(manifest))}
        r1.write_once(run / "decision.json", decision)
        run.rename(out)
    return decision


def verify(out, report, expected_result, expected_report, inputs):
    require(
        {path.name for path in r1.unlocked(out).iterdir()}
        == ARTIFACT_NAMES | {RESULT_MANIFEST, "decision.json"},
        "UNEXPECTED_RESULT_FILES",
    )
    manifest_path = out / RESULT_MANIFEST
    manifest_info = r1.authenticated_file(manifest_path, expected_result)
    report_info = r1.authenticated_file(report, expected_report)
    decision_path = out / "decision.json"
    decision_info = receipt(decision_path)
    manifest = read(manifest_path)
    require(manifest["schema"] == "m3_datum_resolution_result.v1", "WRONG_MANIFEST_SCHEMA")
    require(inputs == manifest["authenticated_inputs"], "INPUT_RECEIPTS_CHANGED")
    require(set(manifest["artifacts"]) == ARTIFACT_NAMES, "SEALED_ARTIFACT_SET_CHANGED")
    for name, info in manifest["artifacts"].items():
        require(receipt(out / name) == info, f"RESULT_RECEIPT_CHANGED: {name}")
    decision = read(decision_path)
    require(
        decision == {**manifest["decision"], "M3_DATUM_RESOLUTION_RESULT_SHA256": expected_result},
        "DECISION_MISMATCH",
    )
    require(
        read(out / "fathom_provenance_audit.json")["downloaded_provenance_artifacts"] == [],
        "UNEXPECTED_DOWNLOADED_PROVENANCE_ARTIFACT",
    )
    require(
        receipt(manifest_path) == manifest_info
        and receipt(report) == report_info
        and receipt(decision_path) == decision_info,
        "ARTIFACT_CHANGED_DURING_VERIFY",
    )
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "RECONSTRUCTIONS": 0,
        "MODEL_FORWARDS": 0,
        "MODEL_TRAINING": 0,
        "PEC_READS": 0,
        "I15_TARGET_READS": 0,
        "sealed_file_count": len(ARTIFACT_NAMES) + 3,
        "authenticated_input_file_count": len(inputs),
        "hash_size_mtime_receipts_match": True,
        "M3_R2_STATUS": decision["M3_R2_STATUS"],
        "M3_DATUM_RESOLUTION_RESULT_SHA256": expected_result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        inputs = authenticate()
        result = (
            verify(OUT, REPORT, RESULT_SHA, REPORT_SHA, inputs)
            if args.verify
            else seal(OUT, inputs)
        )
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"M3_R2_AUDIT_OR_AUTHENTICATION_FAILED: {exc}\n")
    print(encode(result).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
