"""I13A safeguards use synthetic rasters only; reference values stay unread."""

import ast
import copy
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import qualify_sr_new_sources as q  # noqa: E402
from fathom_values import (  # noqa: E402
    FathomValues,
    convert_fathom_raw_to_meters,
    metadata_scale_conflict,
)


def raster(tmp_path, name="native.tif", *, crs="EPSG:4326", transform=None, nodata=-32768):
    p = tmp_path / name
    with rasterio.open(
        p,
        "w",
        driver="GTiff",
        width=6,
        height=6,
        count=1,
        dtype="int32",
        crs=crs,
        transform=transform or Affine(1 / 3600, 0, -52, 0, -1 / 3600, 1),
        nodata=nodata,
    ) as ds:
        ds.write(np.full((6, 6), 10000, np.int32), 1)
        ds.update_tags(
            INSTITUTE="Fathom",
            LAYERID="TERRAIN-1ARCSEC-v2.0",
            VERTICAL_DATUM="EGM2008",
            VERTICAL_UNITS="centimeters",
        )
    return p


@pytest.mark.parametrize(
    ("raw", "meters"), [(0, 0), (1, 0.01), (100, 1), (12345, 123.45), (-150, -1.5), (999, 9.99)]
)
def test_fathom_numeric_contract(raw, meters):
    converted = convert_fathom_raw_to_meters(FathomValues(np.array([raw]), np.array([True])))
    assert converted.values.dtype == np.float32
    assert converted.values[0] == np.float32(meters)
    assert converted.domain == "METERS"
    assert converted.application_count == 1
    assert converted.valid.all()


def test_mask_nodata_before_scaling_and_nonfinite():
    raw = np.array([12345.6, -32768, 100, np.nan, np.inf], np.float64)
    mask = np.array([True, True, False, True, True])
    result = convert_fathom_raw_to_meters(FathomValues(raw, mask), nodata=-32768)
    np.testing.assert_array_equal(result.valid, [True, False, False, False, False])
    assert result.values[0] == np.float32(123.46)
    assert np.isnan(result.values[1:]).all()
    np.testing.assert_array_equal(mask, [True, True, False, True, True])


def test_no_double_scaling_or_unmarked_array():
    raw = FathomValues(np.array([10000]), np.array([True]))
    result = convert_fathom_raw_to_meters(raw)
    with pytest.raises(ValueError, match="only RAW"):
        convert_fathom_raw_to_meters(result)
    with pytest.raises(ValueError, match="only RAW"):
        convert_fathom_raw_to_meters(FathomValues(result.values, result.valid, "RAW", 1))
    with pytest.raises(ValueError, match="only RAW"):
        convert_fathom_raw_to_meters(result.values)


@pytest.mark.parametrize(("scale", "offset"), [(0.0001, 0), (100, 0), (1, 1)])
def test_metadata_scale_conflict(scale, offset):
    assert metadata_scale_conflict([scale], [offset])
    with pytest.raises(ValueError, match="SCALE_CONFLICT"):
        convert_fathom_raw_to_meters(
            FathomValues(np.array([100]), np.array([True])), scales=[scale], offsets=[offset]
        )


@pytest.mark.parametrize("scale", [1.0, 0.01])
def test_metadata_never_applied_in_addition(scale):
    result = convert_fathom_raw_to_meters(
        FathomValues(np.array([10000]), np.array([True])), scales=[scale]
    )
    assert result.values[0] == 100


def test_mask_shape_validation():
    with pytest.raises(ValueError, match="shape"):
        convert_fathom_raw_to_meters(FathomValues(np.zeros(3), np.ones(2, bool)))


def test_constant_dem_scale_before_d3_end_to_end():
    report = q.synthetic_scale_validation()
    assert report["T_native_m"] == report["D3_m"] == report["B0_m"] == 100
    assert report["R_target_m"] == 0
    assert report["FATHOM_SCALE_APPLICATION_COUNT"] == 1
    assert report["identity_max_abs_m"] <= 1e-5


def test_pipeline_rejects_meter_input_and_metadata_conflict():
    raw = np.full((9, 9), 10000, np.int32)
    valid = np.ones_like(raw, bool)
    spectral = [raw] * 4
    args = (valid, spectral, Affine(30, 0, 0, 0, -30, 300), "EPSG:3857")
    meters = convert_fathom_raw_to_meters(FathomValues(raw, valid))
    with pytest.raises(ValueError, match="only RAW"):
        q.h.mechanical_arrays(meters, *args)
    with pytest.raises(ValueError, match="SCALE_CONFLICT"):
        q.h.mechanical_arrays(raw, *args, scales=[0.0001])


def test_d3_uses_rounded_meters_and_requires_nine_valid():
    raw = np.full((6, 6), 12345.6)
    valid = np.ones((6, 6), bool)
    valid[0, 0] = False
    native = convert_fathom_raw_to_meters(FathomValues(raw, valid))
    coarse, mask = q.h.corpus.i08.degrade3(native.values, native.valid)
    assert not mask[0, 0]
    assert np.isnan(coarse[0, 0])
    assert coarse[1, 1] == np.float32(123.46)


def test_metadata_epsg_affine_geographic_and_provenance(tmp_path):
    p = raster(tmp_path)
    row = q.raster_inventory(p, "FATHOM_AMAPA", tmp_path)
    assert row["EPSG"] == 4326
    assert row["EPSG_RESOLUTION"] == "EXACT"
    assert row["CRS_kind"] == "GEOGRAPHIC"
    assert row["horizontal_units"] == ["degree", "degree"]
    assert row["transform_a"] == 1 / 3600
    assert row["transform_e"] == -1 / 3600
    assert row["pixel_size_x"] == row["pixel_size_y"] == 1 / 3600
    assert row["square_native_pixels"]
    assert 30 < row["ground_spacing"]["m_range"][0] < 32
    assert row["nodata"] == [-32768]
    assert row["validity"]["valid_pixels_per_band"] == [36]
    assert row["SOURCE_PROVENANCE"] == "AUTHENTICATED"
    assert row["FATHOM_SCALE_RULE_SOURCE"] == "USER_CONFIRMED_OPERATIONAL_RULE"
    assert not row["FATHOM_METADATA_SCALE_CONFLICT"]
    assert row["vertical"]["vertical_datum"] == "EGM2008"


def test_projected_spacing_is_geodesic_not_projected_units(tmp_path):
    p = raster(tmp_path, crs="EPSG:3857", transform=Affine(30, 0, 0, 0, -30, 3500000))
    row = q.raster_inventory(p, "FATHOM_RS", tmp_path)
    assert row["CRS_kind"] == "PROJECTED"
    assert row["horizontal_units"] == ["metre", "metre"]
    assert row["pixel_size_x"] == 30
    assert row["ground_spacing"]["m_range"][1] < 30


def test_rotated_nonsquare_grid_metadata_and_mosaic_rejection(tmp_path):
    p = raster(tmp_path, crs="EPSG:3857", transform=Affine(30, 1, 0, 2, -20, 300))
    row = q.raster_inventory(p, "FATHOM_RS", tmp_path)
    assert row["rotation_skew"] == [1, 2]
    assert not row["square_native_pixels"]
    assert row["pixel_vector_lengths_native"][0] == pytest.approx(np.hypot(30, 2))
    assert q.grid_alignment([row])["GRID_ALIGNMENT"] == "INCOMPATIBLE"


def test_epsg_unresolved_retains_wkt(tmp_path):
    p = raster(
        tmp_path,
        crs="+proj=aeqd +lat_0=12.345 +lon_0=-52 +datum=WGS84 +units=m",
        transform=Affine(30, 0, 0, 0, -30, 300),
    )
    row = q.raster_inventory(p, "FATHOM_RS", tmp_path)
    assert row["EPSG"] is None
    assert row["EPSG_RESOLUTION"] == "UNRESOLVED"
    assert "Azimuthal" in row["CRS_WKT"]


def test_reference_unit_not_inferred_from_horizontal_crs_or_values(tmp_path):
    p = raster(
        tmp_path, crs="EPSG:31982", transform=Affine(2.5, 0, 400000, 0, -2.5, 6700000), nodata=None
    )
    with rasterio.open(p, "r+") as ds:
        # Empty tags remove the synthetic Fathom vertical semantics.
        ds.update_tags(VERTICAL_UNITS="", VERTICAL_DATUM="", INSTITUTE="", LAYERID="")
    row = q.raster_inventory(p, "REFERENCE_RS", tmp_path)
    assert row["pixel_size_x"] == 2.5
    assert row["EPSG"] == 31982
    assert row["REFERENCE_RAW_TO_METERS_POLICY"] == q.REFERENCE_POLICY
    assert row["REFERENCE_VERTICAL_UNIT_STATUS"] == "UNAUTHENTICATED"
    assert row["vertical"]["vertical_datum_status"] == "UNAUTHENTICATED"
    assert row["REFERENCE_QUALITY_PROVENANCE"] == "USER_DECLARED_ONLY"
    assert not row["automatic_fathom_scale_applied"]
    assert not row["elevation_band_read"]
    assert "FATHOM_SCALE_POLICY" not in row


def test_reference_unit_from_band_metadata_not_fathom(tmp_path):
    p = raster(tmp_path)
    with rasterio.open(p, "r+") as ds:
        ds.update_tags(VERTICAL_UNITS="", VERTICAL_DATUM="")
        ds.set_band_unit(1, "m")
    row = q.raster_inventory(p, "REFERENCE_AMAPA", tmp_path)
    assert row["vertical"]["vertical_unit"] == "m"
    assert row["REFERENCE_VERTICAL_UNIT_STATUS"] == "AUTHENTICATED_LOCAL_METADATA"
    assert not row["automatic_fathom_scale_applied"]


def test_reference_elevation_band_never_read(tmp_path, monkeypatch):
    p = raster(tmp_path)
    real_open = rasterio.open

    class MetadataAndMaskOnly:
        def __init__(self, ds):
            self.ds = ds

        def __getattr__(self, name):
            if name in {"read", "sample", "statistics", "stats"}:
                raise AssertionError("reference elevations must stay blinded")
            return getattr(self.ds, name)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.ds.close()

    monkeypatch.setattr(
        q.rasterio, "open", lambda *a, **kw: MetadataAndMaskOnly(real_open(*a, **kw))
    )
    row = q.raster_inventory(p, "REFERENCE_AMAPA", tmp_path)
    assert row["REFERENCE_VALUES_BLINDED"]


def test_sidecar_statistics_are_not_used_as_quality_evidence(tmp_path):
    p = tmp_path / "native.tif.aux.xml"
    p.write_text('<PAMDataset><MDI key="STATISTICS_MEAN">100</MDI></PAMDataset>')
    row = q.documentary_inventory(tmp_path)[0]
    assert row["metadata_evidence"] == {}
    assert row["quality_class_authentication"] == "NO_CLASS_CERTIFICATION_EXTRACTED"


def inventory_tile(tmp_path, name, x=0):
    return q.raster_inventory(
        raster(tmp_path, name, transform=Affine(30, 0, x, 0, -30, 300), crs="EPSG:3857"),
        "FATHOM_RS",
        tmp_path,
    )


def test_grid_phase_integer_offsets_overlap_and_gaps(tmp_path):
    left = inventory_tile(tmp_path, "left.tif")
    right = inventory_tile(tmp_path, "right.tif", 180)
    assert q.grid_alignment([left])["GRID_ALIGNMENT"] == "EXACT"
    assert q.grid_alignment([left, right])["GRID_ALIGNMENT"] == "COMPATIBLE_INTEGER_OFFSET"
    for x in (179.5, 150, 210):
        broken = copy.deepcopy(right)
        broken["transform"][2] = x
        assert q.grid_alignment([left, broken])["GRID_ALIGNMENT"] == "INCOMPATIBLE"
    assert q.grid_alignment([left, left])["GRID_ALIGNMENT"] == "INCOMPATIBLE"


@pytest.mark.parametrize("field", ["dtype", "nodata", "CRS_WKT"])
def test_mosaic_requires_common_semantics(tmp_path, field):
    a, b = inventory_tile(tmp_path, "a.tif"), inventory_tile(tmp_path, "b.tif", 180)
    b[field] = {"dtype": ["int16"], "nodata": [None], "CRS_WKT": q.CRS.from_epsg(31982).to_wkt()}[
        field
    ]
    assert q.grid_alignment([a, b])["GRID_ALIGNMENT"] == "INCOMPATIBLE"


def test_vrt_no_resampling_keeps_raw_values_and_mask(tmp_path, monkeypatch):
    rows = [inventory_tile(tmp_path, "a.tif"), inventory_tile(tmp_path, "b.tif", 180)]
    monkeypatch.setattr(q, "STORAGE", tmp_path)
    vrt, identity = q.logical_source(rows, q.grid_alignment(rows), tmp_path / "mosaic.vrt")
    with rasterio.open(vrt) as ds:
        assert ds.shape == (6, 12)
        assert (ds.read(1) == 10000).all()
        assert ds.read_masks(1).all()
        assert ds.transform == Affine(30, 0, 0, 0, -30, 300)
    assert len(identity) == 64
    text = vrt.read_text()
    assert "Warped" not in text
    assert "ScaleRatio" not in text
    with pytest.raises(FileExistsError):
        q.logical_source(rows, q.grid_alignment(rows), vrt)


def test_source_provenance_not_inferred_from_folder(tmp_path):
    p = raster(tmp_path)
    with rasterio.open(p, "r+") as ds:
        ds.update_tags(INSTITUTE="", LAYERID="")
    row = q.raster_inventory(p, "FATHOM_AMAPA", tmp_path)
    assert row["SOURCE_PROVENANCE"] == "USER_CONFIRMED_FATHOM"
    assert row["acquisition_date"] is None


def test_reference_contract_and_truth_lock():
    contract = q.reference_contract([])
    assert contract["REFERENCE_VALUES_BLINDED"]
    assert not contract["REFERENCE_USED_FOR_M2_TRAINING"]
    assert not contract["REFERENCE_USED_FOR_M2_DEV_SELECTION"]
    assert not contract["REFERENCE_USED_FOR_PROXY_HOLDOUT_SELECTION"]
    assert not contract["REFERENCE_USED_FOR_LOSS_DESIGN"]
    assert not contract["references_resampled"]
    assert q.TRUTH_LOCK == "LOCKED_UNTIL_POST_PROXY_MODEL_SELECTION"


def test_reference_geometry_overlap_without_altitudes(tmp_path):
    p = raster(tmp_path)
    row = q.raster_inventory(p, "REFERENCE_AMAPA", tmp_path)
    source = {"path": str(p), "group": "FATHOM_AMAPA"}
    result = q.reference_overlap([source], [row])
    pair = result["pairs"][0]
    assert pair["intersects"]
    assert pair["reference_bounds_coverage_fraction"] == pytest.approx(1)
    assert not result["reference_values_read"]
    assert result["geometry_only"]


def test_eligible_blocks_raw_mask_and_old_geometry_exclusions(tmp_path):
    p = raster(tmp_path, crs="EPSG:3857", transform=Affine(30, 0, 0, 0, -30, 180))
    source = {
        "path": str(p),
        "sha256": "x",
        "shape": [6, 6],
        "CRS": "EPSG:3857",
        "transform": [30, 0, 0, 0, -30, 180],
        "geometry": {"macroblock_edge_pixels": 3},
    }
    rows = q.h.candidate_universe(source, {"entries": []})
    assert sum(r["eligible"] for r in rows) == 4
    entries = [{"id": "old", "group": "TRAIN", "CRS": "EPSG:3857", "bounds": [0, 90, 90, 180]}]
    rows = q.h.candidate_universe(source, {"entries": entries})
    assert sum(r["eligible"] for r in rows) == 3
    assert rows[0]["overlap_exclusions"] == ["TRAIN:old"]
    with rasterio.open(p, "r+") as ds:
        values = ds.read(1)
        values[3, 3] = -32768
        ds.write(values, 1)
    rows = q.h.candidate_universe(source, {"entries": entries})
    assert sum(r["eligible"] for r in rows) == 2


def test_geographic_macroblocks_use_ground_not_degrees(tmp_path):
    with rasterio.open(raster(tmp_path)) as ds:
        geom = q.h.corpus.i08.patch_geometry(ds, {})
    edge = geom["macroblock_edge_pixels"]
    assert edge % 3 == 0
    assert edge != 1065
    assert geom["minimum_macroblock_ground_edge_m"] >= 30000
    assert edge >= 6 * 160


def source(name, count):
    return {
        "sha256": name,
        "CRS": "EPSG:4326",
        "transform": [1 / 3600, 0, -52, 0, -1 / 3600, 1],
        "shape": [3600, 3600],
        "compatible": True,
        "priority": 1,
        "numeric_semantics": "USER_CONFIRMED_RAW_DIVIDE_BY_100",
        "eligible_complete_blocks": count,
    }


def test_single_source_requirement_no_automatic_multi_source_merge():
    assert q.h.source_selection([source("a", 15), source("b", 5)]) is None
    assert q.h.source_selection([source("a", 19), source("b", 20)])["sha256"] == "b"
    a, b = source("a", 20), source("b", 21)
    assert q.h.source_selection([a, b]) == q.h.source_selection([b, a])
    a["compatible"] = False
    assert q.h.source_selection([a]) is None


def test_membership_exact_twenty_deterministic_without_performance():
    s = source("a", 30)
    rows = [
        {
            "qualified_id": f"a:{i}",
            "pixel_bounds": [i * 1000, 0, (i + 1) * 1000, 1000],
            "eligible": True,
            "complete": True,
            "source_valid_geometry": True,
            "overlap_exclusions": [],
        }
        for i in range(30)
    ]
    chosen = q.h.select_twenty(s, rows)
    assert len(chosen) == 20
    assert chosen == q.h.select_twenty(s, list(reversed(rows)))
    assert chosen[0]["selection_key"] == q.h.digest(
        [42, s["sha256"], s["CRS"], s["transform"], chosen[0]["pixel_bounds"]]
    )


def test_large_storage_root_and_disk_preflight(tmp_path):
    assert q.storage_path(q.STORAGE / "holdout_shards/a.npy").drive == "D:"
    with pytest.raises(ValueError, match="D:/"):
        q.storage_path(tmp_path / "shard.npy")
    required = 1000 * 1.25 + 2 * q.h.cleanup.c.GIB
    assert q.h.disk_preflight({"raw": 1000}, int(required))["DISK_PREFLIGHT_FOR_HOLDOUT"] == "PASS"
    assert (
        q.h.disk_preflight({"raw": 1000}, int(required) - 1)["DISK_PREFLIGHT_FOR_HOLDOUT"]
        == "BLOCKED"
    )


def test_sentinel_and_normalization_unchanged():
    assert q.h.corpus.INTERVAL == "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
    assert q.h.corpus.BANDS == ("B04", "B03", "B02", "B08")
    assert q.h.SCALE == 3.276184347757525


def test_no_model_or_elevation_comparison_calls():
    tree = ast.parse(Path(q.__file__).read_text())
    calls = {
        n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute | ast.Name)
    }
    assert not calls & {
        "sample",
        "statistics",
        "load_model",
        "load_state_dict",
        "forward",
        "train_epochs",
        "fit_normalization",
        "fit_target_scale",
        "backward",
    }
    assert "read" not in {
        n.attr
        for n in ast.walk(
            next(
                n
                for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name == "reference_overlap"
            )
        )
        if isinstance(n, ast.Attribute)
    }
