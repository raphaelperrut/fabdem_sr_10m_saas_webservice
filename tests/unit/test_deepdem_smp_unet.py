"""Tests for the DeepDEM SMP U-Net ResNet34 adapter."""

from __future__ import annotations

import json
import sys
from typing import cast
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import torch

from dtm_sr.application import ModelInput
from dtm_sr.application.model_contracts import EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
from dtm_sr.domain import GridSpec
from dtm_sr.ml import (
    DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
    DeepDEMSMPUnetConfig,
    PyTorchModelRunner,
    PyTorchModelRunnerConfig,
    build_deepdem_smp_unet,
    load_deepdem_smp_unet_checkpoint,
)

EXPECTED_ACCEPTED_DEEPDEM_SHA256 = (
    "47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd"
)


class FakeSMPUnet(torch.nn.Module):
    """Small torch module with the same constructor contract as smp.Unet."""

    def __init__(
        self,
        *,
        encoder_name: str,
        encoder_weights: str | None,
        in_channels: int,
        classes: int,
        decoder_channels: tuple[int, ...],
    ) -> None:
        super().__init__()
        self.encoder_name = encoder_name
        self.encoder_weights = encoder_weights
        self.in_channels = in_channels
        self.classes = classes
        self.decoder_channels = decoder_channels
        self.projection = torch.nn.Conv2d(in_channels, classes, kernel_size=1)

    def forward(self, tensor: torch.Tensor) -> torch.Tensor:
        return cast(torch.Tensor, self.projection(tensor))


def _install_fake_smp(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        sys.modules,
        "segmentation_models_pytorch",
        SimpleNamespace(Unet=FakeSMPUnet),
    )


def _write_lightning_checkpoint(path: Path) -> None:
    model = build_deepdem_smp_unet(DeepDEMSMPUnetConfig())
    state_dict = {
        f"model.{key}": value.detach().clone() for key, value in model.state_dict().items()
    }
    torch.save(
        {
            "epoch": 15,
            "global_step": 195,
            "pytorch-lightning_version": "2.5.5",
            "state_dict": state_dict,
        },
        path,
    )


def _grid(*, width: int, height: int) -> GridSpec:
    return GridSpec(
        crs="EPSG:31983",
        transform=(10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0),
        width=width,
        height=height,
        resolution=(10.0, 10.0),
    )


def _model_input(*, width: int, height: int) -> ModelInput:
    values = tuple(
        tuple(tuple(float(channel_index) for _ in range(width)) for _ in range(height))
        for channel_index, _ in enumerate(EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER)
    )
    return ModelInput(
        schema_version="1.0.0",
        model_id="deepdem-fabdem-s2-v0",
        model_version="0.1.0-experimental",
        target_grid=_grid(width=width, height=height),
        values=values,
        channel_order=EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER,
    )


def _runner(checkpoint_path: Path) -> PyTorchModelRunner:
    return PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=checkpoint_path,
            device="cpu",
            architecture=DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
        )
    )


def test_deepdem_smp_unet_loads_checkpoint_state_dict(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_smp(monkeypatch)
    checkpoint_path = tmp_path / "deepdem_model.ckpt"
    _write_lightning_checkpoint(checkpoint_path)

    result = load_deepdem_smp_unet_checkpoint(checkpoint_path, device="cpu")

    assert isinstance(result.model, FakeSMPUnet)
    assert result.metadata["architecture"] == DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE
    assert result.metadata["encoder"] == "resnet34"
    assert result.metadata["decoder_channels"] == [256, 128, 64, 32, 16]
    assert result.metadata["input_channels"] == 7
    assert result.metadata["output_channels"] == 1
    assert result.metadata["missing_keys"] == []
    assert result.metadata["unexpected_keys"] == []
    assert result.metadata["state_dict_prefix_removed"] == "model."


def test_deepdem_runner_predicts_1x1xhxw(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_smp(monkeypatch)
    checkpoint_path = tmp_path / "deepdem_model.ckpt"
    _write_lightning_checkpoint(checkpoint_path)

    output = _runner(checkpoint_path).predict(_model_input(width=64, height=64))

    assert output.shape == (64, 64)
    assert output.metadata["input_tensor_shape"] == (1, 7, 64, 64)
    assert output.metadata["output_tensor_shape"] == (1, 1, 64, 64)
    assert output.metadata["architecture"] == DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE
    assert output.metadata["checkpoint_hash"] == output.metadata["checkpoint_sha256"]
    assert output.metadata["device"] == "cpu"


def test_deepdem_runner_preserves_spatial_shape_for_96(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_smp(monkeypatch)
    checkpoint_path = tmp_path / "deepdem_model.ckpt"
    _write_lightning_checkpoint(checkpoint_path)

    output = _runner(checkpoint_path).predict(_model_input(width=96, height=96))

    assert output.shape == (96, 96)
    assert output.metadata["output_tensor_shape"] == (1, 1, 96, 96)


def test_deepdem_checkpoint_hash_matches_model_card() -> None:
    model_card_path = Path("docs/model_cards/deepdem-fabdem-s2-v0.json")
    model_card: dict[str, Any] = json.loads(model_card_path.read_text())

    assert model_card["checkpoint"]["sha256_expected"] == EXPECTED_ACCEPTED_DEEPDEM_SHA256
    assert model_card["checkpoint"]["sha256_status"] == "accepted"
    assert model_card["architecture"] == {
        "name": DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
        "library": "segmentation-models-pytorch",
        "class": "segmentation_models_pytorch.Unet",
        "encoder_name": "resnet34",
        "encoder_weights": None,
        "input_channels": 7,
        "output_channels": 1,
        "decoder_channels": [256, 128, 64, 32, 16],
    }
