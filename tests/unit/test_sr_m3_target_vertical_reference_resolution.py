"""R8 geodetic gates, isolated numerical checks, and sealed inputs."""

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r8 = importlib.import_module("resolve_sr_m3_target_vertical_reference")


def test_r8_authenticates_exact_r7_window_and_eight_distinct_cores():
    assert r8.HEAD == "bd19bfb04236aac0ea715b83a688e242e5dadd9c"
    inputs = r8.authenticate()
    assert inputs["r7_sha"] == r8.r7.RESULT_SHA
    assert inputs["scenario"] == "E2_GEOBASES_ES_TARGETED"
    assert len(set(inputs["cores"])) == 8
    assert inputs["cores"][0] == (294400, 7680000)
    assert inputs["cores"][-1] == (300800, 7699200)


@pytest.fixture
def complete_evidence():
    return {
        "native_vertical_reference": "Authoritatively bound historical reference",
        "lineage": "L3",
        "source_height_type": True,
        "mapgeo2010_version_bound_to_source": True,
        "source_sign_resolved": True,
        "frame_operation_3d": "Synthetic complete operation",
        "tide_compatible": True,
        "target_sign_resolved": True,
        "mapgeo2010_artifact_authenticated": True,
        "mapgeo2010_interpolation_reproducible": True,
        "egm2008_provenance_authenticated": True,
        "domain_valid": True,
        "independent_validation_pass": True,
    }


def test_horizontal_crs_alone_has_no_vertical_grade(complete_evidence):
    assert r8.grade({**complete_evidence, "native_vertical_reference": "EPSG:31984"}) == "V0"
    assert r8.grade({"native_vertical_reference": "Imbituba", "lineage": "L2"}) == "V1"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("lineage", "L2"),
        ("frame_operation_3d", None),
        ("tide_compatible", False),
        ("source_height_type", None),
        ("mapgeo2010_version_bound_to_source", False),
    ],
)
def test_v3_requires_l3_height_type_frame_tide_and_historical_build(
    complete_evidence, field, value
):
    assert r8.grade(complete_evidence) == "V3"
    assert r8.grade({**complete_evidence, field: value}) == "V1"


@pytest.mark.parametrize(
    "field",
    [
        "mapgeo2010_artifact_authenticated",
        "egm2008_provenance_authenticated",
        "domain_valid",
        "independent_validation_pass",
    ],
)
def test_v3_requires_exact_artifacts_domain_and_independent_validation(complete_evidence, field):
    assert r8.grade({**complete_evidence, field: False}) == "V2"


@pytest.mark.parametrize("model", ["MAPGEO2015", "hgeoHNOR2020"])
def test_historical_geoid_model_cannot_be_substituted(model):
    r8.require_historical_model("MAPGEO2010")
    with pytest.raises(ValueError, match="HISTORICAL_MAPGEO2010_SUBSTITUTION_FORBIDDEN"):
        r8.require_historical_model(model)


def test_fitted_target_base_shift_is_forbidden(complete_evidence):
    with pytest.raises(ValueError, match="EMPIRICAL_TARGET_BASE_FIT_FORBIDDEN"):
        r8.grade(complete_evidence, empirical_fit=True)


def test_synthetic_geoid_sign_and_metre_precision():
    h = r8.recover_ellipsoidal(100.123456, -7.25)
    assert h == pytest.approx(92.873456, abs=1e-12)
    assert r8.to_gravity_height(h, -7.25) == pytest.approx(100.123456, abs=1e-12)
    assert r8.to_gravity_height(h, 2.1) == pytest.approx(90.773456, abs=1e-12)
    assert r8.bilinear_at(np.array([[0, 10], [20, 30]]), 0.25, 0.75) == 17.5


def test_domain_requires_full_interpolation_neighborhood():
    affine = Affine(1, 0, 0, 0, -1, 4)
    assert r8.interpolation_window((0.6, 1.6, 1.4, 2.4), affine, 4, 4) == (0, 1, 2, 3)
    with pytest.raises(ValueError, match="OUTSIDE_GEOID_GRID_SUPPORT"):
        r8.interpolation_window((0, 1, 2, 3), affine, 4, 4)


@pytest.mark.parametrize("name", ["PEC", "referencias", "S02-I15-closed", "M3_CONFIRM"])
def test_protected_target_paths_are_rejected(name):
    with pytest.raises(ValueError, match="LOCKED_"):
        r8.r3.safe_path(r8.DATA / name / "target.tif")


def test_sealed_evidence_keeps_survey_and_raster_vertical_claims_separate():
    if not r8.OUT.is_dir():
        pytest.skip("Requires local R8 seal")
    decision = r8.r3.read(r8.OUT / "decision.json")
    native = r8.r3.read(r8.OUT / r8.LINEAGE)
    validation = r8.r3.read(r8.OUT / r8.VALIDATION)
    assert decision["MAPES_TECHNICAL_REFERENCE_AUTHENTICATED"]
    assert native["survey_reference"]["pdf_sha256"] == r8.OBSERVED_SHA["mapes_reference"]
    assert native["survey_reference"]["vertical_reference"] == "Marégrafo de Imbituba-SC"
    assert native["survey_reference"]["model"] == "MAPGEO2010"
    assert decision["MAPES_SURVEY_VERTICAL_GRADE"] == "V1"
    assert decision["GEOBASES_5M_VERTICAL_LINEAGE_GRADE"] == "L2_ALTIMETRIC_SOURCE_LINKED"
    assert decision["GEOBASES_NATIVE_VERTICAL_GRADE"] == "V0"
    assert decision["GEOBASES_EGM2008_COMPATIBILITY"] == "PARTIAL"
    assert decision["VERTICAL_TRANSFORM_EXECUTABLE"] is False
    assert validation["all_eight_cores_within_both_geoid_grid_domains"]
    assert validation["geoid_component_validation"] == "PASS"
    assert validation["mapgeo_original_and_isg_nodes_exactly_equal"] == 265680
    assert decision["PRODUCTION_CHANGE"] is False
    assert all(
        decision[key] == 0
        for key in (
            "TARGET_RASTER_DOWNLOADS",
            "NEW_FABDEM_DOWNLOADS",
            "NEW_FABDEM_EXTRACTIONS",
            "SENTINEL_DOWNLOADS",
            "REAL_MODEL_FORWARDS",
            "REAL_MODEL_TRAINING_STEPS",
            "PEC_REFERENCE_ELEVATION_READS",
            "I15_TARGET_READS",
            "M3_CONFIRM_SCIENTIFIC_READS",
        )
    )


def test_verify_remains_offline_and_read_only(monkeypatch):
    import rasterio

    if not r8.OUT.is_dir():
        pytest.skip("Requires local R8 seal")
    original_open = Path.open

    def readonly(path, mode="r", *args, **kwargs):
        assert mode in {"r", "rb"}
        r8.r3.safe_path(path)
        return original_open(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("R8 verify attempted acquisition, transformation, or a write")

    monkeypatch.setattr(Path, "open", readonly)
    monkeypatch.setattr(rasterio, "open", forbidden)
    for name in ("urlopen", "ZipFile", "validate_components", "acquire_geodetic", "seal_run"):
        monkeypatch.setattr(r8, name, forbidden)
    inputs = r8.authenticate()
    r8.geodetic_receipts(inputs["receipts"])
    receipt = r8.verify_run(r8.OUT, inputs["receipts"])
    assert receipt["VERIFY_STATUS"] == "PASS"
    assert receipt["READ_ONLY"]
    assert receipt["sealed_artifact_count"] == 8
    assert receipt["hash_preserved"]
    assert receipt["size_preserved"]
    assert receipt["mtime_preserved"]
