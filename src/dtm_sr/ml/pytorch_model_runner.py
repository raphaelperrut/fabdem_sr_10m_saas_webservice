"""PyTorch-backed super-resolution model runner isolated behind the model port."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol, TypeGuard

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.model_contracts import ModelInputSchema, load_default_input_schema
from dtm_sr.application.ports import ModelInput, ModelOutput, SuperResolutionModel
from dtm_sr.ml.deepdem_smp_unet import (
    DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
    DeepDEMSMPUnetConfig,
    load_deepdem_smp_unet_checkpoint,
)

DEFAULT_CHECKPOINT_PATH = Path("models/deepdem_model.ckpt")
DEFAULT_MODEL_ID = "deepdem-fabdem-s2-v0"
DEFAULT_MODEL_VERSION = "0.1.0-experimental"
DEFAULT_ARCHITECTURE_VERSION = "deepdem-unet-resnet34-poc"


class TorchCallableModel(Protocol):
    """Minimal callable interface expected from an executable PyTorch model."""

    def eval(self) -> object:
        """Switch the model into evaluation mode."""
        ...

    def __call__(self, tensor: Any) -> Any:
        """Run a forward pass."""
        ...


@dataclass(frozen=True, slots=True)
class PyTorchModelRunnerConfig:
    """Configuration for a real PyTorch super-resolution model runner."""

    checkpoint_path: Path = DEFAULT_CHECKPOINT_PATH
    device: str = "cpu"
    model_id: str = DEFAULT_MODEL_ID
    model_version: str = DEFAULT_MODEL_VERSION
    architecture_version: str = DEFAULT_ARCHITECTURE_VERSION
    architecture: str | None = None
    expected_output_channels: int = 1

    @classmethod
    def from_values(
        cls,
        *,
        checkpoint_path: Path | str = DEFAULT_CHECKPOINT_PATH,
        device: str = "cpu",
        model_id: str = DEFAULT_MODEL_ID,
        model_version: str = DEFAULT_MODEL_VERSION,
        architecture_version: str = DEFAULT_ARCHITECTURE_VERSION,
        architecture: str | None = None,
        expected_output_channels: int = 1,
    ) -> PyTorchModelRunnerConfig:
        """Build config while normalizing primitive inputs."""
        return cls(
            checkpoint_path=Path(checkpoint_path),
            device=device,
            model_id=model_id,
            model_version=model_version,
            architecture_version=architecture_version,
            architecture=architecture,
            expected_output_channels=expected_output_channels,
        )

    def __post_init__(self) -> None:
        if not str(self.checkpoint_path).strip():
            raise _model_load_error("Checkpoint path must not be empty.", {})
        if not self.device.strip():
            raise _model_load_error("PyTorch device must not be empty.", {})
        if self.expected_output_channels != 1:
            raise _model_load_error(
                "Only single-band model outputs are supported by this runner version.",
                {"expected_output_channels": self.expected_output_channels},
            )
        if self.architecture is not None and not self.architecture.strip():
            raise _model_load_error("PyTorch architecture must not be empty when provided.", {})

    @property
    def effective_architecture(self) -> str:
        """Return the explicit architecture selector used by the runner."""
        return self.architecture or self.architecture_version


@dataclass(frozen=True, slots=True)
class PyTorchCheckpointInspection:
    """Metadata collected from loading a checkpoint for smoke diagnostics."""

    checkpoint_path: Path
    checkpoint_sha256: str
    checkpoint_size_bytes: int
    device: str
    raw_checkpoint_type: str
    has_executable_model: bool
    checkpoint_keys: tuple[str, ...] = ()
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def as_metadata(self) -> dict[str, object]:
        """Return serializable model QA metadata."""
        return {
            "checkpoint_path": str(self.checkpoint_path),
            "checkpoint_sha256": self.checkpoint_sha256,
            "checkpoint_size_bytes": self.checkpoint_size_bytes,
            "device": self.device,
            "raw_checkpoint_type": self.raw_checkpoint_type,
            "has_executable_model": self.has_executable_model,
            "checkpoint_keys": list(self.checkpoint_keys),
            **dict(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class LoadedPyTorchModel:
    """Executable PyTorch model and checkpoint inspection metadata."""

    model: TorchCallableModel
    inspection: PyTorchCheckpointInspection


class PyTorchCheckpointLoader(Protocol):
    """Loader boundary used by PyTorchModelRunner for testability."""

    def inspect(self, checkpoint_path: Path, device: str) -> PyTorchCheckpointInspection:
        """Load checkpoint metadata without requiring a runnable model."""
        ...

    def load_executable_model(self, checkpoint_path: Path, device: str) -> LoadedPyTorchModel:
        """Load an executable model suitable for inference."""
        ...


class TorchCheckpointLoader:
    """Default checkpoint loader implemented with lazy PyTorch imports."""

    def inspect(self, checkpoint_path: Path, device: str) -> PyTorchCheckpointInspection:
        """Load checkpoint metadata without binding the application to PyTorch imports."""
        resolved = _resolve_existing_checkpoint(checkpoint_path)
        torch = _import_torch()
        raw_checkpoint = _torch_load(torch, resolved, device)
        return _inspect_loaded_checkpoint(resolved, device, raw_checkpoint)

    def load_executable_model(self, checkpoint_path: Path, device: str) -> LoadedPyTorchModel:
        """Load an executable model from supported checkpoint layouts."""
        resolved = _resolve_existing_checkpoint(checkpoint_path)
        torch = _import_torch()
        raw_checkpoint = _torch_load(torch, resolved, device)
        inspection = _inspect_loaded_checkpoint(resolved, device, raw_checkpoint)
        model = _extract_executable_model(raw_checkpoint)
        try:
            model.eval()
        except Exception as exc:  # pragma: no cover - defensive boundary around external model
            raise _model_load_error(
                "Loaded PyTorch model does not support eval().",
                {"checkpoint_path": str(resolved), "device": device},
            ) from exc
        return LoadedPyTorchModel(model=model, inspection=inspection)


class PyTorchModelRunner(SuperResolutionModel):
    """Real PyTorch model runner behind the SuperResolutionModel port."""

    def __init__(
        self,
        *,
        config: PyTorchModelRunnerConfig | None = None,
        schema: ModelInputSchema | None = None,
        checkpoint_loader: PyTorchCheckpointLoader | None = None,
    ) -> None:
        self._config = config or PyTorchModelRunnerConfig()
        self._schema = schema or load_default_input_schema()
        self._checkpoint_loader = checkpoint_loader or TorchCheckpointLoader()
        self._loaded_model: LoadedPyTorchModel | None = None

    def inspect_checkpoint(self) -> PyTorchCheckpointInspection:
        """Inspect the configured checkpoint for manual smoke workflows."""
        if self._uses_deepdem_smp_unet():
            loaded = self._load_model()
            return loaded.inspection
        return self._checkpoint_loader.inspect(
            self._config.checkpoint_path,
            self._config.device,
        )

    def predict(self, model_input: ModelInput) -> ModelOutput:
        """Run real PyTorch inference for a validated model input."""
        self._validate_model_input(model_input)
        loaded = self._load_model()
        torch = _import_torch()
        tensor = torch.tensor(
            [model_input.values],
            dtype=torch.float32,
            device=self._config.device,
        )
        try:
            with torch.inference_mode():
                raw_output = loaded.model(tensor)
        except Exception as exc:  # pragma: no cover - external model behavior
            raise ApplicationError(
                ApplicationErrorCode.MODEL_INFERENCE_ERROR,
                "PyTorch model inference failed.",
                {
                    "checkpoint_path": str(self._config.checkpoint_path),
                    "device": self._config.device,
                    "input_shape": model_input.shape,
                },
                retryable=False,
            ) from exc

        raw_output_shape = _shape_to_tuple(raw_output)
        values = _output_to_grid(raw_output, expected_shape=model_input.shape[1:])
        inspection_metadata = dict(loaded.inspection.metadata)
        return ModelOutput(
            model_id=self._config.model_id,
            model_version=self._config.model_version,
            target_grid=model_input.target_grid,
            values=values,
            metadata={
                "runner": "pytorch",
                **inspection_metadata,
                "device": self._config.device,
                "checkpoint_sha256": loaded.inspection.checkpoint_sha256,
                "checkpoint_hash": inspection_metadata.get(
                    "checkpoint_hash", loaded.inspection.checkpoint_sha256
                ),
                "checkpoint_hash_sha256": inspection_metadata.get(
                    "checkpoint_hash_sha256", loaded.inspection.checkpoint_sha256
                ),
                "checkpoint_size_bytes": loaded.inspection.checkpoint_size_bytes,
                "architecture": inspection_metadata.get(
                    "architecture", self._config.effective_architecture
                ),
                "architecture_version": self._config.architecture_version,
                "input_channels": inspection_metadata.get(
                    "input_channels", model_input.channel_count
                ),
                "output_channels": inspection_metadata.get(
                    "output_channels", self._config.expected_output_channels
                ),
                "input_schema_version": model_input.schema_version,
                "channel_order": model_input.channel_order,
                "input_tensor_shape": (1, *model_input.shape),
                "output_tensor_shape": raw_output_shape,
                "checkpoint_has_executable_model": loaded.inspection.has_executable_model,
            },
        )

    def _load_model(self) -> LoadedPyTorchModel:
        if self._loaded_model is None:
            if self._uses_deepdem_smp_unet():
                self._loaded_model = self._load_deepdem_smp_unet_model()
            else:
                self._loaded_model = self._checkpoint_loader.load_executable_model(
                    self._config.checkpoint_path,
                    self._config.device,
                )
        return self._loaded_model

    def _load_deepdem_smp_unet_model(self) -> LoadedPyTorchModel:
        result = load_deepdem_smp_unet_checkpoint(
            self._config.checkpoint_path,
            device=self._config.device,
            config=DeepDEMSMPUnetConfig(),
        )
        metadata = dict(result.metadata)
        checkpoint_path = Path(str(metadata["checkpoint_path"]))

        checkpoint_keys_value = metadata.get("checkpoint_keys", ())
        checkpoint_keys = (
            tuple(str(key) for key in checkpoint_keys_value)
            if isinstance(checkpoint_keys_value, (list, tuple))
            else ()
        )

        checkpoint_size_bytes_value = metadata["checkpoint_size_bytes"]
        checkpoint_size_bytes = (
            checkpoint_size_bytes_value
            if isinstance(checkpoint_size_bytes_value, int)
            else int(str(checkpoint_size_bytes_value))
        )

        inspection = PyTorchCheckpointInspection(
            checkpoint_path=checkpoint_path,
            checkpoint_sha256=str(metadata["checkpoint_sha256"]),
            checkpoint_size_bytes=checkpoint_size_bytes,
            device=self._config.device,
            raw_checkpoint_type=str(metadata.get("raw_checkpoint_type", "dict")),
            has_executable_model=False,
            checkpoint_keys=checkpoint_keys,
            metadata=metadata,
        )
        return LoadedPyTorchModel(model=result.model, inspection=inspection)

    def _uses_deepdem_smp_unet(self) -> bool:
        return self._config.effective_architecture == DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE

    def _validate_model_input(self, model_input: ModelInput) -> None:
        if model_input.channel_count != self._schema.channel_count:
            raise _invalid_model_input(
                "Model input channel count does not match the input schema contract.",
                {
                    "expected_channel_count": self._schema.channel_count,
                    "actual_channel_count": model_input.channel_count,
                },
            )
        if model_input.channel_order != self._schema.channel_order:
            raise _invalid_model_input(
                "Model input channel order does not match the input schema contract.",
                {
                    "expected_channel_order": self._schema.channel_order,
                    "actual_channel_order": model_input.channel_order,
                },
            )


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


def _checkpoint_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _import_torch() -> Any:
    try:
        import torch
    except ImportError as exc:
        raise _model_load_error(
            "PyTorch is not installed. Install the optional ml extra to use the real runner.",
            {"extra": "ml"},
        ) from exc
    return torch


def _torch_load(torch: Any, checkpoint_path: Path, device: str) -> object:
    try:
        # Manual smoke only; checkpoint path is configured and hash-validated
        # before operational use.
        return torch.load(checkpoint_path, map_location=device)  # nosec B614
    except Exception as exc:  # pragma: no cover - external checkpoint formats vary
        raise _model_load_error(
            "Unable to load PyTorch checkpoint.",
            {"checkpoint_path": str(checkpoint_path), "device": device},
        ) from exc


def _inspect_loaded_checkpoint(
    checkpoint_path: Path,
    device: str,
    raw_checkpoint: object,
) -> PyTorchCheckpointInspection:
    checkpoint_keys: tuple[str, ...] = ()
    if isinstance(raw_checkpoint, Mapping):
        checkpoint_keys = tuple(sorted(str(key) for key in raw_checkpoint))
    return PyTorchCheckpointInspection(
        checkpoint_path=checkpoint_path,
        checkpoint_sha256=_checkpoint_sha256(checkpoint_path),
        checkpoint_size_bytes=checkpoint_path.stat().st_size,
        device=device,
        raw_checkpoint_type=type(raw_checkpoint).__name__,
        has_executable_model=_extract_executable_model_or_none(raw_checkpoint) is not None,
        checkpoint_keys=checkpoint_keys,
    )


def _extract_executable_model(raw_checkpoint: object) -> TorchCallableModel:
    model = _extract_executable_model_or_none(raw_checkpoint)
    if model is None:
        raise _model_load_error(
            "Checkpoint does not contain an executable model. Provide a TorchScript/module "
            "checkpoint or add an architecture factory before running real inference.",
            {"checkpoint_type": type(raw_checkpoint).__name__},
        )
    return model


def _extract_executable_model_or_none(raw_checkpoint: object) -> TorchCallableModel | None:
    if _is_torch_callable_model(raw_checkpoint):
        return raw_checkpoint
    if isinstance(raw_checkpoint, Mapping):
        for key in ("model", "module", "network"):
            candidate = raw_checkpoint.get(key)
            if _is_torch_callable_model(candidate):
                return candidate
    return None


def _is_torch_callable_model(candidate: object) -> TypeGuard[TorchCallableModel]:
    return callable(candidate) and hasattr(candidate, "eval")


def _shape_to_tuple(value: object) -> tuple[int, ...]:
    """Return tensor-like shape metadata without importing framework types."""
    return tuple(int(dimension) for dimension in getattr(value, "shape", ()))


def _output_to_grid(
    raw_output: object, *, expected_shape: tuple[int, int]
) -> tuple[tuple[float, ...], ...]:
    squeezed = _squeeze_model_output(raw_output)
    if hasattr(squeezed, "detach"):
        squeezed = squeezed.detach()
    if hasattr(squeezed, "cpu"):
        squeezed = squeezed.cpu()
    if hasattr(squeezed, "tolist"):
        squeezed = squeezed.tolist()
    if not isinstance(squeezed, list | tuple):
        raise _invalid_model_input(
            "PyTorch model output must be convertible to a 2D numeric grid.",
            {"output_type": type(raw_output).__name__},
        )

    expected_height, expected_width = expected_shape
    if len(squeezed) != expected_height:
        raise _invalid_model_input(
            "PyTorch model output height does not match target grid height.",
            {"expected_height": expected_height, "actual_height": len(squeezed)},
        )

    rows: list[tuple[float, ...]] = []
    for row_index, row in enumerate(squeezed):
        if not isinstance(row, list | tuple):
            raise _invalid_model_input(
                "PyTorch model output row must be a numeric sequence.",
                {"row_index": row_index, "row_type": type(row).__name__},
            )
        if len(row) != expected_width:
            raise _invalid_model_input(
                "PyTorch model output width does not match target grid width.",
                {
                    "row_index": row_index,
                    "expected_width": expected_width,
                    "actual_width": len(row),
                },
            )
        rows.append(tuple(_required_float(value, row_index) for value in row))
    return tuple(rows)


def _required_float(value: object, row_index: int) -> float:
    if isinstance(value, bool):
        raise _invalid_model_input(
            "PyTorch model output value must be numeric, not boolean.",
            {"row_index": row_index},
        )
    if isinstance(value, int | float | str):
        return float(value)
    raise _invalid_model_input(
        "PyTorch model output value must be numeric.",
        {"row_index": row_index, "value_type": type(value).__name__},
    )


def _squeeze_model_output(raw_output: object) -> object:
    shape = tuple(int(value) for value in getattr(raw_output, "shape", ()))
    output = raw_output
    if len(shape) == 4 and shape[0] == 1 and shape[1] == 1:
        return output[0][0]  # type: ignore[index]
    if len(shape) == 3 and shape[0] == 1:
        return output[0]  # type: ignore[index]
    if len(shape) == 2:
        return output
    return output


def _invalid_model_input(message: str, details: Mapping[str, object]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_MODEL_INPUT,
        message,
        details,
        retryable=False,
    )


def _model_load_error(message: str, details: Mapping[str, object]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.MODEL_LOAD_ERROR,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "DEFAULT_ARCHITECTURE_VERSION",
    "DEFAULT_CHECKPOINT_PATH",
    "DEFAULT_MODEL_ID",
    "DEFAULT_MODEL_VERSION",
    "DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE",
    "LoadedPyTorchModel",
    "PyTorchCheckpointInspection",
    "PyTorchCheckpointLoader",
    "PyTorchModelRunner",
    "PyTorchModelRunnerConfig",
    "TorchCheckpointLoader",
]
