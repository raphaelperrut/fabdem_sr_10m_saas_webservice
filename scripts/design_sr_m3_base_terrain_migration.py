"""Freeze and verify the isolated M3-R4 design overlay."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from math import floor, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import resolve_sr_m3_external_base_source as r3  # noqa: E402
from fathom_values import SCALE_CONTRACT  # noqa: E402

r0, r1, r2 = r3.r0, r3.r1, r3.r2
require, encode, digest = r0.require, r0.encode, r0.sha256
HEAD = "f52f5a7f9684e69b341ba0b61fed27996e345515"
OUT = r0.DIAGNOSTICS / "S02-I16A-M3-R4-base-terrain-migration-design/run01"
MIGRATION = "m3_base_terrain_migration_contract.json"
GRID = "m3_fabdem_b10_grid_contract.json"
PROVENANCE = "m3_fabdem_sample_provenance_contract.json"
TILES = "fabdem_v1_2_tile_manifest.json"
QUALIFICATION = "fabdem_v1_2_research_base_qualification.json"
COVERAGE = "fabdem_v1_2_coverage_audit.json"
HISTORICAL_BASE = "CURRENT_OPERATIONAL_FATHOM"
RESEARCH_BASE = "FABDEM_V1_2_AUTHENTICATED_12_TILE_SET"
DATUM = "EGM2008"
NODATA = -9999.0
CHANNELS = ("B10", "Red", "Green", "Blue", "NIR", "NDVI", "DEM_VALIDITY")
STRICT_SUPPORT = "ALL_POSITIVE_WEIGHT_NEIGHBORS_VALID"
NEXT_STAGE = "S02_I16A_M3_TARGET_SOURCE_REQUALIFICATION_WITH_FABDEM_BASE"
TRANSFORM_FIELDS = (
    "source_vertical_crs",
    "destination_vertical_crs",
    "authoritative_evidence",
    "official_model",
    "grid_filename",
    "grid_version",
    "grid_sha256",
    "software_and_version",
    "direction",
    "units",
)
PRIOR_STAGES = (
    (
        r0.OUT,
        "m3_retraining_design.json",
        r1.DESIGN_SHA,
        "M3_R0_STATUS",
        "PASS_DESIGN_ONLY",
        "M3_RETRAINING_DESIGN_SHA256",
    ),
    (
        r1.OUT,
        "result_manifest.json",
        r2.R1_SHA,
        "M3_R1_STATUS",
        "BLOCKED_VERTICAL_REFERENCE",
        "M3_SOURCE_QUALIFICATION_RESULT_SHA256",
    ),
    (
        r2.OUT,
        "result_manifest.json",
        r2.RESULT_SHA,
        "M3_R2_STATUS",
        "BLOCKED_VERTICAL_REFERENCE",
        "M3_DATUM_RESOLUTION_RESULT_SHA256",
    ),
    (
        r3.OUT,
        "result_manifest.json",
        r3.RESULT_SHA,
        "M3_R3_STATUS",
        "PASS_AUTHENTICATED_RESEARCH_BASE",
        r3.RESULT_KEY,
    ),
)


def authenticate_head():
    git = r0.git
    require(git("branch", "--show-current") == r0.BRANCH, "WRONG_BRANCH")
    require(git("rev-parse", "HEAD") == HEAD, "WRONG_HEAD")
    require(git("rev-parse", f"refs/remotes/origin/{r0.BRANCH}") == HEAD, "WRONG_ORIGIN")
    require(not git("diff", "--name-only", "HEAD", "--"), "TRACKED_TREE_CHANGED")
    require(not git("diff", "--cached", "--name-only", "HEAD", "--"), "INDEX_CHANGED")


def authenticate():
    """Read only allowlisted evidence. Never open a raster or deserialize a model."""
    authenticate_head()
    receipts = {}

    def check(path, sha=None, sealed=None):
        info = r3.receipt(r3.safe_path(path))
        require(sha is None or info["sha256"] == sha, f"SHA_MISMATCH: {path.name}")
        require(sealed is None or info == sealed, f"SEALED_RECEIPT_CHANGED: {path.name}")
        receipts[path] = info
        return info

    prior = {}
    for directory, name, sha, stage, status, sha_key in PRIOR_STAGES:
        path = directory / name
        check(path, sha)
        manifest = r3.read(path)
        decision = manifest["decision"]
        require(decision[stage] == status, f"WRONG_PRIOR_STATUS: {stage}")
        require(
            r3.read(r3.safe_path(directory / "decision.json")) == {**decision, sha_key: sha},
            f"PRIOR_DECISION_MISMATCH: {stage}",
        )
        check(directory / "decision.json")
        prior[stage] = manifest

    require(
        prior["M3_R2_STATUS"]["decision"]["LOCAL_FATHOM_PROVENANCE_GRADE"]
        == "P1_PRODUCT_COMPATIBLE",
        "WRONG_FATHOM_GRADE",
    )
    for name, sha in prior["M3_R0_STATUS"]["contracts_sha256"].items():
        check(r0.OUT / name, sha)

    source = prior["M3_R3_STATUS"]
    expected = source["decision"]
    for path, sha in (
        (r1.FATHOM, r1.FATHOM_SHA),
        (r0.ROOT / "models/deepdem_model.ckpt", None),
    ):
        check(path, sha, source["inputs"][str(path)])

    scope_path = r3.OUT / r3.RECEIPT
    for name in sorted(r3.ARTIFACTS | set(r3.METADATA) | {r3.RECEIPT}):
        path = r3.OUT / name
        check(path, sealed=source["files"][str(path)])
    scope = r3.read(scope_path)
    r3.check_scope(scope)
    manifest_path = r3.OUT / TILES
    tile_manifest = r3.read(manifest_path)
    ids = scope["FABDEM_V12_INTERSECTING_TILE_IDS"]
    require(
        sorted(tile["tile_id"] for tile in tile_manifest["tiles"])
        == ids
        == expected["FABDEM_INTERSECTING_TILE_IDS"],
        "WRONG_TILE_SET",
    )
    require(set(tile_manifest["archives"]) == set(r3.ARCHIVES), "WRONG_ARCHIVES")
    # The R3 verify contract requires comparing full hash, size and mtime receipts.
    for name, archive in tile_manifest["archives"].items():
        path = r3.terrain_path(Path(archive["source"]["destination"]), name)
        require(archive["source"] == scope["archives"][name], "ARCHIVE_SCOPE_MISMATCH")
        check(path, archive["file"]["sha256"], source["files"][str(path)])
        require(receipts[path] == archive["file"], "ARCHIVE_MANIFEST_MISMATCH")
        sidecar = r3.DEST / f"{name}.receipt.json"
        check(sidecar, sealed=source["files"][str(sidecar)])
    for tile in tile_manifest["tiles"]:
        name = r3.official_filename(tile["tile_id"])
        path = r3.terrain_path(Path(tile["destination"]), name)
        require(tile["filename"] == tile["archive_member"] == name, "WRONG_TILE_FILENAME")
        archive = tile_manifest["archives"][tile["archive"]]
        require(tile["archive_sha256"] == archive["file"]["sha256"], "WRONG_TILE_ARCHIVE")
        check(path, tile["file"]["sha256"], source["files"][str(path)])
        require(receipts[path] == tile["file"], "TILE_MANIFEST_MISMATCH")
        raster = tile["raster"]
        require(
            (raster["crs"], raster["nodata"], raster["scale"], raster["offset"])
            == ("EPSG:4326", NODATA, 1.0, 0.0),
            "WRONG_TILE_SEMANTICS",
        )
    coverage = r3.read(r3.OUT / COVERAGE)
    qualification = r3.read(r3.OUT / QUALIFICATION)
    percent = round(100 * coverage["valid_coverage_fraction"], 6)
    require(
        percent == 99.989838
        and coverage["valid_component_count"] == 1
        and coverage["authenticated_tile_count"] == len(ids) == 12
        and qualification["eligible"] is True
        and qualification["doi"] == r3.DOI
        and qualification["grade"] == "B4_RESEARCH_BASE_FULLY_QUALIFIED"
        and qualification["physical_unit"] == "metre"
        and qualification["vertical_reference"] == "EGM2008 (EPSG:3855)"
        and expected["CURRENT_FATHOM_VERTICAL_REFERENCE"] == "UNRESOLVED"
        and expected["CURRENT_FATHOM_USABLE_FOR_M3"] is False
        and expected["DEPLOYMENT_INPUT_MATCH"] is False
        and expected["SENTINEL_CATALOG_FEASIBLE"] is True
        and expected["SENTINEL_JOINT_VALID_95_STATUS"] == "UNMEASURED"
        and expected["FABDEM_LICENSE_STATUS"] == "COMPATIBLE_NONCOMMERCIAL",
        "R3_QUALIFICATION_MISMATCH",
    )
    require(
        set(source["files"])
        == {str(path) for path in receipts if path.parent in (r3.OUT, r3.DEST)}
        - {str(r3.OUT / name) for name in ("result_manifest.json", "decision.json")},
        "UNEXPECTED_R3_FILE_SET",
    )
    return receipts, {
        "manifest": str(manifest_path.relative_to(r0.ROOT).as_posix()),
        "manifest_sha256": receipts[manifest_path]["sha256"],
        "scope_sha256": receipts[scope_path]["sha256"],
        "index_sha256": r3.INDEX_SHA,
        "tile_ids": ids,
        "archive_receipts": {
            name: entry["file"] for name, entry in tile_manifest["archives"].items()
        },
        "valid_coverage_percent": percent,
    }


@dataclass(frozen=True)
class Grid:
    width: int
    height: int
    crs: str
    transform: tuple


def synthetic_b10(values, native_valid, source: Grid, target: Grid):
    """Reference kernel for small synthetic grids only. No raster I/O."""
    import numpy as np
    from affine import Affine
    from pyproj import CRS, Transformer

    target_crs = CRS.from_user_input(target.crs)
    target_affine = Affine(*target.transform)
    require(
        target_crs.is_projected
        and all(axis.unit_conversion_factor == 1 for axis in target_crs.axis_info[:2])
        and np.hypot(target_affine.a, target_affine.d) == 10.0
        and np.hypot(target_affine.b, target_affine.e) == 10.0
        and target_affine.a * target_affine.b + target_affine.d * target_affine.e == 0.0,
        "T10_MUST_BE_PROJECTED_METRIC_10M",
    )
    require(
        0 < target.width * target.height <= 4096
        and values.shape == native_valid.shape == (source.height, source.width)
        and 0 < values.size <= 4096,
        "SYNTHETIC_GRID_ONLY",
    )
    transform = Transformer.from_crs(target_crs, source.crs, always_xy=True, allow_ballpark=False)
    to_pixel = ~Affine(*source.transform)
    base = np.full((target.height, target.width), np.nan, dtype=np.float64)
    channel7 = np.zeros(base.shape, dtype=np.uint8)
    valid = native_valid & np.isfinite(values) & (values != NODATA)
    for row, col in np.ndindex(base.shape):
        x, y = transform.transform(*(target_affine * (col + 0.5, row + 0.5)))
        if not (isfinite(x) and isfinite(y)):
            continue
        u, v = to_pixel * (x, y)
        u, v = u - 0.5, v - 0.5
        left, top = floor(u), floor(v)
        dx, dy = u - left, v - top
        neighbors = [
            (top + i, left + j, wy * wx)
            for i, wy in enumerate((1 - dy, dy))
            for j, wx in enumerate((1 - dx, dx))
            if wy > 0 and wx > 0
        ]
        if all(
            0 <= i < source.height and 0 <= j < source.width and valid[i, j]
            for i, j, _ in neighbors
        ):
            base[row, col] = sum(float(values[i, j]) * weight for i, j, weight in neighbors)
            channel7[row, col] = 1
    return target, base, channel7


def target_datum_status(vertical_reference, conversion=None, *, empirical_offset=False):
    require(not empirical_offset, "EMPIRICAL_VERTICAL_ALIGNMENT_FORBIDDEN")
    if vertical_reference == DATUM and conversion is None:
        return "MATCHES_EGM2008"
    if (
        vertical_reference
        and vertical_reference != "UNRESOLVED"
        and vertical_reference != "UNKNOWN"
        and conversion
        and conversion.get("method") == "AUTHORITATIVE_DETERMINISTIC_TRANSFORM"
        and all(conversion.get(field) for field in TRANSFORM_FIELDS)
        and conversion["source_vertical_crs"] == vertical_reference
        and conversion["destination_vertical_crs"] == DATUM
    ):
        return "RESOLVABLE_TO_EGM2008"
    return "INELIGIBLE_DATUM"


def grid_contract():
    return {
        "schema": "m3_fabdem_b10_grid_contract.v1",
        "source": "FABDEM_NATIVE_BASE",
        "source_identity": RESEARCH_BASE,
        "native_horizontal_crs": "EPSG:4326",
        "target_grid_authority": "T10",
        "target_grid_fields": ["CRS", "affine", "width", "height", "extent", "pixel_centers"],
        "target_crs_policy": (
            "Choose an appropriate projected metric CRS for each group from authoritative "
            "source geography and processing requirements before model evaluation. Groups "
            "may use different CRSs. Geographic degrees and model scores cannot select the grid."
        ),
        "pixel_size_meters": [10.0, 10.0],
        "orthogonal_axes": True,
        "vertical_reference": DATUM,
        "physical_units": "meters",
        "FABDEM_DECODE_SCALE": 1.0,
        "decode_offset": 0.0,
        "round_decimals": None,
        "resampling": "BILINEAR",
        "kernel": {
            "coordinate_order": "x,y",
            "target_pixel_center": "target_affine * (column + 0.5, row + 0.5)",
            "horizontal_transform": (
                "Map target centers directly to native EPSG:4326 using a frozen horizontal-only "
                "operation and software version. No ballpark transform or vertical shift."
            ),
            "source_center_coordinates": "inverse(source_affine) * (x, y) - (0.5, 0.5)",
            "base_indices": "floor(source_column), floor(source_row)",
            "weights": "outer product of (1-dy, dy) and (1-dx, dx) in row-major order",
            "coordinate_and_accumulation_precision": "float64",
            "coordinate_snap_tolerance": 0.0,
            "zero_weight_policy": "Exclude zero-weight neighbors, including at exact centers.",
            "renormalize": False,
        },
        "nodata": {
            "native_sentinel": NODATA,
            "authority": QUALIFICATION,
            "tag": "GDAL_NODATA TIFF tag 42113 and native mask authenticated by R3",
            "mask_before_interpolation": ["native invalid mask", "native sentinel", "nonfinite"],
            "validity_policy": STRICT_SUPPORT,
            "invalid_if": "Any positive-weight sample is missing, outside the source, or invalid.",
            "invalid_representation": "NaN in the reference kernel with a separate binary mask.",
            "target_dependent": False,
        },
        "channel7": {"meaning": "B10_DEM_VALIDITY", "valid": 1, "invalid": 0},
        "forbidden_resampling": [
            "cubic",
            "lanczos",
            "sharpening",
            "super-resolution preprocessing",
        ],
        "permanent_projected_intermediate_required": False,
        "force_epsg_3857": False,
        "source_access": {
            "options": ["authenticated tile reader", "deterministic read-only VRT"],
            "vrt_preserves_values_and_is_hashed": True,
            "order": "Sort by authenticated tile ID unless official metadata requires otherwise.",
            "seam_audit_required_before_corpus": [
                "pixel alignment",
                "edge adjacency",
                "overlap",
                "gaps",
                "duplicate boundary samples",
                "NoData transitions",
                "shared and adjacent boundary coordinates and elevation consistency",
            ],
            "overlap_policy": (
                "Resolve official tiling semantics and freeze deterministic priority before "
                "materialization. No averaging, smoothing, or data-dependent priority."
            ),
            "seam_mask": "Diagnostics only. Exclusion requires a preregistered corpus rule.",
        },
    }


def provenance_contract(frozen):
    return {
        "schema": "m3_fabdem_sample_provenance_contract.v1",
        "source_set": frozen,
        "release_doi": r3.DOI,
        "authenticate_before_use": [
            "tile_id",
            "filename",
            "sha256",
            "size_bytes",
            "raster_metadata",
        ],
        "required_sample_fields": [
            "sample_id",
            "source_group",
            "fabdem_tile_ids",
            "fabdem_tile_sha256",
            "t10_source_id",
            "t10_source_sha256",
            "target_crs",
            "target_transform",
            "target_width",
            "target_height",
            "target_window",
            "horizontal_transform",
            "b10_resampling",
            "b10_grid_contract_sha256",
            "datum_transformation_or_null",
            "sentinel_item_ids",
            "channel_validity",
        ],
        "checksum_chain": [
            "B10 patch",
            "target grid",
            "resampling contract",
            "FABDEM tile IDs",
            "tile SHA256",
            "R3 manifest SHA256",
            "FABDEM V1-2 release",
        ],
        "channel_validity": {
            "model_channel7": "B10 DEM validity",
            "separate_loss_and_evaluation_masks": ["T10 validity", "Sentinel joint validity"],
        },
        "reject_patch_if_provenance_incomplete": True,
    }


def package(frozen, receipts):
    grid = grid_contract()
    files = {GRID: encode(grid), PROVENANCE: encode(provenance_contract(frozen))}
    hashes = {f"{Path(name).stem.upper()}_SHA256": digest(data) for name, data in files.items()}
    historical = {
        "identity": HISTORICAL_BASE,
        "path": r1.FATHOM.as_posix(),
        "sha256": r1.FATHOM_SHA,
        "role": "HISTORICAL_PRODUCTION_BASELINE",
        "provenance": "P1_PRODUCT_COMPATIBLE",
        "version": "UNRESOLVED",
        "vertical_reference": "UNRESOLVED",
        "usable_for_real_m3_supervision": False,
        "decode_contract": SCALE_CONTRACT,
    }
    research = {
        "identity": RESEARCH_BASE,
        "product": "FABDEM",
        "version": r3.VERSION,
        "provenance": "B4_RESEARCH_BASE_FULLY_QUALIFIED",
        "vertical_reference": DATUM,
        "physical_units": "meters",
        "source_set": frozen,
        "authenticated_tile_count": r3.EXPECTED_COUNT,
        "contiguous_valid_component": True,
        "immutable_sources": ["complete official regional ZIPs", "authenticated GeoTIFFs"],
        "research_use_allowed": True,
        "research_use_status": "COMPATIBLE_NONCOMMERCIAL",
        "license": "CC BY-NC-SA 4.0",
        "license_basis": "R3 base_terrain_license_audit.json",
        "production_license_status": "NOT_CLEARED_BY_THIS_STAGE",
        "commercial_use_requires_separate_license_or_permission": True,
    }
    authorization = {
        "USER_AUTHORIZED_M3_RESEARCH_BASE_MIGRATION": True,
        "AUTHORIZED_NEW_M3_BASE": "FABDEM_V1_2",
        "AUTHORIZATION_SCOPE": "RESEARCH_M3_PIPELINE_ONLY",
        "PRODUCTION_BASE_CHANGE_AUTHORIZED": False,
    }
    a1 = r0.architecture_contract()[r0.A1]
    a1_frozen = {key: a1[key] for key in ("width", "blocks", "trainable_parameters")}
    overlay = {
        "schema": "m3_base_terrain_migration_contract.v1",
        "mode": "DESIGN_ONLY",
        "baseline_head": HEAD,
        "historical_design_sha256": r1.DESIGN_SHA,
        "r3_result_sha256": r3.RESULT_SHA,
        "old_task": r0.PRIMARY,
        "effective_task": "AUTHENTICATED_FABDEM_V1_2_30M_CLASS_TO_INDEPENDENT_10M_REFERENCE",
        "supersedes_only": [
            "PRIMARY_BASE_TERRAIN_IDENTITY",
            "BASE_TERRAIN_DATUM",
            "BASE_TERRAIN_UNIT_SEMANTICS",
            "DEPLOYMENT_INPUT_MATCH",
            "DERIVED_BASE_GRID_CONSTRUCTION",
        ],
        "r0_inheritance": "Inherit every other R0 architecture, loss, training and selection rule.",
        "authorization": authorization,
        "historical_fathom": historical,
        "fabdem_research_base": research,
        "deployment_input_match": False,
        "production_migration": "NOT_AUTHORIZED",
        "production_evaluation_required": "M3_FABDEM_PRODUCTION_MIGRATION_EVALUATION",
        "future_research_claim": "FABDEM_BASED_M3_RESEARCH_MODEL",
        "claim_scope": "FABDEM research only. M2 findings retain their historical Fathom scope.",
        "grid_contract": {"filename": GRID, "sha256": hashes["M3_FABDEM_B10_GRID_CONTRACT_SHA256"]},
        "provenance_contract": {
            "filename": PROVENANCE,
            "sha256": hashes["M3_FABDEM_SAMPLE_PROVENANCE_CONTRACT_SHA256"],
        },
        "target_requirements": {
            "requalify_all_sources_including_five_r1_candidates": True,
            "maximum_native_pixel_size_m": 10,
            "surface": "Independent bare-earth terrain with documented semantics.",
            "required_evidence": [
                "source identity and hash",
                "resolution",
                "terrain semantics",
                "horizontal CRS",
                "vertical datum",
                "physical units",
                "NoData and mask",
                "FABDEM valid overlap",
                "Sentinel overlap and measured joint validity",
                "license",
                "geographic independence",
            ],
            "required_vertical_reference": DATUM,
            "allowed_datum_states": ["MATCHES_EGM2008", "RESOLVABLE_TO_EGM2008"],
            "authoritative_conversion_fields": TRANSFORM_FIELDS,
            "empirical_vertical_alignment_allowed": False,
            "construction": "Deterministic 10 m downsampling without sharpening or cubic detail.",
            "residual": "R_target = T10 - B10",
            "residual_support": "Same grid, EGM2008-compatible meters, joint valid support.",
            "minimum_independent_real_source_groups": 3,
            "required_splits": ["TRAIN", "DEV", "CONFIRM"],
            "random_patch_split_allowed": False,
            "independent_confirm_group_sealed": True,
            "r0_split_and_selection_contract_applies": True,
        },
        "channels_in_order": CHANNELS,
        "sentinel": {
            "bands_in_order": ["B04", "B03", "B02", "B08"],
            "align_to": "Exact T10/B10 grid",
            "reflectance_multiplier": 0.0001,
            "ndvi": "(NIR - Red) / (NIR + Red + 1e-6)",
            "ndvi_clipping": False,
            "catalog_feasibility": "PASS",
            "minimum_pixelwise_joint_valid_percent": 95,
            "joint_valid_status": "UNMEASURED",
        },
        "candidates": r0.CANDIDATES,
        "a1": a1_frozen,
        "paired_training": {
            "from_scratch": True,
            "identical_across_candidates": [
                "corpus",
                "TRAIN",
                "DEV",
                "normalization",
                "target scale",
                "augmentation",
                "optimizer policy",
                "horizon policy",
            ],
            "normalization_and_target_scale_fit": "FINAL_M3_TRAIN_ONLY",
        },
        "evaluation": {
            "B0_M3": "FABDEM_DERIVED_B10",
            "accuracy": "R0 DEV candidate vs B0 gates",
            "structure": ["slope", "roughness", "curvature", "local relief"],
            "structural_and_hydro_comparators": ["B0_M3", "M3 SR", "T10"],
            "hydro_thresholds": "Freeze from R0 and new corpus design before candidate evaluation.",
            "periodicity": ["prediction error SR_pred - T10", "phase consistency"],
            "historical_nine_i16a_rois": "HISTORICAL_DEVELOPMENT_DIAGNOSTIC_ONLY",
            "m2_comparison": "HISTORICAL_SYSTEM_LEVEL",
        },
        "hardware": {
            "a1_cpu_batch1_fp32": {
                "forward": "PASS",
                "backward": "PASS",
                "adam_allocation": "PASS",
            },
            "gpu_detected": "NVIDIA T1000 8 GB",
            "project_pytorch": "CPU_ONLY",
            "gpu_feasibility": "UNRESOLVED",
            "gpu_gate": "Separate technical prerequisite before expensive training.",
        },
        "isolation": {
            **r3.LOCKS,
            "PEC_EXCLUDED_FROM": [
                "TRAIN",
                "DEV",
                "M3_CONFIRM",
                "normalization",
                "target scale",
                "datum calibration",
            ],
            "SOURCE_MUTATIONS": 0,
            "ENVIRONMENT_CHANGE": False,
        },
        "next_stage": NEXT_STAGE,
    }
    files[MIGRATION] = encode(overlay)
    hashes["M3_BASE_TERRAIN_MIGRATION_CONTRACT_SHA256"] = digest(files[MIGRATION])
    decision = {
        "M3_R4_STATUS": "PASS_DESIGN_ONLY",
        "BASELINE_HEAD": HEAD,
        "M3_R0_STATUS": "PASS_DESIGN_ONLY",
        "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
        "M3_R1_STATUS": "BLOCKED_VERTICAL_REFERENCE",
        "M3_R1_RESULT_SHA256": r2.R1_SHA,
        "M3_R2_STATUS": "BLOCKED_VERTICAL_REFERENCE",
        "M3_R2_RESULT_SHA256": r2.RESULT_SHA,
        "M3_R3_STATUS": "PASS_AUTHENTICATED_RESEARCH_BASE",
        "M3_R3_RESULT_SHA256": r3.RESULT_SHA,
        "USER_AUTHORIZED_MIGRATION": True,
        **authorization,
        "HISTORICAL_FATHOM_SHA256": historical["sha256"],
        "HISTORICAL_FATHOM_ROLE": historical["role"],
        "HISTORICAL_FATHOM_PROVENANCE": historical["provenance"],
        "HISTORICAL_FATHOM_VERTICAL_REFERENCE": historical["vertical_reference"],
        "M3_PRIMARY_BASE_TERRAIN": "FABDEM_V1_2",
        "M3_PRIMARY_BASE_TERRAIN_ID": RESEARCH_BASE,
        "FABDEM_VERSION": research["version"],
        "FABDEM_PROVENANCE_GRADE": research["provenance"],
        "FABDEM_AUTHENTICATED_TILE_COUNT": research["authenticated_tile_count"],
        "FABDEM_VERTICAL_REFERENCE": research["vertical_reference"],
        "FABDEM_PHYSICAL_UNIT": research["physical_units"],
        "FABDEM_VALID_COVERAGE": frozen["valid_coverage_percent"],
        "FABDEM_RESEARCH_USE_STATUS": research["research_use_status"],
        "FABDEM_RESEARCH_USE_ALLOWED": research["research_use_allowed"],
        "M3_RESEARCH_PATH_ALLOWED": True,
        "FABDEM_PRODUCTION_LICENSE_STATUS": research["production_license_status"],
        "FABDEM_PRODUCTION_DEPLOYMENT": "NOT_CLEARED",
        "DEPLOYMENT_INPUT_MATCH": False,
        "PRODUCTION_MIGRATION": "NOT_AUTHORIZED",
        "PRODUCTION_MIGRATION_AUTHORIZED": False,
        "B10_TARGET_GRID_AUTHORITY": grid["target_grid_authority"],
        "B10_RESAMPLING": grid["resampling"],
        "B10_VALIDITY_POLICY": grid["nodata"]["validity_policy"],
        "CHANNEL7_SEMANTICS": grid["channel7"]["meaning"],
        "TARGET_REQUIRED_VERTICAL_REFERENCE": DATUM,
        "M3_CANDIDATE_COUNT": len(r0.CANDIDATES),
        "A1_PARAMETER_COUNT": a1_frozen["trainable_parameters"],
        **hashes,
        "EFFECTIVE_M3_DESIGN": {
            "M3_R0_DESIGN_SHA256": r1.DESIGN_SHA,
            "M3_BASE_TERRAIN_MIGRATION_CONTRACT_SHA256": hashes[
                "M3_BASE_TERRAIN_MIGRATION_CONTRACT_SHA256"
            ],
        },
        "SENTINEL_JOINT_VALID_95_STATUS": "UNMEASURED",
        "GPU_FEASIBILITY": "UNRESOLVED",
        **r3.LOCKS,
        "SOURCE_MUTATIONS": 0,
        "NEXT_STAGE": NEXT_STAGE,
        "authenticated_input_receipts": {path.as_posix(): info for path, info in receipts.items()},
    }
    files["decision.json"] = encode(decision)
    return files, decision


def check_preserved(receipts):
    for path, expected in receipts.items():
        current = r3.safe_path(path).stat()
        require(
            (current.st_size, current.st_mtime_ns) == (expected["bytes"], expected["mtime_ns"]),
            f"SIZE_OR_MTIME_CHANGED: {path.name}",
        )


def run(*, verify):
    out = r3.safe_path(OUT)
    require(out.is_dir() if verify else not out.exists(), "WRONG_OUTPUT_STATE")
    receipts, frozen = authenticate()
    files, decision = package(frozen, receipts)
    if verify:
        require({path.name for path in out.iterdir()} == set(files), "R4_FILE_SET_CHANGED")
        outputs = {}
        for name, data in files.items():
            path = r3.safe_path(out / name)
            outputs[path] = r1.authenticated_file(path, digest(data))
        check_preserved({**receipts, **outputs})
        authenticate_head()
        return {
            "VERIFY_STATUS": "PASS",
            "READ_ONLY": True,
            "MODEL_FORWARDS": 0,
            "TRAINING_STEPS": 0,
            "SCIENTIFIC_OPTIMIZER_STEPS": 0,
            "PEC_READS": 0,
            "I15_TARGET_READS": 0,
            "M3_CONFIRM_READS": 0,
            "SOURCE_MUTATIONS": 0,
            "sealed_artifact_count": len(outputs),
            "authenticated_input_file_count": len(receipts),
            "hash_size_mtime_preserved": True,
            "M3_R4_STATUS": decision["M3_R4_STATUS"],
            "EFFECTIVE_M3_DESIGN": decision["EFFECTIVE_M3_DESIGN"],
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as staging:
        pending = Path(staging) / out.name
        pending.mkdir()
        for name, data in files.items():
            (pending / name).write_bytes(data)
        check_preserved(receipts)
        authenticate_head()
        pending.rename(out)
    return {key: value for key, value in decision.items() if key != "authenticated_input_receipts"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", action="store_true", help="Authenticate an existing R4 package."
    )
    args = parser.parse_args()
    try:
        print(encode(run(verify=args.verify)).decode(), end="")
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
