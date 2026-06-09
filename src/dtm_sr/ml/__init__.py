"""ML adapter package boundary for the DTM-SR modular monolith."""

from dtm_sr.ml.deepdem_smp_unet import (
    DEEPDEM_DECODER_CHANNELS,
    DEEPDEM_ENCODER_NAME,
    DEEPDEM_INPUT_CHANNELS,
    DEEPDEM_OUTPUT_CHANNELS,
    DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
    DeepDEMSMPUnetConfig,
    build_deepdem_smp_unet,
    load_deepdem_smp_unet_checkpoint,
)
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
    "DEEPDEM_DECODER_CHANNELS",
    "DEEPDEM_ENCODER_NAME",
    "DEEPDEM_INPUT_CHANNELS",
    "DEEPDEM_OUTPUT_CHANNELS",
    "DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE",
    "DeepDEMSMPUnetConfig",
    "build_deepdem_smp_unet",
    "load_deepdem_smp_unet_checkpoint",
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
