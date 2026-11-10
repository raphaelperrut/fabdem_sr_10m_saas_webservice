"""R7 geometry, acquisition accounting and isolation controls."""

import importlib
import sys
from pathlib import Path

import pytest
from shapely.geometry import box, mapping
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
r7 = importlib.import_module("design_sr_m3_fabdem_base_expansion")


def test_r7_authenticates_exact_parent_and_sealed_r6():
    assert r7.HEAD == "ab5fcfa011fdf700f57b4916f6ac67557f78db52"
    inputs = r7.authenticate()
    assert inputs["r6_sha"] == r7.r6.RESULT_SHA
    assert len(inputs["tile_manifest"]["tiles"]) == 12
    for tile in inputs["tile_manifest"]["tiles"]:
        assert inputs["receipts"][Path(tile["destination"])] == tile["file"]
    assert r7.BLOCK_KM2 == 40.96
    assert inputs["r6_sample"]["fabdem"]["strict_valid_fraction"] == 1
    assert inputs["r6_sample"]["largest_valid_component_m2"] / 1e6 < r7.BLOCK_KM2


def test_release_mismatch_rejected_before_archive_mapping():
    row = {
        "geometry": mapping(box(-50, -28, -49, -27)),
        "properties": {
            "tile_name": "S028W050",
            "file_name": "S028W050_FABDEM_V1-1.tif",
            "zipfile_name": "S30W050-S20W040_FABDEM_V1-2.zip",
        },
    }
    with pytest.raises(ValueError, match="WRONG_FABDEM_RELEASE"):
        r7.indexed_tiles({"features": [row]}, "")


def test_domain_and_positive_area_tile_intersection():
    parent = box(-50, -28, -49, -27)
    assert r7.domain_status(box(-49.5, -27.5, -49.1, -27.1), parent) == (
        "INSIDE_CURRENT_FABDEM_DOMAIN"
    )
    assert r7.domain_status(box(-49.5, -27.5, -48.5, -27.1), parent) == (
        "PARTIALLY_OUTSIDE_CURRENT_FABDEM_DOMAIN"
    )
    adjacent = box(-49, -28, -48, -27)
    assert r7.domain_status(adjacent, parent) == "OUTSIDE_CURRENT_FABDEM_DOMAIN"
    assert r7.domain_status(None, parent) == "UNKNOWN_FOOTPRINT"
    assert r7.intersect_tiles(
        parent,
        {
            "parent": {"geometry": parent},
            "touch_only": {"geometry": adjacent},
        },
    ) == ["parent"]


def test_block_capacity_requires_shape_and_clearance():
    assert r7.blocks(box(0, 0, 6400, 6400)) == [(0, 0)]
    assert r7.blocks(box(0, 0, 6400, 6400), buffer_m=2240) == []
    narrow = box(0, 0, 3200, 30_000)
    fragmented = unary_union([narrow, box(6400, 0, 9600, 30_000)])
    assert fragmented.area > 40_960_000
    assert r7.blocks(fragmented) == []


def test_hard_failed_terrain_never_drives_expansion():
    family = {
        "footprint": box(-49.0, -28.0, -48.5, -27.5),
        "crs": "EPSG:31982",
        "meters": 0.5,
        "terrain": "DSM_NOT_DTM",
        "documentarily_resolvable": True,
        "delivery": "AUTHENTICATED",
        "vertical": "EGM2008",
        "license": "PUBLIC_DOMAIN",
    }
    result = r7.assess_family(family, box(-51, -29, -50, -28), {})
    assert result["fabdem_domain_blocker"]
    assert not result["promising_for_base_expansion"]
    family["terrain"] = "BARE_EARTH_DTM"
    assert r7.assess_family(family, box(-51, -29, -50, -28), {})["promising_for_base_expansion"]
    covered = r7.assess_family(family, family["footprint"], {})
    assert not covered["fabdem_domain_blocker"]


def test_zip_cost_charges_full_container_once_and_reuses_authenticated_archive():
    tiles = {
        "a": {"archive": "existing.zip"},
        "b": {"archive": "existing.zip"},
        "c": {"archive": "new.zip"},
        "d": {"archive": "new.zip"},
    }
    sizes = {"existing.zip": 1234, "new.zip": 5678}
    result = r7.costs(tiles, tiles, sizes, {"a"}, {"existing.zip"})
    assert result["new_tile_ids"] == ["b", "c", "d"]
    assert result["new_archive_ids"] == ["new.zip"]
    assert result["published_zip_bytes"] == 5678
    assert r7.costs(["b"], tiles, sizes, {"a"}, {"existing.zip"})["published_zip_bytes"] == 0


def test_lexicographic_selection_prioritizes_families_then_full_cost():
    candidate = {
        "design_eligible": True,
        "potential_source_families": 1,
        "potential_independent_groups": 1,
        "r0_role_capacity_possible": False,
        "new_archive_count": 1,
        "published_zip_bytes": 100,
        "new_tile_count": 1,
    }
    expensive = {**candidate, "id": "E2"}
    local = {**candidate, "id": "E4", "new_archive_count": 0, "published_zip_bytes": 0}
    portfolio = {**expensive, "id": "E5", "potential_source_families": 2, "design_eligible": False}
    assert r7.select_scenario([expensive, local, portfolio])["id"] == "E4"
    portfolio["design_eligible"] = True
    assert r7.select_scenario([expensive, local, portfolio])["id"] == "E5"


def test_catalog_paginates_and_keeps_pixel_validity_unmeasured(monkeypatch):
    metric = box(292160, 7677760, 303040, 7688640)
    domain = r7.r5.project(metric, "EPSG:31984", "EPSG:4326")
    calls = []

    def fake_page(url, *, payload, limit):
        assert url == r7.STAC
        calls.append(payload)
        if "next" not in payload:
            return {
                "features": [],
                "links": [
                    {
                        "rel": "next",
                        "href": r7.STAC,
                        "method": "POST",
                        "body": {"next": "token"},
                    }
                ],
            }, {"sha256": "first"}
        return {
            "features": [
                {
                    "id": "scene",
                    "geometry": mapping(domain.buffer(0.1)),
                    "assets": dict.fromkeys(("blue", "green", "red", "nir"), {}),
                    "properties": {"eo:cloud_cover": 1, "datetime": "2026-08-01T00:00:00Z"},
                }
            ],
            "links": [],
        }, {"sha256": "second"}

    monkeypatch.setattr(r7, "source_json", fake_page)
    report = r7.sentinel_catalog(
        {
            "window_wgs84": mapping(domain),
            "window_bounds_m": list(metric.bounds),
            "window_crs": "EPSG:31984",
            "potential_blocks": 1,
        }
    )
    assert len(calls) == 2
    assert report["status"] == "CATALOG_FEASIBLE"
    assert report["blocks_with_full_core_item"] == 1
    assert report["pixel_joint_validity"] is None


@pytest.mark.parametrize("name", ["PEC", "referencias", "S02-I15-closed", "M3_CONFIRM"])
def test_isolation_paths_reject_access(name):
    with pytest.raises(ValueError, match="LOCKED_"):
        r7.r3.safe_path(r7.r6.DATA / name / "target.tif")


def test_sealed_design_does_not_authorize_acquisition_or_model_work():
    if not r7.OUT.is_dir():
        pytest.skip("Requires local R7 seal")
    decision = r7.r3.read(r7.OUT / "decision.json")
    contract = r7.r3.read(r7.OUT / r7.CONTRACT)
    assert decision["ACQUISITION_AUTHORIZED"] is False
    assert decision["PRODUCTION_CHANGE"] is False
    assert decision["PEC_REFERENCE_VALUES_BLINDED"] is True
    assert decision["I15_CLOSED"] is True
    assert all(
        decision[key] == 0
        for key in (
            "NEW_FABDEM_DOWNLOADS",
            "NEW_FABDEM_EXTRACTIONS",
            "REAL_MODEL_FORWARDS",
            "REAL_MODEL_TRAINING_STEPS",
            "SCIENTIFIC_OPTIMIZER_STEPS",
            "M3_CONFIRM_SCIENTIFIC_READS",
            "PEC_REFERENCE_ELEVATION_READS",
            "I15_TARGET_READS",
        )
    )
    assert contract["expanded_base_identity_scheme"]["additive_only"] is True
    assert not set(contract["parent_tile_ids"]) & set(contract["selected_new_tile_ids"])


def test_verify_is_offline_and_preserves_receipts(monkeypatch):
    import rasterio

    if not r7.OUT.is_dir():
        pytest.skip("Requires local R7 seal")
    original_open = Path.open

    def readonly(path, mode="r", *args, **kwargs):
        assert mode in {"r", "rb"}
        r7.r3.safe_path(path)
        return original_open(path, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("R7 verifier tried to access network, open raster/ZIP or write outputs")

    monkeypatch.setattr(r7, "urlopen", forbidden)
    monkeypatch.setattr(r7, "ZipFile", forbidden)
    monkeypatch.setattr(rasterio, "open", forbidden)
    monkeypatch.setattr(r7, "seal_run", forbidden)
    monkeypatch.setattr(Path, "open", readonly)
    inputs = r7.authenticate()
    receipt = r7.verify_run(r7.OUT, inputs["receipts"])
    assert receipt["VERIFY_STATUS"] == "PASS"
    assert receipt["READ_ONLY"]
    assert receipt["sealed_artifact_count"] == 6
    assert receipt["hash_preserved"]
    assert receipt["size_preserved"]
    assert receipt["mtime_preserved"]
