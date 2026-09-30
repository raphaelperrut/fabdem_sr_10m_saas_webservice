"""Synthetic contract experiments; no network, production modules or real weights.

Run as a script with --output-path to retain the same numerical evidence tested
by pytest. Gaussian filtering here is a test-only discrete reference, not a new
pipeline implementation or an assertion about actual training rasters.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest
import rasterio
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

Array = npt.NDArray[np.float64]


def mask_experiment() -> dict[str, Any]:
    valid = np.array([[True, False], [True, True]])
    current = valid.astype("float64")
    notebook = (~valid).astype("float64")
    # Fixed illustrative correction. No call to a neural network.
    correction = np.array([[1.0, 100.0], [-2.0, 3.0]])
    return {
        "validity": valid.tolist(),
        "one_means_valid": current.tolist(),
        "one_means_nodata": notebook.tolist(),
        "changed_fraction": float(np.mean(current != notebook)),
        "correct_valid_mean": float(correction[valid].mean()),
        "inverted_selection_mean": float(correction[~valid].mean()),
        "correct_valid_count": int(valid.sum()),
        "inverted_selection_count": int((~valid).sum()),
    }


def spectral_experiment() -> dict[str, Any]:
    dn = np.array([2000.0, 1500.0, 1000.0, 6000.0])  # R,G,B,NIR
    reflectance = dn * 0.0001
    ratio_dn = (dn[3] - dn[0]) / (dn[3] + dn[0])
    ratio_reflectance = (reflectance[3] - reflectance[0]) / (reflectance[3] + reflectance[0])
    nir_unsigned = np.array([1000], dtype="uint16")
    red_unsigned = np.array([2000], dtype="uint16")
    return {
        "channel_order": ["R", "G", "B", "NIR"],
        "dn": dn.tolist(),
        "reflectance": reflectance.tolist(),
        "input_scale_ratio": (dn / reflectance).tolist(),
        "ndvi_float_dn": float(ratio_dn),
        "ndvi_float_reflectance": float(ratio_reflectance),
        "unsigned_ndvi_expression": float(
            ((nir_unsigned - red_unsigned) / (nir_unsigned + red_unsigned + 1e-10))[0]
        ),
        "signed_float_ndvi_expression": float(
            (
                (nir_unsigned.astype("float64") - red_unsigned)
                / (nir_unsigned.astype("float64") + red_unsigned + 1e-10)
            )[0]
        ),
    }


def gaussian_reference(values: Array, sigma: float = 5.0) -> Array:
    """Separable normalized Gaussian, truncate=4, half-sample symmetric edges."""
    radius = int(4 * sigma + 0.5)
    positions = np.arange(-radius, radius + 1, dtype="float64")
    weights = np.exp(-0.5 * (positions / sigma) ** 2)
    weights /= weights.sum()
    result = values.copy()
    for axis in (0, 1):
        padding = [(0, 0), (0, 0)]
        padding[axis] = (radius, radius)
        padded = np.pad(result, padding, mode="symmetric")
        result = np.apply_along_axis(
            lambda row: np.convolve(row, weights, mode="valid"), axis, padded
        )
    return result


def composition_experiment() -> dict[str, Any]:
    coarse = np.full((5, 5), 100.0)
    coarse[2, 2] = 110.0
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff",
            count=1,
            width=5,
            height=5,
            dtype="float64",
            crs="EPSG:31983",
            transform=from_origin(500000, 7400000, 30, 30),
        ) as ds:
            ds.write(coarse, 1)
        with memory.open() as ds:
            bilinear = ds.read(1, out_shape=(15, 15), resampling=Resampling.bilinear)
    trend = gaussian_reference(bilinear)
    fixed_residual = np.full((15, 15), 1.25)
    composed_bilinear = bilinear + fixed_residual
    composed_trend = trend + fixed_residual
    delta = composed_bilinear - composed_trend
    return {
        "fixture": "5x5 at 100, central pixel 110; 3x bilinear resampling; no invalid pixels",
        "gaussian": {"sigma": 5, "truncate": 4, "boundary": "half_sample_symmetric"},
        "fixed_synthetic_residual": 1.25,
        "bilinear_center": float(bilinear[7, 7]),
        "trend_center": float(trend[7, 7]),
        "composed_bilinear_center": float(composed_bilinear[7, 7]),
        "composed_trend_center": float(composed_trend[7, 7]),
        "surface_difference_mae": float(np.abs(delta).mean()),
        "surface_difference_max_abs": float(np.abs(delta).max()),
        "cancellation_identity_max_abs": float(np.abs(delta - (bilinear - trend)).max()),
    }


def persistence_experiment(dtype: str) -> dict[str, Any]:
    residual = np.array([[-2.75, -0.25, 0.0, 0.25, 2.75]], dtype="float64")
    with MemoryFile() as memory:
        # Emulate the notebook's inheritance of dtype/nodata from a S2 profile.
        profile = {
            "driver": "GTiff",
            "count": 4,
            "width": 5,
            "height": 1,
            "dtype": dtype,
            "nodata": 0,
            "crs": "EPSG:31983",
            "transform": from_origin(500000, 7400000, 10, 10),
        }
        target_profile = dict(profile)
        target_profile["count"] = 1
        with memory.open(**target_profile) as ds:
            ds.write(residual, 1)  # Deliberately pass floats to the requested disk dtype.
        with memory.open() as ds:
            stored = ds.read(1)
            valid = ds.read_masks(1) > 0
            read_as_float = stored.astype("float32")  # Dataset conversion after IO.
    return {
        "dtype": dtype,
        "input": residual.ravel().tolist(),
        "stored": stored.ravel().tolist(),
        "read_then_float32": read_as_float.ravel().tolist(),
        "valid_under_inherited_nodata_zero": valid.ravel().tolist(),
        "max_abs_difference": float(np.abs(read_as_float - residual).max()),
    }


def experiment_report() -> dict[str, Any]:
    return {
        "schema_version": "deepdem-synthetic-contract-experiments.v1",
        "synthetic_only": True,
        "checkpoint_loaded": False,
        "software": {
            "numpy": np.__version__,
            "rasterio": rasterio.__version__,
            "gdal": rasterio.__gdal_version__,
        },
        "mask": mask_experiment(),
        "spectral": spectral_experiment(),
        "composition": composition_experiment(),
        "persistence": [
            persistence_experiment(dtype) for dtype in ("float32", "float64", "int16", "uint16")
        ],
        "limitations": [
            "Numbers demonstrate synthetic encoding/composition differences, "
            "not checkpoint output.",
            "Actual training dtype, units and normalization cannot be recovered "
            "from these fixtures.",
            "Integer conversion observations apply to the recorded NumPy/Rasterio/GDAL versions.",
        ],
    }


def test_polarity_inverts_every_pixel_and_changes_selection() -> None:
    result = mask_experiment()
    assert result["changed_fraction"] == 1
    assert result["correct_valid_mean"] == pytest.approx(2 / 3)
    assert result["inverted_selection_mean"] == 100
    assert result["correct_valid_count"] == 3
    assert result["inverted_selection_count"] == 1
    assert np.array_equal(1 - np.asarray(result["one_means_valid"]), result["one_means_nodata"])


def test_dn_reflectance_scale_and_ndvi_invariance_for_floats() -> None:
    result = spectral_experiment()
    assert result["reflectance"] == pytest.approx([0.2, 0.15, 0.1, 0.6])
    assert result["input_scale_ratio"] == pytest.approx([10000] * 4)
    assert result["ndvi_float_dn"] == pytest.approx(0.5)
    assert result["ndvi_float_reflectance"] == pytest.approx(0.5)


def test_unsigned_ndvi_can_leave_physical_range() -> None:
    result = spectral_experiment()
    assert result["unsigned_ndvi_expression"] > 1
    assert result["signed_float_ndvi_expression"] == pytest.approx(-1 / 3)


def test_changing_only_composition_base_changes_final_elevation() -> None:
    result = composition_experiment()
    assert result["bilinear_center"] == 110
    assert result["composed_bilinear_center"] == 111.25
    assert result["trend_center"] < result["bilinear_center"]
    assert result["surface_difference_mae"] > 0.1
    assert result["surface_difference_max_abs"] > 5
    assert result["cancellation_identity_max_abs"] < 1e-12


def test_gaussian_reference_constant_and_impulse() -> None:
    np.testing.assert_allclose(gaussian_reference(np.full((15, 15), 100.0)), 100.0)
    impulse = np.zeros((81, 81))
    impulse[40, 40] = 1
    smoothed = gaussian_reference(impulse)
    positions = np.arange(-20, 21)
    kernel = np.exp(-0.5 * (positions / 5) ** 2)
    kernel /= kernel.sum()
    assert smoothed.sum() == pytest.approx(1)
    assert smoothed[40, 40] == pytest.approx(kernel[20] ** 2)
    np.testing.assert_allclose(smoothed, smoothed[::-1, ::-1])


@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_float_persistence_preserves_signed_fractions_but_nodata_masks_zero(dtype: str) -> None:
    result = persistence_experiment(dtype)
    assert result["stored"] == result["input"]
    assert result["max_abs_difference"] == 0
    assert result["valid_under_inherited_nodata_zero"] == [True, True, False, True, True]


def test_signed_integer_persistence_loses_fractions_before_float_conversion() -> None:
    result = persistence_experiment("int16")
    assert result["stored"] == [-2, 0, 0, 0, 2]
    assert result["read_then_float32"] == [-2, 0, 0, 0, 2]
    assert result["max_abs_difference"] == 0.75
    assert result["valid_under_inherited_nodata_zero"] == [True, False, False, False, True]


def test_unsigned_persistence_cannot_preserve_negative_residual() -> None:
    result = persistence_experiment("uint16")
    # Do not require a portable wrap-vs-clamp policy for out-of-range conversion.
    assert result["stored"] != result["input"]
    assert min(result["stored"]) >= 0
    assert result["read_then_float32"][0] != result["input"][0]
    assert result["stored"][1:4] == [0, 0, 0]
    assert result["stored"][4] == 2


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-path", type=Path, required=True)
    path = parser.parse_args().output_path
    report = experiment_report()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(path.resolve())


if __name__ == "__main__":
    main()
