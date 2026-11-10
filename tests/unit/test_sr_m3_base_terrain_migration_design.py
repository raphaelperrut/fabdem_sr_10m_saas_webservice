"""R4 integrity and synthetic grid checks without scientific raster access."""

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r4 = importlib.import_module("design_sr_m3_base_terrain_migration")
fathom = importlib.import_module("fathom_values")


@pytest.fixture
def planar_source():
    source = r4.Grid(3, 3, "EPSG:31983", (30, 0, 0, 0, -30, 90))
    rows, cols = np.indices((3, 3))
    values = 134.56789 + 4 * cols + 8 * rows
    return source, values, np.ones(values.shape, dtype=bool)


def test_bilinear_is_on_exact_t10_grid_in_physical_meters(planar_source):
    source, values, valid = planar_source
    target = r4.Grid(2, 2, source.crs, (10, 0, 20, 0, -10, 70))
    actual, base, channel7 = r4.synthetic_b10(values, valid, source, target)
    assert actual is target
    assert base.shape == (target.height, target.width)
    assert actual.crs == target.crs
    assert actual.transform == target.transform
    np.testing.assert_allclose(
        base, 134.56789 + np.array([[4, 16 / 3], [20 / 3, 8]]), rtol=0, atol=1e-10
    )
    np.testing.assert_array_equal(channel7, np.ones_like(base))


def test_projected_target_centers_transform_into_native_geographic_grid():
    # At the equator the center of the second target pixel is exactly (0, 0).
    source = r4.Grid(1, 1, "EPSG:4326", (1 / 3600, 0, -1 / 7200, 0, -1 / 3600, 1 / 7200))
    target = r4.Grid(2, 1, "EPSG:32631", (10, 0, 166006.44308054057, 0, -10, 5))
    # Use a padded planar source to avoid testing numeric snap at a geographic boundary.
    padded = r4.Grid(3, 3, source.crs, (1 / 3600, 0, -3 / 7200, 0, -1 / 3600, 3 / 7200))
    values = np.tile([100.0, 101.0, 102.0], (3, 1))
    grid, base, channel7 = r4.synthetic_b10(values, np.ones((3, 3), bool), padded, target)
    assert grid == target
    assert base[0, 1] == pytest.approx(101.0, abs=1e-9)
    assert base[0, 0] == pytest.approx(100.676924, abs=1e-5)
    assert channel7.tolist() == [[1, 1]]


@pytest.mark.parametrize("kind", ["sentinel", "nan", "mask", "outside"])
def test_strict_nodata_and_channel7(planar_source, kind):
    source, values, valid = planar_source
    target = r4.Grid(1, 1, source.crs, (10, 0, 25, 0, -10, 65))
    if kind == "sentinel":
        values[1, 1] = -9999
    elif kind == "nan":
        values[1, 1] = np.nan
    elif kind == "mask":
        valid[1, 1] = False
    else:
        target = r4.Grid(1, 1, source.crs, (10, 0, 0, 0, -10, 90))
    _, base, channel7 = r4.synthetic_b10(values, valid, source, target)
    assert np.isnan(base[0, 0])
    assert channel7[0, 0] == 0


def test_exact_center_does_not_require_zero_weight_neighbors():
    source = r4.Grid(1, 1, "EPSG:31983", (32, 0, 0, 0, -32, 32))
    target = r4.Grid(1, 1, source.crs, (10, 0, 11, 0, -10, 21))
    _, base, mask = r4.synthetic_b10(np.array([[0.0]]), np.array([[True]]), source, target)
    assert base[0, 0] == 0.0
    assert mask[0, 0] == 1


@pytest.mark.parametrize(
    ("crs", "pixel_size"), [("EPSG:4326", 10), ("EPSG:2263", 10), ("EPSG:31983", 9)]
)
def test_t10_requires_projected_metric_ten_meter_pixels(planar_source, crs, pixel_size):
    source, values, valid = planar_source
    target = r4.Grid(1, 1, crs, (pixel_size, 0, 0, 0, -10, 0))
    with pytest.raises(ValueError, match="T10_MUST_BE_PROJECTED_METRIC_10M"):
        r4.synthetic_b10(values, valid, source, target)


def test_historical_fathom_decoder_is_single_pass():
    raw = fathom.FathomValues(np.array([12345.67, -9999, 125.123, 500]), np.array([1, 1, 1, 0]))
    decoded = fathom.convert_fathom_raw_to_meters(raw, nodata=-9999)
    np.testing.assert_array_equal(decoded.valid, [True, False, True, False])
    np.testing.assert_allclose(decoded.values, [123.46, np.nan, 1.25, np.nan])
    assert decoded.values.dtype == np.float32
    assert decoded.application_count == 1
    with pytest.raises(ValueError, match="only RAW"):
        fathom.convert_fathom_raw_to_meters(decoded)


def test_target_datum_and_empirical_offset_gate():
    conversion = dict.fromkeys(r4.TRANSFORM_FIELDS, "documented")
    conversion.update(
        method="AUTHORITATIVE_DETERMINISTIC_TRANSFORM",
        source_vertical_crs="EPSG:5773",
        destination_vertical_crs="EGM2008",
    )
    assert r4.target_datum_status("EGM2008") == "MATCHES_EGM2008"
    assert r4.target_datum_status("EPSG:5773", conversion) == "RESOLVABLE_TO_EGM2008"
    assert r4.target_datum_status("UNKNOWN", conversion) == "INELIGIBLE_DATUM"
    assert r4.target_datum_status("EPSG:5773") == "INELIGIBLE_DATUM"
    with pytest.raises(ValueError, match="EMPIRICAL_VERTICAL_ALIGNMENT_FORBIDDEN"):
        r4.target_datum_status("EGM2008", empirical_offset=True)
    conversion["method"] = "MEDIAN_OFFSET"
    assert r4.target_datum_status("EPSG:5773", conversion) == "INELIGIBLE_DATUM"


@pytest.mark.parametrize(
    "folder", ["referencias", "PEC", "S02-I15-holdout", "M3_CONFIRM", "confirm"]
)
def test_locked_elevations_cannot_be_read(monkeypatch, folder):
    def forbidden(*args, **kwargs):
        pytest.fail("Attempted to open a locked path")

    monkeypatch.setattr(Path, "open", forbidden)
    with pytest.raises(ValueError, match="LOCKED_"):
        r4.r3.safe_path(r4.r2.DATA / folder / "target.tif")


def test_overlay_does_not_rewrite_architecture_or_inherit_old_hydro_counts():
    files, decision = r4.package({"valid_coverage_percent": 99.989838}, {})
    overlay = json.loads(files[r4.MIGRATION])
    assert overlay["historical_fathom"]["identity"] != overlay["fabdem_research_base"]["identity"]
    assert decision["DEPLOYMENT_INPUT_MATCH"] is False
    assert overlay["channels_in_order"] == [
        "B10",
        "Red",
        "Green",
        "Blue",
        "NIR",
        "NDVI",
        "DEM_VALIDITY",
    ]
    assert overlay["candidates"] == {
        "M3_C0": ["A0_CURRENT_UNET", "L0_M2_WEIGHTED_L1"],
        "M3_C1_OBJECTIVE": ["A0_CURRENT_UNET", "L1_GEOMORPH_PHASE_OBJECTIVE"],
        "M3_C2_ARCH": ["A1_FULL_RESOLUTION_RESIDUAL_CNN", "L0_M2_WEIGHTED_L1"],
        "M3_C3_ARCH_OBJECTIVE": ["A1_FULL_RESOLUTION_RESIDUAL_CNN", "L1_GEOMORPH_PHASE_OBJECTIVE"],
    }
    assert overlay["a1"] == {"width": 264, "blocks": 20, "trainable_parameters": 25_120_393}
    assert "757" not in overlay["evaluation"]["hydro_thresholds"]
    assert "148" not in overlay["evaluation"]["hydro_thresholds"]
    assert all(
        decision[key] == 0
        for key in (
            "REAL_MODEL_FORWARDS",
            "REAL_MODEL_TRAINING_STEPS",
            "SCIENTIFIC_OPTIMIZER_STEPS",
        )
    )
    assert decision["PRODUCTION_CHANGE"] is False


def test_sealed_package_verify_is_read_only(monkeypatch):
    import rasterio

    if not r4.OUT.is_dir():
        pytest.skip("Requires the local R4 design package")
    open_path = Path.open

    def guarded_open(path, mode="r", *args, **kwargs):
        assert mode in {"r", "rb"}
        r4.r3.safe_path(path)
        return open_path(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Verify attempted to open a raster or call an acquisition path")

    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(rasterio, "open", forbidden)
    for name in ("download", "extract_tiles", "audit_tiles", "urlopen"):
        monkeypatch.setattr(r4.r3, name, forbidden)
    receipt = r4.run(verify=True)
    assert receipt["VERIFY_STATUS"] == "PASS"
    assert receipt["READ_ONLY"]
    assert receipt["sealed_artifact_count"] == 4
    assert receipt["hash_size_mtime_preserved"]
    assert receipt["EFFECTIVE_M3_DESIGN"]["M3_R0_DESIGN_SHA256"] == (
        "0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146"
    )
    assert all(
        receipt[key] == 0
        for key in ("PEC_READS", "I15_TARGET_READS", "M3_CONFIRM_READS", "SOURCE_MUTATIONS")
    )


def test_verify_rejects_tampering_and_generation_refuses_overwrite(tmp_path, monkeypatch):
    out = tmp_path / "run01"
    monkeypatch.setattr(r4, "OUT", out)
    monkeypatch.setattr(r4, "authenticate", lambda: ({}, {"valid_coverage_percent": 99.989838}))
    monkeypatch.setattr(r4, "authenticate_head", lambda: None)
    open_path = Path.open
    written = set()

    def guarded_open(path, mode="r", *args, **kwargs):
        if mode == "wb":
            assert path.is_relative_to(tmp_path)
            assert path.parent.name == out.name
            written.add(path.name)
        return open_path(path, mode, *args, **kwargs)

    with monkeypatch.context() as generation:
        generation.setattr(Path, "open", guarded_open)
        r4.run(verify=False)
    assert written == {"decision.json", r4.MIGRATION, r4.GRID, r4.PROVENANCE}
    with pytest.raises(ValueError, match="WRONG_OUTPUT_STATE"):
        r4.run(verify=False)
    path = out / r4.GRID
    path.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA_MISMATCH"):
        r4.run(verify=True)
