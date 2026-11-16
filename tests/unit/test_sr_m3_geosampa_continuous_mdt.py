"R14 source/domain topology and continuous linear MDT support; no adapter shopping."

import importlib
import shutil
import socket
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
from scipy.spatial import Delaunay
from shapely.geometry import Polygon, box

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r14 = importlib.import_module("build_sr_m3_geosampa_continuous_mdt")


def classify_synthetic_component(points, component, footprint, complete):
    hull = Polygon(points[Delaunay(points).convex_hull.ravel()]).convex_hull
    inside_source = footprint.covers(component)
    inside_domain = hull.covers(component)
    center = np.array([[component.centroid.x, component.centroid.y]])
    tri = Delaunay(points)
    simplex = tri.find_simplex(center)[0]
    vertices = points[tri.simplices[simplex]] if simplex >= 0 else np.zeros((3, 2))
    max_edge = max(np.linalg.norm(vertices[a] - vertices[b]) for a, b in ((0, 1), (1, 2), (2, 0)))
    interior = (
        complete
        and inside_source
        and inside_domain
        and simplex >= 0
        and max_edge > r14.r13.MAX_EDGE
    )
    return r14.component_class(not inside_source, False, not inside_domain, interior)


def test_synthetic_missing_sheet_is_never_interpolated_across():
    points = np.array([[0, 0], [40, 0], [40, 40], [0, 40]], dtype=np.float64)
    footprint = box(0, 0, 15, 40).union(box(25, 0, 40, 40))
    component = box(16, 10, 24, 20)
    assert classify_synthetic_component(points, component, footprint, False) == "MISSING_SOURCE_GAP"
    nodes = np.array([[20.0, 15.0]])
    xyz = np.column_stack((points, [10, 20, 30, 20]))
    values, _ = r14.certified_global_evaluate(
        xyz, nodes, np.array([False]), np.array([True]), (-10, -10, 50, 50), True
    )
    assert np.isnan(values[0])


def test_building_like_interior_void_is_long_edge_not_missing_acquisition():
    points = np.array([[0, 0], [40, 0], [40, 40], [0, 40]], dtype=np.float64)
    footprint = box(0, 0, 40, 40)
    assert (
        classify_synthetic_component(points, box(15, 15, 25, 25), footprint, True)
        == "INTERIOR_LONG_EDGE_GAP"
    )
    nodes = np.array([[20.0, 20.0]])
    xyz = np.column_stack((points, 10 + 0.1 * points[:, 0] + 0.2 * points[:, 1]))
    continuous, _ = r14.certified_global_evaluate(
        xyz, nodes, np.array([True]), np.array([True]), (-100, -100, 100, 100), True
    )
    strict, _, _ = r14.r13.tin_evaluate(xyz, nodes)
    assert np.isnan(strict[0])
    assert continuous[0] == pytest.approx(16.0)


def test_outside_global_hull_remains_invalid_without_extrapolation():
    xyz = np.array([[0, 0, 10], [10, 0, 11], [0, 10, 12]], dtype=np.float64)
    nodes = np.array([[2.0, 2.0], [20.0, 20.0]])
    values, _ = r14.certified_global_evaluate(
        xyz, nodes, np.ones(2, dtype=bool), np.array([True, False]), (-100, -100, 100, 100), True
    )
    assert np.isfinite(values[0])
    assert np.isnan(values[1])


def test_compute_halo_expands_for_uncertified_global_triangle_not_for_coverage_score():
    xyz = np.array([[0, 0, 0], [40, 0, 4], [0, 40, 8]], dtype=np.float64)
    nodes = np.array([[1.0, 1.0]])
    values, proof = r14.certified_global_evaluate(
        xyz, nodes, np.array([True]), np.array([True]), (0, 0, 41, 41), False
    )
    assert values is None
    assert "circumcircle" in proof["expand"]
    values, _ = r14.certified_global_evaluate(
        xyz, nodes, np.array([True]), np.array([True]), (-100, -100, 100, 100), False
    )
    assert values[0] == pytest.approx(0.3)


def test_same_interpolation_on_nodes_already_valid_in_r13():
    x, y = np.meshgrid(np.arange(0, 21, 2), np.arange(0, 21, 2))
    xyz = np.column_stack((x.ravel(), y.ravel(), (100 + 0.01 * x + 0.02 * y).ravel()))
    nx, ny = np.meshgrid(np.arange(10) + 0.5, np.arange(10) + 0.5)
    nodes = np.column_stack((nx.ravel(), ny.ravel()))
    strict, _, _ = r14.r13.tin_evaluate(xyz, nodes)
    continuous, _ = r14.certified_global_evaluate(
        xyz, nodes, np.ones(100, dtype=bool), np.ones(100, dtype=bool), (-100, -100, 100, 100), True
    )
    np.testing.assert_allclose(strict, continuous, atol=1e-8, rtol=0)
    old, _ = r14.r13.node_mean_to_target(strict, 10)
    new, _ = r14.r13.node_mean_to_target(continuous, 10)
    np.testing.assert_allclose(old, new, atol=1e-8, rtol=0)


def test_user_amendment_keeps_all_valid_node_mean_and_reports_possible_deltas():
    values = np.arange(100, dtype=np.float64)
    old = values.copy()
    old[-5:] = np.nan
    a, _ = r14.r13.node_mean_to_target(old, 10)
    b, _ = r14.r13.node_mean_to_target(values, 10)
    assert a[0, 0] == 47
    assert b[0, 0] == 49.5
    assert "dispensando a igualdade" in r14.AMENDMENT["instruction"]


def test_gap_classification_does_not_depend_on_z_or_component_size_threshold():
    xy = np.array([[0, 0], [40, 0], [40, 40], [0, 40]], dtype=np.float64)
    footprint = box(0, 0, 40, 40)
    for region in (box(19, 19, 21, 21), box(2, 2, 38, 38)):
        assert classify_synthetic_component(xy, region, footprint, True) == "INTERIOR_LONG_EDGE_GAP"
    assert len(r14.CLASSES) == len(set(r14.CLASSES)) == 5


def test_complete_source_gate_is_mandatory_before_continuous_processing():
    with pytest.raises(ValueError, match="REJECT_GEOSAMPA_ACQUISITION_GAPS"):
        r14.build_continuous(
            {}, [], {"SOURCE_DELIVERY_COMPLETE": False, "SOURCE_FOOTPRINT_COVERAGE_FRACTION": 0.9}
        )


@pytest.mark.parametrize("fraction", [0.19, 0.72, 0.94, 0.949999])
def test_global_95_percent_gate_cannot_be_lowered_for_an_improvement(fraction):
    with pytest.raises(ValueError, match="REJECT_GEOSAMPA_CONTINUOUS_MDT_SUPPORT"):
        r14.require_target_support(fraction)


def test_r4_strict_positive_weight_support_keeps_physical_metres():
    data = np.array([[800.12345, -9999.0], [1000.12345, 1200.12345]])
    valid = data != -9999.0
    base, mask = r14.strict_bilinear(
        data, valid, np.array([0.0, 0.5, -0.5]), np.array([0.0, 0.5, 0.0])
    )
    assert base[0] == 800.12345
    assert mask.tolist() == [True, False, False]
    assert np.isnan(base[1:]).all()


def test_real_source_delivery_and_global_point_domain_are_complete():
    value = r14.read(r14.DATA / "receipts/m3_g01_source_delivery_completeness.json")
    assert value["required_file_count"] == value["authenticated_readable_nonzero_file_count"] == 170
    assert value["SOURCE_DELIVERY_COMPLETE"] is True
    assert value["BLOCK_AREA"] == value["SOURCE_FOOTPRINT_INTERSECTION_AREA"] == 40960000.0
    assert value["SOURCE_FOOTPRINT_COVERAGE_FRACTION"] == 1.0
    assert value["missing_source_area_m2"] == 0.0
    assert value["block_inside_global_Delaunay_domain"] is True
    assert all(
        row["point_count"] > 0
        and row["file_present"]
        and row["file_hash_valid"]
        and row["file_readable"]
        for row in value["files"]
    )
    assert all(row["Z_accessed_for_causal_analysis"] is False for row in value["files"])


def test_real_causal_components_cover_exactly_all_r13_invalid_cells():
    value = r14.read(r14.DATA / "receipts/m3_g01_r13_gap_causal_analysis.json")
    assert value["classification_uses_XY_only"] is True
    assert value["R13_invalid_cell_count"] == 113847
    assert value["component_count"] == 4587
    assert sum(value["class_cell_counts"].values()) == 113847
    assert value["class_cell_counts"] == {
        "MISSING_SOURCE_GAP": 0,
        "SOURCE_BOUNDARY_GAP": 0,
        "OUTSIDE_POINT_DOMAIN": 0,
        "INTERIOR_LONG_EDGE_GAP": 113337,
        "MIXED_GAP": 510,
    }
    assert len(value["components"]) == 4587
    assert sum(row["cell_count"] for row in value["components"]) == 113847
    assert all(row["size_used_for_classification"] is False for row in value["components"])
    assert all(
        row["fraction_covered_by_authenticated_source_sheets"] == pytest.approx(1.0)
        for row in value["components"]
    )
    assert all(
        row["fraction_inside_global_Delaunay_domain"] == pytest.approx(1.0)
        for row in value["components"]
    )


def test_channel7_and_residual_are_independent_of_target_and_spectral_masks():
    base = np.array([[np.nan, 800.12345], [810.23456, 820.34567]])
    target = np.array([[790.0, np.nan], [830.23456, 825.34567]])
    red = np.array([[0.1, 0.2], [np.nan, 0.3]])
    other = np.full((2, 2), 0.5)
    stack, tvalid, truth, residual = r14.assemble_supervision(
        target, base, np.isfinite(base), red, other, other, other, other
    )
    np.testing.assert_array_equal(stack[6], [[0, 1], [1, 1]])
    assert not tvalid[0, 1]
    assert np.isnan(stack[1, 1, 0])
    assert stack[6, 0, 1] == stack[6, 1, 0] == 1
    assert truth[1, 0]
    np.testing.assert_array_equal(residual[truth], (target - base)[truth])
    assert residual[1, 0] == 20.0
    assert stack[0, 1, 0] == 810.23456


def test_real_continuous_support_and_recorded_user_amendment():
    native = r14.read(r14.OUT / "m3_g01_t10_continuous_manifest.json")
    support = native["support"]
    assert support["TARGET_VALID_CELL_COUNT"] == support["TARGET_TOTAL_CELL_COUNT"] == 409600
    assert support["TARGET_VALID_FRACTION"] == 1.0
    assert support["R13_VALID_AND_R14_VALID"] == 295753
    assert support["R13_INVALID_R14_VALID"] == 113847
    assert support["R13_INVALID_R14_INVALID"] == support["R13_VALID_R14_INVALID"] == 0
    assert support["user_amendment"] == r14.AMENDMENT
    assert support["prior_valid_cells_delta_above_1e_8_m"] == 12590
    assert support["prior_valid_absolute_delta_max_m"] == pytest.approx(0.2979382586963766)
    assert native["global_certified_core_count"] == 400
    with rasterio.open(r14.DATA / "continuous_tin/t10_native_imbituba_continuous_tin.tif") as src:
        assert src.shape == (640, 640)
        assert src.crs.to_epsg() == 31983
        assert src.res == (10, 10)
        assert tuple(src.bounds) == (326720, 7390300, 333120, 7396700)
        assert src.units == ("metre",)


def test_real_vertical_formula_units_and_authenticated_models():
    v = r14.read(r14.OUT / "m3_g01_vertical_transform_contract.json")
    assert v["executed"] is True
    assert v["empirical_vertical_correction"] is False
    assert v["physical_unit"] == "metres"
    assert (
        v["MAPGEO2015"]["source"]["sha256"]
        == "31eabc15db52cf8e03fa192f477b74964c5e9e10e515465baf76d37f72898d6d"
    )
    assert (
        v["EGM2008"]["sha256"] == "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a"
    )
    assert v["EGM2008"]["redownloaded"] is False
    assert v["frame_operation"]["allow_ballpark"] is False
    assert v["frame_operation"]["documented_accuracy_m"] == 1.0
    assert v["frame_vertical_accuracy_m"] is None
    assert v["EGM2008_manual_vs_PROJ_max_abs_difference_m"] <= 1e-5

    def load(name):
        with rasterio.open(r14.DATA / name) as src:
            assert src.units == ("metre",)
            return src.read(1)

    native = load("continuous_tin/t10_native_imbituba_continuous_tin.tif")
    nmap = load("vertical/n_mapgeo2015.tif")
    hs = load("vertical/ellipsoidal_sirgas2000.tif")
    ht = load("vertical/ellipsoidal_wgs84.tif")
    negm = load("vertical/n_egm2008.tif")
    target = load("vertical/t10_egm2008.tif")
    np.testing.assert_array_equal(hs, native + nmap)
    np.testing.assert_array_equal(target, ht - negm)


def test_real_fabdem_and_frozen_sentinel_gates():
    base = r14.read(r14.OUT / "m3_g01_fabdem_manifest.json")
    image = r14.read(r14.OUT / "m3_g01_sentinel_manifest.json")
    assert base["release"] == "FABDEM V1-2"
    assert base["physical_unit"] == "metres"
    assert base["vertical_reference"] == "EGM2008"
    assert base["decode_scale"] == 1.0
    assert base["round_decimals"] is None
    assert base["FABDEM_STRICT_VALID_FRACTION"] == 1.0
    assert image["item_id"] == "S2B_23KLP_20260818_0_L2A"
    assert image["scene_shopping"] is False
    assert image["SENTINEL_4BAND_JOINT_VALID_FRACTION"] == 1.0
    assert len(image["sources"]) == 4
    assert all(
        row["reflectance_multiplier_once"] == 0.0001 and row["additional_offset_applied"] == 0.0
        for row in image["sources"]
    )


def test_real_7_channel_target_residual_and_no_centering():
    package = r14.DATA / "group" / r14.r13.GROUP_ID
    with np.load(package / "m3_g01_input_7ch.npz", allow_pickle=False) as data:
        stack = data["input"]
        assert stack.shape == (7, 640, 640)
        assert data["channel_order"].tolist() == [
            "B10",
            "Red",
            "Green",
            "Blue",
            "NIR",
            "NDVI",
            "B10 validity mask",
        ]
    with np.load(package / "m3_g01_target_t10_egm2008.npz", allow_pickle=False) as data:
        target = data["target"]
        assert data["physical_unit"].item() == "metres"
    with np.load(package / "m3_g01_rtarget.npz", allow_pickle=False) as data:
        residual = data["r_target"]
        valid = data["validity"].astype(bool)
        assert data["physical_unit"].item() == "metres"
    assert set(np.unique(stack[6])).issubset({0.0, 1.0})
    with rasterio.open(r14.DATA / "fabdem/b10_validity.tif") as src:
        np.testing.assert_array_equal(stack[6], src.read(1))
    np.testing.assert_array_equal(residual[valid], (target - stack[0])[valid])
    np.testing.assert_array_equal(stack[5], (stack[4] - stack[1]) / (stack[4] + stack[1] + 1e-6))
    assert np.any(np.abs(stack[0] - np.round(stack[0], 2)) > 1e-8)
    assert np.mean(residual[valid]) == pytest.approx(-1.0075712438106006)
    assert abs(np.mean(residual[valid])) > 1.0


def test_eligibility_one_and_no_training_or_production_change():
    d = r14.read(r14.OUT / "decision.json")
    assert d["M3_R14_STATUS"] == "PASS_FIRST_REAL_GROUP_BUILT"
    assert d["GROUP_ELIGIBLE"] is True
    assert d["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 1
    assert d["GROUP_ID"] == "M3_G01_GEOSAMPA_MDT2020_E326720_N7390300"
    assert d["NEXT_STAGE"] == "S02_I16A_M3_SECOND_INDEPENDENT_REAL_TARGET_GROUP_ACQUISITION"
    for key in (
        "TARGET_SOURCE_REDOWNLOADS",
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
    ):
        assert d[key] == 0
    assert d["EXTERNAL_CONTACT_ALLOWED"] is False
    assert d["PRODUCTION_CHANGE"] is False
    group = r14.read(r14.OUT / "m3_g01_group_manifest.json")
    assert group["split_assignment"] is None
    assert group["target_centering"] is False
    assert group["fitted_vertical_offset"] is False


def test_verify_is_offline_read_only_and_performs_no_reconstruction(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden network, mutation, decode or scientific reconstruction")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r14.requests, "get", forbidden)
    monkeypatch.setattr(r14.requests, "post", forbidden)
    monkeypatch.setattr(r14, "public_get", forbidden)
    monkeypatch.setattr(r14.laspy, "open", forbidden)
    monkeypatch.setattr(r14, "Delaunay", forbidden)
    monkeypatch.setattr(r14, "ConvexHull", forbidden)
    monkeypatch.setattr(r14, "build_causal", forbidden)
    monkeypatch.setattr(r14, "build_continuous", forbidden)
    monkeypatch.setattr(r14, "build_vertical", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    before = {p: r14.receipt(p) for p in r14.OUT.iterdir()}
    result = r14.verify()
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["GROUP_ARRAY_IDENTITIES_VERIFIED"] is True
    assert result["READ_ONLY"] is True
    assert (
        result["WEB_REQUESTS"]
        == result["TIN_RECOMPUTATIONS"]
        == result["RASTER_RECOMPUTATIONS"]
        == result["MODEL_EXECUTIONS"]
        == 0
    )
    assert before == {p: r14.receipt(p) for p in r14.OUT.iterdir()}


@pytest.mark.parametrize(
    "name",
    [
        "m3_g01_continuous_tin_contract.json",
        "m3_g01_r13_gap_causal_analysis.json",
        "m3_g01_group_manifest.json",
        "decision.json",
        "result_manifest.json",
    ],
)
def test_verify_rejects_seal_tampering(tmp_path, name):
    copied = tmp_path / "sealed-copy"
    shutil.copytree(r14.OUT, copied)
    (copied / name).write_bytes((copied / name).read_bytes() + b" ")
    with pytest.raises(
        ValueError, match="ARTIFACT_DRIFT|DECISION_BYTES_DRIFT|RESULT_MANIFEST_DRIFT"
    ):
        r14.verify(copied)
