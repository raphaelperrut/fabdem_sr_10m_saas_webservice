"""Synthetic offline checks for independent SR surface diagnostics."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from dtm_sr.infrastructure.raster.sr_diagnostics import (
    GRID_ALIGNMENT_TOLERANCE_PIXELS,
    StreamingStatistics,
    compare_surfaces,
    max_grid_corner_offset_pixels,
    validate_grids,
    windows,
    write_reports,
)


def grid_metadata(transform: Any, *, width: int = 1, height: int = 1) -> Any:
    """Metadata-only fixture allows testing accumulated errors on huge grids."""
    return SimpleNamespace(
        transform=transform,
        res=(math.hypot(transform.a, transform.d), math.hypot(transform.b, transform.e)),
        width=width,
        height=height,
        crs=rasterio.crs.CRS.from_epsg(3857),
        count=1,
        dtypes=("float32",),
        scales=(1.0,),
        offsets=(0.0,),
        units=(None,),
        tags=lambda *args: {},
    )


def test_float_resolution_noise_accepted_and_reported(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[10, 20], [30, 40]])
    baseline = raster(
        tmp_path / "base.tif",
        [[10, 20], [30, 40]],
        transform=from_origin(500000, 7400000, 10 + 1e-8, 10 - 1e-8),
    )
    report = compare_surfaces(sr, baseline)
    alignment = report["grid_alignment"]
    assert 0 < alignment["maximum_grid_corner_offset_pixels"] < GRID_ALIGNMENT_TOLERANCE_PIXELS
    assert alignment["grid_alignment_tolerance_pixels"] == 1e-4
    assert alignment["resampling"] == "none"
    assert report["metrics"]["mae_surface_difference"] == 0
    json_path, md_path = write_reports(report, tmp_path / "report")
    assert json.loads(json_path.read_text(encoding="utf-8"))["grid_alignment"] == alignment
    markdown = md_path.read_text(encoding="utf-8")
    for key, value in alignment.items():
        assert f"{key} = {value}" in markdown


def test_reported_real_resolution_noise_on_large_grid_is_accepted() -> None:
    # Dimensions verified from the real raster headers; no large arrays allocated.
    sr = grid_metadata(
        from_origin(0, 0, 11.205881877663316, 11.205881875252231),
        height=22301,
        width=29803,
    )
    baseline = grid_metadata(
        from_origin(0, 0, 11.205881870952561, 11.205881867097114),
        height=22301,
        width=29803,
    )
    offset = max_grid_corner_offset_pixels(sr, baseline)
    assert 2e-5 < offset < GRID_ALIGNMENT_TOLERANCE_PIXELS
    validate_grids(sr, baseline)


def test_half_pixel_shift_is_rejected(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[1, 2]])
    baseline = raster(
        tmp_path / "base.tif", [[1, 2]], transform=from_origin(500005, 7400000, 10, 10)
    )
    with rasterio.open(sr) as left, rasterio.open(baseline) as right:
        assert max_grid_corner_offset_pixels(left, right) == 0.5
    with pytest.raises(ValueError, match="maximum_grid_corner_offset_pixels=0.5"):
        compare_surfaces(sr, baseline)


def test_resolution_error_accumulated_over_extent_is_rejected() -> None:
    sr = grid_metadata(from_origin(0, 0, 10, 10), width=100_000, height=100_000)
    baseline = grid_metadata(from_origin(0, 0, 10 + 1e-7, 10), width=100_000, height=100_000)
    assert max_grid_corner_offset_pixels(sr, baseline) == pytest.approx(0.001)
    with pytest.raises(ValueError, match="maximum_grid_corner_offset_pixels"):
        validate_grids(sr, baseline)


@pytest.mark.parametrize("position", ["below", "equal", "above"])
def test_corner_tolerance_boundary_uses_strict_greater_than(position: str) -> None:
    tolerance = GRID_ALIGNMENT_TOLERANCE_PIXELS
    shift = {
        "below": math.nextafter(tolerance, 0),
        "equal": tolerance,
        "above": math.nextafter(tolerance, math.inf),
    }[position]
    sr = grid_metadata(from_origin(0, 0, 1, 1))
    baseline = grid_metadata(from_origin(shift, 0, 1, 1))
    assert max_grid_corner_offset_pixels(sr, baseline) == shift
    if position == "above":
        with pytest.raises(ValueError, match="maximum_grid_corner_offset_pixels"):
            validate_grids(sr, baseline)
    else:
        validate_grids(sr, baseline)


@pytest.mark.parametrize("sign", [-1, 1])
def test_off_diagonal_corners_detect_shear_cancellation(sign: int) -> None:
    sr = grid_metadata(from_origin(0, 0, 1, 1), width=1000, height=1000)
    baseline = grid_metadata(
        rasterio.Affine(1 + sign * 2e-7, -sign * 2e-7, 0, 0, -1, 0),
        width=1000,
        height=1000,
    )
    # Opposite corners approximately coincide, but the other two do not.
    assert max_grid_corner_offset_pixels(sr, baseline) == pytest.approx(2e-4)
    with pytest.raises(ValueError, match="maximum_grid_corner_offset_pixels"):
        validate_grids(sr, baseline)


def test_euclidean_offset_normalizes_each_axis_by_sr_resolution() -> None:
    sr = grid_metadata(from_origin(0, 0, 2, 4))
    baseline = grid_metadata(from_origin(3, 4, 2, 4))
    assert max_grid_corner_offset_pixels(sr, baseline) == pytest.approx(math.hypot(1.5, 1))


@pytest.mark.parametrize("resolution", [0.0, math.nan, math.inf])
def test_corner_offset_rejects_invalid_sr_resolution(resolution: float) -> None:
    sr = grid_metadata(from_origin(0, 0, 1, 1))
    baseline = grid_metadata(sr.transform)
    sr.res = (resolution, 1)
    with pytest.raises(ValueError, match="resolution must be finite and positive"):
        max_grid_corner_offset_pixels(sr, baseline)


def raster(
    path: Path,
    values: Any,
    *,
    mask: Any = None,
    nodata: float | None = None,
    **options: Any,
) -> Path:
    array = np.asarray(values, dtype="float64")
    profile = {
        "driver": "GTiff",
        "width": array.shape[1],
        "height": array.shape[0],
        "count": 1,
        "dtype": "float64",
        "crs": "EPSG:31983",
        "transform": from_origin(500000, 7400000, 10, 10),
        "nodata": nodata,
        **options,
    }
    with rasterio.open(path, "w", **profile) as dataset:
        dataset.write(array, 1)
        if mask is not None:
            dataset.write_mask(np.asarray(mask, dtype="uint8") * 255)
    return path


def test_identical_and_preserved_inputs(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[0, 1], [-2, 3]])
    baseline = raster(tmp_path / "base.tif", [[0, 1], [-2, 3]])
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.iterdir()}
    report = compare_surfaces(sr, baseline, block_size=1)
    metrics = report["metrics"]
    assert metrics["valid_pixel_count"] == 4
    assert metrics["mae_surface_difference"] == 0
    assert metrics["rmse_surface_difference"] == 0
    assert metrics["percentiles"] == dict.fromkeys(("P01", "P05", "P50", "P95", "P99"), 0)
    assert metrics["coverage"]["common_percent_of_valid_union"] == 100
    assert metrics["distribution"]["estimated"] is False
    assert report["processing"]["blocks_read"] == 4
    json_path, md_path = write_reports(report, tmp_path / "report")
    assert json.loads(json_path.read_text(encoding="utf-8")) == report
    assert "não medem acurácia" in md_path.read_text(encoding="utf-8")
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == h for p, h in before.items())


def test_known_signed_differences(tmp_path: Path) -> None:
    delta = np.array([[-2, -0.5, -0.1], [0.1, 0.5, 2]])
    sr = raster(tmp_path / "sr.tif", delta)
    baseline = raster(tmp_path / "base.tif", np.zeros((2, 3)))
    metrics = compare_surfaces(sr, baseline, block_size=2)["metrics"]
    assert metrics["min"] == -2
    assert metrics["max"] == 2
    assert metrics["mean"] == pytest.approx(delta.mean())
    assert metrics["median"] == 0
    assert metrics["std_population"] == pytest.approx(delta.std())
    assert metrics["mae_surface_difference"] == pytest.approx(np.abs(delta).mean())
    assert metrics["rmse_surface_difference"] == pytest.approx(np.sqrt(np.mean(delta**2)))
    assert metrics["absolute_difference_gt_percent"] == pytest.approx(
        {"0.1": 100 * 4 / 6, "0.5": 100 * 2 / 6, "1.0": 100 * 2 / 6}
    )
    assert list(metrics["percentiles"].values()) == pytest.approx(
        np.percentile(delta, [1, 5, 50, 95, 99])
    )


def test_known_constant_offset(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", np.full((5, 3), 103.25))
    baseline = raster(tmp_path / "base.tif", np.full((5, 3), 100.0))
    metrics = compare_surfaces(sr, baseline, block_size=2)["metrics"]
    assert metrics["mean"] == metrics["median"] == 3.25
    assert metrics["std_population"] == 0
    assert metrics["rmse_surface_difference"] == metrics["mae_surface_difference"] == 3.25


def test_masks_nodata_nan_infinity_and_real_zero(tmp_path: Path) -> None:
    sr = raster(
        tmp_path / "sr.tif",
        [[0, -9999, np.nan, np.inf], [3, 4, 5, 6]],
        nodata=-9999,
        mask=[[1, 1, 1, 1], [0, 1, 1, 1]],
    )
    baseline = raster(
        tmp_path / "base.tif",
        [[0, 0, 0, 0], [3, -8888, -np.inf, 5]],
        nodata=-8888,
        mask=[[1, 1, 1, 0], [1, 1, 1, 1]],
    )
    metrics = compare_surfaces(sr, baseline, block_size=2)["metrics"]
    assert metrics["valid_pixel_count"] == 2
    assert metrics["mean"] == 0.5
    coverage = metrics["coverage"]
    assert coverage["sr_valid_pixels"] == 4
    assert coverage["baseline_valid_pixels"] == 5
    assert coverage["common_percent_of_grid"] == 25
    assert coverage["common_percent_of_valid_union"] == pytest.approx(200 / 7)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"crs": "EPSG:4326"}, "CRS"),
        ({"crs": None}, "CRS"),
        ({"transform": from_origin(500005, 7400000, 10, 10)}, "transform"),
        ({"transform": from_origin(500000, 7400000, 20, 10)}, "res"),
        ({"transform": rasterio.Affine(10, 1, 500000, 0, -10, 7400000)}, "transform"),
    ],
)
def test_incompatible_grids(tmp_path: Path, options: dict[str, Any], message: str) -> None:
    sr = raster(tmp_path / "sr.tif", [[1, 2]])
    baseline = raster(tmp_path / "base.tif", [[1, 2]], **options)
    with pytest.raises(ValueError, match=message):
        compare_surfaces(sr, baseline)


def test_dimensions(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[1, 2]])
    baseline = raster(tmp_path / "base.tif", [[1], [2]])
    with pytest.raises(ValueError, match="width"):
        compare_surfaces(sr, baseline)


def test_disjoint_masks(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[1, 2]], mask=[[1, 0]])
    baseline = raster(tmp_path / "base.tif", [[1, 2]], mask=[[0, 1]])
    with pytest.raises(ValueError, match="No valid pixels in common"):
        compare_surfaces(sr, baseline)


def test_nan_nodata(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[1, np.nan]], nodata=np.nan)
    baseline = raster(tmp_path / "base.tif", [[0, 1]])
    report = compare_surfaces(sr, baseline)
    assert report["metrics"]["valid_pixel_count"] == 1
    json.dumps(report, allow_nan=False)


def test_sampling_bounded_reproducible_and_moments_exact(tmp_path: Path) -> None:
    values = np.arange(10000, dtype="float64").reshape(100, 100)
    sr = raster(tmp_path / "sr.tif", values)
    baseline = raster(tmp_path / "base.tif", np.zeros_like(values))
    a = compare_surfaces(sr, baseline, sample_size=50, seed=3, block_size=13)
    b = compare_surfaces(sr, baseline, sample_size=50, seed=3, block_size=13)
    assert a == b
    stats = a["metrics"]
    assert stats["distribution"]["estimated"] is True
    assert stats["distribution"]["sample_size"] == 50
    assert stats["mean"] == pytest.approx(values.mean())
    assert stats["std_population"] == pytest.approx(values.std())
    assert a["processing"]["blocks_read"] == 64
    stream = StreamingStatistics(sample_size=50)
    for chunk in values:
        stream.update(chunk)
        assert stream.sample.size <= 50
        assert stream.priorities.size <= 50


def test_all_reads_are_bounded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sr = raster(tmp_path / "sr.tif", np.ones((17, 19)))
    baseline = raster(tmp_path / "base.tif", np.zeros((17, 19)))
    real_open = rasterio.open
    reads: list[tuple[int, int]] = []

    class Spy:
        def __init__(self, dataset: Any) -> None:
            self.dataset = dataset

        def __getattr__(self, name: str) -> Any:
            return getattr(self.dataset, name)

        def __enter__(self) -> Spy:
            return self

        def __exit__(self, *args: Any) -> None:
            self.dataset.close()

        def read(self, *args: Any, **kwargs: Any) -> Any:
            window = kwargs["window"]
            reads.append((window.width, window.height))
            assert window.width <= 4
            assert window.height <= 4
            return self.dataset.read(*args, **kwargs)

        def read_masks(self, *args: Any, **kwargs: Any) -> Any:
            assert "window" in kwargs
            return self.dataset.read_masks(*args, **kwargs)

    monkeypatch.setattr(rasterio, "open", lambda *a, **kw: Spy(real_open(*a, **kw)))
    compare_surfaces(sr, baseline, block_size=4)
    # 50 scan reads plus bounded rereads for up to three extreme neighborhoods.
    assert len(reads) >= 50
    planned = list(windows(19, 17, 4))
    assert sum(w.width * w.height for w in planned) == 19 * 17


def test_refuse_overwrite_and_input_alias(tmp_path: Path) -> None:
    sr = raster(tmp_path / "diagnosis.json", [[1]])
    baseline = raster(tmp_path / "base.tif", [[1]])
    report = compare_surfaces(sr, baseline)
    content = sr.read_bytes()
    with pytest.raises(ValueError, match="already exists"):
        write_reports(report, tmp_path)
    assert sr.read_bytes() == content


@pytest.mark.parametrize("property_name", ["scales", "offsets", "units"])
def test_reject_nonphysical_encoding(tmp_path: Path, property_name: str) -> None:
    sr = raster(tmp_path / "sr.tif", [[1]])
    baseline = raster(tmp_path / "base.tif", [[1]])
    with rasterio.open(baseline, "r+") as dataset:
        setattr(dataset, property_name, ["feet"] if property_name == "units" else [2.0])
    with pytest.raises(ValueError, match="encoding"):
        compare_surfaces(sr, baseline)


@pytest.mark.parametrize("parameters", [{"block_size": 0}, {"sample_size": 0}, {"seed": -1}])
def test_invalid_parameters(tmp_path: Path, parameters: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="positive|nonnegative"):
        compare_surfaces(tmp_path / "absent", tmp_path / "absent", **parameters)


def test_cli_success_and_spatial_failure(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[11, 12]])
    baseline = raster(tmp_path / "base.tif", [[10, 11]])
    script = Path(__file__).resolve().parents[2] / "scripts" / "diagnose_sr.py"
    command = [
        sys.executable,
        str(script),
        "--sr-path",
        str(sr),
        "--baseline-path",
        str(baseline),
        "--output-dir",
        str(tmp_path / "reports"),
        "--block-size",
        "1",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    report = json.loads((tmp_path / "reports" / "diagnosis.json").read_text(encoding="utf-8"))
    assert report["metrics"]["mae_surface_difference"] == 1
    raster(baseline, [[10, 11]], transform=from_origin(500010, 7400000, 10, 10))
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert "transform" in result.stderr


def test_optional_observer_returns_identical_objects_and_excludes_invalid() -> None:
    from dtm_sr.application.model_contracts import load_default_input_schema
    from dtm_sr.application.ports import ModelInput, ModelOutput
    from dtm_sr.domain import GridSpec
    from dtm_sr.infrastructure.raster.sr_diagnostics import ResidualDiagnosticObserver

    grid = GridSpec(
        crs="EPSG:31983",
        transform=(10, 0, 500000, 0, -10, 7400000),
        width=2,
        height=1,
        resolution=(10, 10),
    )
    schema = load_default_input_schema()
    model_input = ModelInput(
        model_id=schema.model_id,
        model_version=schema.model_version,
        schema_version=schema.schema_version,
        channel_order=schema.channel_order,
        target_grid=grid,
        values=tuple([((1.0, 2.0),)] * 6 + [((1.0, 0.0),)]),
    )
    output = ModelOutput(
        model_id="fixture", model_version="1", target_grid=grid, values=((2.0, 999.0),)
    )

    class Model:
        def predict(self, value: ModelInput) -> ModelOutput:
            assert value is model_input
            return output

    observer = ResidualDiagnosticObserver(Model())
    assert observer.predict(model_input) is output
    assert observer.predict(model_input) is output
    report = observer.report()
    assert report["statistics"]["valid_pixel_count"] == 2
    assert report["statistics"]["mean"] == 2
    assert report["prediction_calls"] == 2
    assert "unverified" in report["unit"]


def test_exact_extreme_locations_rankings_and_centers(tmp_path: Path) -> None:
    values = [[-2, 8, -9, 8], [3, -9, 0, -1], [7, 0, -4, 1]]
    transform = rasterio.Affine(2, 0.5, 100, 0.25, -4, 200)
    sr = raster(tmp_path / "sr.tif", values, transform=transform)
    baseline = raster(tmp_path / "base.tif", np.zeros((3, 4)), transform=transform)
    report = compare_surfaces(sr, baseline, block_size=2, extreme_count=3)
    extremes = report["global_extremes"]
    assert extremes["minimum"]["pixel_id"] == "0:2"
    assert extremes["maximum"]["pixel_id"] == "0:1"
    assert extremes["largest_absolute"]["pixel_id"] == "0:2"
    assert extremes["minimum"]["x"] == 105.25
    assert extremes["minimum"]["y"] == 198.625
    assert extremes["minimum"]["sr_value"] == -9
    assert extremes["minimum"]["baseline_value"] == 0
    assert report["top_extremes"]["rankings"] == {
        "most_negative": ["0:2", "1:1", "2:2"],
        "most_positive": ["0:1", "0:3", "2:0"],
        "largest_absolute": ["0:2", "1:1", "0:1"],
    }
    other = compare_surfaces(sr, baseline, block_size=1, extreme_count=3)
    assert other["global_extremes"] == extremes
    assert other["top_extremes"] == report["top_extremes"]


@pytest.mark.parametrize("block_size", [1, 3, 8])
def test_top_n_matches_independent_full_sort(tmp_path: Path, block_size: int) -> None:
    values = np.random.default_rng(19).integers(-20, 21, size=(9, 11)).astype(float)
    sr = raster(tmp_path / "sr.tif", values)
    base = raster(tmp_path / "base.tif", np.zeros_like(values))
    report = compare_surfaces(sr, base, block_size=block_size, extreme_count=7)
    pixels = [(r, c, values[r, c]) for r in range(9) for c in range(11)]
    expected = {
        "most_negative": sorted((p for p in pixels if p[2] < 0), key=lambda p: (p[2], p[0], p[1])),
        "most_positive": sorted((p for p in pixels if p[2] > 0), key=lambda p: (-p[2], p[0], p[1])),
        "largest_absolute": sorted(pixels, key=lambda p: (-abs(p[2]), p[0], p[1])),
    }
    for category, ranked in expected.items():
        assert report["top_extremes"]["rankings"][category] == [
            f"{r}:{c}" for r, c, _ in ranked[:7]
        ]


def test_exact_extended_signed_thresholds_and_histogram(tmp_path: Path) -> None:
    values = [
        -1001,
        -501,
        -101,
        -100,
        -50,
        -20,
        -10,
        -5,
        -2,
        -1,
        -0.5,
        -0.1,
        0,
        0.1,
        0.5,
        1,
        2,
        5,
        10,
        20,
        50,
        100,
        101,
        501,
        1001,
    ]
    sr = raster(tmp_path / "sr.tif", [values])
    base = raster(tmp_path / "base.tif", np.zeros((1, len(values))))
    report = compare_surfaces(sr, base, block_size=4, sample_size=1)
    for record in report["extended_thresholds"]["values"]:
        n = sum(abs(v) > record["threshold_m"] for v in values)
        assert record["count"] == n
        assert record["percent"] == pytest.approx(100 * n / len(values))
    for sign in ("negative", "positive"):
        for record in report["signed_thresholds"][sign]:
            t = record["threshold_m"]
            n = sum(v < -t if sign == "negative" else v > t for v in values)
            assert record["count"] == n
            assert record["percent"] == pytest.approx(100 * n / len(values))
    bins = report["histogram"]["bins"]
    assert [b["count"] for b in bins] == [3] + [1] * 8 + [2] + [1] * 8 + [4]
    assert sum(b["percent"] for b in bins) == pytest.approx(100)
    assert report["metrics"]["distribution"]["estimated"] is True


def test_all_outlier_class_boundaries() -> None:
    from dtm_sr.infrastructure.raster.sr_spatial_diagnostics import outlier_classes

    values = np.array([[-51, -50, -20, -10, -5, -2, -1, 0, 1, 2, 5, 10, 20, 50, 51]])
    expected = [[6, 5, 4, 3, 2, 1, 0, 0, 0, 7, 8, 9, 10, 11, 12]]
    np.testing.assert_array_equal(
        outlier_classes(values, np.ones_like(values, dtype=bool)), expected
    )
    edges = np.array([[1.0, 2.0, 5.0, 10.0, 20.0, 50.0]])
    beyond = np.nextafter(edges, np.inf)
    np.testing.assert_array_equal(
        outlier_classes(beyond, np.ones_like(beyond, dtype=bool)), [[7, 8, 9, 10, 11, 12]]
    )
    np.testing.assert_array_equal(
        outlier_classes(-beyond, np.ones_like(beyond, dtype=bool)), [[1, 2, 3, 4, 5, 6]]
    )


def test_spatial_products_masks_crs_blocks_and_input_preservation(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[0, -9999, -60], [2, 8, np.inf]], nodata=-9999)
    base = raster(tmp_path / "base.tif", [[0, 0, 0], [0, 0, 0]], mask=[[1, 1, 1], [1, 0, 1]])
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    output = tmp_path / "products"
    report = compare_surfaces(
        sr,
        base,
        output_dir=output,
        block_size=2,
        write_delta_raster=True,
        write_outlier_mask=True,
        extreme_count=2,
    )
    write_reports(report, output)
    with rasterio.open(output / "sr_minus_baseline.tif") as delta, rasterio.open(sr) as original:
        assert delta.crs == original.crs
        assert delta.transform == original.transform
        assert delta.shape == original.shape
        assert delta.dtypes == ("float32",)
        assert delta.profile["tiled"] is True
        assert delta.compression.name == "deflate"
        assert math.isnan(delta.nodata)
        np.testing.assert_array_equal(delta.read_masks(1), [[255, 0, 255], [255, 0, 0]])
        assert delta.read(1)[0, 2] == -60
        assert delta.read(1)[0, 0] == 0
    with rasterio.open(output / "delta_outlier_classes.tif") as classes:
        np.testing.assert_array_equal(classes.read(1), [[0, 255, 6], [7, 255, 255]])
        assert classes.nodata == 255
        assert classes.dtypes == ("uint8",)
        assert json.loads(classes.tags()["class_legend"]) == report["outlier_classes"]
    points = json.loads((output / "extreme_points.geojson").read_text())
    assert points["crs"]["properties"]["name"] == "EPSG:31983"
    ids = [p["properties"]["pixel_id"] for p in points["features"]]
    assert len(ids) == len(set(ids))
    for p in points["features"]:
        assert p["geometry"]["coordinates"] == [p["properties"]["x"], p["properties"]["y"]]
    negative = next(p for p in points["features"] if p["properties"]["delta"] == -60)
    assert len(negative["properties"]["memberships"]) == 2
    blocks = json.loads((output / "delta_blocks.geojson").read_text())["features"]
    assert len(blocks) == 2
    first = blocks[0]["properties"]
    assert first["valid_count"] == 2
    assert first["mean_delta"] == first["mean_abs_delta"] == 1
    assert first["rmse_difference"] == pytest.approx(math.sqrt(2))
    assert first["max_abs_delta"] == 2
    assert first["pct_abs_gt_1"] == 50
    assert first["pct_abs_gt_2"] == 0
    assert blocks[0]["geometry"]["coordinates"][0] == [
        [500000, 7400000],
        [500020, 7400000],
        [500020, 7399980],
        [500000, 7399980],
        [500000, 7400000],
    ]
    assert all(p.read_bytes() == data for p, data in before.items())
    assert not list(output.glob(".sr-diagnostic-*"))


@pytest.mark.parametrize(
    ("neighbor_count", "label"),
    [(0, "isolated"), (1, "locally_clustered"), (4, "strongly_clustered")],
)
def test_extreme_neighborhood_classification(
    tmp_path: Path, neighbor_count: int, label: str
) -> None:
    values = np.zeros((3, 3))
    values.ravel()[:neighbor_count] = -100
    values[1, 1] = -1253
    sr = raster(tmp_path / "sr.tif", values + 1253)
    base = raster(tmp_path / "base.tif", np.full((3, 3), 1253))
    report = compare_surfaces(sr, base, block_size=1, extreme_neighborhood_radius=1)
    local = next(n for n in report["extreme_neighborhoods"] if n["center"]["delta"] == -1253)
    assert local["classification"] == label
    assert local["center_sr_near_zero"] is True
    assert local["center"]["baseline_value"] == 1253
    assert local["valid_count"] == 9
    assert local["exceeding_neighbors_excluding_center"] == neighbor_count
    assert local["valid_neighbor_count_excluding_center"] == 8
    assert local["delta_local"]["mean"] == pytest.approx(values.mean())
    assert local["delta_local"]["median"] == np.median(values)
    assert local["delta_local"]["std"] == pytest.approx(values.std())
    assert local["delta_values"] == values.tolist()


def test_neighborhood_clipping_invalid_neighbors_and_radius_zero(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[-100, np.nan], [-60, 1]])
    base = raster(tmp_path / "base.tif", [[0, 0], [0, 0]], mask=[[1, 1], [0, 0]])
    report = compare_surfaces(sr, base, extreme_neighborhood_radius=5)
    local = report["extreme_neighborhoods"][0]
    assert local["classification"] == "insufficient_neighbors"
    assert local["valid_count"] == 1
    assert local["common_invalid_count"] == 3
    assert local["sr_invalid_count"] == 1
    assert local["baseline_invalid_count"] == 2
    assert local["clipped_by_grid_edge"] is True
    assert local["delta_values"] == [[-100, None], [None, None]]
    local_zero = compare_surfaces(sr, base, extreme_neighborhood_radius=0)["extreme_neighborhoods"][
        0
    ]
    assert local_zero["width"] == local_zero["height"] == 1


def test_empty_blocks_and_no_automatic_rasters(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[np.nan, 2], [np.nan, 0]])
    base = raster(tmp_path / "base.tif", [[0, 0], [0, 0]])
    output = tmp_path / "out"
    report = compare_surfaces(sr, base, block_size=1, output_dir=output)
    assert report["spatial_block_summary"]["empty_blocks"] == 2
    block = json.loads((output / "delta_blocks.geojson").read_text())["features"][0]
    assert block["properties"]["valid_count"] == 0
    assert block["properties"]["mean_delta"] is None
    assert not list(output.glob("*.tif"))
    assert report["top_extremes"]["rankings"]["most_negative"] == []


def test_failed_comparison_leaves_no_products_and_refuses_overwrite(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[np.nan]])
    base = raster(tmp_path / "base.tif", [[0]])
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="No valid pixels"):
        compare_surfaces(sr, base, output_dir=output, write_delta_raster=True)
    assert list(output.iterdir()) == []
    sentinel = output / "sr_minus_baseline.tif"
    sentinel.write_bytes(b"preserve")
    with pytest.raises(ValueError, match="already exists"):
        compare_surfaces(sr, base, output_dir=output, write_delta_raster=True)
    assert sentinel.read_bytes() == b"preserve"


def test_top_n_storage_is_bounded() -> None:
    from dtm_sr.infrastructure.raster.sr_spatial_diagnostics import SpatialStatistics

    stats = SpatialStatistics(3, from_origin(0, 0, 1, 1))
    for row in range(20):
        values = np.full((2, 10), row - 10.0, dtype=float)
        stats.update(
            values,
            np.zeros_like(values),
            np.ones_like(values, dtype=bool),
            rasterio.windows.Window(0, row * 2, 10, 2),
        )
        assert all(len(heap) <= 3 for heap in stats.heaps.values())


@pytest.mark.parametrize(
    "parameters",
    [
        {"extreme_count": 0},
        {"extreme_neighborhood_radius": -1},
        {"extreme_threshold": 0},
        {"extreme_threshold": math.nan},
        {"write_delta_raster": True},
        {"write_outlier_mask": True},
    ],
)
def test_invalid_spatial_parameters(tmp_path: Path, parameters: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="positive|nonnegative|require output_dir"):
        compare_surfaces(tmp_path / "absent", tmp_path / "absent", **parameters)


def test_cli_all_spatial_options(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[-60, 51], [0, 2]])
    base = raster(tmp_path / "base.tif", np.zeros((2, 2)))
    output = tmp_path / "out"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/diagnose_sr.py",
            "--sr-path",
            str(sr),
            "--baseline-path",
            str(base),
            "--output-dir",
            str(output),
            "--extreme-count",
            "1",
            "--extreme-neighborhood-radius",
            "1",
            "--extreme-threshold",
            "10",
            "--write-delta-raster",
            "--write-outlier-mask",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads((output / "diagnosis.json").read_text(encoding="utf-8"))
    assert len(report["generated_spatial_products"]) == 4
    assert report["parameters"]["extreme_threshold_m"] == 10
    assert all((output / name).exists() for name in report["generated_spatial_products"])


def test_raster_writes_are_windowed_and_do_not_change_metrics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = np.arange(35, dtype=float).reshape(5, 7) / 3 - 4
    sr = raster(tmp_path / "sr.tif", values)
    base = raster(tmp_path / "base.tif", np.zeros_like(values))
    control = compare_surfaces(sr, base, block_size=2, sample_size=5)
    real_open = rasterio.open
    writes = []

    class WriterSpy:
        def __init__(self, dataset: Any) -> None:
            self.dataset = dataset

        def __getattr__(self, name: str) -> Any:
            return getattr(self.dataset, name)

        def __enter__(self) -> WriterSpy:
            return self

        def __exit__(self, *args: Any) -> None:
            self.dataset.close()

        def write(self, data: Any, *args: Any, **kwargs: Any) -> None:
            window = kwargs["window"]
            assert window.width <= 2
            assert window.height <= 2
            assert data.size <= 4
            writes.append(window)
            self.dataset.write(data, *args, **kwargs)

    def open_spy(*args: Any, **kwargs: Any) -> Any:
        dataset = real_open(*args, **kwargs)
        return WriterSpy(dataset) if len(args) > 1 and args[1] == "w" else dataset

    monkeypatch.setattr(rasterio, "open", open_spy)
    report = compare_surfaces(
        sr,
        base,
        block_size=2,
        sample_size=5,
        output_dir=tmp_path / "out",
        write_delta_raster=True,
        write_outlier_mask=True,
    )
    assert len(writes) == 24
    assert report["metrics"] == control["metrics"]
    assert report["inputs"] == control["inputs"]
    assert report["global_extremes"] == control["global_extremes"]


def test_delta_float32_overflow_does_not_publish_products(tmp_path: Path) -> None:
    sr = raster(tmp_path / "sr.tif", [[1e39]])
    base = raster(tmp_path / "base.tif", [[0]])
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="cannot be represented as float32"):
        compare_surfaces(sr, base, output_dir=output, write_delta_raster=True)
    assert list(output.iterdir()) == []
