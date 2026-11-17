"""R17 metadata selection, physical target rules, VDatum isolation and real seals."""

import importlib
import inspect
import shutil
import socket
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box, mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r = importlib.import_module("build_sr_m3_g03_usgs3dep_group")


@pytest.fixture(scope="module")
def decision():
    return r.read(r.OUT / "decision.json")


def test_public_domain_cannot_be_substituted_by_public_access():
    source = {"project_id": "A", "product": r.FAMILY, "bare_earth": True}
    with pytest.raises(RuntimeError, match="BLOCKED_G03_LICENSE"):
        r.validate_target_sources("A", [source], False)
    r.validate_target_sources("A", [source], True)


@pytest.mark.parametrize("product", ["S1M", "1/3 arc-second", "1 arc-second", "LPC", "MDS"])
def test_only_project_based_one_meter_bare_earth_is_target(product):
    with pytest.raises(RuntimeError, match="REJECT_G03_TARGET_SEMANTICS"):
        r.validate_target_sources(
            "A", [{"project_id": "A", "product": product, "bare_earth": True}], True
        )
    with pytest.raises(RuntimeError, match="REJECT_G03_TARGET_SEMANTICS"):
        r.validate_target_sources(
            "A", [{"project_id": "A", "product": r.FAMILY, "bare_earth": False}], True
        )


def test_cross_project_target_fails():
    sources = [{"project_id": pid, "product": r.FAMILY, "bare_earth": True} for pid in ("A", "B")]
    with pytest.raises(RuntimeError, match="CROSS_PROJECT_SOURCE"):
        r.validate_target_sources("A", sources, True)


def test_global_geometric_selector_matches_known_exact_optimum():
    result = r.maximum_interior_block(box(0, 0, 10000, 10000))
    assert result["positions"] == [(1800.0, 1800.0)]
    assert result["boundary_clearance_m"] == 1800
    assert result["global_optimum_certified"]
    assert result["scientific_selection_reads"] == 0


def test_grid_phase_is_preserved_and_undersized_project_rejected():
    result = r.maximum_interior_block(box(0.25, 0.75, 10000.25, 10000.75), offset=(0.25, 0.75))
    assert result["positions"] == [(1800.25, 1800.75)]
    assert r.maximum_interior_block(box(0, 0, 6000, 8000)) is None


def test_project_and_block_selection_cannot_read_scientific_pixels():
    for function in (
        r.inventory,
        r.project_geometry,
        r.maximum_interior_block,
        r.select_project_block,
    ):
        source = inspect.getsource(function)
        for forbidden in ("src.read(", "src.sample(", "np.load(", "loadtxt", "residual", "slope"):
            assert forbidden not in source


def test_aligned_target_is_exact_10_by_10_mean_and_95_percent_support():
    source = np.arange(400, dtype=float).reshape(20, 20)
    target, support = r.aggregate_aligned(source)
    assert target[0, 0] == source[:10, :10].mean()
    assert target[1, 1] == source[10:, 10:].mean()
    assert np.all(support == 1)
    source[0, :5] = np.nan
    target, support = r.aggregate_aligned(source)
    assert support[0, 0] == 0.95
    assert target[0, 0] == np.nanmean(source[:10, :10])
    source[0, 5] = np.nan
    assert np.isnan(r.aggregate_aligned(source)[0][0, 0])


def test_area_overlap_uses_actual_fractional_source_support():
    weights = r.axis_overlap(
        np.array([0.0]), np.array([10.0]), np.array([-0.25, 0.75]), np.array([0.75, 1.75])
    )
    np.testing.assert_array_equal(weights.toarray(), [[0.75, 1.0]])
    assert "bilinear" not in inspect.getsource(r.aggregate_aligned)
    assert "sample_direct" not in inspect.getsource(r.target)


def test_vdatum_is_required_and_navd88_is_not_egm2008():
    probe = {
        "returncode": 0,
        "point_count": 9,
        "all_finite": True,
        "source": "NAVD88",
        "target": "EGM2008",
        "geoid": "GEOID18",
        "authority": "NOAA VDatum",
    }
    assert r.vdatum_gate(probe)
    for key, value in (("all_finite", False), ("target", "NAVD88"), ("authority", "PROJ")):
        assert not r.vdatum_gate({**probe, key: value})
    assert "BLOCKED_G03_EGM2008_TRANSFORM" in inspect.getsource(r.vertical_probe)


def test_unsupported_vdatum_path_seals_exact_binding_status(monkeypatch):
    def unsupported():
        raise RuntimeError("BLOCKED_G03_EGM2008_TRANSFORM: unsupported exact path")

    decisions = []
    monkeypatch.setattr(r, "vertical", unsupported)
    monkeypatch.setattr(r, "seal_result", lambda status, detail: decisions.append((status, detail)))
    assert not r.run_vertical_gate()
    assert len(decisions) == 1
    assert decisions[0][0] == "BLOCKED_G03_EGM2008_TRANSFORM"


@pytest.mark.parametrize("field", ["fitted_offset", "fitted_plane", "manual_geoid_difference"])
def test_no_empirical_vertical_fit(field):
    with pytest.raises(RuntimeError, match="FORBIDDEN_EMPIRICAL_VERTICAL_METHOD"):
        r.reject_empirical_fit({"empirical_vertical_fit": False, field: 0.4})


def test_vdatum_refuses_buffer_overflow_before_execution(monkeypatch):
    monkeypatch.setattr(Path, "read_text", lambda self: "max_records=1024\n")
    with pytest.raises(RuntimeError, match="VDATUM_RECORD_BUFFER_CONTRACT"):
        r.execute_vdatum(Path("unused/vdatum.jar"), np.zeros((1025, 3)), "unused")
    monkeypatch.setattr(Path, "read_text", lambda self: "max_records=65536\n")
    with pytest.raises(RuntimeError, match="VDATUM_RECORD_BUFFER_CONTRACT"):
        r.execute_vdatum(Path("unused/vdatum.jar"), np.zeros((65537, 3)), "unused")


def test_real_bulk_vdatum_checks_independent_buffer_boundaries():
    result = r.read(r.DATA / "vertical/full_transform_manifest.json")
    assert result["status"] == "PASS"
    assert result["valid_transformed_cells"] == 409600
    assert len(result["execution"]["batches"]) == 48
    for batch in result["execution"]["batches"]:
        assert batch["independent_validation"]["returncode"] == 0
        indices = batch["independent_validation_rows"]
        assert indices[:6] == [0, 1, 1023, 1024, 2047, 2048]
        main = np.loadtxt(
            Path(batch["input"]["path"]).with_name(Path(batch["input"]["path"]).stem + "_output")
            / Path(batch["input"]["path"]).name,
            delimiter=",",
            skiprows=1,
        )
        independent_path = Path(batch["independent_validation"]["input"]["path"])
        independent = np.loadtxt(
            independent_path.with_name(independent_path.stem + "_output") / independent_path.name,
            delimiter=",",
            skiprows=1,
        )
        np.testing.assert_allclose(main[indices, 3:], independent[:, 3:], rtol=0, atol=1e-9)


def test_strict_fabdem_metres_no_scaling_rounding_or_fill():
    source = np.array([[1200.123456, 1300.123456], [1400.123456, 1500.123456]])
    valid = np.ones((2, 2), bool)
    valid[1, 1] = False
    values, support = r.strict_bilinear(
        source, valid, np.array([[0.0, 0.5]]), np.array([[0.0, 0.5]])
    )
    assert values[0, 0] == source[0, 0]
    assert support[0, 0]
    assert not support[0, 1]
    assert np.isnan(values[0, 1])


def test_stack_ndvi_mask_and_residual_physical_identity():
    target = np.full((640, 640), 1203.54321)
    base = np.full((640, 640), 1200.12345)
    valid = np.ones((640, 640), bool)
    valid[0, 1] = False
    spectral = np.full((4, 640, 640), 0.2)
    spectral[3] = 0.8
    spectral[:, 0, 0] = np.nan
    stack, tv, truth, residual = r.assemble(target, base, valid, spectral)
    assert stack.shape == (7, 640, 640)
    np.testing.assert_array_equal(stack[6], valid)
    assert stack[6, 0, 0] == 1
    assert tv.all()
    assert truth[0, 0]
    assert np.isnan(residual[0, 1])
    assert residual[0, 0] == target[0, 0] - base[0, 0]
    assert stack[5, 1, 1] == (0.8 - 0.2) / (0.8 + 0.2 + 1e-6)


def test_sentinel_requires_all_bands_and_uses_temporal_cloud_id_ranking():
    reference = datetime(2025, 5, 17, 12, tzinfo=UTC)
    window = ["2025-05-01T00:00:00+00:00", "2025-05-31T00:00:00+00:00"]
    item = {
        "id": "B",
        "geometry": mapping(box(0, 0, 2, 2)),
        "properties": {"datetime": "2025-05-17T12:00:00Z", "eo:cloud_cover": 10},
        "assets": dict.fromkeys(("red", "green", "blue", "nir"), {}),
    }
    a = {**item, "id": "A"}
    assert r.select_sentinel([item, a], box(0.2, 0.2, 1, 1), reference, window)["id"] == "A"
    assert r.select_sentinel([{**a, "assets": {}}], box(0.2, 0.2, 1, 1), reference, window) is None
    assert r.select_sentinel([item], box(0.2, 0.2, 1, 1), reference, None) is None


def test_real_baseline_project_area_and_source_metadata():
    auth = r.read(r.OUT / "m3_g01_g02_authentication.json")
    frozen = r.read(r.OUT / "m3_g03_block_contract.json")
    assert auth["BASELINE_HEAD"] == r.HEAD
    assert auth["R16_RESULT_SHA256"] == r.R16_SHA
    assert frozen["project_id"] == "AZ_NWGrandCanyonNP_D25"
    assert frozen["area_m2"] == 40960000
    assert frozen["shape"] == [640, 640]
    assert frozen["scientific_values_read_before_freeze"] == 0
    assert frozen["selection_result"]["global_optimum_certified"]
    sources = r.read(r.OUT / "m3_g03_source_manifest.json")["sources"]
    assert len(sources) == 2
    assert all(row["vertical_datum"] == "NAVD88" for row in sources)
    assert all(row["project_id"] == frozen["project_id"] for row in sources)


def test_real_target_and_noaa_probe():
    target = r.read(r.OUT / "m3_g03_target_manifest.json")
    assert target["TARGET_VALID_FRACTION"] == 1.0
    probe = r.read(r.OUT / "m3_g03_vertical_probe.json")
    assert r.vdatum_gate(probe)
    assert probe["output_horizontal_reference"].startswith("WGS84_G1674")
    contract = r.read(r.OUT / "m3_g03_vertical_transform_contract.json")
    assert contract["alternate_vertical_methods"] == []
    assert not contract["empirical_vertical_fit"]


def test_real_temporal_intersection_and_isolation(decision):
    spectral = r.read(r.OUT / "m3_g03_sentinel_manifest.json")
    assert spectral["temporal_contract"]["window_empty"]
    assert spectral["selected_item_ids"] == []
    assert spectral["spectral_pixel_reads"] == 0
    assert decision["M3_R17_STATUS"] == "REJECT_G03_SENTINEL_SUPPORT"
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    assert not decision["G03_GROUP_ELIGIBLE"]
    assert not decision["SPLITS_ASSIGNED"]
    assert all(decision[k] == 0 for k in r.ZERO_KEYS)
    assert not decision["PRODUCTION_CHANGE"]


def test_offline_read_only_verify(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Verifier attempted acquisition, mutation or scientific recomputation")

    class ForbiddenClock:
        now = staticmethod(forbidden)

    monkeypatch.setattr(r, "datetime", ForbiddenClock)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r.requests, "get", forbidden)
    monkeypatch.setattr(r.requests, "head", forbidden)
    monkeypatch.setattr(r.subprocess, "run", forbidden)
    monkeypatch.setattr(r.rasterio, "open", forbidden)
    monkeypatch.setattr(r, "fetch", forbidden)
    monkeypatch.setattr(r, "target", forbidden)
    monkeypatch.setattr(r, "vertical", forbidden)
    monkeypatch.setattr(r, "fabdem", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    before = {p.name: r.receipt(p) for p in r.OUT.glob("*.json")}
    assert r.verify()["G01_UNCHANGED"]
    assert before == {p.name: r.receipt(p) for p in r.OUT.glob("*.json")}


def test_tampered_artifact_is_rejected(tmp_path):
    for name in ("result_manifest.json", "decision.json", *r.ARTIFACTS):
        shutil.copy2(r.OUT / name, tmp_path / name)
    path = tmp_path / "m3_g03_3dep_public_domain_evidence.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(RuntimeError, match="R17_ARTIFACT_DRIFT"):
        r.verify(tmp_path)
