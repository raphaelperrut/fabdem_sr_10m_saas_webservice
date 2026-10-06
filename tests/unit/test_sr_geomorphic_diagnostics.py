"""Offline numerical regression for S01-I03c; synthetic rasters and vector only."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin
from rasterio.windows import Window

from dtm_sr.infrastructure.raster.sr_geomorphic_diagnostics import diagnose_geomorphology
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import (
    ClassSummary,
    ProcessingGrid,
    Summary,
    directional_pairs,
    periodicity,
    seam_classes,
)
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import (
    SourceTerrain,
    classify_terrain,
    local_moments,
    physical_basis,
    source_zero_classes,
    terrain_attributes,
)


def raster(path: Path, values: Any, **options: Any) -> Path:
    values = np.asarray(values, dtype="float64")
    profile = {
        "driver": "GTiff",
        "count": 1,
        "dtype": "float64",
        "width": values.shape[1],
        "height": values.shape[0],
        "crs": "EPSG:32722",
        "transform": from_origin(500000, 7000000, 10, 10),
        **options,
    }
    with rasterio.open(path, "w", **profile) as dataset:
        dataset.write(values, 1)
    return path


def pair(tmp_path: Path, values: Any) -> tuple[Path, Path]:
    return raster(tmp_path / "sr.tif", values), raster(tmp_path / "base.tif", np.zeros_like(values))


def run(tmp_path: Path, values: Any, **options: Any) -> dict[str, Any]:
    sr, base = pair(tmp_path, values)
    return diagnose_geomorphology(
        sr, base, tmp_path / "out", block_size=3, sample_size=50, **options
    )


def test_borders_extreme_elimination_and_last_rows(tmp_path: Path) -> None:
    values = np.ones((9, 11))
    values[-1, :] = -1000
    values[-2, :] = -100
    report = run(tmp_path, values)
    for border in (0, 1, 2):
        expected = values[border : 9 - border, border : 11 - border]
        actual = report["border_sensitivity"][str(border)]
        assert actual["count"] == expected.size
        assert actual["rmse_surface_difference"] == pytest.approx(np.sqrt(np.mean(expected**2)))
    assert report["border_sensitivity"]["2"]["min"] == 1
    assert report["border_sensitivity"]["2"]["count_delta_lt_minus_50"] == 0
    assert report["border_sensitivity"]["32"]["count"] == 0
    assert report["border_sensitivity"]["32"]["rmse_surface_difference"] is None
    assert report["last_rows_only_sensitivity"]["1"]["count"] == 88
    assert report["last_rows_only_sensitivity"]["2"]["rmse_surface_difference"] == 1


def test_exact_zero_near_zero_and_nodata(tmp_path: Path) -> None:
    values = [[0.0, 0.001, 0.01, 0.05, 0.1, 0.10001, np.nan, np.inf, -0.001]]
    report = run(tmp_path, values)
    counts = report["delta_zero_analysis"]["global"]
    assert [r["count"] for r in counts] == [1, 3, 4, 5, 6]
    assert report["border_sensitivity"]["0"]["count"] == 7
    json.dumps(report, allow_nan=False)
    blocks = json.loads((tmp_path / "out/geomorphic_blocks.geojson").read_text())
    assert blocks["features"][0]["properties"]["pct_delta_exact_zero"] == pytest.approx(100 / 3)
    assert blocks["features"][0]["properties"]["pct_abs_delta_le_001"] == 100
    assert report["delta_zero_analysis"]["block_uniformity"]["all_exact_zero"] == 0
    assert report["periodicity_analysis"]["status"] == "not_executed"


def test_slope_classes_combined_valley_and_zero() -> None:
    slope = np.array([[0.0, 1.999, 2, 4.999, 5, 15, 30, np.nan]])
    attributes = {
        "slope": slope,
        "tpi_local": np.full_like(slope, -1),
        "tpi_intermediate": np.array([[-1, -1, -1, 0, 0, 1, 1, np.nan]]),
        "curvature": np.ones_like(slope),
        "roughness": np.zeros_like(slope),
        "elevation": np.array([[0, 0.001, -0.1, 0.101, 5, 8, 10, np.nan]]),
    }
    classes = classify_terrain(attributes, (-0.1, 0.1), (1, 2), 0.1)
    np.testing.assert_array_equal(classes["slope"], [[0, 0, 1, 1, 2, 3, 4, np.nan]])
    np.testing.assert_array_equal(classes["combined"], [[0, 0, 0, 2, 2, 3, 3, np.nan]])
    np.testing.assert_array_equal(classes["source_zero"], [[0, 1, 1, 2, 2, 2, 2, np.nan]])
    assert classes["valley_like"][0, 0] == 1
    assert classes["valley_like"][0, 5] == 0


def test_physical_planar_slope_and_curvature() -> None:
    row, col = np.mgrid[:41, :41]
    z = 100 + 0.1 * col * 10 + 0.2 * (-row * 10)
    attributes = terrain_attributes(z, np.diag([10.0, -10.0]), (20.0, 50.0))
    assert attributes["slope"][20, 20] == pytest.approx(
        math.degrees(math.atan(math.hypot(0.1, 0.2)))
    )
    assert attributes["curvature"][20, 20] == pytest.approx(0, abs=1e-12)
    assert attributes["tpi_local"][20, 20] == pytest.approx(0, abs=1e-10)


@pytest.mark.parametrize("sign", [-1, 1])
def test_bowl_and_hill_position_curvature(sign: int) -> None:
    row, col = np.mgrid[-20:21, -20:21]
    z = sign * 0.01 * ((col * 10.0) ** 2 + (row * 10.0) ** 2)
    attributes = terrain_attributes(z, np.diag([10.0, -10.0]), (30.0, 60.0))
    assert attributes["curvature"][20, 20] == pytest.approx(sign * 0.04)
    assert np.sign(attributes["tpi_intermediate"][20, 20]) == -sign
    classes = classify_terrain(attributes, (-0.001, 0.001), (1, 10), 0.1)
    assert classes["curvature"][20, 20] == (2 if sign == 1 else 0)
    assert classes["position_intermediate"][20, 20] == (0 if sign == 1 else 2)


def test_roughness_and_invalid_support() -> None:
    flat = np.full((15, 15), 100.0)
    mean, std = local_moments(flat, 2, 2)
    assert mean[7, 7] == 100
    assert std[7, 7] == 0
    flat[7, 7] = 110
    _, std = local_moments(flat, 2, 2)
    assert std[7, 7] == pytest.approx(np.std([110] + [100] * 24))
    flat[4:10, 4:10] = np.nan
    assert math.isnan(local_moments(flat, 2, 2)[0][7, 7])


def test_horizontal_units_degrees_and_web_mercator() -> None:
    geographic = physical_basis("EPSG:4326", from_origin(0, 60, 0.001, 0.001), 0, 0)
    assert 55 < np.linalg.norm(geographic[:, 0]) < 57
    assert 110 < np.linalg.norm(geographic[:, 1]) < 112
    _, y = Transformer.from_crs(4326, 3857, always_xy=True).transform(0, 60)
    mercator = physical_basis("EPSG:3857", from_origin(0, y, 30, 30), 0, 0)
    assert 14.9 < np.linalg.norm(mercator[:, 0]) < 15.1
    assert 14.9 < np.linalg.norm(mercator[:, 1]) < 15.1


def test_source_scale_nearest_transfer_and_source_zero(tmp_path: Path) -> None:
    row, col = np.mgrid[:81, :81]
    raw = (100 + col * 2 + row) * 100.0
    source_path = raster(
        tmp_path / "source.tif", raw, transform=from_origin(499000, 7001000, 30, 30)
    )
    target_path = raster(tmp_path / "target.tif", np.zeros((6, 6)))
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        terrain = SourceTerrain(source, target, 0.01, (60, 180))
        attrs = terrain.read(Window(0, 0, 6, 6))
        # First center (500005,6999995) lies in original cell row=33,col=33.
        assert attrs["elevation"][0, 0] == 199
        assert attrs["elevation"][0, 1] == 199
        original = SourceTerrain(source, target, 1.0, (60, 180)).read(Window(0, 0, 6, 6))
        assert original["elevation"][0, 0] == 19900
        assert original["slope"][0, 0] > attrs["slope"][0, 0]
        assert terrain.report()["horizontal_unit"] == "meter"
    np.testing.assert_array_equal(
        source_zero_classes(np.array([0.0, -0.1, 0.10001, np.nan]), 0.1), [0, 1, 2, np.nan]
    )


def test_transfer_across_crs_and_source_nodata(tmp_path: Path) -> None:
    source_path = raster(
        tmp_path / "source.tif",
        np.full((101, 101), 123.0),
        crs="EPSG:4326",
        transform=from_origin(-0.05, 0.05, 0.001, 0.001),
    )
    target_path = raster(
        tmp_path / "target.tif",
        np.zeros((5, 5)),
        crs="EPSG:3857",
        transform=from_origin(-100, 100, 40, 40),
    )
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        attrs = SourceTerrain(source, target, 1.0, (90, 300)).read(Window(0, 0, 5, 5))
        np.testing.assert_allclose(attrs["elevation"], 123)
        np.testing.assert_allclose(attrs["slope"], 0, atol=1e-10)
    raster(
        source_path,
        np.full((101, 101), -9999.0),
        crs="EPSG:4326",
        transform=from_origin(-0.05, 0.05, 0.001, 0.001),
        nodata=-9999,
    )
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        assert np.isnan(
            SourceTerrain(source, target, 1.0, (90, 300)).read(Window(0, 0, 5, 5))["elevation"]
        ).all()


def test_class_summary_empty_and_exact_moments() -> None:
    summary = ClassSummary(("a", "b", "empty"), 1, 42)
    summary.update(np.array([1.0, -3.0, 4]), np.array([0.0, 0.0, 1]), np.ones(3, dtype=bool))
    groups = summary.report()["classes"]
    assert groups[0]["mean_delta"] == -1
    assert groups[0]["mean_abs_delta"] == 2
    assert groups[0]["rmse_surface_difference"] == pytest.approx(math.sqrt(5))
    assert groups[0]["distribution"]["estimated"] is True
    assert groups[2]["count"] == 0
    assert groups[2]["P05"] is None


def test_directional_halo_counts_and_invariance(tmp_path: Path) -> None:
    row, col = np.mgrid[:8, :11]
    values = 2 * col + 3 * row
    sr_path, base_path = pair(tmp_path, values)
    for block in (1, 3, 8):
        report = diagnose_geomorphology(
            sr_path, base_path, tmp_path / f"out{block}", block_size=block, sample_size=10
        )
        directions = report["directional_structure_analysis"]["global"]
        assert directions["dx"]["count"] == 8 * 10
        assert directions["dy"]["count"] == 7 * 11
        assert directions["dx"]["mean_abs_delta"] == 2
        assert directions["dy"]["mean_abs_delta"] == 3
    with rasterio.open(sr_path) as sr, rasterio.open(base_path) as base:
        dx, vx, dy, vy = directional_pairs(sr, base, Window(3, 3, 3, 3))
        assert dx.shape == dy.shape == (3, 3)
        assert vx.all()
        assert vy.all()


def metadata(path: Path, sr: Any) -> Path:
    data = {
        "diagnostic_processing_grid": {
            "crs": str(sr.crs),
            "width": sr.width,
            "height": sr.height,
            "transform": list(sr.transform)[:6],
            "geometry_kind": "full_axis_boundaries",
            "layers": {
                "tiles": {
                    "x_edges_pixels": [20.0],
                    "y_edges_pixels": [],
                    "tile_size_pixels": 20,
                    "tile_overlap_pixels": 4,
                    "feather_strategy": "linear",
                }
            },
        }
    }
    path.write_text(json.dumps(data))
    return path


def test_pipeline_metadata_and_near_seam_contrast(tmp_path: Path) -> None:
    values = np.ones((10, 45))
    values[:, 18:22] = 10
    sr, base = pair(tmp_path, values)
    with rasterio.open(sr) as dataset:
        path = metadata(tmp_path / "metadata.json", dataset)
        grid = ProcessingGrid(path, dataset)
        d = grid.distances("tiles", Window(18, 0, 4, 1))
        np.testing.assert_array_equal(d, [[1.5, 0.5, 0.5, 1.5]])
    report = diagnose_geomorphology(
        sr,
        base,
        tmp_path / "out",
        pipeline_metadata_path=path,
        block_size=7,
        sample_size=10,
        write_seam_classes=True,
    )
    assert report["processing_grid_analysis"]["status"] == "executed"
    contrast = report["seam_distance_analysis"]["contrasts"]["tiles"]["classes"]
    assert contrast[0]["mean_abs_delta"] == 10
    assert contrast[1]["mean_abs_delta"] == 1
    with rasterio.open(tmp_path / "out/processing_seam_distance_classes.tif") as dataset:
        assert dataset.dtypes == ("uint8",)
        assert dataset.nodata == 255
        assert dataset.read(1)[4, 19] == 0
    np.testing.assert_array_equal(seam_classes(np.array([0.0, 1, 2, 4, 8, 16])), [0, 1, 2, 3, 4, 5])


def test_metadata_missing_incomplete_and_mismatched(tmp_path: Path) -> None:
    sr, base = pair(tmp_path, np.ones((7, 7)))
    report = diagnose_geomorphology(sr, base, tmp_path / "out", sample_size=5)
    assert report["processing_grid_analysis"]["status"] == "not_executed"
    assert report["slope_analysis"]["status"] == "not_executed"
    path = tmp_path / "metadata.json"
    path.write_text('{"tile_size":128,"tile_overlap":16}')
    with rasterio.open(sr) as dataset:
        assert ProcessingGrid(path, dataset).layers == {}
        metadata(path, dataset)
        raw = json.loads(path.read_text())
        raw["diagnostic_processing_grid"]["width"] = 500
        path.write_text(json.dumps(raw))
        with pytest.raises(ValueError, match="grid does not exactly"):
            ProcessingGrid(path, dataset)


def test_full_source_run_uint8_products_and_inputs_preserved(tmp_path: Path) -> None:
    row, col = np.mgrid[:81, :81]
    source = raster(
        tmp_path / "source.tif",
        100.0 + (row - 40) ** 2 + (col - 40) ** 2,
        transform=from_origin(499000, 7001000, 30, 30),
    )
    sr, base = pair(tmp_path, np.arange(100, dtype=float).reshape(10, 10) / 10)
    originals = {p: p.read_bytes() for p in (source, sr, base)}
    report = diagnose_geomorphology(
        sr,
        base,
        tmp_path / "out",
        source_dem_path=source,
        block_size=4,
        sample_size=100,
        write_terrain_classes=True,
    )
    assert report["slope_analysis"]["eligible_pixel_count"] == 36
    assert report["source_dem_scaling"]["factor"] == 1
    assert all(p.read_bytes() == value for p, value in originals.items())
    for name in ("slope", "position", "curvature"):
        with rasterio.open(tmp_path / f"out/terrain_{name}_classes.tif") as dataset:
            assert dataset.dtypes == ("uint8",)
            assert dataset.nodata == 255
            assert dataset.profile["tiled"]
            assert "class_legend" in dataset.tags()
    assert not (tmp_path / "out/sr_minus_baseline.tif").exists()
    assert not (tmp_path / "out/extreme_points.geojson").exists()


def test_periodicity_on_known_synthetic_signal(tmp_path: Path) -> None:
    values = np.tile(np.sin(2 * np.pi * np.arange(512) / 16), (64, 1))
    sr, base = pair(tmp_path, values)
    with rasterio.open(sr) as left, rasterio.open(base) as right:
        result = periodicity(left, right, 37, ProcessingGrid(None, left))
    rows = [p for p in result["profiles"] if p["axis"] == "row"]
    assert rows[0]["peaks"][0]["period_pixels"] == pytest.approx(16, rel=0.02)
    assert result["processing_metadata_available"] is False


def test_external_drainage_distance_bands(tmp_path: Path) -> None:
    from dtm_sr.infrastructure.raster.sr_drainage_diagnostics import ReferenceDrainage

    sr, _ = pair(tmp_path, np.zeros((5, 30)))
    vector = tmp_path / "drainage.geojson"
    vector.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": "EPSG:32722"}},
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[500005, 6999800], [500005, 7000100]],
                        },
                    }
                ],
            }
        )
    )
    with rasterio.open(sr) as dataset:
        drainage = ReferenceDrainage(vector, dataset)
        classes = drainage.classes(dataset, Window(0, 0, 30, 5))
    assert classes[2, 0] == 0
    assert classes[2, 3] == 1
    assert classes[2, 7] == 2
    assert classes[2, 15] == 3
    assert classes[2, 29] == 4


def test_geomorphic_cli_no_legacy_products(tmp_path: Path) -> None:
    sr, base = pair(tmp_path, np.zeros((6, 6)))
    cmd = [
        sys.executable,
        "scripts/diagnose_sr.py",
        "--sr-path",
        str(sr),
        "--baseline-path",
        str(base),
        "--output-dir",
        str(tmp_path / "out"),
        "--geomorphic-diagnostics",
        "--sample-size",
        "10",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out/geomorphic_diagnosis.json").exists()
    report = json.loads((tmp_path / "out/geomorphic_diagnosis.json").read_text(encoding="utf-8"))
    assert report["delta_zero_analysis"]["block_uniformity"]["all_exact_zero"] == 1
    assert not (tmp_path / "out/diagnosis.json").exists()
    result = subprocess.run(
        [*cmd, "--write-delta-raster"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 2


def test_summary_percentiles_and_empty() -> None:
    stats = Summary(2, 42)
    assert stats.report()["count"] == 0
    stats.update(np.array([-1.0, 0, 1, 2]))
    assert stats.report()["mean_delta"] == 0.5
    assert stats.report()["distribution"]["estimated"] is True


def test_explicit_source_scale_does_not_implicitly_apply_geotiff_tags(tmp_path: Path) -> None:
    source_path = raster(
        tmp_path / "source.tif",
        np.full((51, 51), 10000.0),
        transform=from_origin(499500, 7000500, 30, 30),
    )
    target_path = raster(tmp_path / "target.tif", np.zeros((3, 3)))
    with rasterio.open(source_path, "r+") as source:
        source.scales = [0.01]
        source.offsets = [10.0]
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        elevation = SourceTerrain(source, target, 0.01, (90, 300)).read(Window(0, 0, 3, 3))[
            "elevation"
        ]
    np.testing.assert_array_equal(elevation, np.full((3, 3), 100.0))


def test_periodic_compatibility_requires_explicit_regular_edges(tmp_path: Path) -> None:
    values = np.tile(np.sin(2 * np.pi * np.arange(512) / 16), (64, 1))
    sr_path, base_path = pair(tmp_path, values)
    with rasterio.open(sr_path) as sr, rasterio.open(base_path) as base:
        path = metadata(tmp_path / "metadata.json", sr)
        raw = json.loads(path.read_text())
        raw["diagnostic_processing_grid"]["layers"]["tiles"]["x_edges_pixels"] = list(
            range(16, 512, 16)
        )
        path.write_text(json.dumps(raw))
        result = periodicity(sr, base, 32, ProcessingGrid(path, sr))
    rows = [p for p in result["profiles"] if p["axis"] == "row"]
    assert rows[0]["compatible_declared_edge_spacings_5pct"][0]["edge_spacing_pixels"] == 16


def test_directional_pairs_exclude_both_invalid_endpoints(tmp_path: Path) -> None:
    sr_path, base_path = pair(tmp_path, [[1.0, np.nan, 3.0], [4.0, 5.0, 6.0]])
    with rasterio.open(sr_path) as sr, rasterio.open(base_path) as base:
        dx, vx, dy, vy = directional_pairs(sr, base, Window(0, 0, 3, 2))
    assert vx.sum() == 2
    assert vy.sum() == 2
    np.testing.assert_array_equal(dx[vx], [1.0, 1.0])
    np.testing.assert_array_equal(dy[vy], [3.0, 3.0])


def test_no_source_substitute_or_overwrite(tmp_path: Path) -> None:
    sr, base = pair(tmp_path, np.ones((6, 6)))
    with pytest.raises(ValueError, match="original input"):
        diagnose_geomorphology(sr, base, tmp_path / "out", source_dem_path=base)
    report_path = tmp_path / "existing"
    report_path.mkdir()
    sentinel = report_path / "geomorphic_diagnosis.json"
    sentinel.write_text("preserve")
    with pytest.raises(ValueError, match="already exists"):
        diagnose_geomorphology(sr, base, report_path)
    assert sentinel.read_text() == "preserve"
