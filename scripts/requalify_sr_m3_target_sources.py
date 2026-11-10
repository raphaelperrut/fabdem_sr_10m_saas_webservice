"""Audit R5 target eligibility and seal technical support evidence."""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from collections import defaultdict
from contextlib import ExitStack
from math import ceil, floor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import design_sr_m3_base_terrain_migration as r4  # noqa: E402

r0, r1, r3 = r4.r0, r4.r1, r4.r3
require, encode, digest = r4.require, r4.encode, r4.digest
HEAD = "2d37a2a57301f23b16c8ddf82d29e249cf01c494"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R5-target-source-requalification/run01"
RESULT_KEY = "M3_TARGET_SOURCE_REQUALIFICATION_RESULT_SHA256"
RESULT_SHA = "ab9aa3a896e6c044e8ead700413a5dd303212d1c6d0602987e16147c8ad00d21"
R4_DECISION_SHA = "9804f69bfadf44c0b7b013db4bfa0114fa51329824eaa143697e724819672812"
R4_HASHES = {
    r4.MIGRATION: "715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e",
    r4.GRID: "36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0",
    r4.PROVENANCE: "1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91",
}
R1_ARTIFACTS = (
    "source_inventory.json",
    "source_footprints.geojson",
    "fathom_sentinel_overlap_audit.json",
)
ARTIFACTS = (
    "target_source_inventory.json",
    "target_source_groups.json",
    "target_vertical_datum_audit.json",
    "fabdem_target_support_audit.json",
    "sentinel_joint_validity_audit.json",
    "m3_train_dev_confirm_feasibility.json",
)
BANDS = ("B02", "B03", "B04", "B08")
MIN_FRACTION = 0.95
BUFFER_M = 2240
MAX_PROBE_PIXELS = 2_000_000
SENTINEL_HOST = "sentinel-cogs.s3.us-west-2.amazonaws.com"
LOCKS = {**r3.LOCKS, "M3_CONFIRM_SCIENTIFIC_READS": 0, "SOURCE_MUTATIONS": 0}
NEXT = {
    "PASS_QUALIFIED_FOR_CORPUS_DESIGN": "CORPUS_DESIGN_AND_MATERIALIZATION_PREREGISTRATION",
    "BLOCKED_INSUFFICIENT_GROUP_COUNT": "TARGET_SOURCE_EXPANSION",
    "BLOCKED_VERTICAL_DATUM": "TARGET_DATUM_RESOLUTION",
    "BLOCKED_FABDEM_COVERAGE": "TARGET_SOURCE_BLOCKER_RESOLUTION",
    "BLOCKED_SENTINEL_VALIDITY": "SENTINEL_SOURCE_REDESIGN",
    "BLOCKED_LICENSE": "TARGET_SOURCE_BLOCKER_RESOLUTION",
    "BLOCKED_TARGET_SEMANTICS": "TARGET_SOURCE_BLOCKER_RESOLUTION",
    "BLOCKED_MULTIPLE_CONSTRAINTS": "TARGET_SOURCE_BLOCKER_RESOLUTION",
    "TECHNICAL_FAILURE": "TARGET_SOURCE_BLOCKER_RESOLUTION",
}


def authenticate_head():
    git = r0.git
    require(git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    require(not git("diff", "--cached", "--name-only", "HEAD", "--"), "INDEX_CHANGED")


def authenticate():
    """Authenticate exact predecessors at R5 HEAD without invoking legacy HEAD guards."""
    authenticate_head()
    receipts = {}

    def read(path, *, sha=None, sealed=None, parse=True):
        path = r3.safe_path(path)
        info = r1.receipt(path)
        require(sha is None or info["sha256"] == sha, f"SHA_MISMATCH: {path.name}")
        require(sealed is None or info == sealed, f"SEALED_INPUT_CHANGED: {path.name}")
        receipts[path] = info
        if parse:
            data = path.read_bytes()
            require(digest(data) == info["sha256"], f"INPUT_CHANGED_DURING_READ: {path.name}")
            return json.loads(data)
        return None

    design = read(r0.OUT / "m3_retraining_design.json", sha=r1.DESIGN_SHA)
    require(design["decision"]["M3_R0_STATUS"] == "PASS_DESIGN_ONLY", "WRONG_R0_STATUS")
    contracts = {
        name: read(r0.OUT / name, sha=design["contracts_sha256"][name])
        for name in ("m3_data_requirements.json", "m3_selection_contract.json")
    }
    r1_result = read(r1.OUT / "result_manifest.json", sha=r1.EXPECTED_RESULT_SHA)
    inventory, footprints, catalog = (
        read(r1.OUT / name, sealed=r1_result["artifacts"][name]) for name in R1_ARTIFACTS
    )
    r3_result = read(r3.OUT / "result_manifest.json", sha=r3.RESULT_SHA)
    require(
        r3_result["decision"]["M3_R3_STATUS"] == "PASS_AUTHENTICATED_RESEARCH_BASE",
        "WRONG_R3_STATUS",
    )
    tiles_path = r3.OUT / r4.TILES
    tiles = read(tiles_path, sealed=r3_result["files"][str(tiles_path)])
    scope_path = r3.OUT / r3.RECEIPT
    scope = read(scope_path, sealed=r3_result["files"][str(scope_path)])
    r3.check_scope(scope)
    overlay, grid, provenance = (read(r4.OUT / name, sha=sha) for name, sha in R4_HASHES.items())
    decision = read(r4.OUT / "decision.json", sha=R4_DECISION_SHA)
    require(decision["M3_R4_STATUS"] == "PASS_DESIGN_ONLY", "WRONG_R4_STATUS")
    require(
        all(
            decision[f"{Path(name).stem.upper()}_SHA256"] == sha for name, sha in R4_HASHES.items()
        ),
        "R4_DECISION_HASH_DRIFT",
    )
    require(
        overlay["historical_design_sha256"] == r1.DESIGN_SHA
        and overlay["r3_result_sha256"] == r3.RESULT_SHA
        and overlay["grid_contract"]["sha256"] == R4_HASHES[r4.GRID]
        and overlay["provenance_contract"]["sha256"] == R4_HASHES[r4.PROVENANCE]
        and provenance["source_set"] == overlay["fabdem_research_base"]["source_set"]
        and provenance["source_set"]["manifest_sha256"] == receipts[tiles_path]["sha256"]
        and provenance["source_set"]["scope_sha256"] == receipts[scope_path]["sha256"],
        "R4_LINEAGE_MISMATCH",
    )
    base = overlay["fabdem_research_base"]
    require(
        base["identity"] == grid["source_identity"] == "FABDEM_V1_2_AUTHENTICATED_12_TILE_SET"
        and base["product"] == "FABDEM"
        and base["version"] == "V1-2"
        and base["provenance"] == "B4_RESEARCH_BASE_FULLY_QUALIFIED"
        and base["vertical_reference"] == grid["vertical_reference"] == "EGM2008"
        and base["physical_units"] == grid["physical_units"] == "meters"
        and overlay["deployment_input_match"] is False
        and grid["FABDEM_DECODE_SCALE"] == 1.0
        and grid["decode_offset"] == 0.0
        and grid["round_decimals"] is None
        and grid["resampling"] == "BILINEAR"
        and grid["nodata"]["validity_policy"] == "ALL_POSITIVE_WEIGHT_NEIGHBORS_VALID"
        and grid["kernel"]["coordinate_snap_tolerance"] == 0.0
        and grid["target_grid_authority"] == "T10"
        and grid["pixel_size_meters"] == [10.0, 10.0]
        and len(overlay["channels_in_order"]) == 7,
        "R4_BASE_OR_KERNEL_MISMATCH",
    )
    require(
        sorted(tile["tile_id"] for tile in tiles["tiles"])
        == provenance["source_set"]["tile_ids"]
        == scope["FABDEM_V12_INTERSECTING_TILE_IDS"]
        and len(tiles["tiles"]) == base["authenticated_tile_count"] == 12
        and set(tiles["archives"]) == set(r3.ARCHIVES),
        "WRONG_FABDEM_SOURCE_SET",
    )
    for name, archive in tiles["archives"].items():
        path = r3.terrain_path(Path(archive["source"]["destination"]), name)
        require(archive["file"] == r3_result["files"][str(path)], "ARCHIVE_RECEIPT_DRIFT")
        read(path, sealed=archive["file"], parse=False)
    for tile in tiles["tiles"]:
        path = r3.terrain_path(Path(tile["destination"]), r3.official_filename(tile["tile_id"]))
        require(path.name == tile["filename"] == tile["archive_member"], "WRONG_FABDEM_FILENAME")
        require(tile["file"] == r3_result["files"][str(path)], "TILE_RECEIPT_DRIFT")
        require(
            tile["archive_sha256"] == tiles["archives"][tile["archive"]]["file"]["sha256"],
            "FABDEM_ARCHIVE_LINK_DRIFT",
        )
        read(path, sealed=tile["file"], parse=False)
    for path in (r1.FATHOM, r0.ROOT / "models/deepdem_model.ckpt"):
        # Byte receipts are production preservation checks, with no GDAL/model access.
        read(path, sealed=r3_result["inputs"][str(path)], parse=False)
    for path, info in receipts.items():
        if path.as_posix() in decision["authenticated_input_receipts"]:
            require(
                info == decision["authenticated_input_receipts"][path.as_posix()],
                f"R4_INPUT_RECEIPT_DRIFT: {path.name}",
            )
    return receipts, overlay, grid, tiles["tiles"], contracts, inventory, footprints, catalog


def resolution_class(meters):
    if meters is None:
        return "UNKNOWN"
    for threshold, label in ((2.5, "EXCELLENT"), (5, "GOOD"), (10, "ACCEPTABLE")):
        if 0 < meters <= threshold:
            return label
    return "INELIGIBLE"


def datum_state(source, conversion=None, *, contradictory=False, empirical_offset=False):
    state = r4.target_datum_status(source, conversion, empirical_offset=empirical_offset)
    if contradictory:
        return "CONTRADICTORY"
    return "UNRESOLVED" if state == "INELIGIBLE_DATUM" else state


def meets_support(fraction):
    return fraction is not None and fraction >= MIN_FRACTION


def joint_mask(bands):
    import numpy as np

    require(set(bands) == set(BANDS), "EXACT_FOUR_SENTINEL_BANDS_REQUIRED")
    masks = [bands[band] for band in BANDS]
    require(len({mask.shape for mask in masks}) == 1, "SENTINEL_GRID_MISMATCH")
    return np.logical_and.reduce(masks)


def qualification_path(path, role, purpose):
    require(
        purpose in {"metadata", "technical_support"}
        or (role != "CONFIRM" and purpose == "technical_validity"),
        "SCIENTIFIC_ACCESS_FORBIDDEN",
    )
    return r3.safe_path(path)


def source_gates(source, group):
    return {
        "RESOLUTION": resolution_class(source["native_resolution_m"])
        in {"EXCELLENT", "GOOD", "ACCEPTABLE"},
        "TERRAIN_SEMANTICS": source["terrain_verified"],
        "HORIZONTAL_CRS_AND_UNITS": bool(source["horizontal_crs"] and source["horizontal_units"]),
        "VERTICAL_DATUM": source["datum_state"] in {"MATCHES_EGM2008", "RESOLVABLE_TO_EGM2008"},
        "VERTICAL_UNITS": bool(source["vertical_units"]),
        "NODATA": source["nodata_verified"],
        "PROVENANCE": source["independent_native_file_authenticated"],
        "LICENSE": source["license_class"] in {"TRAINING_RESEARCH_ALLOWED", "ATTRIBUTION_REQUIRED"},
        "FABDEM": meets_support(group["fabdem_fraction"]),
        "SENTINEL": meets_support(group["sentinel_fraction"]),
        "CONTIGUOUS_JOINT_VALID_AREA": group["contiguous_usable_area_sufficient"],
    }


def source_inventory(prior):
    """Reassess the exact R1 entries, then append leads found in publisher catalogs."""
    sources = []
    reviews = {
        "SIGSC_MDT": (
            "SEPLAN/UDESC confirms 1 m and storage quantization of 0.01 m. "
            "Release-specific vertical CRS, native NoData and training terms remain unverified."
        ),
        "DUNES_BRA": (
            "Publisher supplies an ellipsoidal classified point cloud and collection polygon. "
            "Ground class 2 does not authenticate a ≤10 m DTM, its mask, or a license."
        ),
        "FLORIPA_MDT_LEAD": (
            "Municipal APP methodology identifies the SDS survey, with study-specific void and "
            "terrain edits. No independent release or complete product metadata was authenticated."
        ),
        "GEOSAMPA_LIDAR_2017": (
            "The cataloged LAZ product has ground class 2 and GPLv3. The separately distributed "
            "municipal MDT is not the R1 product. Both are outside the frozen FABDEM scope."
        ),
        "PE3D_MDT": (
            "State mapping scales do not establish native DTM pixel size or vertical CRS. "
            "The state boundary is disjoint from the authenticated FABDEM tiles."
        ),
    }
    require({row["id"] for row in prior} == set(reviews), "WRONG_R1_SOURCE_INVENTORY")
    fields = (
        "id",
        "group_id",
        "publisher",
        "region",
        "version",
        "acquisition",
        "product_type",
        "native_resolution_m",
        "horizontal_crs",
        "horizontal_units",
        "vertical_reference",
        "vertical_units",
        "terrain_regimes",
        "source_urls",
    )
    for row in prior:
        key = row["id"]
        sources.append(
            {
                **{field: row[field] for field in fields},
                "origin": "SEALED_R1_REASSESSED",
                "review": reviews[key],
                "terrain_verified": key in {"SIGSC_MDT", "FLORIPA_MDT_LEAD", "PE3D_MDT"},
                "license_class": "ATTRIBUTION_REQUIRED"
                if key == "GEOSAMPA_LIDAR_2017"
                else "UNCLEAR",
                "license_notes": row["license_notes"],
                "footprint_kind": row["footprint_kind"],
                "temporal_risk": "HIGH" if key == "DUNES_BRA" else "MEDIUM",
                "hydro_semantics": "UNKNOWN",
            }
        )
    sources.extend(
        (
            {
                "id": "BLUMENAU_MDT_2022_2023",
                "group_id": "BLUMENAU_MUNICIPAL_LIDAR_2022_2023",
                "origin": "R5_PUBLISHER_CATALOG",
                "publisher": "Prefeitura Municipal de Blumenau",
                "region": "Blumenau, Santa Catarina",
                "version": "2022/2023 urban and rural municipal release",
                "acquisition": "2022–2023 municipal airborne laser survey",
                "product_type": "DTM",
                "terrain_verified": True,
                "native_resolution_m": None,
                "horizontal_crs": None,
                "horizontal_units": None,
                "vertical_reference": None,
                "vertical_units": None,
                "license_class": "UNCLEAR",
                "license_notes": "Free access announced. Terms for training not established.",
                "footprint_kind": "NO_AUTHENTICATED_DELIVERY_GEOMETRY",
                "terrain_regimes": [],
                "temporal_risk": "UNKNOWN",
                "hydro_semantics": "UNKNOWN",
                "review": "The city publishes MDT and MDS. "
                "Catalog scales are not raster resolution.",
                "source_urls": [
                    "https://geo.blumenau.sc.gov.br/",
                    "https://admin.blumenau.sc.gov.br/secao/noticias/108647",
                ],
            },
            {
                "id": "GAROPABA_SFM_2019",
                "group_id": "USP_GAROPABA_SFM_2019_OVERLAPS_2010",
                "origin": "R5_PUBLISHER_CATALOG",
                "publisher": "USP / OpenTopography",
                "region": "Siriú dunes, Garopaba, Santa Catarina",
                "version": "OTDS.072019.32722.1",
                "acquisition": "2019 SfM-MVS Garopaba dune survey",
                "product_type": "DSM",
                "terrain_verified": False,
                "native_resolution_m": None,
                "horizontal_crs": None,
                "horizontal_units": None,
                "vertical_reference": None,
                "vertical_units": None,
                "license_class": "UNCLEAR",
                "license_notes": "Training license for an authenticated "
                "target raster not established.",
                "footprint_kind": "REPORTED_GAROPABA_OVERLAP_WITH_2010",
                "terrain_regimes": ["coastal dunes"],
                "temporal_risk": "HIGH",
                "hydro_semantics": "UNKNOWN",
                "review": "Publisher describes a surface product "
                "for the same dunes as the 2010 survey.",
                "source_urls": [
                    "https://portal.opentopography.org/dataspace/dataset?opentopoID=OTDS.072019.32722.1",
                ],
            },
        )
    )
    return [
        {
            **source,
            "resolution_class": resolution_class(source["native_resolution_m"]),
            "nodata_verified": False,
            "native_file": None,
            "native_file_status": "UNAUTHENTICATED_NO_TARGET_DOWNLOAD",
            "independent_native_file_authenticated": False,
            "production_license_status": "NOT_CLEARED",
            "seam_risk": "UNKNOWN",
        }
        for source in sources
    ]


def audit_datum(sources):
    from pyproj import __version__, network, proj_version_str
    from pyproj.transformer import TransformerGroup

    require(not network.is_network_enabled(), "PROJ_NETWORK_MUST_BE_DISABLED")
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Best transformation is not available")
        group = TransformerGroup(4979, "EPSG:4326+3855", always_xy=True, allow_ballpark=False)
    grid_name = "us_nga_egm08_25.tif"
    grids = [item for op in group.unavailable_operations for item in op.grids]
    grid_missing = any(item.short_name == grid_name and not item.available for item in grids)
    rows = {}
    for source in sources:
        source["datum_state"] = datum_state(None)
        key = source["id"]
        row = {
            "source_vertical_reference": source["vertical_reference"],
            "destination": "EGM2008 (EPSG:3855)",
            "status": source["datum_state"],
            "transformation_required": None,
            "transformation": None,
            "empirical_offset_used": False,
        }
        if key == "DUNES_BRA":
            row["transformation_required"] = True
            row["transformation"] = {
                "source_vertical_crs": "WGS 84 3D (EPSG:4979) after inverse UTM 22S",
                "destination_vertical_crs": "EGM2008 (EPSG:3855)",
                "authority": "EPSG:3858, NGA geoid via PROJ-data",
                "model": "EGM2008 2.5 arc-minute grid",
                "grid_filename": grid_name,
                "grid_version": "PROJ-data CDN release dated 2020-01-24",
                "grid_sha256": None,
                "grid_metadata": "https://cdn.proj.org/us_nga_README.txt",
                "software_and_version": f"pyproj {__version__}, PROJ {proj_version_str}",
                "direction": "WGS 84 ellipsoidal heights to EGM2008 gravity-related heights",
                "units": "m → m",
                "local_status": (
                    "REQUIRED_GRID_MISSING" if grid_missing else "GRID_BYTES_NOT_AUTHENTICATED"
                ),
                "runnable_no_ballpark_operations": len(group.transformers),
            }
        if key == "GEOSAMPA_LIDAR_2017":
            row["transformation_required"] = True
            row["note"] = "No authenticated realization-to-EGM2008 pipeline for the R1 product."
        rows[key] = row
    return rows


def transform_xy(x, y, src, dst):
    from pyproj import Transformer

    return Transformer.from_crs(src, dst, always_xy=True, allow_ballpark=False).transform(x, y)


def project(geometry, src, dst):
    from shapely.ops import transform

    return transform(lambda x, y: transform_xy(x, y, src, dst), geometry)


def grid_for(geometry, crs):
    from affine import Affine
    from pyproj import CRS

    crs_info = CRS.from_user_input(crs)
    require(
        crs_info.is_projected
        and all(axis.unit_conversion_factor == 1 for axis in crs_info.axis_info[:2]),
        "METRIC_PROJECTED_GRID_REQUIRED",
    )
    left, bottom, right, top = geometry.bounds
    col0, col1 = floor(left / 10), ceil(right / 10)
    row0, row1 = floor(bottom / 10), ceil(top / 10)
    width, height = col1 - col0, row1 - row0
    require(0 < width * height <= MAX_PROBE_PIXELS, "PROBE_SIZE_EXCEEDED")
    return {
        "width": width,
        "height": height,
        "crs": crs,
        "transform": list(Affine(10, 0, 10 * col0, 0, -10, 10 * row1))[:6],
    }


def strict_mask(u, v, lookup):
    """R4 center coordinates with no snapping and no validity renormalization."""
    import numpy as np

    i, j = np.floor(v).astype("int64"), np.floor(u).astype("int64")
    dy, dx = v - i, u - j
    valid = np.ones(u.shape, dtype=bool)
    for di, wy in enumerate((1 - dy, dy)):
        for dj, wx in enumerate((1 - dx, dx)):
            needed = (wy > 0) & (wx > 0)
            valid[needed] &= lookup(i[needed] + di, j[needed] + dj)
    return valid


class FabdemMask:
    """Read only native mask windows from the R3 tile lattice."""

    def __init__(self, tiles, contract, stack):
        from affine import Affine
        from shapely.geometry import box
        from shapely.ops import unary_union

        self.stack = stack
        self.tiles = []
        self.opened = {}
        anchor = min(tiles, key=lambda tile: tile["tile_id"])
        self.affine = Affine(*anchor["raster"]["transform"])
        self.crs = contract["native_horizontal_crs"]
        self.nodata = contract["nodata"]["native_sentinel"]
        self.used = set()
        boxes = []
        for tile in sorted(tiles, key=lambda row: row["tile_id"]):
            raster = tile["raster"]
            affine = Affine(*raster["transform"])
            require(
                (affine.a, affine.b, affine.d, affine.e)
                == (self.affine.a, self.affine.b, self.affine.d, self.affine.e)
                and raster["crs"] == self.crs,
                "NONHOMOGENEOUS_FABDEM_LATTICE",
            )
            col, row = ~self.affine * (affine.c, affine.f)
            require(
                abs(col - round(col)) < 1e-7 and abs(row - round(row)) < 1e-7,
                "FABDEM_TILE_LATTICE_MISALIGNMENT",
            )
            col, row = round(col), round(row)
            extent = box(col, row, col + raster["width"], row + raster["height"])
            require(
                all(not extent.intersection(prior).area for prior in boxes), "FABDEM_TILE_OVERLAP"
            )
            boxes.append(extent)
            self.tiles.append((tile, row, col))
        self.extent = unary_union(
            [
                box(*self.affine * (xmin, ymax), *self.affine * (xmax, ymin))
                for xmin, ymin, xmax, ymax in (bounds.bounds for bounds in boxes)
            ]
        )

    def lookup(self, rows, cols):
        import numpy as np
        import rasterio
        from rasterio.windows import Window

        result = np.zeros(rows.shape, dtype=bool)
        for tile, row0, col0 in self.tiles:
            raster = tile["raster"]
            local_r, local_c = rows - row0, cols - col0
            inside = (
                (local_r >= 0)
                & (local_r < raster["height"])
                & (local_c >= 0)
                & (local_c < raster["width"])
            )
            if not inside.any():
                continue
            tile_id = tile["tile_id"]
            if tile_id not in self.opened:
                path = r3.terrain_path(Path(tile["destination"]), r3.official_filename(tile_id))
                path = qualification_path(path, None, "technical_support")
                dataset = self.stack.enter_context(rasterio.open(path, "r"))
                require(
                    r3.raster_inventory(dataset, path) == raster, "FABDEM_RASTER_METADATA_DRIFT"
                )
                self.opened[tile_id] = dataset
            self.used.add(tile_id)
            rr, cc = local_r[inside], local_c[inside]
            r, c = int(rr.min()), int(cc.min())
            window = Window(c, r, int(cc.max()) - c + 1, int(rr.max()) - r + 1)
            array = self.opened[tile_id].read(1, window=window, masked=True)
            raw = array.data[rr - r, cc - c]
            result[inside] = (
                ~np.ma.getmaskarray(array)[rr - r, cc - c] & np.isfinite(raw) & (raw != self.nodata)
            )
        return result

    def support(self, x, y, crs):
        lon, lat = transform_xy(x, y, crs, self.crs)
        col, row = ~self.affine * (lon, lat)
        return strict_mask(col - 0.5, row - 0.5, self.lookup)


def sentinel_window(dataset, grid):
    import numpy as np
    from affine import Affine
    from rasterio.transform import array_bounds
    from rasterio.warp import Resampling, reproject, transform_bounds
    from rasterio.windows import Window, from_bounds

    height, width = grid["height"], grid["width"]
    transform = Affine(*grid["transform"])
    bounds = transform_bounds(grid["crs"], dataset.crs, *array_bounds(height, width, transform))
    src = from_bounds(*bounds, transform=dataset.transform)
    c0, r0 = max(0, floor(src.col_off) - 2), max(0, floor(src.row_off) - 2)
    c1 = min(dataset.width, ceil(src.col_off + src.width) + 2)
    r1 = min(dataset.height, ceil(src.row_off + src.height) + 2)
    if c1 <= c0 or r1 <= r0:
        return np.zeros((height, width), dtype=bool)
    require((c1 - c0) * (r1 - r0) <= MAX_PROBE_PIXELS, "SENTINEL_READ_WINDOW_TOO_LARGE")
    window = Window(c0, r0, c1 - c0, r1 - r0)
    native = dataset.read(1, window=window, masked=True).astype("float32").filled(np.nan)
    target = np.full((height, width), np.nan, dtype="float32")
    reproject(
        native,
        target,
        src_transform=dataset.window_transform(window),
        src_crs=dataset.crs,
        src_nodata=np.nan,
        dst_transform=transform,
        dst_crs=grid["crs"],
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return np.isfinite(target)


def sentinel_masks(item, grids):
    """Audit the selected public COG windows with native NoData and project bilinear alignment."""
    import rasterio

    masks = [{} for _ in grids]
    bands = {}
    signature = None
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_TIMEOUT="20",
    ):
        for band in BANDS:
            asset = item["assets"][band]
            uri = urlsplit(asset["href"])
            require(
                uri.scheme == "https"
                and uri.netloc == SENTINEL_HOST
                and uri.path.endswith(f"/{item['id']}/{band}.tif")
                and not uri.query
                and not uri.fragment,
                "UNAPPROVED_SENTINEL_ASSET",
            )
            with rasterio.open(asset["href"], "r") as ds:
                observed = (
                    ds.crs.to_string(),
                    tuple(ds.transform)[:6],
                    (ds.height, ds.width),
                    ds.nodata,
                )
                require(
                    observed[1] == tuple(asset["proj:transform"])
                    and observed[2] == tuple(asset["proj:shape"])
                    and observed[3] == asset["raster:bands"][0]["nodata"]
                    and ds.count == 1
                    and ds.dtypes[0] == "uint16",
                    "SENTINEL_COG_METADATA_DRIFT",
                )
                require(signature is None or observed == signature, "BAND_COREGISTRATION_MISMATCH")
                signature = observed
                bands[band] = {
                    "href": asset["href"],
                    "crs": observed[0],
                    "transform": observed[1],
                    "shape": observed[2],
                    "nodata": observed[3],
                }
                for band_masks, grid in zip(masks, grids, strict=True):
                    band_masks[band] = sentinel_window(ds, grid)
    return masks, bands


def component_counts(mask):
    import numpy as np
    from rasterio.features import shapes
    from shapely.geometry import shape

    areas = [
        round(shape(geometry).area)
        for geometry, _ in shapes(mask.astype("uint8"), mask=mask, connectivity=4)
    ]
    return {
        "valid_count": int(np.count_nonzero(mask)),
        "component_count": len(areas),
        "largest_component_m2": max(areas, default=0) * 100,
    }


def probe_domain(source, geometry, catalog, fabdem):
    import numpy as np
    from shapely import contains_xy, get_parts
    from shapely.geometry import shape

    crs = source["horizontal_crs"]
    projected = project(geometry, "EPSG:4326", crs)
    parts = [part for part in get_parts(projected) if part.area > 0]
    grids = [grid_for(part, crs) for part in parts]
    domain_masks, base_masks = [], []
    fabdem.used.clear()
    for part, grid in zip(parts, grids, strict=True):
        x, y = np.meshgrid(
            grid["transform"][2] + 10 * (np.arange(grid["width"]) + 0.5),
            grid["transform"][5] - 10 * (np.arange(grid["height"]) + 0.5),
        )
        domain = contains_xy(part, x, y)
        mask = np.zeros(domain.shape, dtype=bool)
        mask[domain] = fabdem.support(x[domain], y[domain], crs)
        domain_masks.append(domain)
        base_masks.append(mask)
    potential = sum(int(mask.sum()) for mask in domain_masks)
    require(potential > 0, "EMPTY_T10_PROBE")
    counts = [component_counts(mask) for mask in base_masks]
    base_count = sum(row["valid_count"] for row in counts)
    fabdem_result = {
        "probe_grids": grids,
        "potential_t10_pixels": potential,
        "strict_valid_b10_count": base_count,
        "strict_valid_fraction": base_count / potential,
        "probe_meets_95": meets_support(base_count / potential),
        "tile_ids": sorted(fabdem.used),
        "component_count": sum(row["component_count"] for row in counts),
        "largest_component_m2": max(row["largest_component_m2"] for row in counts),
        "source_seam_risk": "UNKNOWN_NO_ELEVATION_SEAM_COMPARISON",
    }
    items = [
        item
        for item in catalog["items"]
        if item["collection"] == "sentinel-2-l2a"
        and item["cloud_cover"] <= catalog["query"]["query"]["eo:cloud_cover"]["lte"]
        and set(item["assets"]) == set(BANDS)
        and "2026-08-01" <= item["datetime"][:10] <= "2026-08-31"
        and shape(item["geometry"]).intersection(geometry).area > 0
    ]
    items.sort(key=lambda item: (item["cloud_cover"], item["datetime"], item["id"]))
    sentinel = {
        "selected_item_id": None,
        "candidate_item_ids_in_order": [item["id"] for item in items],
        "date": None,
        "joint_valid_fraction": None,
        "band_valid_fractions": dict.fromkeys(BANDS),
        "status": "NO_ITEM_IN_FROZEN_R1_CATALOG_ON_DOMAIN",
    }
    if not items:
        return fabdem_result, sentinel
    item = items[0]
    sentinel.update(selected_item_id=item["id"], date=item["datetime"])
    try:
        band_masks, assets = sentinel_masks(item, grids)
    except OSError as exc:
        sentinel.update(status="SENTINEL_ASSET_READ_FAILED", error=type(exc).__name__)
        return fabdem_result, sentinel
    common = [
        (joint_mask(masks) & domain) for masks, domain in zip(band_masks, domain_masks, strict=True)
    ]
    joint_count = sum(int(mask.sum()) for mask in common)
    sentinel.update(
        {
            "status": "MEASURED",
            "assets": assets,
            "potential_t10_pixels": potential,
            "joint_valid_count": joint_count,
            "joint_valid_fraction": joint_count / potential,
            "probe_meets_95": meets_support(joint_count / potential),
            "band_valid_fractions": {
                band: sum(
                    int((masks[band] & domain).sum())
                    for masks, domain in zip(band_masks, domain_masks, strict=True)
                )
                / potential
                for band in BANDS
            },
            "largest_b10_and_sentinel_component_m2": max(
                component_counts(base & spectral)["largest_component_m2"]
                for base, spectral in zip(base_masks, common, strict=True)
            ),
        }
    )
    return fabdem_result, sentinel


def audit_support(sources, footprints, prior_sentinel, tiles, grid):
    from shapely.geometry import shape

    geometries = {
        row["properties"]["source_id"]: shape(row["geometry"]) for row in footprints["features"]
    }
    # The two R1 administrative proxies keep their deterministic 160 px probe.
    # DUNES uses the entire publisher collection footprint instead of Fathom-clipping it.
    rows, base_audit, sentinel_audit = {}, {}, {}
    with ExitStack() as stack:
        fabdem = FabdemMask(tiles, grid, stack)
        for source in sources:
            key = source["id"]
            geometry = geometries.get(key)
            overlap = (
                project(geometry.intersection(fabdem.extent), "EPSG:4326", "EPSG:6933").area
                if geometry is not None
                else None
            )
            row = {
                "target_group_id": source["group_id"],
                "native_truth_footprint_authenticated": False,
                "geometry_scope": source["footprint_kind"],
                "fabdem_native_overlap_geometry_km2": None if overlap is None else overlap / 1e6,
                "target_valid_fraction": None,
                "target_nodata_fraction": None,
                "target_contiguous_valid_area_m2": None,
                "target_internal_gaps": None,
                "fabdem_fraction": None,
                "sentinel_fraction": None,
                "contiguous_usable_area_sufficient": False,
                "qualified_usable_area_km2": 0,
            }
            rows[key] = row
            reason = "NO_AUTHENTICATED_NUMERIC_TARGET_FOOTPRINT"
            if overlap == 0:
                reason = "NO_POSITIVE_OVERLAP_WITH_FROZEN_FABDEM_TILES"
                row["fabdem_fraction"] = 0.0
            base_audit[key] = {"group_id": source["group_id"], "status": reason}
            sentinel_audit[key] = {
                "group_id": source["group_id"],
                "status": reason,
                "temporal_risk": source["temporal_risk"],
                "target_acquisition": source["acquisition"],
            }
            if not overlap:
                continue
            scope = "FULL_PUBLISHER_POINT_CLOUD_FOOTPRINT"
            if key in {"SIGSC_MDT", "FLORIPA_MDT_LEAD"}:
                probe = prior_sentinel["coverage"][key]["sentinel"]["probe_support_geometry"]
                geometry = shape(probe).intersection(geometry)
                scope = "SEALED_R1_ADMINISTRATIVE_PROXY_PROBE"
            base, sentinel = probe_domain(source, geometry, prior_sentinel["catalog"], fabdem)
            base_audit[key].update(
                base, measurement_scope=scope, status="MEASURED_TECHNICAL_DOMAIN"
            )
            sentinel_audit[key].update(sentinel, measurement_scope=scope)
            if scope == "FULL_PUBLISHER_POINT_CLOUD_FOOTPRINT":
                row["fabdem_fraction"] = base["strict_valid_fraction"]
                row["sentinel_fraction"] = sentinel["joint_valid_fraction"]
            row["technical_measurement_scope"] = scope
    return rows, base_audit, sentinel_audit


def independent(left, right):
    from shapely.geometry import shape

    if left["acquisition_identity"] == right["acquisition_identity"]:
        return False
    a = project(shape(left["footprint_wgs84"]), "EPSG:4326", "EPSG:31982")
    b = project(shape(right["footprint_wgs84"]), "EPSG:4326", "EPSG:31982")
    return a.distance(b) >= BUFFER_M


def split_feasibility(groups, minimum, min_blocks, *, method="GEOGRAPHIC_SOURCE_GROUPS"):
    from itertools import combinations

    require(method == "GEOGRAPHIC_SOURCE_GROUPS", "RANDOM_PATCH_SPLIT_FORBIDDEN")
    eligible = sorted(
        [row for row in groups if row["eligible"] and row["footprint_wgs84"]],
        key=lambda row: (-row["qualified_usable_area_km2"], row["group_id"]),
    )
    independent_sets = []
    for size in range(len(eligible), 0, -1):
        independent_sets = [
            subset
            for subset in combinations(eligible, size)
            if all(independent(a, b) for a, b in combinations(subset, 2))
        ]
        if independent_sets:
            break
    best = independent_sets[0] if independent_sets else ()
    roles = ("TRAIN", "DEV", "CONFIRM")
    candidates = {
        role: [row["group_id"] for row in eligible if role in row["possible_roles"]]
        for role in roles
    }
    feasible = dict.fromkeys(roles, False)
    assignment = None
    # Smaller subsets may have feasible roles even when every maximum set lacks a role.
    for size in range(len(best), min(minimum.values()) - 1, -1):
        for subset in combinations(eligible, size):
            if not all(independent(a, b) for a, b in combinations(subset, 2)):
                continue
            choices = {
                role: [row for row in subset if role in row["possible_roles"]] for role in roles
            }
            for role, rows in choices.items():
                feasible[role] |= len(rows) >= minimum[role] and (
                    role == "TRAIN" or sum(row["qualified_blocks"] for row in rows) >= min_blocks
                )
            if len(subset) < sum(minimum.values()) or not all(
                len(choices[role]) >= minimum[role] for role in roles
            ):
                continue
            for train in combinations(choices["TRAIN"], minimum["TRAIN"]):
                train_ids = {row["group_id"] for row in train}
                dev_pool = [row for row in choices["DEV"] if row["group_id"] not in train_ids]
                for dev_count in range(minimum["DEV"], len(dev_pool) + 1):
                    for dev in combinations(dev_pool, dev_count):
                        if sum(row["qualified_blocks"] for row in dev) < min_blocks:
                            continue
                        dev_ids = {row["group_id"] for row in dev}
                        confirm = [
                            row
                            for row in choices["CONFIRM"]
                            if row["group_id"] not in train_ids | dev_ids
                        ]
                        if (
                            len(confirm) >= minimum["CONFIRM"]
                            and sum(row["qualified_blocks"] for row in confirm) >= min_blocks
                        ):
                            assignment = {
                                role: [row["group_id"] for row in rows]
                                for role, rows in zip(roles, (train, dev, confirm), strict=True)
                            }
                            break
                    if assignment:
                        break
                if assignment:
                    break
            if assignment:
                break
        if assignment:
            break
    return {
        "method": method,
        "buffer_m": BUFFER_M,
        "buffer_crs": "EPSG:31982",
        "buffer_policy": (
            "Measure gap between exact truth footprints in the audited region. Require 2240 m "
            "between split groups and disjoint truth/acquisition identities. Apply reserved "
            "and historical exclusions and support halos before freezing any polygons."
        ),
        "shared_fabdem_and_sentinel_policy": (
            "Shared base tiles and Sentinel item IDs are recorded. Geographic truth and "
            "acquisition independence govern role separation."
        ),
        "minimum_independent_groups": 3,
        "required_r0_groups_by_role": minimum,
        "minimum_r0_blocks_each_of_dev_and_confirm": min_blocks,
        "r0_block_geometry_pixels": [640, 640],
        "independent_eligible_group_count": len(best),
        "eligible_group_ids": [row["group_id"] for row in eligible],
        "role_candidates": candidates,
        "provisional_assignment": assignment,
        **{f"{role}_FEASIBLE": feasible[role] for role in roles},
        "simultaneous_feasibility": assignment is not None,
    }


def decision_status(split, sources):
    count = split["independent_eligible_group_count"]
    if count >= 3 and split["simultaneous_feasibility"]:
        return "PASS_QUALIFIED_FOR_CORPUS_DESIGN"
    if count > 0:
        return "BLOCKED_INSUFFICIENT_GROUP_COUNT"
    categories = {
        gate
        for source in sources
        for gate in source["blockers"]
        if gate in {"VERTICAL_DATUM", "LICENSE", "TERRAIN_SEMANTICS"}
        or (gate == "FABDEM" and source["fabdem_fraction"] is not None)
        or (gate == "SENTINEL" and source["sentinel_fraction"] is not None)
    }
    if len(categories) == 1:
        category = next(iter(categories))
        return "BLOCKED_" + {"FABDEM": "FABDEM_COVERAGE", "SENTINEL": "SENTINEL_VALIDITY"}.get(
            category, category
        )
    return "BLOCKED_MULTIPLE_CONSTRAINTS" if categories else "BLOCKED_INSUFFICIENT_GROUP_COUNT"


def collect(inputs):
    _, overlay, grid, tiles, contracts, inventory, footprints, catalog = inputs
    sources = source_inventory(inventory["sources"])
    datum = audit_datum(sources)
    metrics, base_audit, sentinel_audit = audit_support(sources, footprints, catalog, tiles, grid)
    grouped = defaultdict(list)
    for source in sources:
        key = source["id"]
        group = metrics[key]
        gates = source_gates(source, group)
        source.update(
            {
                "gates": gates,
                "blockers": [gate for gate, passed in gates.items() if not passed],
                "eligible": all(gates.values()),
                "fabdem_fraction": group["fabdem_fraction"],
                "sentinel_fraction": group["sentinel_fraction"],
            }
        )
        grouped[source["group_id"]].append(source)
    groups = []
    for group_id, members in grouped.items():
        groups.append(
            {
                "group_id": group_id,
                "source_ids": [source["id"] for source in members],
                "region": [source["region"] for source in members],
                "acquisition_identity": group_id,
                "acquisition_records": [source["acquisition"] for source in members],
                "terrain_regimes_catalog_only": sorted(
                    {regime for source in members for regime in source["terrain_regimes"]}
                ),
                "eligible": any(source["eligible"] for source in members),
                "status": "NOT_QUALIFIED",
                "footprint_wgs84": None,
                "qualified_usable_area_km2": 0,
                "qualified_blocks": 0,
                "possible_roles": [],
                "target_support_by_source": {
                    source["id"]: metrics[source["id"]] for source in members
                },
            }
        )
    splits = contracts["m3_data_requirements.json"]["splits"]
    geometry = contracts["m3_selection_contract.json"]["evaluation_geometry"]
    require(
        geometry["block_px"] == 640 and splits["no_random_patch_split"], "R0_SPLIT_POLICY_DRIFT"
    )
    minimum = {role: splits[f"min_{role.lower()}_groups"] for role in ("TRAIN", "DEV", "CONFIRM")}
    split = split_feasibility(groups, minimum, splits["min_blocks_each_of_dev_and_confirm"])
    status = decision_status(split, sources)
    assignment = split["provisional_assignment"] or {}
    base = overlay["fabdem_research_base"]
    decision = {
        "M3_R5_STATUS": status,
        "M3_REAL_SUPERVISION": (
            "QUALIFIED_WITH_FABDEM_BASE" if status.startswith("PASS_") else "BLOCKED"
        ),
        "BASELINE_HEAD": HEAD,
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "M3_R4_MIGRATION_CONTRACT_SHA256": R4_HASHES[r4.MIGRATION],
        "M3_R4_CONTRACT_SHA256_BY_FILENAME": R4_HASHES,
        "M3_PRIMARY_BASE_TERRAIN": "FABDEM_V1_2",
        "M3_PRIMARY_BASE_TERRAIN_ID": base["identity"],
        "FABDEM_VERSION": base["version"],
        "FABDEM_PROVENANCE_GRADE": base["provenance"],
        "FABDEM_AUTHENTICATED_TILE_COUNT": base["authenticated_tile_count"],
        "FABDEM_VERTICAL_REFERENCE": base["vertical_reference"],
        "FABDEM_PHYSICAL_UNIT": base["physical_units"],
        "DEPLOYMENT_INPUT_MATCH": overlay["deployment_input_match"],
        "CURRENT_FATHOM_ROLE": overlay["historical_fathom"]["role"],
        "CURRENT_FATHOM_PROVENANCE": overlay["historical_fathom"]["provenance"],
        "CURRENT_FATHOM_VERTICAL_REFERENCE": overlay["historical_fathom"]["vertical_reference"],
        "TARGET_SOURCE_CANDIDATE_COUNT": len(sources),
        "TARGET_SOURCE_ELIGIBLE_COUNT": sum(source["eligible"] for source in sources),
        "TARGET_GROUP_COUNT": len(groups),
        "INDEPENDENT_ELIGIBLE_GROUP_COUNT": split["independent_eligible_group_count"],
        "ELIGIBLE_GROUP_IDS": split["eligible_group_ids"],
        **{
            f"PROVISIONAL_{role}_GROUP_IDS": assignment.get(role, [])
            for role in ("TRAIN", "DEV", "CONFIRM")
        },
        **{key: split[key] for key in ("TRAIN_FEASIBLE", "DEV_FEASIBLE", "CONFIRM_FEASIBLE")},
        "TARGET_DATUM_COMPATIBILITY_STATUS": "NO_AUTHENTICATED_COMPATIBLE_TARGET",
        "FABDEM_SUPPORT_STATUS": "TECHNICAL_PROBES_ONLY_NO_ELIGIBLE_TARGET_DOMAIN",
        "SENTINEL_JOINT_VALIDITY_STATUS": "TECHNICAL_PROBES_ONLY_NO_ELIGIBLE_TARGET_DOMAIN",
        "MIN_SENTINEL_JOINT_VALIDITY": MIN_FRACTION,
        "MIN_FABDEM_VALID_FRACTION": MIN_FRACTION,
        "A1_CPU_MEMORY_STATUS": "PASS_BATCH1_FP32",
        "GPU_MEMORY_STATUS": "UNRESOLVED",
        "NEXT_STAGE": "S02_I16A_M3_" + NEXT[status],
        **LOCKS,
    }
    return dict(
        zip(
            ARTIFACTS,
            (
                {"sources": sources, "target_download_receipts": [], "target_raster_reads": 0},
                {"groups": groups},
                {"sources": datum},
                {"sources": base_audit, "validity_policy": grid["nodata"]["validity_policy"]},
                {
                    "sources": sentinel_audit,
                    "scene_query": catalog["catalog"]["query"],
                    "scene_order": ["cloud_cover ASC", "datetime ASC", "id ASC"],
                    "scene_selection": "First intersecting R1 scene, fixed before pixels. "
                    "No scene fallback.",
                    "mask_policy": "Native NoData, project bilinear, "
                    "four-band logical AND. No SCL.",
                    "spectral_contract": overlay["sentinel"],
                },
                split,
            ),
            strict=True,
        )
    ), decision


def file_seal(data):
    return {"sha256": digest(data), "bytes": len(data)}


def seal_inputs(receipts):
    return {
        (path.relative_to(r0.ROOT) if path.is_relative_to(r0.ROOT) else path).as_posix(): {
            "sha256": info["sha256"],
            "bytes": info["bytes"],
        }
        for path, info in receipts.items()
    }


def write_run(out, receipts, artifacts, decision):
    require(not out.exists(), "WRONG_OUTPUT_STATE")
    require(set(artifacts) == set(ARTIFACTS), "UNEXPECTED_R5_ARTIFACTS")
    files = {name: encode(payload) for name, payload in artifacts.items()}
    manifest = encode(
        {
            "schema": "m3_target_source_requalification.v1",
            "artifacts": {name: file_seal(data) for name, data in files.items()},
            "inputs": seal_inputs(receipts),
            "decision": decision,
        }
    )
    decision = {**decision, RESULT_KEY: digest(manifest)}
    files.update({"result_manifest.json": manifest, "decision.json": encode(decision)})
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as staging:
        pending = Path(staging) / out.name
        pending.mkdir()
        for name, data in files.items():
            (pending / name).write_bytes(data)
        r4.check_preserved(receipts)
        authenticate_head()
        pending.rename(out)
    return decision


def verify_run(out, receipts, *, expected_sha=RESULT_SHA):
    expected_names = set(ARTIFACTS) | {"decision.json", "result_manifest.json"}
    require({path.name for path in out.iterdir()} == expected_names, "R5_FILE_SET_CHANGED")
    sealed = {out / name: r1.receipt(r3.safe_path(out / name)) for name in expected_names}

    def read(name):
        path = r3.safe_path(out / name)
        data = path.read_bytes()
        require(digest(data) == sealed[path]["sha256"], f"R5_INPUT_CHANGED_DURING_READ: {name}")
        return json.loads(data)

    manifest = read("result_manifest.json")
    decision = read("decision.json")
    sha = sealed[out / "result_manifest.json"]["sha256"]
    require(sha == expected_sha, "R5_RESULT_SHA_MISMATCH")
    require(
        manifest["schema"] == "m3_target_source_requalification.v1"
        and decision == {**manifest["decision"], RESULT_KEY: sha}
        and decision["BASELINE_HEAD"] == HEAD
        and decision["M3_R5_STATUS"] in NEXT,
        "R5_RESULT_MISMATCH",
    )
    require(manifest["inputs"] == seal_inputs(receipts), "R5_INPUTS_CHANGED")
    require(
        manifest["artifacts"]
        == {
            name: {key: sealed[out / name][key] for key in ("sha256", "bytes")}
            for name in ARTIFACTS
        },
        "R5_ARTIFACT_HASH_OR_SIZE_CHANGED",
    )
    r4.check_preserved({**receipts, **sealed})
    authenticate_head()
    return {
        "VERIFY_STATUS": "PASS",
        "READ_ONLY": True,
        "WEB_REQUESTS": 0,
        "DOWNLOADS": 0,
        "RASTER_REPROCESSING": 0,
        "MODEL_FORWARDS": 0,
        "MODEL_TRAINING": 0,
        "PEC_READS": 0,
        "I15_TARGET_READS": 0,
        "M3_CONFIRM_SCIENTIFIC_READS": 0,
        "SOURCE_MUTATIONS": 0,
        "sealed_artifact_count": len(sealed),
        "authenticated_input_file_count": len(receipts),
        "hash_size_mtime_preserved": True,
        "M3_R5_STATUS": decision["M3_R5_STATUS"],
        RESULT_KEY: sha,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Read and check seals only.")
    args = parser.parse_args()
    try:
        out = r3.safe_path(OUT)
        require(out.is_dir() if args.verify else not out.exists(), "WRONG_OUTPUT_STATE")
        inputs = authenticate()
        if args.verify:
            result = verify_run(out, inputs[0])
        else:
            artifacts, decision = collect(inputs)
            result = write_run(out, inputs[0], artifacts, decision)
        print(encode(result).decode(), end="")
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(
            json.dumps({"M3_R5_STATUS": "TECHNICAL_FAILURE", "reason": str(exc)}), file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
