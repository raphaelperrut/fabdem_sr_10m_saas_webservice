"""M3-R3 provenance gates and isolation tests."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest
from shapely.geometry import box, mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
audit = importlib.import_module("resolve_sr_m3_external_base_source")


@pytest.fixture
def fabdem_facts():
    return dict.fromkeys(
        (
            "release",
            "tile_ids",
            "tile_bytes",
            "semantics",
            "horizontal",
            "vertical",
            "units",
            "nodata",
            "homogeneous",
            "coverage",
            "reproducible",
        ),
        True,
    ) | {"license": "COMPATIBLE_NONCOMMERCIAL"}


def test_research_success_does_not_resolve_operational_fathom(fabdem_facts):
    decision = audit.decide(audit.provider_resolution(), audit.qualify_base(fabdem_facts))
    assert decision["M3_R3_STATUS"] == "PASS_AUTHENTICATED_RESEARCH_BASE"
    assert decision["TRACK_A_STATUS"] == "CURRENT_FATHOM_PENDING_PROVIDER"
    assert decision["TRACK_B_STATUS"] == "QUALIFIED"
    assert decision["FATHOM_VERTICAL_REFERENCE_STATUS"] == "UNRESOLVED"
    assert decision["AUTHENTICATED_REPLACEMENT_AVAILABLE"]
    assert decision["BASE_TERRAIN_MIGRATION_REQUIRED"]
    assert not decision["DEPLOYMENT_INPUT_MATCH"]
    assert not decision["CURRENT_FATHOM_USABLE_FOR_M3"]


@pytest.fixture
def supplier_evidence():
    product = {
        "family": "FathomDEM",
        "version": "v1.0",
        "authoritative": True,
        "horizontal_crs": "EPSG:4326",
        "vertical_reference": "EGM2008",
        "vertical_crs": "EPSG:3855",
        "stored_unit": "cm",
        "physical_unit": "m",
        "nodata_semantics": "Publisher mask",
    }
    manifest = {
        "family": product["family"],
        "version": product["version"],
        "authority_verified": True,
        "delivery_id": "vendor:order-42",
        "tile_ids": ["provider:tile-7"],
        "source_horizontal_crs": "EPSG:4326",
        "local_horizontal_crs": "EPSG:3857",
        "local_vertical_reference": "EGM2008",
        "local_vertical_crs": "EPSG:3855",
        "local_stored_unit": "cm",
        "local_physical_unit": "m",
        "local_nodata_semantics": "Custodian documented mask",
    }
    return product, manifest


def test_product_records_and_unbound_delivery_cannot_pass_p3(supplier_evidence):
    product, manifest = supplier_evidence
    assert audit.provider_resolution(product)["grade"] == "P1_PRODUCT_COMPATIBLE"
    assert audit.provider_resolution(product, manifest)["grade"] == "P2_LOCAL_LINEAGE_PARTIAL"
    resolved = audit.provider_resolution(product, {**manifest, "local_sha256": audit.r1.FATHOM_SHA})
    assert resolved["resolved"]
    assert resolved["grade"] == "P3_SUPPLIER_AUTHENTICATED"


def test_real_index_matches_frozen_twelve():
    if not (audit.OUT / audit.RECEIPT).exists():
        pytest.skip("Official R3 metadata and receipt are external diagnostic inputs")
    scope, _, rows = audit.frozen_scope()
    assert scope == audit.read(audit.OUT / audit.RECEIPT)
    assert len(rows) == 12
    assert scope["FABDEM_V12_INTERSECTING_TILE_IDS"] == sorted(row[0] for row in rows)


def test_wrong_count_stops_before_download(monkeypatch):
    synthetic = {
        "features": [
            {
                "geometry": mapping(box(-50, -27, -49, -26)),
                "properties": {
                    "tile_name": "S027W050",
                    "file_name": "S027W050_FABDEM_V1-2.tif",
                    "zipfile_name": "S30W050-S20W040_FABDEM_V1-2.zip",
                },
            }
        ],
    }

    def wrong_scope():
        return audit.intersect_tiles(synthetic, box(-51, -28, -48, -25))

    def forbidden(*args, **kwargs):
        pytest.fail("Tile download attempted before count passed")

    monkeypatch.setattr(audit, "read", lambda _: {})
    monkeypatch.setattr(audit, "check_scope", lambda _: None)
    monkeypatch.setattr(audit, "frozen_scope", wrong_scope)
    monkeypatch.setattr(audit, "fetch_archive", forbidden)
    monkeypatch.setattr(audit, "urlopen", forbidden)
    with pytest.raises(ValueError, match="TILE_COUNT_MISMATCH"):
        audit.download()


@pytest.fixture
def tile():
    return {
        "tile_id": "S027W050",
        "filename": "S27W050_FABDEM_V1-2.tif",
        "archive": "S30W050-S20W040_FABDEM_V1-2.zip",
        "file": {"sha256": "b" * 64, "bytes": 1},
        "raster": {
            "driver": "GTiff",
            "dtype": "float32",
            "crs": "EPSG:4326",
            "band_count": 1,
            "width": 3600,
            "height": 3600,
            "nodata": -9999.0,
            "scale": 1.0,
            "offset": 0.0,
            "band_unit": None,
            "area_or_point": "Point",
            "compression": "DEFLATE",
            "resolution_degrees": [1 / 3600] * 2,
            "transform": [1 / 3600, 0, -50, 0, -1 / 3600, -26],
            "gdal_metadata_domains": {
                "dataset": {"IMAGE_STRUCTURE": {"PREDICTOR": "2"}, "": {"TITLE": "FABDEM v1-2"}},
                "band_1": {},
            },
        },
    }


def test_tile_byte_and_raster_gates(tile):
    assert audit.valid_tile(tile, tile)
    for invalid in (
        {**tile, "file": {"bytes": 1}},
        {**tile, "file": {"sha256": "b" * 64, "bytes": 0}},
        {**tile, "tile_id": "S027W049"},
        {**tile, "raster": {**tile["raster"], "driver": "VRT"}},
    ):
        assert not audit.valid_tile(invalid, tile)


def test_mixed_generation_blocks_qualification(tile, fabdem_facts):
    assert audit.homogeneous([tile])
    changed = {
        **tile,
        "raster": {
            **tile["raster"],
            "gdal_metadata_domains": {
                "dataset": {"IMAGE_STRUCTURE": {"PREDICTOR": "2"}, "": {"FABDEM_VERSION": "V1-0"}},
                "band_1": {},
            },
        },
    }
    assert not audit.homogeneous([tile, changed])
    assert not audit.qualify_base({**fabdem_facts, "homogeneous": False})["eligible"]


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("vertical", False, "UNRESOLVED_VERTICAL_REFERENCE"),
        ("units", False, "UNRESOLVED_VERTICAL_UNITS"),
        ("nodata", False, "UNRESOLVED_NODATA"),
        ("license", "UNKNOWN", "UNKNOWN_OR_INCOMPATIBLE_RESEARCH_LICENSE"),
        ("license", "INCOMPATIBLE", "UNKNOWN_OR_INCOMPATIBLE_RESEARCH_LICENSE"),
    ],
)
def test_scientific_evidence_gates(fabdem_facts, key, value, reason):
    failed = audit.qualify_base({**fabdem_facts, key: value})
    assert not failed["eligible"]
    assert failed["grade"] == "B3_TILE_BYTES_AUTHENTICATED"
    assert reason in failed["blockers"]
    assert audit.qualify_base(fabdem_facts)["eligible"]


@pytest.mark.parametrize(
    "relative",
    [
        "referencias/amapa/pec.tif",
        "S02-I15/run01/targets.tif",
        "M3_CONFIRM/target.tif",
        "S02-I16A/run01/confirm/target.tif",
    ],
)
def test_blind_inputs_rejected(relative):
    with pytest.raises(ValueError, match="LOCKED"):
        audit.safe_path(audit.r2.DATA / relative)


@pytest.mark.parametrize(
    "relative",
    [
        "models/deepdem_model.ckpt",
        "frontend/src/config.js",
        "app/main.py",
        "app/services/tile.py",
        "app/services/merge.py",
    ],
)
def test_production_paths_are_not_writable_destinations(relative):
    path = audit.r0.ROOT / relative
    with pytest.raises(ValueError, match="OUTSIDE_R3_TERRAIN_DIRECTORY"):
        audit.terrain_path(path, path.name)


def test_operational_terrain_is_not_a_writable_destination():
    path = audit.r1.FATHOM
    with pytest.raises(ValueError, match="OUTSIDE_R3_TERRAIN_DIRECTORY"):
        audit.terrain_path(path, path.name)


def test_footprint_reads_no_operational_height(monkeypatch):
    import rasterio

    if not (audit.OUT / audit.RECEIPT).exists():
        pytest.skip("Official R3 metadata is an external diagnostic input")
    open_raster = rasterio.open

    class MetadataOnly:
        def __init__(self, src):
            self.src = src

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.src.close()

        def __getattr__(self, name):
            if name in {"read", "read_masks", "sample"}:
                pytest.fail(f"Forbidden operational raster values: {name}")
            return getattr(self.src, name)

    def guarded_open(path, *args, **kwargs):
        assert path == audit.r1.FATHOM
        return MetadataOnly(open_raster(path, *args, **kwargs))

    monkeypatch.setattr(rasterio, "open", guarded_open)
    assert len(audit.frozen_scope()[2]) == 12
    assert audit.LOCKS["HEIGHT_COMPARISONS"] == 0


def test_verify_only_reads_seals(monkeypatch):
    import rasterio

    if not (audit.OUT / "verification_receipt.json").exists():
        pytest.skip("Requires the sealed R3 diagnostic run")

    def forbidden(*args, **kwargs):
        pytest.fail("Verify attempted collection, web access or a raster read")

    for name in ("download", "extract_tiles", "frozen_scope", "audit_tiles", "urlopen", "collect"):
        monkeypatch.setattr(audit, name, forbidden)
    monkeypatch.setattr(rasterio, "open", forbidden)
    evidence = audit.verify()
    assert evidence["READ_ONLY"]
    assert evidence["hash_size_mtime_receipts_match"]
    assert evidence["NEW_COVERAGE_COMPUTATIONS"] == 0
    assert (
        evidence["PEC_READS"] == evidence["I15_TARGET_READS"] == evidence["M3_CONFIRM_READS"] == 0
    )
