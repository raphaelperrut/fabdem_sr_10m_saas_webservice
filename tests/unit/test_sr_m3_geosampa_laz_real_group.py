"""R12 real provenance and native target, preregistered support rule, isolation."""

import copy
import importlib
import shutil
import socket
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r12 = importlib.import_module("build_sr_m3_geosampa_laz_real_group")


@pytest.fixture
def frozen():
    return r12.read(r12.r11.OUT / "m3_g01_geosampa_block_contract.json")


@pytest.fixture
def first():
    return r12.read(r12.OUT / "m3_g01_geosampa_laz_probe.json")


def test_exact_baseline_and_preserved_r11_closure(frozen):
    inputs, actual = r12.authenticate()
    assert actual == frozen
    assert len(inputs) >= 150
    assert r12.receipt(r12.r11.OUT / "result_manifest.json")["sha256"] == r12.r11.RESULT_SHA
    assert (
        r12.read(r12.r11.OUT / "decision.json")["M3_R11_STATUS"]
        == "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD"
    )


def test_existing_r11_laz_hash_and_readable_metadata(first):
    assert first["sha256"] == "d0f35f99ef6377c923028e0e48d614ec6ab5f960bf18f5875bb5f00c08e093b9"
    assert r12.receipt(Path(first["path"]))["sha256"] == first["sha256"]
    with laspy.open(first["path"]) as src:
        assert src.header.point_count == first["point_count"] == 571619
        assert src.header.parse_crs().to_epsg() == 31983
    assert first["classification_histogram"] == {"8": 571619}
    assert first["nonfinite_XYZ_count"] == 0
    assert first["finite_XYZ_count"] == first["point_count"]
    assert first["GeoKeys"]["3076"] == first["GeoKeys"]["4099"] == 9001
    assert first["horizontal_units"] == first["Z_units"] == "metres"
    assert first["vertical_lineage_VLR"] == ["Maregr.Imbituba(SC)-MAPGEO2015"]


def test_terrain_semantics_requires_actual_official_product_provenance(first, frozen):
    assert r12.semantics(first, frozen)["PASS"] is True
    fake = copy.deepcopy(first)
    fake["classification_histogram"] = {"2": 571619}
    fake["official_url"] = "https://example.org/MDT.laz"
    assert r12.semantics(fake, frozen)["PASS"] is False
    fake["official_url"] = first["official_url"]
    fake["filename"] = "MDS_3311-433_1000.laz"
    assert r12.semantics(fake, frozen)["PASS"] is False


def test_crs_and_z_units_cannot_be_silently_inferred(first, frozen):
    fake = copy.deepcopy(first)
    fake["Z_units"] = None
    with pytest.raises(ValueError, match="BLOCKED_GEOSAMPA_LAZ_CRS"):
        r12.source_gates(fake, frozen)


def test_all_170_source_provenance_and_frozen_sheet_intersections(frozen):
    sources = r12.read(r12.OUT / "m3_g01_geosampa_laz_manifest.json")["sources"]
    assert [row["articulation_id"] for row in sources] == sorted(frozen["target_articulation_ids"])
    features = r12.read(r12.r11.DATA / "receipts/articulation_2020.geojson")["features"]
    sheets = {f["properties"]["cd_quadricula"]: r12.shape(f["geometry"]) for f in features}
    for row in sources:
        assert row["terrain_semantics"]["PASS"] is True
        assert row["crs"] == "EPSG:31983"
        assert row["horizontal_units"] == row["Z_units"] == "metres"
        assert row["finite_XYZ_count"] == row["point_count"]
        assert len(row["sha256"]) == 64
        assert row["bytes"] > 0
        assert sheets[row["articulation_id"]].intersects(r12.box(*row["bounds"]))
        assert len(row["parent_archive_sha256"]) == 64
        assert row["official_url"].startswith(
            r12.r11.HOST + "/PaginasPublicas/downloadArquivo.aspx"
        )


def rasterize_fixture(points, side=10):
    data = np.array(points, dtype=np.float64)
    sums = np.zeros(side * side, dtype=np.float64)
    counts = np.zeros(side * side, dtype=np.uint32)
    r12.accumulate_points(sums, counts, data[:, 0], data[:, 1], data[:, 2], 0, 0, side)
    return r12.reduce_support(sums, counts, side)


def fixture_cells(count, z=10.0):
    return [(index % 10 + 0.25, index // 10 + 0.25, z) for index in range(count)]


@pytest.mark.parametrize(("occupied", "expected_valid"), [(94, False), (95, True), (100, True)])
def test_95_of_100_support_rule(occupied, expected_valid):
    target, valid, support, point_count = rasterize_fixture(fixture_cells(occupied))
    assert bool(valid[0, 0]) is expected_valid
    assert support[0, 0] == occupied
    assert point_count[0, 0] == occupied
    if expected_valid:
        assert target[0, 0] == 10
    else:
        assert np.isnan(target[0, 0])


def test_support_means_avoid_point_density_weighting():
    points = fixture_cells(95) + [(0.25, 0.25, 30.0)] * 99
    target, valid, _, point_count = rasterize_fixture(points)
    cell0_mean = (10 + 99 * 30) / 100
    assert valid[0, 0]
    assert target[0, 0] == pytest.approx((94 * 10 + cell0_mean) / 95)
    assert target[0, 0] != pytest.approx(np.mean(np.array(points)[:, 2]))
    assert point_count[0, 0] == 194


def test_holes_are_not_filled_or_extrapolated():
    points = fixture_cells(95)
    target, valid, support, _ = rasterize_fixture(points, side=20)
    # Southwest source block appears in the south row of the north-up raster.
    assert valid.tolist() == [[False, False], [True, False]]
    assert target[1, 0] == 10
    assert np.isnan(target[0, 0])
    assert support.tolist() == [[0, 0], [95, 0]]


def test_half_open_bounds_and_nonfinite_points():
    sums = np.zeros(100, dtype=np.float64)
    counts = np.zeros(100, dtype=np.uint32)
    points = np.array(
        [
            (0, 0, 1),
            (10, 0, 2),
            (0, 10, 3),
            (-0.1, 0, 4),
            (9.999, 9.999, 5),
            (np.nan, 0, 6),
            (0, 0, np.nan),
        ]
    )
    used = r12.accumulate_points(sums, counts, *points.T, 0, 0, 10)
    assert used == 2
    assert counts[0] == counts[-1] == 1
    assert sums[0] == 1
    assert sums[-1] == 5


def test_point_rasterization_is_deterministic():
    points = fixture_cells(100) + [(0.25, 0.25, 31.1234567)] * 27
    first = rasterize_fixture(points)
    second = rasterize_fixture(points)
    for a, b in zip(first, second, strict=True):
        np.testing.assert_array_equal(a, b)


def test_contract_frozen_before_other_sources_and_derived_processing(frozen):
    contract = r12.read(r12.OUT / "m3_g01_t10_rasterization_contract.json")
    assert contract == r12.rasterization_contract(frozen)
    assert contract["classification_filter"] is None
    assert contract["deduplication"] is None
    assert contract["gap_fill"] is False
    assert contract["extrapolation"] is False
    assert contract["raster_0_50m_created"] is False
    assert contract["scale_physical_Z"] == 1
    assert contract["round_decimals"] is None
    plan_path = r12.DATA / "receipts/m3_g01_geosampa_laz_download_receipt.json"
    contract_path = r12.DATA / "receipts/m3_g01_t10_rasterization_contract.json"
    source_times = [p.stat().st_mtime_ns for p in (r12.DATA / "geosampa/source").glob("*.zip")]
    assert max(plan_path.stat().st_mtime_ns, contract_path.stat().st_mtime_ns) < min(source_times)


def test_actual_native_target_grid_units_and_validity(frozen):
    native = r12.read(r12.OUT / "m3_g01_t10_native_manifest.json")
    path = r12.DATA / "geosampa/derived/t10_native_imbituba.tif"
    with rasterio.open(path) as src:
        assert src.shape == (640, 640)
        assert src.res == (10, 10)
        assert list(src.transform)[:6] == frozen["affine"]
        assert tuple(src.bounds) == (frozen["xmin"], frozen["ymin"], frozen["xmax"], frozen["ymax"])
        assert src.units == ("metre",)
        values = src.read(1)
    assert np.isfinite(values).sum() == native["TARGET_VALID_CELL_COUNT"] == 78937
    assert native["TARGET_TOTAL_CELL_COUNT"] == 409600
    assert native["TARGET_VALID_FRACTION"] == 78937 / 409600
    assert native["TARGET_VALID_FRACTION"] < 0.95


def test_vertical_sign_convention_without_empirical_adjustment():
    h, height = r12.native_to_ellipsoidal_to_egm2008(700.0, -5.0, -8.0)
    assert h == 695
    assert height == 703
    h, height = r12.native_to_ellipsoidal_to_egm2008(700.0, -5.0, -8.0, h_target=695.1)
    assert h == 695
    assert height == pytest.approx(703.1)
    transform = r12.read(r12.OUT / "m3_g01_vertical_transform_contract.json")
    assert transform["units"] == "metres"
    assert transform["fitted_offset"] is False
    assert transform["executed"] is False


def test_stop_rule_and_scientific_isolation():
    decision = r12.read(r12.OUT / "decision.json")
    assert decision["M3_R12_STATUS"] == "REJECT_GEOSAMPA_TARGET_COVERAGE"
    assert decision["GROUP_ELIGIBLE"] is False
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0
    for key in (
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
        "FABDEM_DOWNLOADS",
        "SENTINEL_PIXEL_DOWNLOADS",
    ):
        assert decision[key] == 0
    assert decision["EXTERNAL_CONTACT_ALLOWED"] is False
    assert decision["PRODUCTION_CHANGE"] is False
    group = r12.read(r12.OUT / "m3_g01_group_manifest.json")
    assert group["split_assignment"] is None
    assert group["arrays_materialized"] is False
    assert group["target_centering"] is False
    assert group["target_scale_fit"] is False
    assert group["fitted_offset"] is False


def test_verify_offline_read_only_without_laz_decode_or_raster_recomputation(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Forbidden verify network, decode, extraction or mutation")

    for name in ("get", "post"):
        monkeypatch.setattr(r12.requests, name, forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r12.laspy, "open", forbidden)
    monkeypatch.setattr(r12.laspy, "read", forbidden)
    monkeypatch.setattr(r12, "rasterize", forbidden)
    monkeypatch.setattr(r12, "acquire_all", forbidden)
    monkeypatch.setattr(r12, "ZipFile", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    before = {p: r12.receipt(p) for p in r12.OUT.iterdir()}
    result = r12.verify()
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["READ_ONLY"] is True
    assert result["LAZ_DECODES"] == result["RASTER_RECOMPUTATIONS"] == result["WEB_REQUESTS"] == 0
    assert before == {p: r12.receipt(p) for p in r12.OUT.iterdir()}


@pytest.mark.parametrize(
    "name",
    [
        "m3_g01_geosampa_laz_probe.json",
        "m3_g01_t10_rasterization_contract.json",
        "m3_g01_t10_native_manifest.json",
        "decision.json",
        "result_manifest.json",
    ],
)
def test_verify_rejects_sealed_artifact_tampering(tmp_path, name):
    dest = tmp_path / "copied-seal"
    shutil.copytree(r12.OUT, dest)
    (dest / name).write_bytes((dest / name).read_bytes() + b" ")
    with pytest.raises(
        ValueError, match="ARTIFACT_DRIFT|DECISION_BYTES_DRIFT|RESULT_MANIFEST_DRIFT"
    ):
        r12.verify(dest)


def test_final_group_arrays_not_claimed_after_target_rejection():
    package = r12.DATA / "group" / r12.GROUP_ID
    for name in (
        "m3_g01_input_7ch.npz",
        "m3_g01_target_t10_egm2008.npz",
        "m3_g01_target_validity.npz",
        "m3_g01_rtarget.npz",
    ):
        assert not (package / name).exists()
    assert r12.read(package / "m3_g01_group_manifest.json")["GROUP_ELIGIBLE"] is False
