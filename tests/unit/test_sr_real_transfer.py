"""I16A controls: physical units, masks, frozen rejection, inference and receipts."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
import torch
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
transfer = importlib.import_module("evaluate_sr_real_transfer")


def grid(shape):
    return {
        "crs": "EPSG:3857",
        "transform": [10, 0, 0, 0, -10, 1000],
        "width": shape[1],
        "height": shape[0],
        "resolution": [10, 10],
    }


def test_scale_masks_before_division_and_preserves_zero():
    raw = np.array([0, 123456, -12345, -9999, np.inf], dtype=np.float32)
    result = transfer.scale_raw(raw, np.array([True, True, True, False, False]))
    np.testing.assert_array_equal(result[:3], np.array([0, 1234.56, -123.45], np.float32))
    assert np.isnan(result[3:]).all()
    assert result.dtype == np.float32


def test_real_base_bilinear_mask_and_single_scale(tmp_path):
    source = tmp_path / "source.tif"
    raw = np.array([[10000, 20000, 30000], [10000, -9999, 30000], [10000, 20000, 30000]], np.int32)
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        height=3,
        width=3,
        count=1,
        dtype="int32",
        crs="EPSG:3857",
        transform=Affine(30, 0, 0, 0, -30, 90),
        nodata=-9999,
    ) as dst:
        dst.write(raw, 1)
    target = grid((9, 9))
    target["transform"] = [10, 0, 0, 0, -10, 90]
    base, valid = transfer.real_base(source, target)
    assert base[1, 1] == 100
    assert base[1, 7] == 300
    assert not valid[4, 4]
    assert np.isnan(base[4, 4])
    assert base[1, 3] > 100
    assert base[1, 3] < 200


def test_train_normalization_does_not_standardize_channel7():
    inputs = np.zeros((7, 2, 3), dtype=np.float32)
    inputs[:6] = np.asarray(transfer.training.MEAN, np.float32)[:, None, None]
    inputs[6] = 1
    inputs[6, 0, 0] = 0
    inputs[:6, 0, 0] = -9999
    normalized = transfer.normalize(inputs)
    assert np.all(normalized[:6] == 0)
    np.testing.assert_array_equal(normalized[6], inputs[6])


def test_ndvi_uses_reflectance_epsilon_without_clip():
    red, nir = np.array([-0.2], np.float32), np.array([0.3], np.float32)
    actual = transfer.training.design.ndvi(red, nir)
    expected = (nir - red) / (nir + red + np.float32(1e-6))
    np.testing.assert_array_equal(actual, expected)
    assert actual[0] > 1


def test_compose_meters_no_rounding_and_no_invalid_infill():
    base = np.array([[100.123, np.nan]])
    residual = np.array([[0.123456789, 40]])
    sr, rejected = transfer.compose(base, residual, np.array([[True, False]]))
    assert sr[0, 0] == base[0, 0] + residual[0, 0]
    assert np.isnan(sr[0, 1])
    assert rejected == 0


@pytest.mark.parametrize("value", [50, -50, 50.00001, -50.00001])
def test_frozen_50m_rejection_is_not_clipping(value):
    result, count = transfer.compose(np.array([[100.0]]), np.array([[value]]), np.array([[True]]))
    assert count == int(abs(value) > 50)
    assert result[0, 0] == (100 if abs(value) > 50 else 100 + value)


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_nonfinite_valid_output_stops_interpretation(value):
    with pytest.raises(ValueError, match="FAIL_TECHNICAL_NONFINITE_OUTPUT"):
        transfer.compose(np.zeros((1, 1)), np.array([[value]]), np.ones((1, 1), bool))


class RecordingModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.calls = []

    def forward(self, x):
        self.calls.append((tuple(x.shape), torch.is_grad_enabled(), self.training))
        return torch.ones_like(x[:, :1]) * 0.5


def test_inference_eval_no_grad_units_partial_tiles_and_exact_repeat():
    model = RecordingModel().eval()
    x = np.zeros((7, 145, 147), np.float32)
    first, audit, tiles = transfer.infer(model, x)
    second, _, _ = transfer.infer(model, x)
    np.testing.assert_array_equal(first, second)
    np.testing.assert_allclose(first, 0.5 * transfer.training.SCALE, rtol=0, atol=1e-15)
    assert model.calls[0][0] == (1, 7, 144, 144)
    assert all(not grad and not train for _, grad, train in model.calls)
    assert audit["raw_rejected_contributions"] == 0
    control = transfer.deterministic_control(tiles, x.shape[1:])
    assert control["status"] == "PASS"
    assert control["max_abs_difference_m"] == 0


def test_infer_rejects_training_mode():
    with pytest.raises(ValueError, match="MODEL_NOT_EVAL"):
        transfer.infer(RecordingModel(), np.zeros((7, 3, 3), np.float32))


def test_product_contract_rejects_grid_and_mask_differences(tmp_path):
    valid = np.array([[True, False], [True, True]])
    path = tmp_path / "B0.tif"
    target = grid(valid.shape)
    transfer.write_tif(path, np.ones(valid.shape), target, valid)
    assert transfer.check_products([path], target, valid)["NODATA_MISMATCH_PIXELS"] == 0
    with pytest.raises(ValueError, match="PRODUCT_NODATA_MISMATCH"):
        transfer.check_products([path], target, np.ones(valid.shape, bool))
    with pytest.raises(ValueError, match="PRODUCT_GRID_MISMATCH"):
        transfer.check_products([path], {**target, "crs": "EPSG:32722"}, valid)
    with pytest.raises(ValueError, match="REFUSE_OVERWRITE"):
        transfer.write_tif(path, np.ones(valid.shape), target, valid)


def test_difference_is_product_difference_not_truth():
    result = transfer.difference(np.array([1.0, 3.0, np.nan]), np.array([0.0, 1.0, np.nan]))
    assert result["MAE"] == 1.5
    assert result["RMSE"] == np.sqrt(2.5)
    assert result["max_abs"] == 2


def test_residual_exceedances_include_unhidden_50m():
    result = transfer.stats(np.array([0.0, 50.0, 51.0]))
    assert result["exceedance_fraction_m"]["50"] == 1 / 3
    assert result["max"] == 51


def test_frozen_hydro_gate_detects_new_robust_sink():
    base = np.array([[10.0, 11.0, 12.0], [9.0, 10.0, 11.0], [8.0, 9.0, 10.0]])
    # All eight differences must be robust to count: avoid equal-height neighbors.
    base[0, 0], base[2, 2] = 10.5, 10.5
    candidate = base.copy()
    candidate[1, 1] = 0
    result = transfer.frozen.hydrology_gate(base, candidate, 0.01, np.zeros((3, 3), bool))
    assert result["status"] == "FAIL"
    assert result["new_robust_pits"] == 1
    assert result["robust_downslope_loss"] == 1


def test_receipt_detects_mtime_changes_without_rewriting(tmp_path):
    path = tmp_path / "evidence.json"
    path.write_text("{}")
    item = transfer.receipt(path)
    before = path.stat().st_mtime_ns
    transfer.check_receipt(item)
    assert path.stat().st_mtime_ns == before
    path.write_text('{"changed":true}')
    with pytest.raises(ValueError, match="CHANGED_BYTES"):
        transfer.check_receipt(item)


def test_missing_rois_never_pass():
    result = transfer.build_decision([])
    assert result["I16A_STATUS"] == "FAIL"
    assert result["COMPLETED_ROI_COUNT"] == 0
    assert result["NEXT_STAGE"] == "S02_I16A_TRANSFER_FAILURE_DIAGNOSIS"
    assert result["REFERENCE_VALUES_BLINDED"]


def test_checkpoint_step_metadata_respects_both_frozen_serializations():
    assert transfer.checkpoint_position({"epoch": 30, "optimizer_steps": 2280}, "M1") == {
        "epoch": 30,
        "global_step": 2280,
    }
    assert transfer.checkpoint_position({"epoch": 49, "global_step": 3724}, "M2") == {
        "epoch": 49,
        "global_step": 3724,
    }


def test_nonfinite_decision_has_required_special_status():
    decision = transfer.build_decision([], "FAIL_TECHNICAL_NONFINITE_OUTPUT")
    assert decision["I16A_STATUS"] == "FAIL_TECHNICAL_NONFINITE_OUTPUT"
    assert decision["TRANSFER_STATUS"] == "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID"


def test_verify_is_read_only_without_models_network_or_raster(tmp_path, monkeypatch, capsys):
    def forbidden(*_args, **_kwargs):
        pytest.fail("verify attempted inference, raster access, network or a write")

    def save(name, data):
        transfer.write(tmp_path / name, data)

    save("decision.json", transfer.build_decision([]))
    save("preservation_before.json", [])
    save("authentication.json", {"evidence": []})
    files = [transfer.receipt(p) for p in tmp_path.iterdir()]
    save("final_seal.json", {"files": files})
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    monkeypatch.setattr(transfer, "authenticate_head", lambda: None)
    monkeypatch.setattr(transfer, "load_models", forbidden)
    monkeypatch.setattr(transfer, "infer", forbidden)
    monkeypatch.setattr(transfer.corpus, "search_items", forbidden)
    monkeypatch.setattr(transfer.rasterio, "open", forbidden)
    monkeypatch.setattr(transfer, "write", forbidden)
    assert transfer.verify(tmp_path) == 0
    after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    assert before == after
    assert '"writes": 0' in capsys.readouterr().out
