"""ML adapter package boundary for the DTM-SR modular monolith."""

from dtm_sr.ml.fake_super_resolution_model import (
    FakeSuperResolutionModel,
    FakeSuperResolutionModelConfig,
)
from dtm_sr.ml.pytorch_model_runner import (
    DEFAULT_ARCHITECTURE_VERSION,
    DEFAULT_CHECKPOINT_PATH,
    DEFAULT_MODEL_ID,
    DEFAULT_MODEL_VERSION,
    LoadedPyTorchModel,
    PyTorchCheckpointInspection,
    PyTorchCheckpointLoader,
    PyTorchModelRunner,
    PyTorchModelRunnerConfig,
    TorchCheckpointLoader,
)

__all__ = [
    "FakeSuperResolutionModel",
    "FakeSuperResolutionModelConfig",
    "DEFAULT_ARCHITECTURE_VERSION",
    "DEFAULT_CHECKPOINT_PATH",
    "DEFAULT_MODEL_ID",
    "DEFAULT_MODEL_VERSION",
    "LoadedPyTorchModel",
    "PyTorchCheckpointInspection",
    "PyTorchCheckpointLoader",
    "PyTorchModelRunner",
    "PyTorchModelRunnerConfig",
    "TorchCheckpointLoader",
]
