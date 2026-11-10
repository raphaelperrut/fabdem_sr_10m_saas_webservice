"""Source, support, split and read-only controls for R5."""

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r5 = importlib.import_module("requalify_sr_m3_target_sources")


def test_r5_head_is_authenticated():
    assert r5.HEAD == "2d37a2a57301f23b16c8ddf82d29e249cf01c494"
    r5.authenticate_head()


def test_authenticated_r4_base_and_historical_fathom_are_distinct():
    _, overlay, grid, tiles, *_ = r5.authenticate()
    base = overlay["fabdem_research_base"]
    assert base["identity"] != overlay["historical_fathom"]["identity"]
    assert grid["source_identity"] == base["identity"] == "FABDEM_V1_2_AUTHENTICATED_12_TILE_SET"
    assert base["version"] == "V1-2"
    assert base["provenance"] == "B4_RESEARCH_BASE_FULLY_QUALIFIED"
    assert base["vertical_reference"] == "EGM2008"
    assert base["physical_units"] == "meters"
    assert len(tiles) == 12
    assert grid["FABDEM_DECODE_SCALE"] == 1.0
    assert grid["round_decimals"] is None
    assert grid["nodata"]["validity_policy"] == "ALL_POSITIVE_WEIGHT_NEIGHBORS_VALID"
    assert len(overlay["channels_in_order"]) == 7
    for tile in tiles:
        assert Path(tile["destination"]) != r5.r1.FATHOM


@pytest.mark.parametrize(
    ("meters", "label"), [(12, "INELIGIBLE"), (10, "ACCEPTABLE"), (2.5, "EXCELLENT")]
)
def test_resolution_class(meters, label):
    assert r5.resolution_class(meters) == label


def test_datum_authentication_and_no_empirical_offsets():
    conversion = dict.fromkeys(r5.r4.TRANSFORM_FIELDS, "authenticated")
    conversion.update(
        method="AUTHORITATIVE_DETERMINISTIC_TRANSFORM",
        source_vertical_crs="EPSG:4979",
        destination_vertical_crs="EGM2008",
    )
    assert r5.datum_state("EGM2008") == "MATCHES_EGM2008"
    assert r5.datum_state("EPSG:4979", conversion) == "RESOLVABLE_TO_EGM2008"
    assert r5.datum_state("UNKNOWN", conversion) == "UNRESOLVED"
    assert r5.datum_state("EGM2008", contradictory=True) == "CONTRADICTORY"
    with pytest.raises(ValueError, match="EMPIRICAL_VERTICAL_ALIGNMENT_FORBIDDEN"):
        r5.datum_state("EGM2008", empirical_offset=True)


@pytest.mark.parametrize(("fraction", "passes"), [(0.9499, False), (0.95, True), (None, False)])
def test_frozen_support_thresholds(fraction, passes):
    assert r5.meets_support(fraction) is passes


def test_strict_bilinear_requires_every_positive_weight_neighbor():
    u = np.array([0.0, 0.5, 0.0])
    v = np.array([0.0, 0.5, 0.5])
    actual = r5.strict_mask(u, v, lambda rows, cols: (rows != 1) | (cols != 1))
    np.testing.assert_array_equal(actual, [True, False, True])
    edge = r5.strict_mask(np.array([0.0, -0.1]), np.zeros(2), lambda rows, cols: cols >= 0)
    np.testing.assert_array_equal(edge, [True, False])


def test_individually_passing_sentinel_bands_can_fail_joint_gate():
    masks = {band: np.ones((100, 100), dtype=bool) for band in r5.BANDS}
    for index, mask in enumerate(masks.values()):
        mask[index * 2 : index * 2 + 2, :] = False
        assert r5.meets_support(mask.mean())
    joint = r5.joint_mask(masks)
    assert joint.mean() == pytest.approx(0.92)
    assert not r5.meets_support(joint.mean())
    masks.pop("B08")
    with pytest.raises(ValueError, match="EXACT_FOUR_SENTINEL_BANDS_REQUIRED"):
        r5.joint_mask(masks)


def group(index, x):
    from shapely.geometry import box, mapping

    return {
        "eligible": True,
        "group_id": f"g{index}",
        "acquisition_identity": f"survey{index}",
        "qualified_usable_area_km2": 100 - index,
        "footprint_wgs84": mapping(box(x, -27, x + 0.01, -26.99)),
        "possible_roles": ["TRAIN", "DEV", "CONFIRM"],
        "qualified_blocks": 8,
    }


def test_geographic_group_floor_and_r0_roles():
    groups = [group(1, -50), group(2, -49), group(3, -48)]
    minimum = {"TRAIN": 1, "DEV": 1, "CONFIRM": 1}
    two = r5.split_feasibility(groups[:2], minimum, 8)
    three = r5.split_feasibility(groups, minimum, 8)
    assert r5.decision_status(two, []) == "BLOCKED_INSUFFICIENT_GROUP_COUNT"
    assert two["TRAIN_FEASIBLE"]
    assert two["DEV_FEASIBLE"]
    assert two["CONFIRM_FEASIBLE"]
    assert not two["simultaneous_feasibility"]
    assert r5.decision_status(three, []) == "PASS_QUALIFIED_FOR_CORPUS_DESIGN"
    assert three["provisional_assignment"] == {"TRAIN": ["g1"], "DEV": ["g2"], "CONFIRM": ["g3"]}
    original_r0 = r5.split_feasibility(groups, {"TRAIN": 2, "DEV": 6, "CONFIRM": 2}, 8)
    assert not original_r0["simultaneous_feasibility"]
    with pytest.raises(ValueError, match="RANDOM_PATCH_SPLIT_FORBIDDEN"):
        r5.split_feasibility(groups, minimum, 8, method="RANDOM_PATCH")


def test_geographic_buffers_and_same_acquisition_fail_independence():
    original = group(1, -50)
    assert not r5.independent(original, group(2, -49.99))
    assert not r5.independent(original, group(2, -49.98))
    assert not r5.independent(original, group(1, -49))
    assert r5.independent(original, group(2, -49))


@pytest.mark.parametrize("folder", ["referencias", "PEC", "S02-I15-closed", "M3_CONFIRM"])
def test_locked_target_paths(folder):
    with pytest.raises(ValueError, match="LOCKED_"):
        r5.qualification_path(r5.r4.r2.DATA / folder / "target.tif", "TRAIN", "technical_support")


def test_provisional_confirm_support_access_and_scientific_lock(tmp_path):
    path = tmp_path / "technical_metadata.tif"
    assert r5.qualification_path(path, "CONFIRM", "technical_support") == path
    with pytest.raises(ValueError, match="SCIENTIFIC_ACCESS_FORBIDDEN"):
        r5.qualification_path(path, "CONFIRM", "model_evaluation")


def test_write_once_and_detect_tampered_seal(tmp_path, monkeypatch):
    monkeypatch.setattr(r5, "authenticate_head", lambda: None)
    out = tmp_path / "run01"
    decision = {"BASELINE_HEAD": r5.HEAD, "M3_R5_STATUS": "BLOCKED_VERTICAL_DATUM"}
    artifacts = dict.fromkeys(r5.ARTIFACTS, {})
    decision = r5.write_run(out, {}, artifacts, decision)
    assert {path.name for path in out.iterdir()} == {
        *r5.ARTIFACTS,
        "result_manifest.json",
        "decision.json",
    }
    result_sha = decision[r5.RESULT_KEY]
    assert r5.verify_run(out, {}, expected_sha=result_sha)["READ_ONLY"]
    with pytest.raises(ValueError, match="WRONG_OUTPUT_STATE"):
        r5.write_run(out, {}, artifacts, decision)
    (out / r5.ARTIFACTS[0]).write_bytes(b"[]")
    with pytest.raises(ValueError, match="R5_ARTIFACT_HASH_OR_SIZE_CHANGED"):
        r5.verify_run(out, {}, expected_sha=result_sha)


def test_real_verify_has_no_raster_web_or_write(monkeypatch):
    import rasterio

    if not r5.OUT.is_dir():
        pytest.skip("Requires the sealed local R5 run")

    def forbidden(*args, **kwargs):
        pytest.fail("Verifier attempted raster processing or a write")

    open_path = Path.open

    def read_only(path, mode="r", *args, **kwargs):
        assert mode in {"r", "rb"}
        r5.r3.safe_path(path)
        return open_path(path, mode, *args, **kwargs)

    monkeypatch.setattr(rasterio, "open", forbidden)
    monkeypatch.setattr(r5, "collect", forbidden)
    monkeypatch.setattr(r5, "write_run", forbidden)
    monkeypatch.setattr(Path, "open", read_only)
    inputs, *_ = r5.authenticate()
    result = r5.verify_run(r5.OUT, inputs)
    assert result["hash_size_mtime_preserved"]
    assert result["sealed_artifact_count"] == 8
    assert all(
        result[key] == 0
        for key in (
            "WEB_REQUESTS",
            "DOWNLOADS",
            "RASTER_REPROCESSING",
            "MODEL_FORWARDS",
            "MODEL_TRAINING",
            "PEC_READS",
            "I15_TARGET_READS",
            "M3_CONFIRM_SCIENTIFIC_READS",
            "SOURCE_MUTATIONS",
        )
    )
