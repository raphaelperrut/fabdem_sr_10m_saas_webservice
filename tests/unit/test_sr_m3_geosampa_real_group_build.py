"""R11 actual acquisition, freeze integrity, and fail-closed offline verification."""

import importlib
import json
import shutil
import socket
import sys
from pathlib import Path

import pytest
from shapely.geometry import box, shape

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r11 = importlib.import_module("build_sr_m3_geosampa_real_group")


def test_authenticated_head_r10_r0_r4():
    inputs, sha, requirements = r11.authenticate()
    assert sha == "7b1fefff6ef6284537b34e21ab69b55f03ff98f34d526ff5d43fbf8fe4e4e943"
    assert len(inputs) >= 110
    assert "float64" in requirements["grid"]["T10"]
    assert requirements["input"]["sentinel"]["interval_utc"].startswith("2026-08-01")


def test_authenticated_certificate_is_not_contradicted_by_public_delivery():
    evidence = r11.product_evidence()
    assert evidence["resolution_m"] == 0.5
    assert evidence["radiometric_bits"] == 32
    assert evidence["reduction_model"] == "MAPGEO2015"
    assert evidence["vertical_reference"] == "Imbituba"
    assert (
        evidence["source"]["sha256"]
        == "f8ad51889e2142391aea7755d1e1b6757868240ee63ec93597ff09a6071006a9"
    )


def test_real_640_grid_and_complete_articulation():
    features, geometries, footprint = r11.load_index(
        r11.DATA / "receipts/articulation_2020.geojson"
    )
    contract = r11.read(r11.OUT / "m3_g01_geosampa_block_contract.json")
    block = box(contract["xmin"], contract["ymin"], contract["xmax"], contract["ymax"])
    assert len(features) == 5401
    assert contract["shape"] == [640, 640]
    assert contract["affine"] == [10, 0, contract["xmin"], 0, -10, contract["ymax"]]
    assert footprint.covers(block)
    assert block.area == 40960000
    assert contract["target_elevation_reads_before_freeze"] == 0
    actual_ids = sorted(
        f["properties"]["cd_quadricula"]
        for f, g in zip(features, geometries, strict=True)
        if g.intersection(block).area > 0
    )
    assert actual_ids == contract["target_articulation_ids"]
    assert len(actual_ids) == 170
    assert contract["required_fabdem_tile_ids"] == ["S024W047"]


def test_selection_branch_bound_matches_exhaustive_lattice():
    footprint = box(326000, 7390000, 332500, 7396500)
    block, codes, _, clearance, _ = r11.select_block(
        footprint, [footprint], [{"properties": {"cd_quadricula": "test"}}]
    )
    candidates = [
        box(x, y, x + 6400, y + 6400)
        for x in range(326000, 326101, 10)
        for y in range(7390000, 7390101, 10)
    ]
    expected = min(
        candidates, key=lambda b: (-b.distance(footprint.boundary), b.bounds[0], b.bounds[1])
    )
    assert block.equals(expected)
    assert clearance == 50
    assert codes == ["test"]


def test_real_sentinel_metadata_selection_and_pagination():
    pages = sorted((r11.DATA / "receipts").glob("sentinel_catalog_page[0-9][0-9].json"))
    assert len(pages) == 2
    assert not any(link["rel"] == "next" for link in r11.read(pages[-1])["links"])
    contract = r11.read(r11.OUT / "m3_g01_geosampa_block_contract.json")
    block = shape(contract["sentinel_geometry"])
    eligible = [
        item
        for p in pages
        for item in r11.read(p)["features"]
        if item["properties"]["eo:cloud_cover"] <= 30 and shape(item["geometry"]).covers(block)
    ]
    chosen = min(
        eligible,
        key=lambda i: (i["properties"]["eo:cloud_cover"], i["properties"]["datetime"], i["id"]),
    )
    assert chosen["id"] == contract["sentinel_item_id"]


def test_actual_download_is_laz_and_all_source_bytes_are_authenticated():
    source = r11.read(r11.OUT / "m3_g01_geosampa_source_manifest.json")
    archive = source["archives"][0]
    actual = r11.receipt(Path(archive["path"]))
    assert all(archive[key] == value for key, value in actual.items())
    members = r11.inspect_source_package(Path(archive["path"]))
    assert members == archive["members"]
    assert members[0]["member_path"] == "MDT_3311-433_1000.laz"
    assert members[0]["crs"] == "EPSG:31983"
    assert len(members[0]["bounds"]) == 4
    assert members[0]["bytes"] > 0
    assert len(members[0]["sha256"]) == 64
    assert members[0]["parent_archive_sha256"] == actual["sha256"]
    assert members[0]["elevation_samples_decoded"] == 0
    assert source["GeoTIFF_count"] == 0


def test_block_freeze_precedes_source_acquisition():
    source = r11.read(r11.DATA / "receipts/first_mdt_source.receipt.json")
    assert (r11.DATA / "receipts/m3_g01_geosampa_block_contract.json").stat().st_mtime_ns < source[
        "mtime_ns"
    ]


def test_verify_is_offline_and_read_only(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network or write forbidden in verify")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r11.requests, "get", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "mkdir", forbidden)
    before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in r11.OUT.iterdir()}
    result = r11.verify()
    assert result["VERIFY_STATUS"] == "PASS"
    assert result["READ_ONLY"] is True
    assert result["GROUP_ARRAYS_VERIFIED"] is False
    assert before == {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in r11.OUT.iterdir()}


@pytest.mark.parametrize(
    "name",
    [
        "m3_g01_geosampa_block_contract.json",
        "m3_g01_geosampa_source_manifest.json",
        "m3_g01_group_manifest.json",
        "decision.json",
    ],
)
def test_verify_rejects_tampering(tmp_path, name):
    copy = tmp_path / "sealed"
    shutil.copytree(r11.OUT, copy)
    (copy / name).write_bytes((copy / name).read_bytes() + b" ")
    with pytest.raises(ValueError, match="ARTIFACT_DRIFT|DECISION_BYTES_DRIFT"):
        r11.verify(copy)


def test_earliest_blocker_keeps_eligibility_zero_and_downstream_unexecuted():
    decision = r11.read(r11.OUT / "decision.json")
    assert decision["M3_R11_STATUS"] == "BLOCKED_GEOSAMPA_PUBLIC_DOWNLOAD"
    assert decision["GROUP_ELIGIBLE"] is False
    assert decision["M3_ELIGIBLE_TARGET_GROUP_COUNT"] == 0
    for key in (
        "EMAILS_SENT",
        "MESSAGES_SENT",
        "PROVIDER_CONTACT_ACTIONS",
        "REAL_MODEL_FORWARDS",
        "M3_TRAINING_STEPS",
        "OPTIMIZER_STEPS",
        "PEC_REFERENCE_ELEVATION_READS",
        "I15_TARGET_READS",
        "M3_CONFIRM_SCIENTIFIC_READS",
        "TARGET_ELEVATION_READS",
        "FABDEM_DOWNLOADS",
        "SENTINEL_PIXEL_DOWNLOADS",
    ):
        assert decision[key] == 0
    assert decision["PRODUCTION_CHANGE"] is False
    group = r11.read(r11.OUT / "m3_g01_group_manifest.json")
    assert group["arrays_materialized"] is False
    assert group["split_assignment"] is None
    assert group["channel_order"] == r11.CHANNELS
    for key in ("target_centering", "target_scaling", "fitted_vertical_offset"):
        assert group[key] is False


@pytest.mark.parametrize(
    "name", ["m3_g01_input_7ch.npz", "m3_g01_target_t10_egm2008.npz", "m3_g01_rtarget.npz"]
)
def test_real_array_identities_are_not_claimed_without_real_arrays(name):
    group = r11.read(r11.OUT / "m3_g01_group_manifest.json")
    assert group["arrays_materialized"] is False
    assert not (r11.DATA / "group" / name).exists()


def test_result_hash_binds_decision_without_self_reference():
    manifest = r11.read(r11.OUT / "result_manifest.json")
    decision = r11.read(r11.OUT / "decision.json")
    assert r11.RESULT_KEY not in manifest["decision"]
    assert decision == {
        **manifest["decision"],
        r11.RESULT_KEY: r11.receipt(r11.OUT / "result_manifest.json")["sha256"],
    }
    assert json.loads(r11.encode(manifest)) == manifest
