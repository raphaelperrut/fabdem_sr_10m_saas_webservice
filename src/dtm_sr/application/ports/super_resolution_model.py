"""Super-resolution model port and framework-agnostic model DTOs."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol, cast

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.domain import GridSpec

if TYPE_CHECKING:
    from dtm_sr.application.processing import InputStack

Number = int | float
ModelGridInput = Sequence[Sequence[Number]]
ModelTensorInput = Sequence[ModelGridInput]
ModelGrid = tuple[tuple[float, ...], ...]
ModelTensor = tuple[ModelGrid, ...]


@dataclass(frozen=True, slots=True)
class ModelInput:
    """Channels-first input tensor passed to a super-resolution model."""

    schema_version: str
    model_id: str
    model_version: str
    target_grid: GridSpec
    values: ModelTensorInput
    channel_order: tuple[str, ...]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.schema_version.strip():
            raise _invalid_model_input("Model input schema_version must not be empty.", {})
        if not self.model_id.strip():
            raise _invalid_model_input("Model input model_id must not be empty.", {})
        if not self.model_version.strip():
            raise _invalid_model_input("Model input model_version must not be empty.", {})
        normalized_values = _normalize_tensor(
            self.values,
            expected_shape=(self.target_grid.height, self.target_grid.width),
        )
        if len(normalized_values) != len(self.channel_order):
            raise _invalid_model_input(
                "Model input channel_order length does not match tensor channel count.",
                {
                    "channel_count": len(normalized_values),
                    "channel_order_count": len(self.channel_order),
                },
            )
        if len(set(self.channel_order)) != len(self.channel_order):
            raise _invalid_model_input(
                "Model input channel_order must contain unique channel names.",
                {"channel_order": self.channel_order},
            )
        object.__setattr__(self, "values", normalized_values)
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    @classmethod
    def from_stack(cls, stack: InputStack) -> ModelInput:
        """Create model input from a validated 7-channel input stack."""
        return cls(
            schema_version=stack.schema_version,
            model_id=stack.model_id,
            model_version=stack.model_version,
            target_grid=stack.target_grid,
            values=stack.values,
            channel_order=stack.channel_order,
            metadata={
                "source": "InputStack",
                "stack_metadata": dict(stack.metadata),
            },
        )

    @property
    def channel_count(self) -> int:
        """Return the number of channels in the input tensor."""
        return len(self.values)

    @property
    def shape(self) -> tuple[int, int, int]:
        """Return tensor shape as [channels,height,width]."""
        return (self.channel_count, self.target_grid.height, self.target_grid.width)


@dataclass(frozen=True, slots=True)
class ModelOutput:
    """Single-band super-resolution model output grid."""

    model_id: str
    model_version: str
    target_grid: GridSpec
    values: ModelGridInput
    metadata: Mapping[str, Any] = field(default_factory=dict)
    values_already_validated: InitVar[bool] = False

    def __post_init__(self, values_already_validated: bool) -> None:
        if not self.model_id.strip():
            raise _invalid_model_input("Model output model_id must not be empty.", {})
        if not self.model_version.strip():
            raise _invalid_model_input("Model output model_version must not be empty.", {})
        if values_already_validated:
            _ensure_grid_shape(
                self.values,
                expected_shape=(self.target_grid.height, self.target_grid.width),
                grid_name="model_output",
            )
            normalized_values = cast(ModelGrid, self.values)
        else:
            normalized_values = _normalize_grid(
                self.values,
                expected_shape=(self.target_grid.height, self.target_grid.width),
                grid_name="model_output",
            )
        object.__setattr__(self, "values", normalized_values)
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    @property
    def shape(self) -> tuple[int, int]:
        """Return output shape as [height,width]."""
        return (self.target_grid.height, self.target_grid.width)


class SuperResolutionModel(Protocol):
    """Port implemented by fake and real super-resolution model runners."""

    def predict(self, model_input: ModelInput) -> ModelOutput:
        """Run super-resolution inference for a validated model input."""


def _normalize_tensor(
    values: ModelTensorInput,
    *,
    expected_shape: tuple[int, int],
) -> ModelTensor:
    if not values:
        raise _invalid_model_input("Model input tensor must contain at least one channel.", {})
    return tuple(
        _normalize_grid(channel, expected_shape=expected_shape, grid_name=f"channel[{index}]")
        for index, channel in enumerate(values)
    )


def _normalize_grid(
    values: ModelGridInput,
    *,
    expected_shape: tuple[int, int],
    grid_name: str,
) -> ModelGrid:
    expected_height, expected_width = expected_shape
    if len(values) != expected_height:
        raise _invalid_model_input(
            "Model grid height does not match target grid height.",
            {"grid": grid_name, "expected_height": expected_height, "actual_height": len(values)},
        )

    rows: list[tuple[float, ...]] = []
    for row_index, row in enumerate(values):
        if len(row) != expected_width:
            raise _invalid_model_input(
                "Model grid width does not match target grid width.",
                {
                    "grid": grid_name,
                    "row_index": row_index,
                    "expected_width": expected_width,
                    "actual_width": len(row),
                },
            )
        normalized_row: list[float] = []
        for col_index, value in enumerate(row):
            normalized = float(value)
            if not math.isfinite(normalized):
                raise _invalid_model_input(
                    "Model grid contains NaN or Inf.",
                    {"grid": grid_name, "row": row_index, "col": col_index},
                )
            normalized_row.append(normalized)
        rows.append(tuple(normalized_row))
    return tuple(rows)


def _ensure_grid_shape(
    values: ModelGridInput,
    *,
    expected_shape: tuple[int, int],
    grid_name: str,
) -> None:
    expected_height, expected_width = expected_shape
    actual_height = len(values)
    actual_width = len(values[0]) if actual_height > 0 else 0
    if (actual_height, actual_width) != expected_shape:
        raise _invalid_model_input(
            "Model grid shape does not match target grid.",
            {
                "grid": grid_name,
                "expected_shape": expected_shape,
                "actual_shape": (actual_height, actual_width),
            },
        )


def _invalid_model_input(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_MODEL_INPUT,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "ModelGrid",
    "ModelGridInput",
    "ModelInput",
    "ModelOutput",
    "ModelTensor",
    "ModelTensorInput",
    "SuperResolutionModel",
]
