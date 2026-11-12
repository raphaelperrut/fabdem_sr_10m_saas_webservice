"""R12: consume official MDT LAZ on the immutable R11 grid; stop at first real gate."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import shutil
import struct
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import laspy
import numpy as np
import rasterio
import requests
from rasterio.transform import Affine
from shapely.geometry import box, shape

import build_sr_m3_geosampa_real_group as r11

HEAD = "a88c6e6858833f21cc1e5292c4242cf5939e40a5"
DATA = Path("D:/teste_fathom_SR/S02-I16A-M3-R12")
OUT = r11.ROOT / "outputs/diagnostics/S02-I16A-M3-R12-geosampa-laz-real-group-continuation/run01"
RESULT_KEY = "M3_GEOSAMPA_LAZ_REAL_GROUP_RESULT_SHA256"
RESULT_SHA = "61982d9bbd3d368d0cb8d50b5b8ce687c7a09b0a67ad5e3019bbf750f75a775f"
GROUP_ID = "M3_G01_GEOSAMPA_MDT2020_E326720_N7390300"
CHUNK = 250000
require, read, receipt, encode = r11.require, r11.read, r11.receipt, r11.encode


def save(path, value):
    """Preserve a completed stage; resumption must reproduce the same value."""
    if path.exists():
        require(path.read_bytes() == encode(value), f"IMMUTABLE_STAGE_DRIFT: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value))


def authenticate(initial=False):
    git = r11.r10.r0.git
    require(git("branch", "--show-current") == "feature/hydrology-sr-v1.1", "WRONG_BRANCH")
    for ref in ("HEAD", "origin/feature/hydrology-sr-v1.1"):
        require(git("rev-parse", ref) == HEAD, f"WRONG_{ref}")
    if initial:
        allowed = {
            "docs/V1_1_S02_M3_GEOSAMPA_LAZ_REAL_GROUP_CONTINUATION.md",
            "scripts/build_sr_m3_geosampa_laz_real_group.py",
            "tests/unit/test_sr_m3_geosampa_laz_real_group.py",
        }
        require(
            all(
                x.startswith("?? ") and x[3:] in allowed
                for x in git("status", "--porcelain").splitlines()
            ),
            "DIRTY_BASELINE",
        )
    manifest = read(r11.OUT / "result_manifest.json")
    decision = read(r11.OUT / "decision.json")
    require(
        receipt(r11.OUT / "result_manifest.json")["sha256"]
        == decision[r11.RESULT_KEY]
        == r11.RESULT_SHA,
        "R11_HASH_DRIFT",
    )
    require(
        decision == {**manifest["decision"], r11.RESULT_KEY: r11.RESULT_SHA}, "R11_DECISION_DRIFT"
    )
    require(decision["M3_R11_STATUS"] == "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD", "R11_STATUS_DRIFT")
    inputs = dict(manifest["inputs"])
    for name, expected in manifest["artifacts"].items():
        path = r11.OUT / name
        require(receipt(path) == expected, f"R11_ARTIFACT_DRIFT: {name}")
        inputs[path.as_posix()] = receipt(path)
    for path, expected in manifest["inputs"].items():
        require(receipt(Path(path)) == expected, f"R11_INPUT_DRIFT: {path}")
    for name in ("decision.json", "result_manifest.json"):
        inputs[(r11.OUT / name).as_posix()] = receipt(r11.OUT / name)
    contract = read(r11.OUT / "m3_g01_geosampa_block_contract.json")
    require(
        contract["block_id"] == "E326720_N7390300" and contract["shape"] == [640, 640],
        "FROZEN_BLOCK_DRIFT",
    )
    require(contract["affine"] == [10, 0, 326720.0, 0, -10, 7396700.0], "FROZEN_GRID_DRIFT")
    return inputs, contract


def histogram(values):
    keys, counts = np.unique(values, return_counts=True)
    return {str(int(k)): int(v) for k, v in zip(keys, counts, strict=True)}


def metadata(path, code, parent, url):
    """Decode actual original terrain points; classification is recorded, never changed."""
    las = laspy.read(path)
    header = las.header
    crs = header.parse_crs()
    vlrs = [
        {
            "user_id": v.user_id,
            "record_id": v.record_id,
            "description": v.description,
            "record_data_hex": v.record_data_bytes().hex(),
        }
        for v in header.vlrs
    ]
    keys = {}
    for v in vlrs:
        if v["record_id"] == 34735:
            payload = bytes.fromhex(v["record_data_hex"])
            entries = struct.unpack("<" + "H" * (len(payload) // 2), payload)
            for i in range(4, len(entries), 4):
                if entries[i + 1] == 0:
                    keys[str(entries[i])] = entries[i + 3]
    x, y, z = (np.asarray(getattr(las, axis)) for axis in "xyz")
    finite = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    return {
        "filename": path.name,
        "path": path.as_posix(),
        **receipt(path),
        "articulation_id": code,
        "official_url": url,
        "parent_archive": parent.as_posix(),
        "parent_archive_sha256": receipt(parent)["sha256"],
        "LAS_version": str(header.version),
        "point_format": header.point_format.id,
        "point_count": len(las.points),
        "XYZ_scale": header.scales.tolist(),
        "XYZ_offset": header.offsets.tolist(),
        "bounds": [
            float(header.mins[0]),
            float(header.mins[1]),
            float(header.maxs[0]),
            float(header.maxs[1]),
        ],
        "Z_bounds_header": [float(header.mins[2]), float(header.maxs[2])],
        "crs": crs.to_string() if crs else None,
        "WKT": crs.to_wkt() if crs else None,
        "VLR": vlrs,
        "EVLR": [
            {
                "user_id": v.user_id,
                "record_id": v.record_id,
                "description": v.description,
                "record_data_hex": v.record_data_bytes().hex(),
            }
            for v in (header.evlrs or [])
        ],
        "GeoKeys": keys,
        "horizontal_units": "metres" if keys.get("3076") == 9001 else None,
        "Z_units": "metres" if keys.get("4099") == 9001 else None,
        "vertical_lineage_VLR": [
            v["description"] for v in vlrs if v["user_id"] == "VertDatum-Geoid"
        ],
        "classification_histogram": histogram(las.classification),
        "return_number_histogram": histogram(las.return_number),
        "number_of_returns_histogram": histogram(las.number_of_returns),
        "finite_XYZ_count": int(finite.sum()),
        "nonfinite_XYZ_count": int((~finite).sum()),
        "finite_Z_count": int(np.isfinite(z).sum()),
        "nonfinite_Z_count": int((~np.isfinite(z)).sum()),
        "minimum_Z": float(z[np.isfinite(z)].min()),
        "maximum_Z": float(z[np.isfinite(z)].max()),
        "mean_point_density_per_m2_over_file_bbox": len(z)
        / ((header.maxs[0] - header.mins[0]) * (header.maxs[1] - header.mins[1])),
    }


def semantics(row, frozen):
    """Option A: official terrain-reduced MDT product, independent of LAS code 2."""
    code = row["articulation_id"]
    expected = next(
        (f for f in frozen["required_source_files"] if f["articulation_id"] == code), None
    )
    official = expected is not None and row["official_url"] == expected["url"].replace(
        "downloadIfr.aspx", "downloadArquivo.aspx"
    )
    name = row["filename"] == f"MDT_{code}_1000.laz"
    certificate = read(r11.OUT / "geosampa_2020_authoritative_product_evidence.json")
    proven = official and name and "Ground" in certificate["semantics"]
    return {
        "PASS": bool(proven),
        "method": "A_OFFICIAL_TERRAIN_REDUCED_MDT_PRODUCT" if proven else "UNPROVEN",
        "classification_histogram": row["classification_histogram"],
        "classification_code_does_not_define_this_gate": True,
        "custom_ground_classification": False,
        "certificate_sha256": certificate["source"]["sha256"],
    }


def source_gates(row, frozen):
    require(semantics(row, frozen)["PASS"], "REJECT_GEOSAMPA_LAZ_TARGET_SEMANTICS")
    require(
        row["crs"] == "EPSG:31983"
        and row["horizontal_units"] == "metres"
        and row["Z_units"] == "metres",
        "BLOCKED_GEOSAMPA_LAZ_CRS",
    )
    require(row["nonfinite_XYZ_count"] == 0, "TECHNICAL_FAILURE_NONFINITE_SOURCE_COORDINATES")
    feature_data = read(r11.DATA / "receipts/articulation_2020.geojson")
    sheet = next(
        shape(f["geometry"])
        for f in feature_data["features"]
        if f["properties"]["cd_quadricula"] == row["articulation_id"]
    )
    require(sheet.intersects(box(*row["bounds"])), "TECHNICAL_FAILURE_SOURCE_SHEET_MISMATCH")


def probe_existing(frozen):
    entry = read(r11.OUT / "m3_g01_geosampa_source_manifest.json")["archives"][0]
    parent = Path(entry["path"])
    member = entry["members"][0]
    path = DATA / "geosampa/source" / member["member_path"]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(parent) as archive, path.open("xb") as stream:
            stream.write(archive.read(member["member_path"]))
    require(receipt(path)["sha256"] == member["sha256"], "R11_LAZ_BYTES_DRIFT")
    row = metadata(path, entry["articulation_id"], parent, entry["url"])
    row["terrain_semantics"] = semantics(row, frozen)
    save(DATA / "receipts/first_laz_probe_authenticated.json", row)
    source_gates(row, frozen)
    return row


def rasterization_contract(frozen):
    return {
        "schema": "official_mdt_laz_1m_support_to_t10.v1",
        "HEAD": HEAD,
        "R11_result_sha256": r11.RESULT_SHA,
        "block_id": frozen["block_id"],
        "grid_contract_sha256": receipt(r11.OUT / "m3_g01_geosampa_block_contract.json")["sha256"],
        "support_grid_m": 1,
        "support_cell_rule": (
            "All official MDT points in half-open XY cell; arithmetic mean of finite physical Z; "
            ">=1 point makes support cell valid"
        ),
        "T10_cell_rule": (
            "Equal-area mean of valid 1m support-cell means; "
            "valid iff at least 95 of 100 occupied; invalid is NaN"
        ),
        "required_occupied_support_cells": 95,
        "support_cells_per_T10_cell": 100,
        "group_required_valid_fraction": 0.95,
        "orientation": "north up",
        "boundary_convention": (
            "xmin<=x<xmax and ymin<=y<ymax; floor indexing from southwest, "
            "then reverse rows to north-up"
        ),
        "source_order": (
            "articulation ID lexicographic, native point-record order, chunks of 250000"
        ),
        "precision": "float64 sum/means; uint32 support-cell counts; float64 GeoTIFF",
        "classification_filter": None,
        "deduplication": None,
        "points_consumed_once_per_source": True,
        "gap_fill": False,
        "extrapolation": False,
        "FABDEM_fill": False,
        "raster_0_50m_created": False,
        "target_centering": False,
        "fitted_offset": False,
        "scale_physical_Z": 1.0,
        "round_decimals": None,
        "R0_adapter_override": (
            "Explicit R12 point-support occupancy 95/100 supersedes R0 full-area "
            "raster-contributor rule for this LAZ adapter only"
        ),
        "software": {
            m: importlib.metadata.version(m)
            for m in ("laspy", "lazrs", "numpy", "rasterio", "pyproj")
        },
    }


def freeze_acquisition(frozen, first):
    save(DATA / "receipts/m3_g01_t10_rasterization_contract.json", rasterization_contract(frozen))
    save(
        DATA / "receipts/m3_g01_geosampa_laz_download_receipt.json",
        {
            "HEAD": HEAD,
            "R11_result_sha256": r11.RESULT_SHA,
            "block_id": frozen["block_id"],
            "required_articulation_ids": frozen["target_articulation_ids"],
            "required_files": [
                {
                    "articulation_id": f["articulation_id"],
                    "filename": f"MDT_{f['articulation_id']}_1000.laz",
                    "parent_filename": f["filename"],
                    "official_url": f["url"].replace("downloadIfr.aspx", "downloadArquivo.aspx"),
                    "expected_size": None,
                }
                for f in frozen["required_source_files"]
            ],
            "existing_files": [first["filename"]],
            "existing_file_sha256": first["sha256"],
            "new_files": [
                f"MDT_{c}_1000.laz"
                for c in frozen["target_articulation_ids"]
                if c != first["articulation_id"]
            ],
            "license_identity": read(r11.OUT / "geosampa_2020_authoritative_product_evidence.json")[
                "license"
            ],
            "EXTERNAL_CONTACT_ALLOWED": False,
            "source_support_margin_m": 0,
        },
    )


def acquire_one(entry, frozen):
    code = entry["articulation_id"]
    completed = DATA / "receipts/sources" / f"{code}.json"
    if completed.exists():
        row = read(completed)
        require(
            receipt(Path(row["path"])) == {k: row[k] for k in ("sha256", "bytes", "mtime_ns")},
            "LAZ_REUSE_DRIFT",
        )
        require(
            receipt(Path(row["parent_archive"]))["sha256"] == row["parent_archive_sha256"],
            "ZIP_REUSE_DRIFT",
        )
        return row
    source = DATA / "geosampa/source"
    source.mkdir(parents=True, exist_ok=True)
    parent = source / entry["parent_filename"]
    transport = DATA / "receipts/http" / f"{code}.json"
    if parent.exists():
        info = read(transport)
        require(
            receipt(parent) == {k: info[k] for k in ("sha256", "bytes", "mtime_ns")},
            "ZIP_REUSE_DRIFT",
        )
    else:
        response = requests.get(entry["official_url"], timeout=(20, 90), allow_redirects=False)
        require(
            response.status_code == 200, f"TECHNICAL_FAILURE_HTTP_{response.status_code}: {code}"
        )
        require(response.content.startswith(b"PK"), f"TECHNICAL_FAILURE_NOT_ZIP: {code}")
        with parent.open("xb") as stream:
            stream.write(response.content)
        save(
            transport,
            {
                "url": entry["official_url"],
                "final_url": response.url,
                "status": response.status_code,
                "content_type": response.headers.get("Content-Type"),
                **receipt(parent),
            },
        )
    path = source / entry["filename"]
    with ZipFile(parent) as archive:
        require(
            archive.namelist() == [entry["filename"]],
            f"REJECT_GEOSAMPA_LAZ_TARGET_SEMANTICS: {code}",
        )
        if not path.exists():
            with archive.open(entry["filename"]) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        member_sha = hashlib.sha256(archive.read(entry["filename"])).hexdigest()
        require(receipt(path)["sha256"] == member_sha, "EXTRACTED_MEMBER_DRIFT")
    row = metadata(path, code, parent, entry["official_url"])
    row["terrain_semantics"] = semantics(row, frozen)
    source_gates(row, frozen)
    save(completed, row)
    return row


def acquire_all(frozen, first):
    plan = read(DATA / "receipts/m3_g01_geosampa_laz_download_receipt.json")
    entries = [
        e for e in plan["required_files"] if e["articulation_id"] != first["articulation_id"]
    ]
    rows = [first]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, row in enumerate(pool.map(lambda e: acquire_one(e, frozen), entries), 1):
            rows.append(row)
            if i % 10 == 0 or i == len(entries):
                print(f"Authenticated LAZ {i + 1}/{len(entries) + 1}", flush=True)
    rows.sort(key=lambda r: r["articulation_id"])
    require(
        [r["articulation_id"] for r in rows] == sorted(frozen["target_articulation_ids"]),
        "SOURCE_SET_DRIFT",
    )
    save(
        DATA / "receipts/m3_g01_geosampa_laz_manifest.json",
        {
            "status": "PASS_AUTHENTICATED_OFFICIAL_MDT_LAZ",
            "sources": rows,
            "point_count": sum(r["point_count"] for r in rows),
            "required_file_count": len(rows),
        },
    )
    return rows


def accumulate_points(sums, counts, x, y, z, west, south, side):
    """Half-open support cells; no spatial filling, interpolation, or classification."""
    keep = (
        np.isfinite(x)
        & np.isfinite(y)
        & np.isfinite(z)
        & (x >= west)
        & (x < west + side)
        & (y >= south)
        & (y < south + side)
    )
    cols = np.floor(x[keep] - west).astype(np.int64)
    rows = np.floor(y[keep] - south).astype(np.int64)
    indices = rows * side + cols
    np.add.at(sums, indices, z[keep])
    np.add.at(counts, indices, 1)
    return int(keep.sum())


def reduce_support(sums, counts, side):
    occupied = counts > 0
    # In-place conversion avoids a second full 1m float64 lattice in memory.
    np.divide(sums, counts, out=sums, where=occupied)
    sums[~occupied] = 0.0
    n10 = side // 10
    occupied10 = occupied.reshape(n10, 10, n10, 10).sum(axis=(1, 3))
    mean10 = sums.reshape(n10, 10, n10, 10).sum(axis=(1, 3))
    np.divide(mean10, occupied10, out=mean10, where=occupied10 > 0)
    valid = occupied10 >= 95
    mean10[~valid] = np.nan
    point_counts = counts.reshape(n10, 10, n10, 10).sum(axis=(1, 3))
    return (
        np.flipud(mean10).copy(),
        np.flipud(valid).copy(),
        np.flipud(occupied10).copy(),
        np.flipud(point_counts).copy(),
    )


def write_tif(path, array, frozen, *, nodata=None, units=None):
    require(not path.exists(), f"DERIVED_ALREADY_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=640,
        height=640,
        count=1,
        dtype=array.dtype,
        crs=frozen["crs"],
        transform=Affine(*frozen["affine"]),
        nodata=nodata,
        compress="deflate",
        tiled=True,
    ) as dst:
        dst.write(array, 1)
        if units:
            dst.set_band_unit(1, units)
        dst.update_tags(
            block_id=frozen["block_id"],
            physical_unit=units or "count",
            rasterization_contract_sha256=receipt(
                DATA / "receipts/m3_g01_t10_rasterization_contract.json"
            )["sha256"],
        )


def rasterize(rows, frozen):
    manifest_path = DATA / "receipts/m3_g01_t10_native_manifest.json"
    if manifest_path.exists():
        manifest = read(manifest_path)
        for path, expected in manifest["outputs"].items():
            require(receipt(Path(path)) == expected, "T10_REUSE_DRIFT")
        return manifest
    contract_path = DATA / "receipts/m3_g01_t10_rasterization_contract.json"
    require(read(contract_path) == rasterization_contract(frozen), "RASTERIZATION_CONTRACT_DRIFT")
    side = 6400
    sums = np.zeros(side * side, dtype=np.float64)
    counts = np.zeros(side * side, dtype=np.uint32)
    total = 0
    for i, row in enumerate(rows, 1):
        with laspy.open(row["path"]) as reader:
            for points in reader.chunk_iterator(CHUNK):
                total += accumulate_points(
                    sums,
                    counts,
                    np.asarray(points.x),
                    np.asarray(points.y),
                    np.asarray(points.z),
                    frozen["xmin"],
                    frozen["ymin"],
                    side,
                )
        if i % 20 == 0 or i == len(rows):
            print(f"Rasterized official LAZ {i}/{len(rows)}", flush=True)
    target, valid, occupied, point_count = reduce_support(sums, counts, side)
    derived = DATA / "geosampa/derived"
    for name, array, nodata, units in (
        ("t10_native_imbituba.tif", target, np.nan, "metre"),
        ("t10_native_validity.tif", valid.astype(np.uint8), None, None),
        ("t10_support_occupied_1m_count.tif", occupied.astype(np.uint8), None, None),
        ("t10_support_valid_fraction.tif", occupied.astype(np.float64) / 100, None, "1"),
        ("t10_source_point_count.tif", point_count.astype(np.uint32), None, None),
    ):
        write_tif(derived / name, array, frozen, nodata=nodata, units=units)
    manifest = {
        "T10_NATIVE_MATERIALIZED": True,
        "vertical_reference": "Imbituba / MAPGEO2015 native physical heights",
        "physical_unit": "metres",
        "grid": {
            k: frozen[k]
            for k in ("crs", "affine", "shape", "xmin", "ymin", "xmax", "ymax", "area_m2")
        },
        "rasterization_contract_sha256": receipt(contract_path)["sha256"],
        "rasterization_contract": read(contract_path),
        "R11_grid_contract_sha256": receipt(r11.OUT / "m3_g01_geosampa_block_contract.json")[
            "sha256"
        ],
        "source_LAZ_hashes": {r["path"]: r["sha256"] for r in rows},
        "TARGET_VALID_CELL_COUNT": int(valid.sum()),
        "TARGET_TOTAL_CELL_COUNT": valid.size,
        "TARGET_VALID_FRACTION": float(valid.mean()),
        "points_inside_frozen_block": total,
        "occupied_1m_count_histogram_per_T10_cell": histogram(occupied),
        "outputs": {p.as_posix(): receipt(p) for p in sorted(derived.glob("*.tif"))},
    }
    save(manifest_path, manifest)
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in (
                    "TARGET_VALID_CELL_COUNT",
                    "TARGET_TOTAL_CELL_COUNT",
                    "TARGET_VALID_FRACTION",
                )
            }
        ),
        flush=True,
    )
    return manifest


def native_to_ellipsoidal_to_egm2008(native, n_mapgeo2015, n_egm2008, *, h_target=None):
    """Physical sign convention only; real use also needs authenticated model/operation."""
    h_sirgas = native + n_mapgeo2015
    return h_sirgas, (h_sirgas if h_target is None else h_target) - n_egm2008


def seal_target_coverage_rejection(inputs, frozen, first, native):
    require(
        native["TARGET_VALID_FRACTION"] < 0.95, "TARGET_COVERAGE_PASSED_CONTINUE_VERTICAL_STAGE"
    )
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    pending = {"status": "NOT_EXECUTED_EARLIER_TARGET_COVERAGE_GATE", "assets": []}
    artifacts = {
        "m3_g01_geosampa_laz_probe.json": first,
        "m3_g01_geosampa_laz_download_receipt.json": read(
            DATA / "receipts/m3_g01_geosampa_laz_download_receipt.json"
        ),
        "m3_g01_geosampa_laz_manifest.json": read(
            DATA / "receipts/m3_g01_geosampa_laz_manifest.json"
        ),
        "m3_g01_t10_rasterization_contract.json": read(
            DATA / "receipts/m3_g01_t10_rasterization_contract.json"
        ),
        "m3_g01_t10_native_manifest.json": native,
        "m3_g01_vertical_transform_contract.json": {
            **pending,
            "executed": False,
            "native_lineage": "SIRGAS2000 / Imbituba / MAPGEO2015; source VertDatum-Geoid VLR",
            "required_formula": (
                "h_SIRGAS2000=H_IMBITUBA+N_MAPGEO2015; H_EGM2008=h_target-N_EGM2008"
            ),
            "MAPGEO2015_acquired": False,
            "EGM2008_redownloaded": False,
            "operation_id": None,
            "operation_selection": (
                "Not reached; must resolve from actual CRS, never blindly hard-code"
            ),
            "fitted_offset": False,
            "units": "metres",
        },
        "m3_g01_fabdem_manifest.json": {
            **pending,
            "required_tile_ids": frozen["required_fabdem_tile_ids"],
            "acquisition_or_extraction": False,
            "B10_materialized": False,
        },
        "m3_g01_sentinel_manifest.json": {
            **pending,
            "R11_frozen_item_id": frozen["sentinel_item_id"],
            "R11_frozen_rule": frozen["sentinel_rule"],
            "pixels_acquired": False,
            "joint_valid_fraction": None,
        },
        "m3_g01_group_manifest.json": {
            **pending,
            "GROUP_ID": GROUP_ID,
            "GROUP_ELIGIBLE": False,
            "grid": {
                k: frozen[k]
                for k in (
                    "grid_id",
                    "crs",
                    "shape",
                    "affine",
                    "xmin",
                    "ymin",
                    "xmax",
                    "ymax",
                    "area_m2",
                )
            },
            "R11_grid_contract_sha256": native["R11_grid_contract_sha256"],
            "R11_result_sha256": r11.RESULT_SHA,
            "arrays_materialized": False,
            "preserved_upstream_assets": native["outputs"],
            "source_LAZ_hashes": native["source_LAZ_hashes"],
            "channel_order": r11.CHANNELS,
            "channel7_rule": (
                "1=B10 valid; 0=B10 invalid, independent of target and Sentinel validity"
            ),
            "R_target_rule": "T10_EGM2008 - B10_FABDEM on mutually valid cells, in metres",
            "target_centering": False,
            "target_scale_fit": False,
            "fitted_offset": False,
            "split_assignment": None,
            "gates": {
                "G1_R11_provenance": "PASS",
                "G2_official_MDT_semantics": "PASS",
                "G3_CRS_units": "PASS",
                "G4_frozen_area_grid": "PASS",
                "G5_target_valid_fraction": "FAIL",
                **dict.fromkeys(
                    (
                        "G6_vertical_transform",
                        "G7_FABDEM_provenance",
                        "G8_FABDEM_support",
                        "G9_Sentinel_joint_validity",
                    ),
                    "NOT_EXECUTED",
                ),
                "G10_acquired_scientific_bytes_authenticated": "PASS",
            },
        },
        "m3_g01_group_statistics.json": {
            "TARGET_VALID_CELL_COUNT": native["TARGET_VALID_CELL_COUNT"],
            "TARGET_TOTAL_CELL_COUNT": native["TARGET_TOTAL_CELL_COUNT"],
            "TARGET_VALID_FRACTION": native["TARGET_VALID_FRACTION"],
            "T10_EGM2008": None,
            "B10": None,
            "R_target": None,
            "diagnostic_statistics_do_not_select_block": True,
        },
    }
    fraction = native["TARGET_VALID_FRACTION"]
    reason = (
        "Preregistered >=95 occupied 1m support cells per 10m cell produced "
        f"{native['TARGET_VALID_CELL_COUNT']} valid cells of "
        f"{native['TARGET_TOTAL_CELL_COUNT']} ({fraction:.12%}); required >=95% target-valid "
        "cells. All frozen LAZ sources acquired; no gap filling, block movement or rule tuning."
    )
    decision = {
        "M3_R12_STATUS": "REJECT_GEOSAMPA_TARGET_COVERAGE",
        "reason": reason,
        "BASELINE_HEAD": HEAD,
        "BASELINE_ORIGIN": HEAD,
        "BASELINE_WORKTREE_CLEAN_OBSERVED": True,
        "M3_R11_HISTORICAL_STATUS": "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD",
        "R11_FAILURE_CLASS": "DELIVERY_ADAPTER_CONTRACT_MISMATCH",
        "R11_RESULT_SHA256": r11.RESULT_SHA,
        "OBSERVED_SOURCE_DELIVERY": "LAZ",
        "R11_EXPECTED_SOURCE_DELIVERY": "GeoTIFF",
        "PRIMARY_BLOCK_ID": frozen["block_id"],
        "GROUP_ID": GROUP_ID,
        "GROUP_ELIGIBLE": False,
        "M3_ELIGIBLE_TARGET_GROUP_COUNT": 0,
        "T10_NATIVE_MATERIALIZED": True,
        "TARGET_VALID_CELL_COUNT": native["TARGET_VALID_CELL_COUNT"],
        "TARGET_TOTAL_CELL_COUNT": native["TARGET_TOTAL_CELL_COUNT"],
        "TARGET_VALID_FRACTION": fraction,
        "ALL_REQUIRED_LAZ_AUTHENTICATED": True,
        "REQUIRED_LAZ_COUNT": len(frozen["target_articulation_ids"]),
        "T10_EGM2008_MATERIALIZED": False,
        "B10_MATERIALIZED": False,
        "FINAL_STACK_MATERIALIZED": False,
        "EXTERNAL_CONTACT_ALLOWED": False,
        "PRODUCTION_CHANGE": False,
        "GEOBASES_DEFERRED": True,
        "NEXT_STAGE": "STOP_TARGET_COVERAGE_GATE_REQUIRES_SEPARATE_SCIENTIFIC_DECISION",
        **dict.fromkeys(
            (
                "NEW_BLOCK_SELECTIONS",
                "CUSTOM_GROUND_CLASSIFICATION_RUNS",
                "REAL_MODEL_FORWARDS",
                "M3_TRAINING_STEPS",
                "OPTIMIZER_STEPS",
                "PEC_REFERENCE_ELEVATION_READS",
                "I15_TARGET_READS",
                "M3_CONFIRM_SCIENTIFIC_READS",
                "EMAILS_SENT",
                "MESSAGES_SENT",
                "PROVIDER_CONTACT_ACTIONS",
                "FABDEM_DOWNLOADS",
                "SENTINEL_PIXEL_DOWNLOADS",
            ),
            0,
        ),
    }
    # Hash all real acquired scientific bytes plus stage contracts and HTTP receipts.
    for path in sorted(DATA.rglob("*")):
        if path.is_file():
            inputs[path.as_posix()] = receipt(path)
    OUT.mkdir(parents=True)
    for name, value in artifacts.items():
        save(OUT / name, value)
    manifest = {
        "schema": "m3_geosampa_laz_real_group_continuation.v1",
        "decision": decision,
        "artifacts": {name: receipt(OUT / name) for name in artifacts},
        "inputs": inputs,
    }
    save(OUT / "result_manifest.json", manifest)
    save(
        OUT / "decision.json",
        {**decision, RESULT_KEY: receipt(OUT / "result_manifest.json")["sha256"]},
    )
    # This partial package retains the actual target, never claims a completed group.
    package = DATA / "group" / GROUP_ID
    save(package / "m3_g01_group_manifest.json", artifacts["m3_g01_group_manifest.json"])
    save(package / "decision.json", read(OUT / "decision.json"))
    return read(OUT / "decision.json")


def verify(out=OUT):
    """Offline/read-only: hash bytes and check identities, never decode LAZ or rasterize."""
    authenticate()
    manifest = read(out / "result_manifest.json")
    digest = receipt(out / "result_manifest.json")["sha256"]
    require(RESULT_SHA is not None and digest == RESULT_SHA, "RESULT_MANIFEST_DRIFT")
    decision = read(out / "decision.json")
    require((out / "decision.json").read_bytes() == encode(decision), "DECISION_BYTES_DRIFT")
    require(decision == {**manifest["decision"], RESULT_KEY: digest}, "DECISION_DRIFT")
    require(
        {p.name for p in out.iterdir()}
        == set(manifest["artifacts"]) | {"decision.json", "result_manifest.json"},
        "OUTPUT_SET_DRIFT",
    )
    for name, expected in manifest["artifacts"].items():
        require(receipt(out / name) == expected, f"ARTIFACT_DRIFT: {name}")
    for path, expected in manifest["inputs"].items():
        require(receipt(Path(path)) == expected, f"INPUT_DRIFT: {path}")
    frozen = read(r11.OUT / "m3_g01_geosampa_block_contract.json")
    sources = read(out / "m3_g01_geosampa_laz_manifest.json")
    native = read(out / "m3_g01_t10_native_manifest.json")
    require(
        [r["articulation_id"] for r in sources["sources"]]
        == sorted(frozen["target_articulation_ids"]),
        "SOURCE_SET_DRIFT",
    )
    require(
        native["source_LAZ_hashes"] == {r["path"]: r["sha256"] for r in sources["sources"]},
        "SOURCE_DERIVED_LINK_DRIFT",
    )
    contract = read(out / "m3_g01_t10_rasterization_contract.json")
    require(
        contract == read(DATA / "receipts/m3_g01_t10_rasterization_contract.json"),
        "RASTERIZATION_CONTRACT_DRIFT",
    )
    require(
        native["rasterization_contract_sha256"]
        == receipt(out / "m3_g01_t10_rasterization_contract.json")["sha256"],
        "TRANSFORM_CONTRACT_IDENTITY_DRIFT",
    )
    arrays = {}
    for name in (
        "t10_native_imbituba",
        "t10_native_validity",
        "t10_support_occupied_1m_count",
        "t10_support_valid_fraction",
        "t10_source_point_count",
    ):
        path = DATA / "geosampa/derived" / (name + ".tif")
        require(native["outputs"][path.as_posix()] == receipt(path), "DERIVED_FILE_DRIFT")
        with rasterio.open(path) as src:
            require(
                src.shape == (640, 640)
                and list(src.transform)[:6] == frozen["affine"]
                and src.crs.to_epsg() == 31983,
                "RASTER_GRID_DRIFT",
            )
            arrays[name] = src.read(1)
            if name == "t10_native_imbituba":
                require(src.units == ("metre",), "T10_UNIT_DRIFT")
    valid = arrays["t10_native_validity"]
    occupied = arrays["t10_support_occupied_1m_count"]
    require(np.array_equal(valid, occupied >= 95), "OCCUPANCY_MASK_IDENTITY_DRIFT")
    require(
        np.array_equal(arrays["t10_support_valid_fraction"], occupied.astype(np.float64) / 100),
        "SUPPORT_FRACTION_IDENTITY_DRIFT",
    )
    require(
        np.array_equal(np.isfinite(arrays["t10_native_imbituba"]), valid.astype(bool)),
        "TARGET_MASK_IDENTITY_DRIFT",
    )
    require(
        int(valid.sum())
        == native["TARGET_VALID_CELL_COUNT"]
        == decision["TARGET_VALID_CELL_COUNT"],
        "TARGET_VALID_COUNT_DRIFT",
    )
    require(
        float(valid.mean())
        == native["TARGET_VALID_FRACTION"]
        == decision["TARGET_VALID_FRACTION"]
        < 0.95,
        "TARGET_COVERAGE_GATE_DRIFT",
    )
    require(
        decision["M3_R12_STATUS"] == "REJECT_GEOSAMPA_TARGET_COVERAGE"
        and decision["GROUP_ELIGIBLE"] is False
        and decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0,
        "ELIGIBILITY_DRIFT",
    )
    package = DATA / "group" / GROUP_ID
    require(
        read(package / "m3_g01_group_manifest.json") == read(out / "m3_g01_group_manifest.json")
        and read(package / "decision.json") == decision,
        "PARTIAL_PACKAGE_DRIFT",
    )
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "LAZ_DECODES": 0,
        "RASTER_RECOMPUTATIONS": 0,
        "EXTRACTIONS": 0,
        "authenticated_source_count": len(sources["sources"]),
        "authenticated_input_count": len(manifest["inputs"]),
        "GROUP_ARRAYS_VERIFIED": False,
        "M3_R12_STATUS": decision["M3_R12_STATUS"],
        RESULT_KEY: digest,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acquire", action="store_true")
    parser.add_argument("--rasterize", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(encode(verify()).decode())
        return
    inputs, frozen = authenticate(initial=True)
    require(not OUT.exists(), "SEALED_RUN_ALREADY_EXISTS_USE_VERIFY")
    first = probe_existing(frozen)
    freeze_acquisition(frozen, first)
    rows = acquire_all(frozen, first)
    if args.acquire:
        return
    native = rasterize(rows, frozen)
    if args.rasterize:
        return
    print(encode(seal_target_coverage_rejection(inputs, frozen, first, native)).decode())


if __name__ == "__main__":
    main()
