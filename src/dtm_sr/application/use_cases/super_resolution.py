"""Use cases for super-resolution inference through the model port."""

from __future__ import annotations

from dataclasses import dataclass

from dtm_sr.application.ports import ModelInput, ModelOutput, SuperResolutionModel
from dtm_sr.application.processing import InputStack


@dataclass(frozen=True, slots=True)
class RunSuperResolutionCommand:
    """Command to run model inference from an already built input stack."""

    stack: InputStack


class RunSuperResolution:
    """Run super-resolution inference without coupling use cases to PyTorch."""

    def __init__(self, model: SuperResolutionModel) -> None:
        self._model = model

    def execute(self, command: RunSuperResolutionCommand) -> ModelOutput:
        """Run the configured model implementation for the given input stack."""
        return self._model.predict(ModelInput.from_stack(command.stack))


__all__ = [
    "RunSuperResolution",
    "RunSuperResolutionCommand",
]
