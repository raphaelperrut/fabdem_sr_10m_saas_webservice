"""R13 fixed TIN support, physical interpolation, provenance and offline identities."""

import importlib
import shutil
import socket
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r13 = importlib.import_module("build_sr_m3_geosampa_tin_real_group")


def test_frozen_edge_threshold_inclusive_and_long_edges_rejected():
    triangle = np.array([[0, 0, 1], [10, 0, 2], [0, 10, 3]], dtype=np.float64)
    nodes = np.array([[1, 1], [30, 30]], dtype=np.float64)
    values, stats, _ = r13.tin_evaluate(triangle, nodes)
    assert np.isfinite(values[0])
    assert np.isnan(values[1])
    assert stats["valid_triangle_count"] == 1
    triangle[2, 1] = 10.000001
    values, stats, _ = r13.tin_evaluate(triangle, nodes)
    assert np.isnan(values).all()
    assert stats["invalid_long_edge_triangle_count"] == 1


def test_barycentric_plane_and_duplicate_density_invariance():
    x, y = np.meshgrid(np.arange(0, 31, 3), np.arange(0, 31, 3))
    points = np.column_stack((x.ravel(), y.ravel(), (5 + 0.1 * x + 0.2 * y).ravel()))
    nodes = np.array([[4.5, 6.5], [20.5, 20.5]])
    unique, _ = r13.deduplicate(points)
    repeated, stats = r13.deduplicate(np.concatenate((points, np.repeat(points[:20], 11, axis=0))))
    a, _, _ = r13.tin_evaluate(unique, nodes)
    b, _, _ = r13.tin_evaluate(repeated, nodes)
    np.testing.assert_allclose(a, 5 + 0.1 * nodes[:, 0] + 0.2 * nodes[:, 1], atol=r13.TOLERANCE)
    np.testing.assert_allclose(a, b, atol=r13.TOLERANCE)
    assert stats["duplicate_XY_point_excess"] == 220


def test_duplicate_xy_mean_does_not_clean_z():
    points = np.array([[1, 2, -1000], [1, 2, 1000], [3, 4, 10]], dtype=np.float64)
    unique, stats = r13.deduplicate(points)
    assert unique[0, 2] == 0
    assert stats["maximum_duplicate_Z_spread_m"] == 2000
    assert stats["maximum_duplicate_multiplicity"] == 2


def test_large_hole_is_not_bridged_or_filled():
    points = np.array([[0, 0, 1], [40, 0, 1], [40, 40, 1], [0, 40, 1]], dtype=np.float64)
    result, _, _ = r13.tin_evaluate(points, np.array([[20, 20], [-1, -1]]))
    assert np.isnan(result).all()


@pytest.mark.parametrize(("count", "valid"), [(94, False), (95, True), (100, True)])
def test_95_of_100_surface_evaluations(count, valid):
    values = np.full(100, np.nan)
    values[:count] = 7
    mean, occupied = r13.node_mean_to_target(values, 10)
    assert bool(np.isfinite(mean[0, 0])) is valid
    assert occupied[0, 0] == count
    if valid:
        assert mean[0, 0] == 7


def test_single_chunk_and_tiled_halo_planar_equivalence():
    rng = np.random.default_rng(2026)
    x, y = np.meshgrid(np.arange(-9, 110, 3), np.arange(-9, 110, 3))
    xy = np.column_stack((x.ravel(), y.ravel())) + rng.uniform(-0.05, 0.05, (x.size, 2))
    points = np.column_stack((xy, 5 + 0.01 * xy[:, 0] - 0.02 * xy[:, 1]))
    xs, ys = np.meshgrid(np.arange(100) + 0.5, np.arange(100) + 0.5)
    nodes = np.column_stack((xs.ravel(), ys.ravel()))
    single, _, _ = r13.tin_evaluate(points, nodes)
    tiled = np.full(len(nodes), np.nan)
    for row in range(2):
        for col in range(2):
            w, s = col * 50, row * 50
            core = (
                (nodes[:, 0] >= w)
                & (nodes[:, 0] < w + 50)
                & (nodes[:, 1] >= s)
                & (nodes[:, 1] < s + 50)
            )
            halo = (
                (xy[:, 0] >= w - 30)
                & (xy[:, 0] < w + 80)
                & (xy[:, 1] >= s - 30)
                & (xy[:, 1] < s + 80)
            )
            tiled[core], _, _ = r13.tin_evaluate(points[halo], nodes[core])
    np.testing.assert_array_equal(np.isfinite(single), np.isfinite(tiled))
    np.testing.assert_allclose(single, tiled, atol=r13.TOLERANCE, rtol=0)


def test_support_geometry_is_independent_of_finite_z_distribution():
    xy = np.array([[0, 0], [10, 0], [0, 10], [10, 10]], dtype=np.float64)
    nodes = np.array([[0.5, 0.5], [9.5, 9.5], [20, 20]])
    a, stats_a, edges_a = r13.tin_evaluate(np.column_stack((xy, [1, 2, 3, 4])), nodes)
    b, stats_b, edges_b = r13.tin_evaluate(np.column_stack((xy, [1e6, -1e6, 0, 700])), nodes)
    np.testing.assert_array_equal(np.isfinite(a), np.isfinite(b))
    np.testing.assert_array_equal(edges_a, edges_b)
    assert stats_a == stats_b
    assert np.sqrt(2) * 10 == r13.MAX_EDGE


def test_nonfinite_points_are_structurally_rejected_not_cleaned_by_z():
    with pytest.raises(ValueError, match="NONFINITE_OR_STRUCTURALLY_INVALID_POINT"):
        r13.deduplicate(np.array([[0, 0, np.nan]]))


def test_edge_percentiles_are_exact_across_chunk_arrays(tmp_path):
    paths = []
    for i, values in enumerate(([1.0, 1.0, 2.0, 7.0], [0.0, 3.0, 4.0, 8.0])):
        p = tmp_path / f"edges{i}.npy"
        np.save(p, values)
        paths.append(p)
    quantiles = r13.exact_edge_quantiles(paths)
    expected = np.percentile([1.0, 1.0, 2.0, 7.0, 0.0, 3.0, 4.0, 8.0], [50, 90, 95, 99])
    np.testing.assert_allclose(list(quantiles.values()), expected, rtol=0, atol=1e-14)


def test_r12_and_all_170_laz_remain_authenticated_and_immutable():
    inputs, frozen, sources = r13.authenticate()
    assert len(sources) == 170
    assert (
        r13.receipt(r13.r12.OUT / "result_manifest.json")["sha256"]
        == "61982d9bbd3d368d0cb8d50b5b8ce687c7a09b0a67ad5e3019bbf750f75a775f"
    )
    assert (
        r13.read(r13.r12.OUT / "decision.json")["M3_R12_STATUS"]
        == "REJECT_GEOSAMPA_TARGET_COVERAGE"
    )
    assert frozen["block_id"] == "E326720_N7390300"
    assert all(row["path"] in inputs for row in sources)
    assert all(
        row["terrain_semantics"]["method"] == "A_OFFICIAL_TERRAIN_REDUCED_MDT_PRODUCT"
        for row in sources
    )


def test_preregistered_adapter_identity_and_freeze_chronology():
    contract_path = r13.DATA / "receipts/m3_g01_tin_adapter_contract.json"
    contract = r13.read(contract_path)
    assert contract["MAX_TIN_EDGE_M"] == 14.142135623730951
    assert contract["halo_m"] == 30
    assert contract["core_chunk_m"] == 320
    assert contract["group_required_valid_fraction"] == 0.95
    assert contract["synthetic_single_vs_tiled_atol_m"] == 1e-8
    for flag in (
        "classification",
        "Z_cleaning",
        "gap_fill",
        "extrapolation",
        "FABDEM_assistance",
        "target_centering",
        "fitted_vertical_offset",
    ):
        assert contract[flag] is False
    assert (
        contract_path.stat().st_mtime_ns
        < (r13.DATA / "receipts/point_partition.json").stat().st_mtime_ns
    )
    assert contract_path.stat().st_mtime_ns < min(
        p.stat().st_mtime_ns for p in (r13.DATA / "receipts/cores").glob("*.json")
    )


def test_actual_target_grid_units_and_fixed_surface_support():
    native = r13.read(r13.OUT / "m3_g01_t10_tin_manifest.json")
    frozen = r13.read(r13.r12.r11.OUT / "m3_g01_geosampa_block_contract.json")
    with rasterio.open(r13.DATA / "target/t10_native_imbituba_tin.tif") as src:
        assert src.shape == (640, 640)
        assert src.res == (10, 10)
        assert list(src.transform)[:6] == frozen["affine"]
        assert tuple(src.bounds) == (326720, 7390300, 333120, 7396700)
        assert src.crs.to_epsg() == 31983
        assert src.units == ("metre",)
        target = src.read(1)
    with rasterio.open(r13.DATA / "target/t10_tin_support_count.tif") as src:
        support = src.read(1)
    np.testing.assert_array_equal(np.isfinite(target), support >= 95)
    assert np.isfinite(target).sum() == 295753
    assert native["diagnostics"]["TARGET_VALID_FRACTION"] == 295753 / 409600
    assert native["diagnostics"]["TARGET_VALID_FRACTION"] < 0.95
    assert native["native_physical_units"] == "metres"
    assert native["adapter_contract"]["target_centering"] is False


def test_real_deduplication_and_geometry_diagnostics():
    d = r13.read(r13.OUT / "m3_g01_tin_geometry_diagnostics.json")
    assert d["point_count"] == d["unique_XY_count"] + d["duplicate_XY_point_excess"]
    assert d["point_count"] == 86164269
    assert d["unique_XY_count"] == 80012822
    assert d["maximum_duplicate_multiplicity"] == 8
    assert d["triangle_count"] == d["valid_triangle_count"] + d["invalid_long_edge_triangle_count"]
    assert d["triangle_count"] == 156964164
    assert d["invalid_long_edge_triangle_count"] == 196364
    assert d["core_count"] == 400
    assert d["qhull_coplanar_omitted_points"] == 0


def test_unreached_vertical_and_fabdem_contracts_are_physical_not_empirical():
    transform = r13.read(r13.OUT / "m3_g01_vertical_transform_contract.json")
    assert transform["executed"] is False
    assert transform["empirical_datum_correction"] is False
    assert (
        transform["required_future_formula"]
        == "h_SIRGAS2000=H_IMBITUBA+N_MAPGEO2015; H_EGM2008=h_target-N_EGM2008"
    )
    h, height = r13.r12.native_to_ellipsoidal_to_egm2008(700.0, -5.0, -8.0)
    assert h == 695
    assert height == 703
    fabdem = r13.read(r13.OUT / "m3_g01_fabdem_manifest.json")
    assert fabdem["required_release"] == "FABDEM V1-2"
    assert fabdem["required_units"] == "metres"
    assert fabdem["required_vertical"] == "EGM2008"
    assert fabdem["B10_materialized"] is False


def test_first_binding_gate_stops_downstream_and_keeps_group_ineligible():
    d = r13.read(r13.OUT / "decision.json")
    assert d["M3_R13_STATUS"] == "REJECT_GEOSAMPA_TIN_SUPPORT"
    assert d["GROUP_ELIGIBLE"] is False
    assert d["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0
    assert d["NEXT_STAGE"] == "S02_I16A_M3_TARGET_SOURCE_STRATEGY_REASSESSMENT"
    for key in (
        "TARGET_SOURCE_REDOWNLOADS",
        "NEW_BLOCK_SELECTIONS",
        "CUSTOM_GROUND_CLASSIFICATION_RUNS",
        "ADDITIONAL_INTERPOLATION_ADAPTERS",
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
    ):
        assert d[key] == 0
    assert d["PRODUCTION_CHANGE"] is False
    assert d["EXTERNAL_CONTACT_ALLOWED"] is False
    group = r13.read(r13.OUT / "m3_g01_group_manifest.json")
    assert group["arrays_materialized"] is False
    assert group["channel_order"] == r13.r12.r11.CHANNELS
    assert group["R_target_rule"] == "T10_EGM2008 - B10_FABDEM on mutually valid cells; metres"
    assert group["split_assignment"] is None


def test_verify_is_offline_read_only_and_never_recomputes_tin(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden verify network, point decode, mutation, or recomputation")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r13.r12.requests, "get", forbidden)
    monkeypatch.setattr(r13.r12.requests, "post", forbidden)
    monkeypatch.setattr(r13.laspy, "open", forbidden)
    monkeypatch.setattr(r13, "Delaunay", forbidden)
    monkeypatch.setattr(r13, "tin_evaluate", forbidden)
    monkeypatch.setattr(r13, "build_tin", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    before = {p: r13.receipt(p) for p in r13.OUT.iterdir()}
    result = r13.verify()
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["READ_ONLY"] is True
    assert (
        result["TIN_RECOMPUTATIONS"]
        == result["RASTER_RECOMPUTATIONS"]
        == result["LAZ_DECODES"]
        == 0
    )
    assert before == {p: r13.receipt(p) for p in r13.OUT.iterdir()}


@pytest.mark.parametrize(
    "name",
    [
        "m3_g01_tin_adapter_contract.json",
        "m3_g01_t10_tin_manifest.json",
        "decision.json",
        "result_manifest.json",
    ],
)
def test_verify_rejects_changed_seals(tmp_path, name):
    dest = tmp_path / "seal-copy"
    shutil.copytree(r13.OUT, dest)
    (dest / name).write_bytes((dest / name).read_bytes() + b" ")
    with pytest.raises(
        ValueError, match="ARTIFACT_DRIFT|DECISION_BYTES_DRIFT|RESULT_MANIFEST_DRIFT"
    ):
        r13.verify(dest)
