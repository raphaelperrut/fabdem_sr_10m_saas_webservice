"""Synthetic decomposition, production-helper linkage and bounded IO regressions."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import Window

from dtm_sr.infrastructure.raster import real_input_alignment as production
from dtm_sr.infrastructure.raster.sr_decomposition_diagnostics import (
    COMPONENTS,
    HIST_EDGES,
    DecompositionSummary,
    ProductionBase,
    StreamingCorrelation,
    diagnose_decomposition,
    histogram_report,
    interaction_classes,
    point_decomposition,
    residual_histogram,
    safe_ratio,
)
from dtm_sr.infrastructure.raster.sr_diagnostics import windows
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import classify_terrain


def raster(path: Path, values: Any, **options: Any) -> Path:
    array = np.asarray(values, dtype="float64")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        count=1,
        dtype="float64",
        width=array.shape[1],
        height=array.shape[0],
        crs=options.pop("crs", "EPSG:32722"),
        transform=options.pop("transform", from_origin(500000, 7000000, 10, 10)),
        **options,
    ) as dataset:
        dataset.write(array, 1)
    return path


def inputs(tmp_path: Path, shape: tuple[int, int] = (9, 11)) -> tuple[Path, Path, Path]:
    return (
        raster(tmp_path / "sr.tif", np.full(shape, 103.0)),
        raster(tmp_path / "q.tif", np.full(shape, 102.0)),
        raster(
            tmp_path / "source.tif",
            np.full((81, 81), 10000.0),
            transform=from_origin(499000, 7001000, 30, 30),
        ),
    )


def run(tmp_path: Path, **options: Any) -> dict[str, Any]:
    c, q, source = inputs(tmp_path)
    return diagnose_decomposition(
        c,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        block_size=4,
        sample_size=100,
        **options,
    )


@pytest.mark.parametrize(
    ("interpolation", "residual", "dominance", "direction", "sign"),
    [
        (1.0, 2.0, 0, 1, 0),  # residual dominant, away, reinforcement
        (2.0, 1.0, 1, 1, 0),  # interpolation dominant
        (1.0, 1.0, 2, 1, 0),  # comparable
        (2.0, -1.0, 1, 0, 1),  # toward, cancellation
        (2.0, -4.0, 0, 2, 1),  # unchanged magnitude despite sign flip
        (0.0, 0.01, 2, 2, 2),  # equality belongs to tolerance classes
        (-2.0, -3.0, 0, 1, 0),
        (-2.0, 1.0, 1, 0, 1),
        (0.0, 0.0, 2, 2, 2),
    ],
)
def test_interactions(
    interpolation: float, residual: float, dominance: int, direction: int, sign: int
) -> None:
    actual = interaction_classes(
        np.array([interpolation + residual]), np.array([interpolation]), np.array([residual]), 0.01
    )
    assert [int(actual[k][0]) for k in ("dominance", "direction", "sign")] == [
        dominance,
        direction,
        sign,
    ]


@pytest.mark.parametrize("factor", [-0.5, 0.5, -1.0])
def test_closure_quadratic_cross_and_full_moments(factor: float) -> None:
    interpolation = np.arange(-9.0, 11.0)
    residual = factor * interpolation
    total = interpolation + residual
    group = DecompositionSummary(100, 42, 0.01)
    for lo, hi in ((0, 3), (3, 11), (11, 20)):
        group.update(total[lo:hi], interpolation[lo:hi], residual[lo:hi])
    report = group.report()
    assert report["decomposition_closure"]["max_abs_error"] == 0
    quadratic = report["quadratic_decomposition"]
    assert quadratic["mean_T_squared"] == pytest.approx(np.mean(total**2))
    assert quadratic["two_mean_I_times_R"] == pytest.approx(2 * np.mean(interpolation * residual))
    assert quadratic["closure_error"] == pytest.approx(0)
    for key, values in zip(COMPONENTS.values(), (total, interpolation, residual), strict=True):
        s = report[key]
        assert s["count"] == values.size
        assert s["std_population"] == pytest.approx(values.std())
        assert s["mean_abs"] == pytest.approx(np.abs(values).mean())
        assert s["P01"] == pytest.approx(np.percentile(values, 1))
        assert s["abs_P95"] == pytest.approx(np.percentile(np.abs(values), 95))
    if factor == -1:
        assert quadratic["cross_fraction_of_T_squared"] is None
        assert report["residual_to_total_mae_ratio"] is None
    elif factor < 0:
        assert quadratic["cross_fraction_of_T_squared"] < 0
        assert quadratic["I_squared_fraction_of_T_squared"] > 1
    else:
        assert quadratic["cross_fraction_of_T_squared"] > 0


def test_centered_streaming_correlation_large_offsets_and_constant() -> None:
    x = np.arange(100.0) + 1e10
    y = np.sin(np.arange(100.0)) - 1e10
    stats = StreamingCorrelation()
    for lo, hi in ((0, 7), (7, 55), (55, 100)):
        stats.update(x[lo:hi], y[lo:hi])
    assert stats.report()["pearson"] == pytest.approx(np.corrcoef(x, y)[0, 1], abs=1e-6)
    stats = StreamingCorrelation()
    stats.update(x, np.ones(100))
    assert stats.report()["pearson"] is None
    assert StreamingCorrelation().report()["count"] == 0


@pytest.mark.parametrize("denominator", [None, 0, 1e-12, -1.0])
def test_unsafe_denominators(denominator: float | None) -> None:
    assert safe_ratio(1.0, denominator, 1e-12) is None
    assert safe_ratio(None, 1.0, 1e-12) is None
    assert safe_ratio(2.0, 4.0, 1e-12) == 0.5


def test_histogram_all_boundaries_and_nextafter() -> None:
    samples = np.array(
        [
            value
            for edge in HIST_EDGES
            for value in (
                np.nextafter(float(edge), -np.inf),
                float(edge),
                np.nextafter(float(edge), np.inf),
            )
        ]
    )
    counts = residual_histogram(samples)
    report = histogram_report(counts, samples.size)
    # Independent interval predicates test inclusivity and complete partition.
    membership = []
    for entry in report["bins"]:
        lo, hi = entry["lower"], entry["upper"]
        lower = (
            np.ones(samples.size, dtype=bool)
            if lo is None
            else (samples >= lo if entry["lower_inclusive"] else samples > lo)
        )
        upper = (
            np.ones(samples.size, dtype=bool)
            if hi is None
            else (samples <= hi if entry["upper_inclusive"] else samples < hi)
        )
        membership.append(lower & upper)
        assert entry["count"] == int(np.count_nonzero(lower & upper))
    assert np.all(np.sum(membership, axis=0) == 1)
    assert counts.sum() == samples.size
    assert residual_histogram(np.array([-0.01, 0.0, 0.01]))[8] == 3


def test_actual_production_read_fabdem_and_window_equivalence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows, cols = np.mgrid[:7, :9]
    raw = 10000.0 + rows * 123 + cols * 87
    raw[2, 2] = -9999
    source_path = raster(
        tmp_path / "source.tif", raw, nodata=-9999, transform=from_origin(500000, 7000000, 30, 30)
    )
    # Obtain B through the actual public production reader, not a new interpolator.
    actual_production = production.read_fabdem(source_path, vertical_scale=0.01)
    expected = np.asarray(actual_production.dem_base.values)
    grid = actual_production.target_grid
    target_path = raster(
        tmp_path / "target.tif",
        np.zeros(expected.shape),
        transform=rasterio.Affine(*grid.transform),
    )
    helper = production._read_preprocessed_fabdem_band
    calls = []

    def observed(**kwargs: Any) -> Any:
        calls.append(kwargs["target_grid"])
        return helper(**kwargs)

    monkeypatch.setattr(production, "_read_preprocessed_fabdem_band", observed)
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        base = ProductionBase(source, target, 0.01, False, False)
        for window in windows(target.width, target.height, 5):
            values, valid = base.read(window)
            r, c, h, w = (
                int(window.row_off),
                int(window.col_off),
                int(window.height),
                int(window.width),
            )
            np.testing.assert_allclose(
                values, expected[r : r + h, c : c + w], atol=2e-5, rtol=0, equal_nan=True
            )
            np.testing.assert_array_equal(valid, np.isfinite(expected[r : r + h, c : c + w]))
    assert len(calls) > 1
    assert max(g.pixel_count for g in calls) <= 25


def test_helper_analytic_plane_scale_round_and_zero_policy(tmp_path: Path) -> None:
    r, c = np.mgrid[:11, :11]
    source_path = raster(
        tmp_path / "source.tif",
        10000 + 300 * c + 600 * r,
        transform=from_origin(500000, 7000000, 30, 30),
    )
    target_path = raster(
        tmp_path / "target.tif", np.zeros((27, 27)), transform=from_origin(500030, 6999970, 10, 10)
    )
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        base = ProductionBase(source, target, 0.01, False, False)
        b, valid = base.read(Window(0, 0, 27, 27))
        rr, cc = np.mgrid[:27, :27]
        # Physical plane evaluated at pixel centers; expected from coordinates alone.
        expected = 100 + 0.1 * (30 + (cc + 0.5) * 10 - 15) + 0.2 * (30 + (rr + 0.5) * 10 - 15)
        np.testing.assert_allclose(b[2:-2, 2:-2], expected[2:-2, 2:-2], atol=2e-5, rtol=0)
        assert valid.all()
    source_path = raster(
        source_path, np.zeros((11, 11)), transform=from_origin(500000, 7000000, 30, 30)
    )
    with rasterio.open(source_path) as source, rasterio.open(target_path) as target:
        assert ProductionBase(source, target, 0.01, False, False).read(Window(0, 0, 3, 3))[1].all()
        assert (
            not ProductionBase(source, target, 0.01, True, False).read(Window(0, 0, 3, 3))[1].any()
        )


def test_reuse_terrain_classes_exact_boundaries() -> None:
    slope = np.array([0, 2, 5, 15, 30, np.nan], dtype=float)
    attrs = {
        "slope": slope,
        "curvature": np.array([-2, -1, 0, 1, 2, np.nan]),
        "roughness": np.array([0, 1, 2, 3, 4, np.nan]),
        "tpi_local": np.array([-1, -0.5, 0, 0.5, 1, np.nan]),
        "tpi_intermediate": np.array([-1, -1, -1, 0, 1, np.nan]),
        "elevation": np.array([0, 0, 1, 2, 3, np.nan]),
    }
    classes = classify_terrain(attrs, (-1, 1), (1, 3), 0.1)
    np.testing.assert_array_equal(classes["slope"], [0, 1, 2, 3, 4, np.nan])
    np.testing.assert_array_equal(classes["roughness"], [0, 0, 1, 1, 2, np.nan])
    np.testing.assert_array_equal(classes["curvature"], [0, 1, 1, 1, 2, np.nan])
    assert not classes["valley_like"][:5].any()
    attrs["curvature"] = np.full(6, 2.0)
    classes = classify_terrain(attrs, (-1, 1), (1, 3), 0.1)
    np.testing.assert_array_equal(classes["valley_like"][:5], [1, 1, 1, 0, 0])


def test_end_to_end_partial_blocks_extremes_rows_and_no_rasters(tmp_path: Path) -> None:
    c, q, source = inputs(tmp_path)
    before = {p: p.read_bytes() for p in (c, q, source)}
    with rasterio.open(c, "r+") as writer:
        values = np.full((9, 11), 103.0)
        values[-2] = -100
        values[-1] = -1000
        writer.write(values, 1)
    before[c] = c.read_bytes()
    report = diagnose_decomposition(
        c,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        block_size=4,
        sample_size=200,
        known_extremes=((8, 3), (2, 3)),
    )
    assert report["global_decomposition"]["count"] == 99
    assert report["interior_border_2"]["count"] == 35
    assert report["decomposition_closure"]["max_abs_error"] == 0
    assert report["base_reconstruction"]["status"] == "approximate"
    assert report["base_reconstruction"]["source_dem_sha256"]
    assert report["base_reconstruction"]["execution_evidence"] is None
    point = report["known_extremes_decomposition"][0]
    assert [point[k] for k in ("C", "Q", "B", "T", "I", "R")] == [-1000, 102, 100, -1102, -2, -1100]
    assert point["dominance"] == "residual_dominant"
    assert report["last_rows_negative_T_lt_minus_50"]["count"] == 22
    assert report["last_rows_decomposition"]["8"]["effective_residual"]["count_abs_gt_50"] == 11
    assert report["last_rows_decomposition"]["7"]["effective_residual"]["abs_P99"] == 200
    assert report["slope_decomposition"]["classes"][0]["count"] == 35
    assert report["roughness_decomposition"]["classes"][0]["count"] == 35
    assert report["curvature_decomposition"]["classes"][1]["count"] == 35
    assert report["valley_like_decomposition"]["classes"][0]["count"] == 35
    assert all(p.read_bytes() == content for p, content in before.items())
    assert not list((tmp_path / "out").glob("*.tif"))
    geojson = json.loads((tmp_path / "out/decomposition_blocks.geojson").read_text())
    assert len(geojson["features"]) == 9
    assert geojson["features"][-1]["properties"]["valid_count"] == 3
    assert geojson["crs"]["properties"]["name"] == "EPSG:32722"
    assert len(report["questions"]) == 16
    assert (
        json.loads((tmp_path / "out/decomposition_diagnosis.json").read_text(encoding="utf-8"))
        == report
    )


def test_source_zero_global_and_interior(tmp_path: Path) -> None:
    c, q, source = inputs(tmp_path)
    with rasterio.open(source, "r+") as writer:
        writer.write(np.zeros((81, 81)), 1)
    report = diagnose_decomposition(
        c,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        block_size=4,
        sample_size=100,
    )
    zero = report["source_zero_decomposition"]["source_dem_zero_interior"]
    assert zero["count"] == 35
    assert zero["mean_abs_I"] == 102
    assert zero["mean_abs_R"] == 103
    assert zero["pct_R_exact_zero"] == 0
    assert zero["pct_abs_R_gt_0_01"] == 100
    assert report["source_zero_decomposition"]["source_dem_nonzero_global"]["count"] == 0


def test_windowed_processing_reads_and_sampling_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = rasterio.open
    observed_windows = []

    class Guard:
        def __init__(self, dataset: Any) -> None:
            self.dataset = dataset

        def __getattr__(self, key: str) -> Any:
            return getattr(self.dataset, key)

        def __enter__(self) -> Guard:
            return self

        def __exit__(self, *args: Any) -> None:
            self.dataset.close()

        def read(self, *args: Any, **kwargs: Any) -> Any:
            window = kwargs.get("window")
            assert window is not None, "Full raster materialization is forbidden"
            observed_windows.append(window)
            return self.dataset.read(*args, **kwargs)

        def read_masks(self, *args: Any, **kwargs: Any) -> Any:
            assert kwargs.get("window") is not None
            return self.dataset.read_masks(*args, **kwargs)

    def guarded(*args: Any, **kwargs: Any) -> Any:
        dataset = original(*args, **kwargs)
        return dataset if len(args) > 1 and args[1] != "r" else Guard(dataset)

    monkeypatch.setattr(rasterio, "open", guarded)
    report = run(tmp_path)
    assert observed_windows
    assert report["terrain_method"]["max_source_patch_pixels"] < 81 * 81
    assert (
        report["global_decomposition"]["effective_residual"]["distribution"]["sample_size"] <= 100
    )
    stats = DecompositionSummary(3, 42, 0.01)
    for _ in range(4):
        values = np.arange(100.0)
        stats.update(2 * values, values, values)
    assert stats.components["R"].stats.sample.size == 3
    assert stats.report()["count"] == 400


def test_optional_rasters_nodata_and_metrics_preserved(tmp_path: Path) -> None:
    c, q, source = inputs(tmp_path)
    with rasterio.open(c, "r+") as writer:
        values = np.full((9, 11), 103.0)
        values[0, 0] = np.nan
        writer.write(values, 1)
    options: dict[str, Any] = {
        "source_dem_vertical_scale": 0.01,
        "block_size": 4,
        "sample_size": 100,
    }
    a = diagnose_decomposition(c, q, source, tmp_path / "a", **options)
    b = diagnose_decomposition(
        c,
        q,
        source,
        tmp_path / "b",
        **options,
        write_bilinear_base_raster=True,
        write_effective_residual_raster=True,
        write_interpolation_component_raster=True,
    )
    assert a["global_decomposition"] == b["global_decomposition"]
    assert a["global_decomposition"]["count"] == 98
    for name, value in (
        ("production_bilinear_base", 100),
        ("effective_deepdem_residual", 3),
        ("interpolation_component", -2),
    ):
        with rasterio.open(tmp_path / f"b/{name}.tif") as dataset:
            assert dataset.dtypes == ("float32",)
            assert np.isnan(dataset.nodata)
            assert dataset.profile["tiled"]
            assert dataset.profile["compress"] == "deflate"
            assert np.isnan(dataset.read(1, window=Window(0, 0, 1, 1))[0, 0])
            assert dataset.read(1, window=Window(1, 1, 1, 1))[0, 0] == value


def test_no_exact_claim_and_safe_failure_without_outputs(tmp_path: Path) -> None:
    c, q, source = inputs(tmp_path)
    with pytest.raises(ValueError, match="Exact production base cannot be established"):
        diagnose_decomposition(
            c,
            q,
            source,
            tmp_path / "out",
            source_dem_vertical_scale=0.01,
            require_exact_production_base=True,
        )
    assert not list((tmp_path / "out").iterdir())
    with pytest.raises(ValueError, match="original input"):
        diagnose_decomposition(c, q, q, tmp_path / "out", source_dem_vertical_scale=0.01)
    report = run(tmp_path)
    assert report["base_reconstruction"]["status"] == "approximate"
    with pytest.raises(ValueError, match="already exists"):
        diagnose_decomposition(c, q, source, tmp_path / "out", source_dem_vertical_scale=0.01)


@pytest.mark.parametrize("option", ["crs", "rotation", "downsample", "scale"])
def test_unsupported_base_geometry_blocked(tmp_path: Path, option: str) -> None:
    c, _, source_path = inputs(tmp_path)
    options: dict[str, Any] = {}
    if option == "crs":
        options["crs"] = "EPSG:3857"
    elif option == "rotation":
        options["transform"] = rasterio.Affine(10, 1, 500000, 0, -10, 7000000)
    elif option == "downsample":
        options["transform"] = from_origin(500000, 7000000, 100, 100)
    if options:
        c = raster(c, np.zeros((9, 11)), **options)
    with (
        rasterio.open(source_path) as source,
        rasterio.open(c) as target,
        pytest.raises(ValueError, match="blocked|scale"),
    ):
        ProductionBase(source, target, float("nan") if option == "scale" else 0.01, False, False)


def test_cli_defaults_and_required_scale(tmp_path: Path) -> None:
    c, q, source = inputs(tmp_path)
    command = [
        sys.executable,
        "scripts/diagnose_sr_decomposition.py",
        "--sr-path",
        str(c),
        "--baseline-path",
        str(q),
        "--source-dem-path",
        str(source),
        "--output-dir",
        str(tmp_path / "out"),
    ]
    assert subprocess.run(command, capture_output=True, check=False).returncode == 2
    result = subprocess.run(
        [*command, "--source-dem-vertical-scale", "0.01"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads((tmp_path / "out/decomposition_diagnosis.json").read_text())
    assert report["parameters"]["decomposition_equality_tolerance_m"] == 0.01
    assert not any(report["parameters"]["raster_flags"].values())


def test_known_extreme_values_synthetic() -> None:
    point = point_decomposition(22300, 15891, 304.50299072265625, 1557.43994140625, 1555.0, 0.01)
    assert point["T"] == -1252.9369506835938
    assert point["T"] == point["I"] + point["R"]
    assert point["dominance"] == "residual_dominant"
    point = point_decomposition(19961, 24909, 74.98544311523438, 21.84000015258789, 70, 0.01)
    assert point["T"] == 53.145442962646484
    assert point["dominance"] == "interpolation_dominant"


@pytest.mark.parametrize("tolerance", [-1.0, float("nan"), float("inf")])
def test_invalid_tolerance(tmp_path: Path, tolerance: float) -> None:
    with pytest.raises(ValueError, match="tolerance"):
        run(tmp_path, decomposition_equality_tolerance=tolerance)


def test_base_mask_exclusion_and_empty_failure(tmp_path: Path) -> None:
    c, q, source_path = inputs(tmp_path)
    with rasterio.open(source_path, "r+") as source:
        source.write_mask(np.zeros((81, 81), dtype="uint8"))
    with pytest.raises(ValueError, match="No eligible pixels"):
        diagnose_decomposition(
            c,
            q,
            source_path,
            tmp_path / "out",
            source_dem_vertical_scale=0.01,
            block_size=4,
            sample_size=100,
        )
    assert not list((tmp_path / "out").iterdir())
