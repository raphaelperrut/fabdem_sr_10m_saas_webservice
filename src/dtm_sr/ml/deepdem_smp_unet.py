"""DeepDEM SMP U-Net ResNet34 adapter for Lightning ``state_dict`` checkpoints."""

from __future__ import annotations

import hashlib
import importlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode

DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE = "deepdem-smp-unet-resnet34"
DEEPDEM_ENCODER_NAME = "resnet34"
DEEPDEM_INPUT_CHANNELS = 7
DEEPDEM_OUTPUT_CHANNELS = 1
DEEPDEM_DECODER_CHANNELS = (256, 128, 64, 32, 16)
DEEPDEM_STATE_DICT_PREFIX = "model."


@dataclass(frozen=True, slots=True)
class DeepDEMSMPUnetConfig:
    """Configuration for the accepted DeepDEM SMP U-Net checkpoint layout."""

    architecture: str = DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE
    encoder_name: str = DEEPDEM_ENCODER_NAME
    encoder_weights: str | None = None
    input_channels: int = DEEPDEM_INPUT_CHANNELS
    output_channels: int = DEEPDEM_OUTPUT_CHANNELS
    decoder_channels: tuple[int, ...] = DEEPDEM_DECODER_CHANNELS
    lightning_state_dict_key: str = "state_dict"
    state_dict_prefix: str = DEEPDEM_STATE_DICT_PREFIX
    strict: bool = True

    def __post_init__(self) -> None:
        if self.architecture != DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE:
            raise _model_load_error(
                "Unsupported DeepDEM architecture.",
                {
                    "architecture": self.architecture,
                    "supported_architecture": DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
                },
            )
        if not self.encoder_name.strip():
            raise _model_load_error("DeepDEM encoder name must not be empty.", {})
        if self.input_channels <= 0:
            raise _model_load_error(
                "DeepDEM input channel count must be positive.",
                {"input_channels": self.input_channels},
            )
        if self.output_channels <= 0:
            raise _model_load_error(
                "DeepDEM output channel count must be positive.",
                {"output_channels": self.output_channels},
            )
        if not self.decoder_channels:
            raise _model_load_error("DeepDEM decoder_channels must not be empty.", {})
        if any(channel <= 0 for channel in self.decoder_channels):
            raise _model_load_error(
                "DeepDEM decoder_channels must contain only positive integers.",
                {"decoder_channels": self.decoder_channels},
            )

    def as_metadata(self) -> dict[str, object]:
        """Return stable architecture metadata for model outputs and smoke reports."""
        return {
            "architecture": self.architecture,
            "encoder": self.encoder_name,
            "encoder_weights": self.encoder_weights,
            "decoder_channels": list(self.decoder_channels),
            "input_channels": self.input_channels,
            "output_channels": self.output_channels,
        }


def build_deepdem_smp_unet(config: DeepDEMSMPUnetConfig | None = None) -> Any:
    """Build the SMP U-Net ResNet34 architecture expected by ``deepdem_model.ckpt``."""
    resolved_config = config or DeepDEMSMPUnetConfig()
    smp = _import_segmentation_models_pytorch()
    try:
        return smp.Unet(
            encoder_name=resolved_config.encoder_name,
            encoder_weights=resolved_config.encoder_weights,
            in_channels=resolved_config.input_channels,
            classes=resolved_config.output_channels,
            decoder_channels=resolved_config.decoder_channels,
        )
    except Exception as exc:  # pragma: no cover - external dependency surface
        raise _model_load_error(
            "Unable to build DeepDEM SMP U-Net architecture.",
            resolved_config.as_metadata(),
        ) from exc


@dataclass(frozen=True, slots=True)
class DeepDEMCheckpointLoadResult:
    """Result of reconstructing DeepDEM and loading a Lightning state_dict."""

    model: Any
    metadata: Mapping[str, object]


def load_deepdem_smp_unet_checkpoint(
    checkpoint_path: Path,
    *,
    device: str = "cpu",
    config: DeepDEMSMPUnetConfig | None = None,
) -> DeepDEMCheckpointLoadResult:
    """Build DeepDEM and load a PyTorch Lightning checkpoint ``state_dict`` strictly."""
    resolved_config = config or DeepDEMSMPUnetConfig()
    resolved_checkpoint = _resolve_existing_checkpoint(checkpoint_path)
    torch = _import_torch()
    raw_checkpoint = _torch_load(torch, resolved_checkpoint, device)
    raw_state_dict = _extract_lightning_state_dict(raw_checkpoint, config=resolved_config)
    model_state_dict = strip_state_dict_prefix(
        raw_state_dict,
        prefix=resolved_config.state_dict_prefix,
    )
    model = build_deepdem_smp_unet(resolved_config)
    try:
        incompatible_keys = model.load_state_dict(
            model_state_dict,
            strict=False,
        )
    except Exception as exc:
        raise _model_load_error(
            "DeepDEM checkpoint is incompatible with the SMP U-Net ResNet34 architecture.",
            {
                **resolved_config.as_metadata(),
                "checkpoint_path": str(resolved_checkpoint),
                "checkpoint_sha256": checkpoint_sha256(resolved_checkpoint),
                "state_dict_key_count": len(model_state_dict),
                "action": (
                    "Verify that the checkpoint is the accepted Lightning state_dict for "
                    "segmentation_models_pytorch.Unet(resnet34, in_channels=7, classes=1)."
                ),
            },
        ) from exc

    missing_keys = tuple(str(key) for key in getattr(incompatible_keys, "missing_keys", ()))
    unexpected_keys = tuple(str(key) for key in getattr(incompatible_keys, "unexpected_keys", ()))
    if resolved_config.strict and (missing_keys or unexpected_keys):
        raise _model_load_error(
            "DeepDEM checkpoint key validation failed.",
            {
                **resolved_config.as_metadata(),
                "checkpoint_path": str(resolved_checkpoint),
                "checkpoint_sha256": checkpoint_sha256(resolved_checkpoint),
                "missing_keys": list(missing_keys),
                "unexpected_keys": list(unexpected_keys),
                "action": (
                    "Use the accepted deepdem_model.ckpt or update the adapter architecture "
                    "only after a model-card change."
                ),
            },
        )

    try:
        model.to(device)
        model.eval()
    except Exception as exc:  # pragma: no cover - defensive boundary around external model
        raise _model_load_error(
            "Loaded DeepDEM model does not support to(device)/eval().",
            {"checkpoint_path": str(resolved_checkpoint), "device": device},
        ) from exc

    sha256 = checkpoint_sha256(resolved_checkpoint)
    return DeepDEMCheckpointLoadResult(
        model=model,
        metadata={
            **resolved_config.as_metadata(),
            "checkpoint_sha256": sha256,
            "checkpoint_hash_sha256": sha256,
            "checkpoint_hash": sha256,
            "checkpoint_size_bytes": resolved_checkpoint.stat().st_size,
            "checkpoint_path": str(resolved_checkpoint),
            "device": device,
            "raw_checkpoint_type": type(raw_checkpoint).__name__,
            "checkpoint_keys": _checkpoint_keys(raw_checkpoint),
            "checkpoint_has_executable_model": False,
            "lightning_state_dict_key": resolved_config.lightning_state_dict_key,
            "state_dict_prefix_removed": resolved_config.state_dict_prefix,
            "state_dict_key_count": len(model_state_dict),
            "missing_keys": [],
            "unexpected_keys": [],
            "load_strict": resolved_config.strict,
        },
    )


def strip_state_dict_prefix(
    state_dict: Mapping[str, Any],
    *,
    prefix: str = DEEPDEM_STATE_DICT_PREFIX,
) -> dict[str, Any]:
    """Remove the Lightning module prefix from every state_dict key."""
    stripped: dict[str, Any] = {}
    missing_prefix: list[str] = []
    for key, value in state_dict.items():
        normalized_key = str(key)
        if prefix and normalized_key.startswith(prefix):
            stripped[normalized_key.removeprefix(prefix)] = value
        else:
            stripped[normalized_key] = value
            if prefix:
                missing_prefix.append(normalized_key)
    if missing_prefix:
        raise _model_load_error(
            "DeepDEM Lightning state_dict contains keys without the expected prefix.",
            {
                "expected_prefix": prefix,
                "sample_keys_without_prefix": missing_prefix[:10],
                "action": (
                    "Verify the checkpoint state_dict namespace or configure the correct prefix."
                ),
            },
        )
    return stripped


def checkpoint_sha256(path: Path) -> str:
    """Calculate SHA256 for a checkpoint file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_lightning_state_dict(
    raw_checkpoint: object,
    *,
    config: DeepDEMSMPUnetConfig,
) -> Mapping[str, Any]:
    if not isinstance(raw_checkpoint, Mapping):
        raise _model_load_error(
            "DeepDEM checkpoint must be a PyTorch Lightning mapping with a state_dict entry.",
            {"checkpoint_type": type(raw_checkpoint).__name__},
        )
    raw_state_dict = raw_checkpoint.get(config.lightning_state_dict_key)
    if not isinstance(raw_state_dict, Mapping):
        raise _model_load_error(
            "DeepDEM checkpoint does not contain a valid Lightning state_dict.",
            {
                "checkpoint_keys": _checkpoint_keys(raw_checkpoint),
                "expected_key": config.lightning_state_dict_key,
                "action": "Use the accepted Lightning checkpoint deepdem_model.ckpt.",
            },
        )
    return raw_state_dict


def _checkpoint_keys(raw_checkpoint: object) -> list[str]:
    if not isinstance(raw_checkpoint, Mapping):
        return []
    return sorted(str(key) for key in raw_checkpoint)


def _resolve_existing_checkpoint(checkpoint_path: Path) -> Path:
    resolved = checkpoint_path.expanduser().resolve()
    if not resolved.exists():
        raise ApplicationError(
            ApplicationErrorCode.MODEL_NOT_FOUND,
            "Model checkpoint file was not found.",
            {"checkpoint_path": str(resolved)},
            retryable=False,
        )
    if not resolved.is_file():
        raise ApplicationError(
            ApplicationErrorCode.MODEL_NOT_FOUND,
            "Model checkpoint path is not a file.",
            {"checkpoint_path": str(resolved)},
            retryable=False,
        )
    return resolved


def _torch_load(torch: Any, checkpoint_path: Path, device: str) -> object:
    try:
        return torch.load(  # nosec B614
            checkpoint_path,
            map_location=device,
            weights_only=False,
        )
    except TypeError:
        try:
            return torch.load(checkpoint_path, map_location=device)  # nosec B614
        except Exception as exc:  # pragma: no cover - external checkpoint formats vary
            raise _model_load_error(
                "Unable to load DeepDEM PyTorch checkpoint.",
                {"checkpoint_path": str(checkpoint_path), "device": device},
            ) from exc
    except Exception as exc:  # pragma: no cover - external checkpoint formats vary
        raise _model_load_error(
            "Unable to load DeepDEM PyTorch checkpoint.",
            {"checkpoint_path": str(checkpoint_path), "device": device},
        ) from exc


def _import_torch() -> Any:
    try:
        return importlib.import_module("torch")
    except ImportError as exc:
        raise _model_load_error(
            "PyTorch is not installed. Install the optional ml extra to use DeepDEM.",
            {"extra": "ml", "package": "torch"},
        ) from exc


def _import_segmentation_models_pytorch() -> Any:
    try:
        return importlib.import_module("segmentation_models_pytorch")
    except ImportError as exc:
        raise _model_load_error(
            (
                "segmentation-models-pytorch is not installed. "
                "Install the optional ml extra to use DeepDEM."
            ),
            {"extra": "ml", "package": "segmentation-models-pytorch"},
        ) from exc


def _model_load_error(message: str, details: Mapping[str, object]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.MODEL_LOAD_ERROR,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "DEEPDEM_DECODER_CHANNELS",
    "DEEPDEM_ENCODER_NAME",
    "DEEPDEM_INPUT_CHANNELS",
    "DEEPDEM_OUTPUT_CHANNELS",
    "DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE",
    "DeepDEMCheckpointLoadResult",
    "DeepDEMSMPUnetConfig",
    "build_deepdem_smp_unet",
    "checkpoint_sha256",
    "load_deepdem_smp_unet_checkpoint",
    "strip_state_dict_prefix",
]
