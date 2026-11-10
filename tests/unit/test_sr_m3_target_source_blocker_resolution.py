"""R6 ancestry, delivery, vertical and isolation checks."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r6 = importlib.import_module("resolve_sr_m3_target_source_blockers")


def test_r6_authenticates_exact_head_and_r5_blocked_state():
    assert r6.HEAD == "abaa89b723c01ad2019a5afeb30e03d556c76cfb"
    inputs = r6.authenticate()
    assert inputs["r5"]["M3_R5_STATUS"] == "BLOCKED_MULTIPLE_CONSTRAINTS"
    assert inputs["r5"]["INDEPENDENT_ELIGIBLE_GROUP_COUNT"] == 0
    assert inputs["r5"]["FABDEM_VERSION"] == "V1-2"
    assert inputs["r5"]["FABDEM_VERTICAL_REFERENCE"] == "EGM2008"
    assert inputs["r5"]["FABDEM_PHYSICAL_UNIT"] == "meters"
    assert len(inputs["tiles"]) == 12
    assert inputs["grid"]["FABDEM_DECODE_SCALE"] == 1.0
    assert inputs["grid"]["round_decimals"] is None
    assert inputs["r5"]["MIN_SENTINEL_JOINT_VALIDITY"] == 0.95


def test_sigsc_native_product_metadata_does_not_establish_vertical_crs():
    fields = r6.SIGSC_METADATA_FIELDS
    assert fields["resolution_m"] == 1.0
    assert fields["terrain"] == "BARE_EARTH_DTM"
    assert fields["horizontal_crs"] == "EPSG:31982"
    assert r6.vertical_grade(fields["horizontal_crs"], authority=True) == "V0_UNRESOLVED"
    assert r6.vertical_grade("Imbituba", authority=True) == "V1_DATUM_IDENTIFIED"


def test_hgeo_alone_does_not_convert_to_egm2008():
    bridge = {"source_separation_model": "hgeoHNOR2020"}
    assert r6.vertical_grade("Imbituba", authority=True, bridge=bridge) == "V1_DATUM_IDENTIFIED"
    bridge["egm2008_model"] = "NGA EGM2008"
    assert r6.vertical_grade("Imbituba", authority=True, bridge=bridge) == (
        "V2_TRANSFORM_PATH_IDENTIFIED"
    )


@pytest.mark.parametrize(
    "field",
    ["source_realization", "height_type", "tide_system_compatibility", "grid_sha256"],
)
def test_v3_requires_every_mandatory_bridge_field(field):
    bridge = dict.fromkeys(r6.BRIDGE_FIELDS, "synthetic validation evidence")
    assert r6.vertical_grade("Imbituba", authority=True, bridge=bridge) == (
        "V3_REPRODUCIBLE_EGM2008_COMPATIBILITY"
    )
    del bridge[field]
    assert r6.vertical_grade("Imbituba", authority=True, bridge=bridge) == (
        "V2_TRANSFORM_PATH_IDENTIFIED"
    )
    with pytest.raises(ValueError, match="EMPIRICAL_VERTICAL_FIT_FORBIDDEN"):
        r6.vertical_grade("Imbituba", authority=True, bridge=bridge, empirical_fit=True)


def test_free_access_is_not_training_permission():
    assert r6.license_grade(free_access=True) == "L1_FREE_ACCESS_ONLY"
    assert r6.license_grade(free_access=True, research_terms=True) == "L2_RESEARCH_REUSE_SUPPORTED"
    assert r6.license_grade(training_terms=True, forbidden=True) == "L4_INCOMPATIBLE"


@pytest.mark.parametrize(
    ("overlap", "meters", "terrain", "access"),
    [(0, 0.5, True, True), (1, 12, True, True), (1, 0.5, False, True), (1, 0.5, True, False)],
)
def test_ineligible_alternatives_fail_before_download(overlap, meters, terrain, access):
    assert not r6.prescreen(overlap, meters, terrain, access)


def test_admin_footprint_cannot_qualify_even_with_full_measured_proxy_support():
    evidence = {
        "footprint_kind": "ADMINISTRATIVE_PROXY",
        "vertical_grade": "V3_REPRODUCIBLE_EGM2008_COMPATIBILITY",
        "license_grade": "L2_RESEARCH_REUSE_SUPPORTED",
        "sufficient_contiguous_area": True,
        "fabdem_fraction": 1.0,
        "sentinel_fraction": 1.0,
    }
    assert not r6.eligible_group(evidence)
    evidence["footprint_kind"] = "AUTHENTICATED_RASTER_VALID_COVERAGE"
    assert r6.eligible_group(evidence)
    evidence["sentinel_fraction"] = 0.9499
    assert not r6.eligible_group(evidence)
    evidence["sentinel_fraction"] = 0.95
    assert r6.eligible_group(evidence)


def test_same_family_distant_groups_are_distinct_geographies():
    from shapely.geometry import box, mapping

    def group(name, lon):
        return {
            "group_id": name,
            "source_family": "SIGSC_STATEWIDE",
            "acquisition_identity": "SIGSC_STATEWIDE",
            "footprint_kind": "AUTHENTICATED_RASTER_VALID_COVERAGE",
            "footprint_wgs84": mapping(box(lon, -27, lon + 0.03, -26.97)),
            "vertical_grade": "V3_REPRODUCIBLE_EGM2008_COMPATIBILITY",
            "license_grade": "L2_RESEARCH_REUSE_SUPPORTED",
            "sufficient_contiguous_area": True,
            "fabdem_fraction": 0.95,
            "sentinel_fraction": 0.95,
            "qualified_usable_area_km2": 10,
            "qualified_blocks": 8,
            "possible_roles": ["TRAIN", "DEV", "CONFIRM"],
            "eligible": True,
        }

    left, right = group("left", -50), group("right", -49)
    assert r6.geographical_independence(left, right)
    assert not r6.geographical_independence(left, group("adjacent", -49.97))
    result = r6.assembly(
        [left, right],
        {
            "min_train_groups": 2,
            "min_dev_groups": 6,
            "min_confirm_groups": 2,
            "min_blocks_each_of_dev_and_confirm": 8,
        },
    )
    assert result["geographic_group_count"] == 2
    assert result["source_family_count"] == 1
    assert not result["r0_split"]["simultaneous_feasibility"]


@pytest.mark.parametrize("part", ["PEC", "referencias", "S02-I15-holdout", "M3_CONFIRM"])
def test_target_reads_are_blocked_in_protected_paths(part):
    with pytest.raises(ValueError, match="LOCKED_"):
        r6.r5.qualification_path(r6.DATA / part / "target.tif", None, "technical_support")


def test_sealed_evidence_contains_real_sheet_support_and_inherited_dunes():
    if not r6.OUT.is_dir():
        pytest.skip("Requires the local R6 seal")
    coverage = r6.r3.read(r6.OUT / "authenticated_target_coverage_audit.json")
    sc = coverage["SIGSC_STATEWIDE"]
    assert sc["actual_file_count"] == 0
    assert sc["fabdem_strict_valid_fraction"] is None
    assert sc["sentinel_joint_valid_fraction"] is None
    tiff = coverage["BLUMENAU_MDT_2022_2023"]["tiff"]
    assert tiff["pixel_size"] == [0.5, 0.5]
    assert tiff["file"]["sha256"] == r6.BLUMENAU_RASTER_SHA
    assert tiff["fabdem"]["strict_valid_fraction"] == 1.0
    assert tiff["sentinel"]["joint_valid_fraction"] == 1.0
    dunes = coverage["DUNES_BRA"]
    assert dunes["status"] == "DEPRIORITIZED"
    assert not r6.r5.meets_support(dunes["fabdem"])
    assert not r6.r5.meets_support(dunes["sentinel"])


def test_verify_only_reads_immutable_receipts(monkeypatch):
    import rasterio

    if not r6.OUT.is_dir():
        pytest.skip("Requires the local R6 seal")
    path_open = Path.open

    def readonly(path, mode="r", *args, **kwargs):
        assert mode in {"r", "rb"}
        r6.r3.safe_path(path)
        return path_open(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("R6 verifier attempted acquisition, extraction or raster evaluation")

    monkeypatch.setattr(r6, "urlopen", forbidden)
    monkeypatch.setattr(rasterio, "open", forbidden)
    monkeypatch.setattr(r6, "collect", forbidden)
    monkeypatch.setattr(r6, "seal_run", forbidden)
    monkeypatch.setattr(Path, "open", readonly)
    inputs = r6.authenticate()
    r6.sample_receipts(inputs["receipts"])
    receipt = r6.verify_run(r6.OUT, inputs["receipts"])
    assert receipt["READ_ONLY"]
    assert receipt["sealed_artifact_count"] == 8
    assert receipt["hash_size_mtime_preserved"]
    assert all(
        receipt[key] == 0
        for key in (
            "WEB_REQUESTS",
            "DOWNLOADS",
            "NEW_EXTRACTIONS",
            "RASTER_REPROCESSING",
            "DATUM_TRANSFORM_EXECUTION",
            "MODEL_FORWARDS",
            "TRAINING_STEPS",
            "PEC_READS",
            "I15_READS",
            "CONFIRM_SCIENTIFIC_READS",
            "SOURCE_MUTATIONS",
        )
    )
