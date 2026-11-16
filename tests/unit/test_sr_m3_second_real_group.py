"""R15 real receipts, geometry isolation and inherited physical supervision rules."""

import importlib
import inspect
import shutil
import socket
import sys
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r15 = importlib.import_module("build_sr_m3_second_real_group")


@pytest.fixture(scope="module")
def decision():
    return r15.read(r15.OUT / "decision.json")


def test_real_baseline_g01_and_r0_independence(decision):
    auth = r15.read(r15.OUT / "m3_g01_authentication.json")
    assert auth["BASELINE_HEAD"] == r15.HEAD
    assert auth["R14_RESULT_SHA256"] == r15.r14.RESULT_SHA
    assert auth["authenticated_G01_input_count"] == 5877
    assert auth["G01_GROUP_ELIGIBLE"] is True
    assert auth["G01_unchanged"] is True
    assert "2.24 km" in auth["r0_independence_rules"]["leakage_checks"]
    assert auth["MIN_G01_G02_EDGE_DISTANCE_M"] == 2240
    assert decision["G01_GROUP_ELIGIBLE"] is True


def test_complete_geometry_lattice_and_fixed_block():
    inventory = r15.read(r15.OUT / "m3_g02_candidate_inventory.json")
    frozen = r15.read(r15.OUT / "m3_g02_block_contract.json")
    enumerated = sum(
        (end - start) // 10 + 1
        for row in inventory["enumeration"]
        for start, end in row["x_runs_inclusive_step10"]
    )
    assert inventory["candidate_count"] == enumerated == 2495608
    assert inventory["scientific_selection_reads"] == 0
    assert frozen["target_elevation_reads_before_freeze"] == 0
    assert frozen["block_id"] == "E321480_N7346470"
    assert frozen["shape"] == [640, 640]
    assert frozen["affine"] == [10, 0, 321480, 0, -10, 7352870]
    assert frozen["area_m2"] == 40960000
    assert frozen["crs"] == "EPSG:31983"
    assert len(frozen["target_articulation_ids"]) == 157
    # Candidate selection has no elevation, imagery or model reader.
    source = inspect.getsource(r15.select_block)
    for forbidden in ("rasterio.open", "laspy", "load_tif", "residual", "np.load"):
        assert forbidden not in source


def test_real_geographic_and_source_independence():
    audit = r15.read(r15.OUT / "m3_g01_g02_independence_audit.json")
    assert audit["PASS"] is True
    assert audit["edge_distance_m"] == 37430
    assert box(*audit["G01_bounds"]).distance(box(*audit["G02_bounds"])) == 37430
    assert audit["target_overlap_m2"] == audit["target_cell_overlap_count"] == 0
    assert audit["source_file_overlap_count"] == audit["source_footprint_overlap_m2"] == 0
    assert audit["conservative_source_window_envelopes_overlap"] is False
    assert audit["G01_G02_SAME_TARGET_SOURCE_FAMILY"] is True
    assert audit["same_survey"] is True
    assert audit["source_family_independent_confirmation"] is False


def test_every_actual_laz_has_full_source_linkage():
    manifest = r15.read(r15.OUT / "m3_g02_source_manifest.json")
    assert len(manifest["sources"]) == 157
    for row in manifest["sources"]:
        assert len(row["sha256"]) == len(row["parent_archive_sha256"]) == 64
        assert row["bytes"] > 0
        assert row["mtime_ns"] > 0
        assert row["point_count"] > 0
        assert len(row["bounds"]) == 4
        assert len(row["XYZ_scale"]) == 3
        assert row["crs"] == "EPSG:31983"
        assert row["horizontal_units"] == row["Z_units"] == "metres"
        assert row["terrain_semantics"]["PASS"] is True
        assert "MDT_2020" in row["official_url"]
        assert "download.geosampa.prefeitura.sp.gov.br" in row["official_url"]
        assert row["filename"].startswith("MDT_")
        assert row["filename"].endswith("_1000.laz")


def test_delivery_gate_binds_before_downstream_science(decision):
    delivery = r15.read(r15.DATA / "receipts/g02_source_delivery.json")
    assert delivery["SOURCE_DELIVERY_COMPLETE"] == (
        delivery["SOURCE_FOOTPRINT_COVERAGE_FRACTION"] >= 0.999999
    )
    if not delivery["SOURCE_DELIVERY_COMPLETE"]:
        assert decision["M3_R15_STATUS"] == "REJECT_G02_SOURCE_DELIVERY"
        assert decision["G02_GROUP_ELIGIBLE"] is False
        assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 1
        assert not (r15.DATA / "target/g02_t10_native_imbituba.tif").exists()
        for name in ("target", "vertical_transform_contract", "fabdem", "sentinel"):
            suffix = "" if name.endswith("contract") else "_manifest"
            assert r15.read(r15.OUT / f"m3_g02_{name}{suffix}.json")["status"] == "NOT_EXECUTED"


def test_continuous_adapter_retains_r14_rule_and_global_domain():
    xyz = np.array([[0, 0, 100], [40, 0, 104], [40, 40, 112], [0, 40, 108]], dtype=float)
    values, _ = r15.r14.certified_global_evaluate(
        xyz,
        np.array([[20.0, 20.0], [45.0, 20.0]]),
        np.array([True, False]),
        np.array([True, False]),
        (-100, -100, 100, 100),
        True,
    )
    assert values[0] == pytest.approx(106)
    assert np.isnan(values[1])
    nodes = np.arange(100, dtype=float)
    nodes[:5] = np.nan
    target, count = r15.r14.r13.node_mean_to_target(nodes, 10)
    assert count[0, 0] == 95
    assert target[0, 0] == np.nanmean(nodes)
    nodes[5] = np.nan
    assert np.isnan(r15.r14.r13.node_mean_to_target(nodes, 10)[0][0, 0])


def test_strict_bilinear_metres_channel7_and_direct_residual():
    base, bv = r15.r14.strict_bilinear(
        np.array([[800.12345, -9999], [900.12345, 1000.12345]]),
        np.array([[True, False], [True, True]]),
        np.array([[0.0, 0.5]]),
        np.array([[0.0, 0.5]]),
    )
    assert base[0, 0] == 800.12345
    assert np.isnan(base[0, 1])
    target = np.array([[803.54321, 600.0]])
    spectral = np.array([[np.nan, 0.1]])
    stack, tv, truth, residual = r15.r14.assemble_supervision(
        target, base, bv, spectral, spectral, spectral, spectral, spectral
    )
    np.testing.assert_array_equal(stack[6], bv)
    assert tv.all()
    assert truth[0, 0]
    assert not truth[0, 1]
    assert stack[6, 0, 0] == 1  # Invalid Sentinel never changes channel 7.
    assert residual[0, 0] == target[0, 0] - base[0, 0]
    assert np.isnan(residual[0, 1])
    assert abs(residual[0, 0]) > 1


def test_successful_real_arrays_and_vertical_models_when_reached(decision):
    if not decision["G02_GROUP_ELIGIBLE"]:
        pytest.skip("Earliest real delivery/support gate stopped downstream materialization")
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 2
    frozen = r15.read(r15.OUT / "m3_g02_block_contract.json")
    group = r15.DATA / "group" / frozen["group_id"]
    with np.load(group / "m3_g02_input_7ch.npz", allow_pickle=False) as d:
        assert d["input"].shape == (7, 640, 640)
        assert d["channel_order"].tolist() == r15.r14.r13.r12.r11.CHANNELS
    vertical = r15.read(r15.OUT / "m3_g02_vertical_transform_contract.json")
    assert vertical["MAPGEO2015"]["source"]["sha256"] == (
        "31eabc15db52cf8e03fa192f477b74964c5e9e10e515465baf76d37f72898d6d"
    )
    assert vertical["EGM2008"]["sha256"] == (
        "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a"
    )
    assert vertical["empirical_vertical_correction"] is False
    assert vertical["frame_vertical_accuracy_m"] is None


def test_offline_read_only_verify_full_g01_closure_and_real_outputs(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden acquisition, mutation or scientific reconstruction")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r15.r14.requests, "get", forbidden)
    monkeypatch.setattr(r15.r14.laspy, "open", forbidden)
    monkeypatch.setattr(r15.r14, "Delaunay", forbidden)
    monkeypatch.setattr(r15, "acquire", forbidden)
    monkeypatch.setattr(r15, "native_target", forbidden)
    monkeypatch.setattr(r15, "vertical_target", forbidden)
    monkeypatch.setattr(r15, "fabdem_target", forbidden)
    monkeypatch.setattr(r15, "sentinel_target", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    before = {p.name: r15.receipt(p) for p in r15.OUT.iterdir()}
    assert r15.verify()["G01_UNCHANGED"] is True
    assert before == {p.name: r15.receipt(p) for p in r15.OUT.iterdir()}


def test_actual_target_support_units_and_vertical_formula_when_reached(decision):
    import rasterio

    if not decision["G02_GROUP_ELIGIBLE"]:
        pytest.skip("Real build stopped at an earlier mandatory gate")
    frozen = r15.read(r15.OUT / "m3_g02_block_contract.json")

    def load(name, units):
        with rasterio.open(r15.DATA / name) as src:
            assert src.shape == (640, 640)
            assert src.crs.to_string() == frozen["crs"]
            assert list(src.transform)[:6] == frozen["affine"]
            assert src.units == (units,)
            return src.read(1)

    native = load("target/g02_t10_native_imbituba.tif", "metre")
    counts = load("target/g02_t10_support_count.tif", "count")
    fraction = load("target/g02_t10_valid_source_fraction.tif", "1")
    np.testing.assert_array_equal(np.isfinite(native), counts >= 95)
    np.testing.assert_array_equal(fraction, counts.astype(float) / 100)
    assert np.isfinite(native).mean() >= 0.95
    nmap = load("vertical/n_mapgeo2015.tif", "metre")
    hs = load("vertical/ellipsoidal_sirgas2000.tif", "metre")
    ht = load("vertical/ellipsoidal_wgs84.tif", "metre")
    negm = load("vertical/n_egm2008.tif", "metre")
    target = load("target/g02_t10_egm2008.tif", "metre")
    base = load("fabdem/g02_b10_fabdem_egm2008.tif", "metre")
    np.testing.assert_array_equal(hs, native + nmap)
    np.testing.assert_array_equal(target, ht - negm)
    assert np.any(np.abs(base - np.round(base, 2)) > 1e-8)
    fabdem = r15.read(r15.OUT / "m3_g02_fabdem_manifest.json")
    assert fabdem["release"] == "FABDEM V1-2"
    assert fabdem["physical_unit"] == "metres"
    assert fabdem["vertical_reference"] == "EGM2008"
    assert fabdem["decode_scale"] == 1.0
    assert fabdem["round_decimals"] is None
    assert decision["G02_TARGET_VALID_FRACTION"] >= 0.95
    assert decision["G02_FABDEM_VALID_FRACTION"] >= 0.95
    assert decision["G02_SENTINEL_VALID_FRACTION"] >= 0.95


def test_shared_native_sources_have_disjoint_contributing_pixel_windows(decision):
    import pyproj
    import rasterio

    if not decision["G02_GROUP_ELIGIBLE"]:
        pytest.skip("Native downstream source windows were not materialized")
    g01 = {"xmin": r15.G01_BOUNDS[0], "ymax": r15.G01_BOUNDS[3]}
    xx, yy = r15.centers(g01)
    base = r15.read(r15.OUT / "m3_g02_fabdem_manifest.json")
    imagery = r15.read(r15.OUT / "m3_g02_sentinel_manifest.json")
    entries = [
        (r["source"], base["contributing_native_windows"][i]["pixel_window"])
        for i, r in enumerate(base["tiles"])
    ]
    entries.extend(
        (r["source_file"], r["source_file"]["contributing_native_window"])
        for r in imagery["sources"]
    )
    for row, g02_window in entries:
        # Only source raster headers and coordinate geometry; never image/elevation values.
        with rasterio.open(row["path"]) as src:
            sx, sy = pyproj.Transformer.from_crs(
                31983, src.crs, always_xy=True, allow_ballpark=False
            ).transform(xx, yy)
            cc, rr = (~src.transform) * (sx, sy)
            g01_window = [
                int(np.floor(cc.min() - 0.5)),
                int(np.floor(rr.min() - 0.5)),
                int(np.floor(cc.max() - 0.5)) + 2,
                int(np.floor(rr.max() - 0.5)) + 2,
            ]
        assert box(*g01_window).intersection(box(*g02_window)).area == 0


@pytest.mark.parametrize(
    "name",
    [
        "m3_g02_block_contract.json",
        "m3_g02_source_manifest.json",
        "m3_g01_g02_independence_audit.json",
        "decision.json",
    ],
)
def test_seal_tampering_is_rejected(tmp_path, monkeypatch, name):
    destination = tmp_path / "seal"
    shutil.copytree(r15.OUT, destination)
    p = destination / name
    p.write_bytes(p.read_bytes() + b" ")
    monkeypatch.setattr(r15, "OUT", destination)
    with pytest.raises(ValueError, match="DRIFT"):
        r15.verify()


def test_isolation_and_no_split_assignment(decision):
    for key in (
        "REAL_MODEL_FORWARDS",
        "M3_TRAINING_STEPS",
        "OPTIMIZER_STEPS",
        "SPLITS_ASSIGNED",
        "PEC_REFERENCE_ELEVATION_READS",
        "I15_TARGET_READS",
        "M3_CONFIRM_SCIENTIFIC_READS",
        "EMAILS_SENT",
        "MESSAGES_SENT",
        "PROVIDER_CONTACT_ACTIONS",
    ):
        assert decision[key] == 0
    assert decision["G01_SPLIT"] == decision["G02_SPLIT"] == "UNASSIGNED"
    assert decision["EXTERNAL_CONTACT_ALLOWED"] is False
    assert decision["PRODUCTION_CHANGE"] is False
