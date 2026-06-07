"""Deterministic fake super-resolution model for CI and local E2E tests."""

from __future__ import annotations

from dataclasses import dataclass

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.model_contracts import ModelInputSchema, load_default_input_schema
from dtm_sr.application.ports import ModelInput, ModelOutput, SuperResolutionModel


@dataclass(frozen=True, slots=True)
class FakeSuperResolutionModelConfig:
    """Configuration for deterministic fake super-resolution inference."""

    model_id: str = "fake-super-resolution-model"
    model_version: str = "0.1.0-fake"
    dem_channel_name: str = "dem_base"
    ndvi_channel_name: str = "ndvi"
    nodata_mask_channel_name: str = "nodata_mask"
    ndvi_residual_gain: float = 0.0


class FakeSuperResolutionModel(SuperResolutionModel):
    """Framework-free fake model that preserves shape and validates channels.

    The fake runner intentionally does not import PyTorch or load checkpoints. It
    returns a deterministic single-band grid derived from the DEM channel and an
    optional NDVI residual. This is sufficient for CI, API lifecycle and worker
    tests before the real model runner is introduced.
    """

    def __init__(
        self,
        *,
        schema: ModelInputSchema | None = None,
        config: FakeSuperResolutionModelConfig | None = None,
    ) -> None:
        self._schema = schema or load_default_input_schema()
        self._config = config or FakeSuperResolutionModelConfig()

    def predict(self, model_input: ModelInput) -> ModelOutput:
        """Validate the model input and return a deterministic output grid."""
        self._validate_channel_contract(model_input)
        dem = _channel_by_name(model_input, self._config.dem_channel_name)
        ndvi = _channel_by_name(model_input, self._config.ndvi_channel_name)
        valid_mask = _channel_by_name(model_input, self._config.nodata_mask_channel_name)

        rows: list[tuple[float, ...]] = []
        for row_index, row in enumerate(dem):
            output_row: list[float] = []
            for col_index, dem_value in enumerate(row):
                if valid_mask[row_index][col_index] <= 0.0:
                    output_row.append(0.0)
                    continue
                residual = ndvi[row_index][col_index] * self._config.ndvi_residual_gain
                output_row.append(dem_value + residual)
            rows.append(tuple(output_row))

        return ModelOutput(
            model_id=self._config.model_id,
            model_version=self._config.model_version,
            target_grid=model_input.target_grid,
            values=tuple(rows),
            metadata={
                "runner": "fake",
                "input_schema_version": model_input.schema_version,
                "input_model_id": model_input.model_id,
                "input_model_version": model_input.model_version,
                "channel_order": model_input.channel_order,
                "ndvi_residual_gain": self._config.ndvi_residual_gain,
            },
        )

    def _validate_channel_contract(self, model_input: ModelInput) -> None:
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


def _channel_by_name(model_input: ModelInput, channel_name: str) -> tuple[tuple[float, ...], ...]:
    try:
        channel_index = model_input.channel_order.index(channel_name)
    except ValueError as exc:
        raise _invalid_model_input(
            "Required model input channel is missing.",
            {"channel": channel_name, "channel_order": model_input.channel_order},
        ) from exc

    return tuple(tuple(float(value) for value in row) for row in model_input.values[channel_index])


def _invalid_model_input(message: str, details: dict[str, object]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_MODEL_INPUT,
        message,
        details,
        retryable=False,
    )


__all__ = [
    "FakeSuperResolutionModel",
    "FakeSuperResolutionModelConfig",
]
