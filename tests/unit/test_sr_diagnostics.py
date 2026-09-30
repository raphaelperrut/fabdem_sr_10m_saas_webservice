"""Synthetic offline checks for independent SR surface diagnostics."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from dtm_sr.infrastructure.raster.sr_diagnostics import (
    StreamingStatistics,
    compare_surfaces,
    windows,
    write_reports,
)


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
    assert len(reads) == 50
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
def test_invalid_parameters(tmp_path: Path, parameters: dict[str, int]) -> None:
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
