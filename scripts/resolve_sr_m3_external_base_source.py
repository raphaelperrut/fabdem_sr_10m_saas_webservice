"""Resolve external base-terrain provenance for the isolated M3-R3 audit."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import resolve_sr_m3_vertical_reference as r2  # noqa: E402

r1, r0 = r2.r1, r2.r0
require, receipt, read = r2.require, r2.receipt, r2.read
HEAD = "8432d1256b1cb5c07ddf2beb2a86a8c458ad7686"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R3-external-source-or-provider-resolution/run01"
DEST = r2.DATA / "S02-I16A-M3-R3/fabdem_v1_2"
REPORT = r0.ROOT / "docs/V1_1_S02_M3_EXTERNAL_SOURCE_OR_PROVIDER_RESOLUTION.md"
RECORD = "https://research-information.bris.ac.uk/en/datasets/fabdem-v1-2/"
DOI = "10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn"
VERSION = "V1-2"
EXPECTED_COUNT = 12
INDEX = "FABDEM_v1-2_tiles.geojson"
INDEX_SHA = "1a624cd20fc888f38903c253c1a845c538cd2906bac82f812e040a4f08ed3f00"
METADATA = {
    INDEX: INDEX_SHA,
    "bristol_readme.txt": "5035c8bc614af0de7ae78f7ef16d19191039e55ff1129a778582c4395c68454e",
    "bristol_license.txt": "047d2259741a3ebb30d8c8a43d4ba79b5b229a069acd1d2bea49f22b297d8e98",
    "bristol_listing.html": "1a4ff2afc5b43e993cd7159f5f0fb928c7a522379b451a079be96cb07e9d2236",
}
ARCHIVES = {
    "S30W050-S20W040_FABDEM_V1-2.zip": (1097127704, '"6390b81e-4164d718"'),
    "S30W060-S20W050_FABDEM_V1-2.zip": (2135111799, '"6390b7c6-7f433877"'),
}
LOCKS = {
    "PEC_REFERENCE_VALUES_BLINDED": True,
    "PEC_REFERENCE_ELEVATION_READS": 0,
    "I15_CLOSED": True,
    "I15_TARGET_READS": 0,
    "I15_NEW_FORWARDS": 0,
    "M3_CONFIRM_SEALED": True,
    "M3_CONFIRM_READS": 0,
    "REAL_MODEL_FORWARDS": 0,
    "REAL_MODEL_TRAINING_STEPS": 0,
    "SCIENTIFIC_OPTIMIZER_STEPS": 0,
    "PRODUCTION_CHANGE": False,
    "HEIGHT_COMPARISONS": 0,
    "CORPUS_CONSTRUCTED": False,
    "TARGETS_CONSTRUCTED": False,
}
RECEIPT = "download_receipt.json"
RESULT_KEY = "M3_EXTERNAL_SOURCE_RESOLUTION_RESULT_SHA256"
RESULT_SHA = "792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33"
REPORT_SHA = "e5f40c2a662d144713e95357311f110d47e5e6be2a6550383132953746e7c6e3"
ARTIFACTS = {
    "current_fathom_provider_evidence.json",
    "fabdem_v1_2_research_base_qualification.json",
    "fabdem_v1_2_tile_manifest.json",
    "fabdem_v1_2_coverage_audit.json",
    "base_terrain_license_audit.json",
}
TILE_ID = re.compile(r"[NS][0-9]{3}[EW][0-9]{3}")


def official_filename(tile_id):
    """The index pads latitude to three digits, while the release uses two."""
    require(TILE_ID.fullmatch(tile_id) and tile_id[1] == "0", "INVALID_TILE_ID")
    return f"{tile_id[0]}{tile_id[2:]}_FABDEM_{VERSION}.tif"


def safe_path(path):
    require(
        not any(
            re.search(r"pec|^confirm$|m3[_-]confirm", part, re.I)
            for p in (path.absolute(), path.resolve())
            for part in p.parts
        ),
        "LOCKED_PEC_OR_M3_CONFIRM_PATH",
    )
    return r1.unlocked(path)


def terrain_path(path, filename):
    path = safe_path(path)
    require(path == DEST / filename, "OUTSIDE_R3_TERRAIN_DIRECTORY")
    return path


def authenticate():
    require(r0.git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(r0.git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(r0.git("rev-parse", "@{u}") == HEAD, "WRONG_ORIGIN")
    require(not r0.git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    paths = {
        r0.OUT / "m3_retraining_design.json": r2.DESIGN_SHA,
        r1.OUT / r1.RESULT_MANIFEST: r2.R1_SHA,
        r2.OUT / r2.RESULT_MANIFEST: r2.RESULT_SHA,
        r1.FATHOM: r1.FATHOM_SHA,
        r0.CHECKPOINT: r0.M2_SHA,
    }
    inputs = {str(safe_path(path)): r1.authenticated_file(path, sha) for path, sha in paths.items()}
    for out, name, status, sha_key in (
        (r0.OUT, "m3_retraining_design.json", "PASS_DESIGN_ONLY", "M3_RETRAINING_DESIGN_SHA256"),
        (
            r1.OUT,
            r1.RESULT_MANIFEST,
            "BLOCKED_VERTICAL_REFERENCE",
            "M3_SOURCE_QUALIFICATION_RESULT_SHA256",
        ),
        (
            r2.OUT,
            r2.RESULT_MANIFEST,
            "BLOCKED_VERTICAL_REFERENCE",
            "M3_DATUM_RESOLUTION_RESULT_SHA256",
        ),
    ):
        decision = read(out / name)["decision"]
        stage = next(
            key for key in ("M3_R0_STATUS", "M3_R1_STATUS", "M3_R2_STATUS") if key in decision
        )
        require(decision[stage] == status, "WRONG_PRIOR_STAGE_STATUS")
        path = out / "decision.json"
        require(read(path) == {**decision, sha_key: paths[out / name]}, "PRIOR_DECISION_MISMATCH")
        inputs[str(path)] = receipt(path)
    prior = read(r2.OUT / "decision.json")
    require(prior["LOCAL_FATHOM_PROVENANCE_GRADE"] == r2.GRADE["P1"], "WRONG_PRIOR_GRADE")
    production = r0.ROOT / "models/deepdem_model.ckpt"
    if production.is_file():
        inputs[str(production)] = receipt(production)
    return inputs


def intersect_tiles(index, footprint):
    from shapely.geometry import shape

    rows = []
    for feature in index["features"]:
        polygon = shape(feature["geometry"])
        overlap = footprint.intersection(polygon)
        if overlap.area > 0:
            props = feature["properties"]
            ident = props["tile_name"]
            filename = f"{ident}_FABDEM_{VERSION}.tif"
            require(TILE_ID.fullmatch(ident) and props["file_name"] == filename, "WRONG_TILE_ID")
            rows.append((ident, filename, props["zipfile_name"], polygon, overlap))
    rows.sort(key=lambda row: row[0])
    require(len({row[0] for row in rows}) == EXPECTED_COUNT == len(rows), "TILE_COUNT_MISMATCH")
    return rows


def frozen_scope():
    import rasterio
    from rasterio.warp import transform_bounds
    from shapely.geometry import box

    metadata = {name: r1.authenticated_file(OUT / name, sha) for name, sha in METADATA.items()}
    index = read(OUT / INDEX)
    require(index["type"] == "FeatureCollection" and "crs" not in index, "WRONG_INDEX_SCHEMA")
    require(len(index["features"]) == 19011, "WRONG_INDEX_FEATURE_COUNT")
    with rasterio.Env(GDAL_PAM_ENABLED="NO"), rasterio.open(safe_path(r1.FATHOM)) as src:
        require(src.driver == "GTiff" and src.crs.to_epsg() == 3857, "WRONG_OPERATIONAL_GRID")
        require(src.transform.b == src.transform.d == 0, "ROTATED_OPERATIONAL_GRID")
        footprint = box(*transform_bounds(src.crs, "EPSG:4326", *src.bounds))
    rows = intersect_tiles(index, footprint)
    listing = (OUT / "bristol_listing.html").read_text(encoding="utf-8")
    tiles = []
    for ident, filename, alias, _, _ in rows:
        archive = alias.replace("-S-20", "-S20")
        require(archive in ARCHIVES and archive in listing, "UNLISTED_BRISTOL_OBJECT")
        tiles.append(
            {
                "tile_id": ident,
                "filename": filename,
                "index_archive_alias": alias,
                "archive": archive,
                "destination": str(DEST / filename),
            }
        )
    scope = {
        "HEAD": HEAD,
        "M3_R2_RESULT_SHA256": r2.RESULT_SHA,
        "dataset_record": RECORD,
        "dataset_version": VERSION,
        "doi": DOI,
        "FABDEM_V12_INTERSECTING_TILE_IDS": [tile["tile_id"] for tile in tiles],
        "expected_count": EXPECTED_COUNT,
        "archives": {
            name: {
                "url": r2.BRISTOL + name,
                "destination": str(DEST / name),
                "expected_size": ARCHIVES[name][0],
                "etag": ARCHIVES[name][1],
                "official_checksum": None,
            }
            for name in sorted({tile["archive"] for tile in tiles})
        },
        "metadata": metadata,
        "tiles": tiles,
        "archive_scope": (
            "Two complete regional containers approved explicitly. Extract frozen members only."
        ),
        **LOCKS,
    }
    return scope, footprint, rows


def check_scope(scope):
    require(
        scope["HEAD"] == HEAD and scope["M3_R2_RESULT_SHA256"] == r2.RESULT_SHA, "WRONG_BASELINE"
    )
    require(scope["dataset_version"] == VERSION and scope["doi"] == DOI, "WRONG_RELEASE")
    ids = scope["FABDEM_V12_INTERSECTING_TILE_IDS"]
    require(
        ids == sorted(set(ids))
        and len(ids) == EXPECTED_COUNT
        and ids == [tile["tile_id"] for tile in scope["tiles"]],
        "INVALID_FROZEN_IDS",
    )
    require(set(scope["archives"]) == set(ARCHIVES), "WRONG_ARCHIVE_SET")
    for name, entry in scope["archives"].items():
        require(
            entry["url"] == r2.BRISTOL + name
            and (entry["expected_size"], entry["etag"]) == ARCHIVES[name],
            "WRONG_ARCHIVE_RECEIPT",
        )
        terrain_path(Path(entry["destination"]), name)
    for tile in scope["tiles"]:
        require(TILE_ID.fullmatch(tile["tile_id"]) is not None, "INVALID_TILE_ID")
        require(tile["filename"] == f"{tile['tile_id']}_FABDEM_{VERSION}.tif", "INVALID_FILENAME")
        require(tile["archive"] in ARCHIVES, "UNAPPROVED_ARCHIVE")
        terrain_path(Path(tile["destination"]), tile["filename"])
    require(all(scope[key] == value for key, value in LOCKS.items()), "LOCK_RECEIPT_DRIFT")


def fetch_archive(item):
    name, entry = item
    path = terrain_path(Path(entry["destination"]), name)
    record_path = terrain_path(DEST / f"{name}.receipt.json", f"{name}.receipt.json")
    if path.exists():
        require(record_path.is_file(), "EXISTING_ARCHIVE_WITHOUT_ORIGINAL_RECEIPT")
        info = receipt(path)
        require(
            read(record_path) == {"file": info, "source": entry}
            and info["bytes"] == entry["expected_size"],
            "EXISTING_ARCHIVE_CHANGED",
        )
        return
    require(not record_path.exists(), "ORPHANED_ARCHIVE_RECEIPT")
    size = entry["expected_size"]
    chunk_size = 16 * 1024 * 1024
    spans = [(first, min(first + chunk_size, size) - 1) for first in range(0, size, chunk_size)]
    with TemporaryDirectory(prefix=f"{name}.ranges-", dir=DEST) as directory:
        chunks = safe_path(Path(directory))
        require(chunks.parent == DEST, "RANGE_DIRECTORY_OUTSIDE_DESTINATION")
        staging = chunks / name

        def fetch_range(span):
            first, last = span
            target = chunks / str(first)
            request = Request(
                entry["url"],
                headers={"Range": f"bytes={first}-{last}", "If-Match": entry["etag"]},
            )
            with urlopen(request, timeout=90) as response:
                require(
                    response.geturl() == entry["url"]
                    and response.status == 206
                    and response.headers["Content-Range"] == f"bytes {first}-{last}/{size}"
                    and response.headers["ETag"] == entry["etag"],
                    "UNEXPECTED_OFFICIAL_RANGE",
                )
                with target.open("xb") as stream:
                    shutil.copyfileobj(response, stream, 1024 * 1024)
            require(target.stat().st_size == last - first + 1, "INCOMPLETE_OFFICIAL_RANGE")
            return target

        with ThreadPoolExecutor(max_workers=24) as pool, staging.open("xb") as output:
            for chunk in pool.map(fetch_range, spans):
                with chunk.open("rb") as stream:
                    shutil.copyfileobj(stream, output, 1024 * 1024)
        require(staging.stat().st_size == size, "INCOMPLETE_ARCHIVE")
        staging.rename(path)
    r1.write_once(record_path, {"file": receipt(path), "source": entry})


def download():
    scope = read(OUT / RECEIPT)
    check_scope(scope)
    expected, _, _ = frozen_scope()
    require(scope == expected, "FROZEN_SCOPE_CHANGED")
    safe_path(DEST).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(fetch_archive, scope["archives"].items()))


def extract_tiles(scope):
    import hashlib

    check_scope(scope)
    archives, tiles = {}, []
    for name, entry in scope["archives"].items():
        path = terrain_path(Path(entry["destination"]), name)
        source_receipt = read(terrain_path(DEST / f"{name}.receipt.json", f"{name}.receipt.json"))
        info = receipt(path)
        require(
            source_receipt == {"file": info, "source": entry}
            and info["bytes"] == entry["expected_size"],
            "ARCHIVE_AUTHENTICATION_FAILED",
        )
        archives[name] = source_receipt
        with ZipFile(path) as archive:
            for tile in scope["tiles"]:
                if tile["archive"] != name:
                    continue
                filename = official_filename(tile["tile_id"])
                matches = [
                    member
                    for member in archive.infolist()
                    if not member.is_dir() and member.filename.rsplit("/", 1)[-1] == filename
                ]
                require(len(matches) == 1, "MISSING_OR_AMBIGUOUS_ZIP_MEMBER")
                member = matches[0]
                dest = terrain_path(DEST / filename, filename)
                with archive.open(member) as stream:
                    if dest.exists():
                        expected = hashlib.file_digest(stream, "sha256").hexdigest()
                    else:
                        staging = terrain_path(
                            DEST / f"{dest.name}.partial", f"{dest.name}.partial"
                        )
                        expected_digest = hashlib.sha256()
                        with staging.open("xb") as output:
                            while block := stream.read(1024 * 1024):
                                expected_digest.update(block)
                                output.write(block)
                        staging.rename(dest)
                        expected = expected_digest.hexdigest()
                file = receipt(dest)
                require(
                    file["sha256"] == expected and file["bytes"] == member.file_size > 0,
                    "MEMBER_AUTH_FAILED",
                )
                tiles.append(
                    {
                        **tile,
                        "index_filename": tile["filename"],
                        "filename": filename,
                        "destination": str(dest),
                        "file": file,
                        "archive_member": member.filename,
                        "archive_crc32": f"{member.CRC:08x}",
                        "archive_sha256": info["sha256"],
                    }
                )
    return archives, sorted(tiles, key=lambda tile: tile["tile_id"])


def raster_inventory(src, path):
    def domains(band):
        return {
            domain: src.tags(band, ns=domain or None)
            for domain in ["", *sorted(src.tag_namespaces(band))]
        }

    return {
        "driver": src.driver,
        "dtype": src.dtypes[0],
        "band_count": src.count,
        "crs": src.crs.to_string() if src.crs else None,
        "crs_wkt": src.crs.to_wkt() if src.crs else None,
        "transform": list(src.transform)[:6],
        "resolution_degrees": list(src.res),
        "width": src.width,
        "height": src.height,
        "nodata": src.nodata,
        "scale": src.scales[0],
        "offset": src.offsets[0],
        "band_unit": src.units[0],
        "area_or_point": src.tags().get("AREA_OR_POINT"),
        "compression": src.compression.value if src.compression else None,
        "block_shape": list(src.block_shapes[0]),
        "geotiff_tags": r2.geotiff_keys(path),
        "gdal_metadata_domains": {"dataset": domains(0), "band_1": domains(1)},
        "mask_flags": [flag.name for flag in src.mask_flag_enums[0]],
    }


def valid_tile(tile, expected):
    metadata = tile.get("raster") or {}
    info = tile.get("file") or {}
    return (
        tile.get("tile_id") == expected["tile_id"]
        and tile.get("filename") == official_filename(expected["tile_id"])
        and tile.get("archive") == expected["archive"]
        and r2.valid_sha(info.get("sha256"))
        and info.get("bytes", 0) > 0
        and metadata.get("driver") == "GTiff"
        and metadata.get("band_count") == 1
        and metadata.get("width", 0) > 0
        and metadata.get("height", 0) > 0
        and r2.populated(metadata.get("crs"))
    )


def homogeneous(tiles):
    import math

    keys = (
        "driver",
        "dtype",
        "band_count",
        "crs",
        "nodata",
        "scale",
        "offset",
        "band_unit",
        "area_or_point",
        "compression",
        "resolution_degrees",
    )
    first = tiles[0]["raster"]
    for tile in tiles:
        row = tile["raster"]
        if not all(row[key] == first[key] for key in keys):
            return False
        if not (
            tile["filename"] == official_filename(tile["tile_id"])
            and tile["archive"].endswith(f"_FABDEM_{VERSION}.zip")
            and row["crs"] == "EPSG:4326"
            and row["area_or_point"] == "Point"
            and row["compression"] == "DEFLATE"
            and row["gdal_metadata_domains"]["dataset"].get("IMAGE_STRUCTURE", {}).get("PREDICTOR")
            == "2"
            and re.match(
                r"FABDEM v1-2\b",
                row["gdal_metadata_domains"]["dataset"].get("", {}).get("TITLE", ""),
                re.I,
            )
            and row["transform"][1] == row["transform"][3] == 0
            and all(
                math.isclose(step, 1 / 3600, rel_tol=0, abs_tol=1e-12)
                for step in row["resolution_degrees"]
            )
            and (row["width"], row["height"]) == (3600, 3600)
        ):
            return False
        for origin, base, step in zip(
            (row["transform"][2], row["transform"][5]),
            (first["transform"][2], first["transform"][5]),
            row["resolution_degrees"],
            strict=True,
        ):
            distance = (origin - base) / step
            if not math.isclose(distance, round(distance), rel_tol=0, abs_tol=1e-6):
                return False
        for namespaces in row["gdal_metadata_domains"].values():
            for tags in namespaces.values():
                for key, value in tags.items():
                    if (
                        key.casefold() in {"product_version", "fabdem_version", "release"}
                        and value != VERSION
                    ):
                        return False
    return True


def components(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry] if not geometry.is_empty else []
    if hasattr(geometry, "geoms"):
        return [polygon for part in geometry.geoms for polygon in components(part)]
    return []


def audit_tiles(tiles, footprint, rows):
    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.features import shapes
    from rasterio.transform import Affine
    from shapely import affinity
    from shapely.geometry import box, mapping, shape
    from shapely.ops import transform, unary_union

    equal_area = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True).transform

    def area(geometry):
        return transform(equal_area, geometry).area

    polygons, native_bounds, details = [], [], {}
    by_id = {row[0]: row[3:] for row in rows}
    native_anchor = None
    nodata_authenticated = True

    def to_geographic(geometry):
        a, b, c, d, e, f = list(native_anchor)[:6]
        return affinity.affine_transform(geometry, [a, b, d, e, c, f])

    with rasterio.Env(GDAL_PAM_ENABLED="NO", GDAL_GEOREF_SOURCES="INTERNAL"):
        for tile in tiles:
            ident = tile["tile_id"]
            path = terrain_path(Path(tile["destination"]), tile["filename"])
            with rasterio.open(path, driver="GTiff") as src:
                meta = raster_inventory(src, path)
                tile["raster"] = meta
                native = box(*src.bounds)
                published, catalog_overlap = by_id[ident]
                require(
                    max(abs(a - b) for a, b in zip(native.bounds, published.bounds, strict=True))
                    <= max(src.res) / 2 + 1e-9,
                    "RASTER_BOUNDS_CONFLICT_WITH_TILE_ID",
                )
                declared = (
                    42113 in meta["geotiff_tags"]["tag_ids"] and "nodata" in meta["mask_flags"]
                )
                nodata_authenticated &= declared and src.nodata is not None
                raw = src.read(1)
                masked = src.read_masks(1) == 0
                finite = np.isfinite(raw)
                valid = ~masked & finite
                if declared and src.nodata is not None:
                    sentinel = np.isnan(raw) if np.isnan(src.nodata) else raw == src.nodata
                    nodata_authenticated &= bool(np.array_equal(sentinel, masked))
                if native_anchor is None:
                    native_anchor = src.transform
                col, row = (~native_anchor) * (src.transform.c, src.transform.f)
                aligned = abs(col - round(col)) < 1e-6 and abs(row - round(row)) < 1e-6
                local_grid = Affine.translation(round(col), round(row))
                valid_shapes = [
                    shape(geometry)
                    for geometry, _ in shapes(
                        valid.astype("uint8"), mask=valid, connectivity=4, transform=local_grid
                    )
                ]

                tile_valid = unary_union(valid_shapes)
                polygons.extend(valid_shapes)
                native_grid = box(
                    round(col), round(row), round(col) + src.width, round(row) + src.height
                )
                native_bounds.append(native_grid)
                overlap = native.intersection(footprint)
                valid_area = area(to_geographic(tile_valid).intersection(footprint))
                intersection_area = area(overlap)
                centers_x = src.transform.c + (np.arange(src.width) + 0.5) * src.transform.a
                centers_y = src.transform.f + (np.arange(src.height) + 0.5) * src.transform.e
                west, south, east, north = footprint.bounds
                inside_x = (centers_x >= west) & (centers_x < east)
                inside_y = (centers_y >= south) & (centers_y < north)
                require(aligned, "NATIVE_PIXEL_ALIGNMENT_CONFLICT")
                details[ident] = {
                    "total_pixels": int(raw.size),
                    "nodata_pixels": int(masked.sum()),
                    "unmasked_nonfinite_pixels": int((~masked & ~finite).sum()),
                    "finite_valid_pixels": int(valid.sum()),
                    "valid_fraction": float(valid.mean()),
                    "catalog_overlap_m2": area(catalog_overlap),
                    "native_overlap_m2": intersection_area,
                    "valid_overlap_pixels_by_center": int(valid[np.ix_(inside_y, inside_x)].sum()),
                    "valid_overlap_area_m2": valid_area,
                    "valid_overlap_area_fraction": valid_area / intersection_area
                    if intersection_area
                    else None,
                }

    catalog_union = unary_union([row[3] for row in rows])
    native_union = to_geographic(unary_union(native_bounds))
    native_overlap = native_union.intersection(footprint)
    valid_overlap = to_geographic(unary_union(polygons)).intersection(native_overlap)
    holes = native_overlap.difference(valid_overlap)
    outer = footprint.difference(native_union)
    footprint_area = area(footprint)
    ordered_components = sorted((area(part) for part in components(valid_overlap)), reverse=True)
    valid_area = area(valid_overlap)
    return {
        "area_crs": "EPSG:6933",
        "fathom_footprint_wgs84": mapping(footprint),
        "fathom_footprint_area_m2": footprint_area,
        "catalog_union_footprint_wgs84": mapping(catalog_union),
        "catalog_union_area_m2": area(catalog_union),
        "catalog_intersection_m2": area(catalog_union.intersection(footprint)),
        "native_union_footprint_wgs84": mapping(native_union),
        "native_union_area_m2": area(native_union),
        "native_intersection_area_m2": area(native_overlap),
        "native_intersection_fraction": area(native_overlap) / footprint_area,
        "valid_intersection_area_m2": valid_area,
        "valid_coverage_fraction": valid_area / footprint_area,
        "outside_native_support_m2": area(outer),
        "nodata_or_nonfinite_area_m2": area(holes),
        "nodata_or_nonfinite_region_count": len(components(holes)),
        "valid_component_count": len(ordered_components),
        "largest_valid_component_area_m2": ordered_components[0] if ordered_components else 0,
        "tile_count": len(rows),
        "authenticated_tile_count": len(tiles),
        "tiles": details,
        "nodata_tag_and_mask_consistent": bool(nodata_authenticated),
        "coverage_status": (
            "QUALIFIED_TECHNICALLY_NOT_YET_SUFFICIENT_FOR_SPLITS"
            if valid_area > 0
            else "NO_VALID_SUPPORT"
        ),
        "split_requirements": (
            "R0 requires geographically separate TRAIN, DEV and CONFIRM, a recommended 2.24 km "
            "buffer, six DEV groups and eight DEV blocks, and two new CONFIRM groups and eight "
            "CONFIRM blocks of 640 by 640 pixels. Independent truth overlap was not tested."
        ),
    }


def provider_resolution(product=None, supplier=None):
    from fathom_values import SCALE_CONTRACT

    partial = bool(
        supplier
        and supplier.get("authority_verified") is True
        and product
        and product.get("authoritative") is True
        and r2.exact_version(product.get("version"))
        and r2.populated(product.get("vertical_reference"))
    )
    evidence = r2.resolve_lineage(
        product, r1.FATHOM_SHA, compatible=True, partial=partial, supplier=supplier
    )
    return {
        **evidence,
        "status": (
            "CURRENT_FATHOM_RESOLVED"
            if evidence["resolved"]
            else "CURRENT_FATHOM_PARTIALLY_RESOLVED"
            if partial
            else "CURRENT_FATHOM_PENDING_PROVIDER"
        ),
        "supplier_confirmation": "CONFIRMED" if evidence["resolved"] else "PENDING",
        "request_sent": False,
        "operational_decoder": SCALE_CONTRACT,
    }


def provider_audit():
    import os

    candidate_name = re.compile(
        r"supplier|custod|delivery|entrega|manifest|checksum|provenance|lineage|license|readme",
        re.I,
    )
    candidates = []
    for root, dirs, files in os.walk(r2.DATA):
        folder = Path(root)
        dirs[:] = [
            name
            for name in sorted(dirs)
            if name != "S02-I16A-M3-R3"
            and r2.eligible_path(folder / name)
            and not (folder / name).is_symlink()
            and (folder / name).resolve() == folder / name
            and not re.search(r"pec|m3[_-]confirm", name, re.I)
        ]
        for name in sorted(files):
            path = folder / name
            if not r2.eligible_path(path) or path.is_symlink() or path.resolve() != path:
                continue
            if path.suffix.lower() in {".eml", ".msg"} or (
                candidate_name.search(name)
                and path.suffix.lower() in {".json", ".txt", ".md", ".pdf", ".sha256", ".xml"}
            ):
                candidates.append(path.relative_to(r2.DATA).as_posix())
    r2_manifest = read(r2.OUT / r2.RESULT_MANIFEST)
    local = r2.OUT / "local_fathom_lineage.json"
    r1.authenticated_file(local, r2_manifest["artifacts"][local.name]["sha256"])
    return {
        **provider_resolution(),
        "local_sha256": r1.FATHOM_SHA,
        "local_sha_authenticated": True,
        "local_horizontal_crs": "EPSG:3857",
        "supplier_delivery_artifacts": [],
        "external_product_records": [
            {
                "authority": "Fathom",
                "record": "https://zenodo.org/records/14523356",
                "immutable_identifier": "10.5281/zenodo.14523356",
                "product": "FathomDEM Americas",
                "version": "v1.0",
                "vertical_reference": "EGM2008 / EPSG:3855",
                "unit": "cm",
                "nodata": None,
                "local_delivery_binding": None,
            },
            {
                "authority": "Fathom",
                "record": r2.LAYERS,
                "immutable_identifier": "TERRAIN-1ARCSEC-NW_OFFSET-FATHOMDEM-ELEVATION-v2.0",
                "product": "FathomDEM API",
                "version": "v2.0",
                "vertical_reference": None,
                "unit": None,
                "nodata": None,
                "local_delivery_binding": None,
            },
        ],
        "local_metadata_candidate_paths": candidates,
        "search_scope": (
            "Public product and delivery-name search, historical R2 lineage, "
            "and local delivery-metadata filename inventory."
        ),
        "blocker": "No authenticated supplier record linked to the local source chain.",
    }


def license_audit():
    return {
        "license": "CC BY-NC-SA 4.0",
        "official_release_license": r2.BRISTOL + "license.txt",
        "legal_code": "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en",
        "research_status": "COMPATIBLE_NONCOMMERCIAL",
        "training": "Compatible only for the noncommercial research purpose assessed here.",
        "redistribution": (
            "Noncommercial redistribution with attribution and license notices. "
            "ShareAlike applies when sharing adapted material."
        ),
        "attribution": (
            "Credit Bristol creators and preserve the upstream Copernicus attribution "
            "and disclaimer in the release README."
        ),
        "commercial_production": "RESTRICTED",
        "commercial_enquiries": "fabdem@fathom.global",
        "model_and_weight_redistribution": "Not adjudicated by this research base audit.",
    }


def qualify_base(facts):
    blockers = [
        label
        for key, label in (
            ("release", "UNAUTHENTICATED_RELEASE"),
            ("tile_ids", "UNAUTHENTICATED_TILE_IDS"),
            ("tile_bytes", "UNAUTHENTICATED_TILE_BYTES"),
            ("semantics", "UNDOCUMENTED_PRODUCT_SEMANTICS"),
            ("horizontal", "UNRESOLVED_HORIZONTAL_REFERENCE"),
            ("vertical", "UNRESOLVED_VERTICAL_REFERENCE"),
            ("units", "UNRESOLVED_VERTICAL_UNITS"),
            ("nodata", "UNRESOLVED_NODATA"),
            ("homogeneous", "INCONSISTENT_TILE_METADATA"),
            ("coverage", "INSUFFICIENT_VALID_COVERAGE"),
            ("reproducible", "UNREPRODUCIBLE_PROVENANCE"),
        )
        if facts.get(key) is not True
    ]
    if facts.get("license") != "COMPATIBLE_NONCOMMERCIAL":
        blockers.append("UNKNOWN_OR_INCOMPATIBLE_RESEARCH_LICENSE")
    if not blockers:
        grade = "B4_RESEARCH_BASE_FULLY_QUALIFIED"
    elif facts.get("release") and facts.get("tile_ids") and facts.get("tile_bytes"):
        grade = "B3_TILE_BYTES_AUTHENTICATED"
    elif facts.get("release") and facts.get("tile_ids"):
        grade = "B2_TILE_IDS_AUTHENTICATED"
    elif facts.get("release"):
        grade = "B1_PRODUCT_METADATA_ONLY"
    else:
        grade = "B0_UNRESOLVED"
    return {
        "grade": grade,
        "eligible": not blockers,
        "blockers": blockers,
        "status": "QUALIFIED" if not blockers else "NOT_QUALIFIED",
    }


def decide(provider, research):
    current = provider["resolved"]
    replacement = research["eligible"]
    if current:
        status = "PASS_BOTH_PATHS" if replacement else "PASS_CURRENT_FATHOM_RESOLVED"
        stage = "SOURCE_REQUALIFICATION_WITH_RESOLVED_DATUM"
    elif replacement:
        status, stage = "PASS_AUTHENTICATED_RESEARCH_BASE", "BASE_TERRAIN_MIGRATION_DESIGN"
    elif provider["supplier_confirmation"] == "PENDING":
        status, stage = (
            "BLOCKED_PENDING_PROVIDER_EVIDENCE",
            "AWAIT_OR_INGEST_FATHOM_PROVENANCE_EVIDENCE",
        )
    else:
        status, stage = "BLOCKED_NO_AUTHENTICATED_BASE", "ALTERNATIVE_BASE_SOURCE_SEARCH"
    identity = provider["identity"] or {}
    return {
        "M3_R3_STATUS": status,
        "TRACK_A_STATUS": provider["status"],
        "TRACK_A_CURRENT_FATHOM_VERDICT": provider["status"],
        "LOCAL_FATHOM_PROVENANCE_GRADE": provider["grade"],
        "LOCAL_FATHOM_SHA_AUTHENTICATED": True,
        "CURRENT_FATHOM_PRODUCT": identity.get("family", "UNRESOLVED"),
        "CURRENT_FATHOM_VERSION": identity.get("version", "UNRESOLVED"),
        "CURRENT_FATHOM_VERTICAL_REFERENCE": identity.get("vertical_reference", "UNRESOLVED"),
        "CURRENT_FATHOM_SOURCE_TILE_IDS": identity.get("tile_ids", []),
        "FATHOM_VERTICAL_REFERENCE_STATUS": "RESOLVED" if current else "UNRESOLVED",
        "CURRENT_FATHOM_USABLE_FOR_M3": current,
        "SUPPLIER_CONFIRMATION": provider["supplier_confirmation"],
        "TRACK_B_STATUS": research["status"],
        "TRACK_B_RESEARCH_BASE_VERDICT": research["status"],
        "FABDEM_RESEARCH_BASE_GRADE": research["grade"],
        "FABDEM_RESEARCH_BASE_ELIGIBLE": replacement,
        "AUTHENTICATED_REPLACEMENT_AVAILABLE": replacement,
        "AUTHENTICATED_REPLACEMENT_ID": DOI if replacement else None,
        "DEPLOYMENT_INPUT_MATCH": current and not replacement,
        "BASE_TERRAIN_MIGRATION_REQUIRED": replacement,
        "NEXT_STAGE": "S02_I16A_M3_" + stage,
    }


def collect():
    from pyproj import CRS

    require(
        not any(
            (OUT / name).exists() for name in ARTIFACTS | {"decision.json", "result_manifest.json"}
        ),
        "REFUSE_EXISTING_RESULT",
    )
    inputs = authenticate()
    scope, footprint, rows = frozen_scope()
    require(read(OUT / RECEIPT) == scope, "FROZEN_SCOPE_CHANGED")
    archives, tiles = extract_tiles(scope)
    coverage = audit_tiles(tiles, footprint, rows)
    license_record = license_audit()
    provider = provider_audit()
    expected = {tile["tile_id"]: tile for tile in scope["tiles"]}
    tile_auth = all(valid_tile(tile, expected[tile["tile_id"]]) for tile in tiles)
    tile_auth &= len({tile["tile_id"] for tile in tiles}) == EXPECTED_COUNT
    readme = (OUT / "bristol_readme.txt").read_text(encoding="utf-8")
    datum = "Vertical - EGM2008 (EPSG 3855)" in readme
    unit = CRS.from_epsg(3855).axis_info[0].unit_name
    units = (
        datum
        and unit == "metre"
        and all(
            tile["raster"]["scale"] == 1
            and tile["raster"]["offset"] == 0
            and tile["raster"]["band_unit"] in {None, "m", "metre", "meter"}
            for tile in tiles
        )
    )
    facts = {
        "release": "Title: " in readme and "FABDEM V1-2" in readme,
        "tile_ids": len(rows) == EXPECTED_COUNT,
        "tile_bytes": tile_auth,
        "semantics": "removes building and tree height biases" in readme,
        "horizontal": "Horizontal - WGS84 (EPSG 4326)" in readme
        and all(tile["raster"]["crs"] == "EPSG:4326" for tile in tiles),
        "vertical": datum,
        "units": units,
        "nodata": coverage["nodata_tag_and_mask_consistent"],
        "homogeneous": homogeneous(tiles),
        "coverage": coverage["largest_valid_component_area_m2"] > 0,
        "license": license_record["research_status"],
        "reproducible": True,
    }
    research = {
        **qualify_base(facts),
        "criteria": facts,
        "product": "FABDEM V1-2",
        "publisher": "University of Bristol",
        "doi": DOI,
        "release_date": "2023-01-17",
        "product_type": "BASE_TERRAIN_30M_CLASS",
        "upstream": "Copernicus GLO-30 2021_1",
        "processing": (
            "Removal of vegetation and building biases. "
            "Version-specific grid alignment and pixel registration."
        ),
        "horizontal_reference": "EPSG:4326",
        "vertical_reference": "EGM2008 (EPSG:3855)" if datum else None,
        "physical_unit": unit if datum else None,
        "stored_unit": unit if units else None,
        "native_grid": "Uniform 1 arc-second, PixelIsPoint",
        "nodata": {
            "verified": facts["nodata"],
            "file_declarations": [tile["raster"]["nodata"] for tile in tiles],
            "format_specification": "https://gdal.org/en/stable/drivers/raster/gtiff.html#nodata-value",
            "basis": (
                "Publisher TIFF tag 42113 and matching GDAL masks. "
                "Bristol README provides no separate numeric sentinel."
            ),
        },
        "sources": [RECORD, r2.BRISTOL + "readme.txt", r2.BRISTOL + "FABDEM-V1-2%20Changelog.pdf"],
        "index": {
            "url": r2.BRISTOL + INDEX,
            "sha256": INDEX_SHA,
            "feature_count": 19011,
            "crs": "OGC:CRS84 (longitude, latitude, WGS84)",
            "tile_id_field": "tile_name",
            "schema": {
                "geometry": "Polygon",
                "properties": ["tile_name", "file_name", "zipfile_name"],
            },
            "semantics": "Nominal 1 degree tile footprints independent of valid pixel support.",
        },
        "future_grid_feasibility": (
            "Deterministic horizontal reprojection is feasible. "
            "Freeze the target grid, mask rule and resampler in migration design."
        ),
    }
    result = {
        **decide(provider, research),
        "BASELINE_HEAD": HEAD,
        "LIVE_ORIGIN_HEAD": HEAD,
        "BASELINE_WORKTREE_CLEAN": True,
        "M3_RETRAINING_DESIGN_SHA256": r2.DESIGN_SHA,
        "M3_R1_RESULT_SHA256": r2.R1_SHA,
        "M3_R2_RESULT_SHA256": r2.RESULT_SHA,
        "LOCAL_FATHOM_SHA256": r1.FATHOM_SHA,
        "FABDEM_PRODUCT_VERSION": VERSION,
        "FABDEM_INDEX_SHA256": INDEX_SHA,
        "FABDEM_INTERSECTING_TILE_COUNT": EXPECTED_COUNT,
        "FABDEM_INTERSECTING_TILE_IDS": scope["FABDEM_V12_INTERSECTING_TILE_IDS"],
        "FABDEM_AUTHENTICATED_TILE_COUNT": len(tiles),
        "FABDEM_VERTICAL_REFERENCE_STATUS": "RESOLVED" if datum else "UNRESOLVED",
        "FABDEM_VERTICAL_REFERENCE": research["vertical_reference"],
        "FABDEM_UNIT_STATUS": "AUTHENTICATED" if units else "UNRESOLVED",
        "FABDEM_NODATA_STATUS": "AUTHENTICATED" if facts["nodata"] else "UNRESOLVED",
        "FABDEM_LICENSE_STATUS": license_record["research_status"],
        "PRODUCTION_LICENSE_STATUS": license_record["commercial_production"],
        "FABDEM_VALID_COVERAGE_STATUS": coverage["coverage_status"],
        "SENTINEL_CATALOG_FEASIBLE": True,
        "SENTINEL_JOINT_VALID_95_STATUS": "UNMEASURED",
        "A1_CPU_MEMORY_STATUS": "PASS_R1_FP32_BATCH1",
        "GPU_MEMORY_STATUS": "UNRESOLVED",
        "GPU_MEMORY_PROBE_STATUS": "PENDING_ISOLATED_ENVIRONMENT",
        **LOCKS,
    }
    artifacts = {
        "current_fathom_provider_evidence.json": provider,
        "fabdem_v1_2_research_base_qualification.json": research,
        "fabdem_v1_2_tile_manifest.json": {"archives": archives, "tiles": tiles},
        "fabdem_v1_2_coverage_audit.json": coverage,
        "base_terrain_license_audit.json": license_record,
    }
    require(authenticate() == inputs, "BASELINE_CHANGED_DURING_COLLECT")
    for name, payload in artifacts.items():
        r1.write_once(OUT / name, payload)
    files = {str(OUT / name): receipt(OUT / name) for name in ARTIFACTS | set(METADATA) | {RECEIPT}}
    for name, archive in archives.items():
        files[str(DEST / name)] = archive["file"]
        archive_receipt = DEST / f"{name}.receipt.json"
        files[str(archive_receipt)] = receipt(archive_receipt)
    files.update({tile["destination"]: tile["file"] for tile in tiles})
    manifest = {
        "schema": "m3_external_source_resolution.v1",
        "inputs": inputs,
        "files": files,
        "decision": result,
    }
    r1.write_once(OUT / "result_manifest.json", manifest)
    result[RESULT_KEY] = r2.digest(r2.encode(manifest))
    r1.write_once(OUT / "decision.json", result)
    return result


def seal_report():
    decision_path = OUT / "decision.json"
    manifest_path = OUT / "result_manifest.json"
    decision = read(decision_path)
    require(
        receipt(manifest_path)["sha256"] == decision[RESULT_KEY] == RESULT_SHA, "WRONG_RESULT_HASH"
    )
    r1.authenticated_file(safe_path(REPORT), REPORT_SHA)
    require(
        decision[RESULT_KEY] in safe_path(REPORT).read_text(encoding="utf-8"),
        "REPORT_RESULT_MISMATCH",
    )
    r1.write_once(
        OUT / "verification_receipt.json",
        {str(path): receipt(path) for path in (REPORT, decision_path, manifest_path)},
    )


def verify():
    check = OUT / "verification_receipt.json"
    check_before = receipt(check)
    outer = read(check)
    require(
        set(outer)
        == {str(path) for path in (REPORT, OUT / "decision.json", OUT / "result_manifest.json")},
        "UNEXPECTED_VERIFICATION_RECEIPT",
    )
    manifest_path = OUT / "result_manifest.json"
    manifest = read(manifest_path)
    require(manifest["schema"] == "m3_external_source_resolution.v1", "WRONG_RESULT_SCHEMA")
    decision = read(OUT / "decision.json")
    sha = receipt(manifest_path)["sha256"]
    require(sha == RESULT_SHA, "WRONG_RESULT_HASH")
    r1.authenticated_file(safe_path(REPORT), REPORT_SHA)
    require(decision == {**manifest["decision"], RESULT_KEY: sha}, "DECISION_MISMATCH")
    require(sha in safe_path(REPORT).read_text(encoding="utf-8"), "REPORT_RESULT_MISMATCH")
    require(authenticate() == manifest["inputs"], "INPUT_RECEIPTS_CHANGED")
    allowed_diagnostics = ARTIFACTS | set(METADATA) | {RECEIPT}
    scope = read(OUT / RECEIPT)
    check_scope(scope)
    allowed_terrain = (
        {str(DEST / name) for name in scope["archives"]}
        | {str(DEST / f"{name}.receipt.json") for name in scope["archives"]}
        | {str(DEST / official_filename(tile["tile_id"])) for tile in scope["tiles"]}
    )
    require(
        set(manifest["files"])
        == {str(OUT / name) for name in allowed_diagnostics} | allowed_terrain,
        "UNEXPECTED_SEALED_PATH",
    )
    require(
        {path.name for path in safe_path(OUT).iterdir()}
        == allowed_diagnostics | {check.name, "decision.json", "result_manifest.json"},
        "DIAGNOSTIC_SET_CHANGED",
    )
    require(
        {str(path) for path in safe_path(DEST).iterdir()} == allowed_terrain,
        "TERRAIN_FILE_SET_CHANGED",
    )
    files = {**manifest["files"], **outer}
    for name, expected in files.items():
        require(receipt(safe_path(Path(name))) == expected, f"SEALED_RECEIPT_CHANGED: {name}")
    require(receipt(check) == check_before, "VERIFICATION_RECEIPT_CHANGED_DURING_READ")
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "EXTRACTIONS": 0,
        "MODEL_FORWARDS": 0,
        "MODEL_TRAINING": 0,
        "PEC_READS": 0,
        "I15_TARGET_READS": 0,
        "M3_CONFIRM_READS": 0,
        "NEW_COVERAGE_COMPUTATIONS": 0,
        "sealed_file_count": len(files) + 1,
        "authenticated_input_file_count": len(manifest["inputs"]),
        "hash_size_mtime_receipts_match": True,
        RESULT_KEY: sha,
        "M3_R3_STATUS": decision["M3_R3_STATUS"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("prepare", "download", "collect", "seal-report", "verify"):
        mode.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    if args.prepare:
        authenticate()
        scope, _, _ = frozen_scope()
        r1.write_once(OUT / RECEIPT, scope)
    elif args.download:
        authenticate()
        download()
    elif args.collect:
        print(json.dumps(collect(), indent=2))
    elif args.seal_report:
        seal_report()
    else:
        print(json.dumps(verify(), indent=2))


if __name__ == "__main__":
    main()
