"""Tile planning and tiled super-resolution inference."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from math import cos, isfinite, pi
from types import MappingProxyType
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelGrid, ModelInput, ModelOutput, SuperResolutionModel
from dtm_sr.application.processing.residual_acceptance import (
    accepts_residual_contribution,
    is_absolute_dem_output,
)
from dtm_sr.domain import GridSpec
from dtm_sr.domain.geospatial import AffineTransform

DEFAULT_TILE_SIZE = 128
DEFAULT_TILE_OVERLAP = 32
DEFAULT_MAX_TILE_MEMORY_MB = 256.0
DEFAULT_TILE_BYTES_PER_VALUE = 4


class TileMergeStrategy(StrEnum):
    """Supported strategies for merging tiled model outputs."""

    CROP_OVERLAP = "crop_overlap"
    AVERAGE = "average"
    FEATHER = "feather"
    COSINE_FEATHER = "cosine_feather"


@dataclass(frozen=True, slots=True)
class TilePlannerConfig:
    """Configuration for model inference tiling."""

    tile_size: int = DEFAULT_TILE_SIZE
    overlap: int = DEFAULT_TILE_OVERLAP
    merge_strategy: TileMergeStrategy = TileMergeStrategy.COSINE_FEATHER
    max_tile_memory_mb: float | None = DEFAULT_MAX_TILE_MEMORY_MB
    bytes_per_value: int = DEFAULT_TILE_BYTES_PER_VALUE

    def __post_init__(self) -> None:
        if self.tile_size <= 0:
            raise _invalid_tiling(
                "tile_size must be greater than zero.",
                {"field": "tile_size", "value": self.tile_size},
            )
        if self.overlap < 0:
            raise _invalid_tiling(
                "overlap must be greater than or equal to zero.",
                {"field": "overlap", "value": self.overlap},
            )
        if self.overlap >= self.tile_size:
            raise _invalid_tiling(
                "overlap must be smaller than tile_size.",
                {"tile_size": self.tile_size, "overlap": self.overlap},
            )
        if self.max_tile_memory_mb is not None and self.max_tile_memory_mb <= 0:
            raise _invalid_tiling(
                "max_tile_memory_mb must be greater than zero when configured.",
                {"field": "max_tile_memory_mb", "value": self.max_tile_memory_mb},
            )
        if self.bytes_per_value <= 0:
            raise _invalid_tiling(
                "bytes_per_value must be greater than zero.",
                {"field": "bytes_per_value", "value": self.bytes_per_value},
            )
        object.__setattr__(self, "merge_strategy", TileMergeStrategy(self.merge_strategy))


@dataclass(frozen=True, slots=True)
class TileWindow:
    """One tiled inference window with core and expanded input coordinates."""

    index: int
    input_row_start: int
    input_row_end: int
    input_col_start: int
    input_col_end: int
    core_row_start: int
    core_row_end: int
    core_col_start: int
    core_col_end: int
    estimated_memory_bytes: int

    @property
    def input_height(self) -> int:
        """Return expanded input window height."""
        return self.input_row_end - self.input_row_start

    @property
    def input_width(self) -> int:
        """Return expanded input window width."""
        return self.input_col_end - self.input_col_start

    @property
    def core_height(self) -> int:
        """Return non-overlapping core window height."""
        return self.core_row_end - self.core_row_start

    @property
    def core_width(self) -> int:
        """Return non-overlapping core window width."""
        return self.core_col_end - self.core_col_start

    @property
    def core_row_offset(self) -> int:
        """Return core start row relative to the expanded input window."""
        return self.core_row_start - self.input_row_start

    @property
    def core_col_offset(self) -> int:
        """Return core start column relative to the expanded input window."""
        return self.core_col_start - self.input_col_start


@dataclass(frozen=True, slots=True)
class TilePlan:
    """Complete deterministic tiling plan for one model input."""

    channel_count: int
    height: int
    width: int
    config: TilePlannerConfig
    windows: tuple[TileWindow, ...]
    estimated_max_tile_memory_bytes: int

    @property
    def tile_count(self) -> int:
        """Return number of planned tiles."""
        return len(self.windows)


@dataclass(frozen=True, slots=True)
class TiledInferenceLogEvent:
    """Structured log event emitted during tiled inference."""

    event: str
    tile_index: int
    job_id: str | None = None
    correlation_id: str | None = None
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "details", MappingProxyType(dict(self.details)))


@dataclass(frozen=True, slots=True)
class TiledInferenceResult:
    """Result of tiled super-resolution inference."""

    output: ModelOutput
    plan: TilePlan
    logs: tuple[TiledInferenceLogEvent, ...]


TileProgressCallback = Callable[[int, int, TileWindow], None]
CancellationCheck = Callable[[], bool]


class TilePlanner:
    """Create deterministic model inference tiles without depending on PyTorch."""

    def __init__(self, config: TilePlannerConfig | None = None) -> None:
        self._config = config or TilePlannerConfig()

    @property
    def config(self) -> TilePlannerConfig:
        """Return planner configuration."""
        return self._config

    def plan_for_input(self, model_input: ModelInput) -> TilePlan:
        """Create a tile plan for a validated model input tensor."""
        channels, height, width = model_input.shape
        return self.plan(channel_count=channels, height=height, width=width)

    def plan(self, *, channel_count: int, height: int, width: int) -> TilePlan:
        """Create a deterministic tile plan for channels-first tensor dimensions."""
        _ensure_positive_dimension(channel_count, "channel_count")
        _ensure_positive_dimension(height, "height")
        _ensure_positive_dimension(width, "width")

        windows: list[TileWindow] = []
        index = 0
        max_memory = 0
        for core_row_start in range(0, height, self._config.tile_size):
            core_row_end = min(core_row_start + self._config.tile_size, height)
            input_row_start = max(0, core_row_start - self._config.overlap)
            input_row_end = min(height, core_row_end + self._config.overlap)
            for core_col_start in range(0, width, self._config.tile_size):
                core_col_end = min(core_col_start + self._config.tile_size, width)
                input_col_start = max(0, core_col_start - self._config.overlap)
                input_col_end = min(width, core_col_end + self._config.overlap)
                memory_bytes = _estimate_tile_memory_bytes(
                    channel_count=channel_count,
                    height=input_row_end - input_row_start,
                    width=input_col_end - input_col_start,
                    bytes_per_value=self._config.bytes_per_value,
                )
                _ensure_within_memory_limit(memory_bytes, self._config)
                max_memory = max(max_memory, memory_bytes)
                windows.append(
                    TileWindow(
                        index=index,
                        input_row_start=input_row_start,
                        input_row_end=input_row_end,
                        input_col_start=input_col_start,
                        input_col_end=input_col_end,
                        core_row_start=core_row_start,
                        core_row_end=core_row_end,
                        core_col_start=core_col_start,
                        core_col_end=core_col_end,
                        estimated_memory_bytes=memory_bytes,
                    )
                )
                index += 1

        return TilePlan(
            channel_count=channel_count,
            height=height,
            width=width,
            config=self._config,
            windows=tuple(windows),
            estimated_max_tile_memory_bytes=max_memory,
        )


class TiledSuperResolutionRunner:
    """Run a SuperResolutionModel over tiles and merge the single-band result."""

    def __init__(
        self,
        model: SuperResolutionModel,
        planner: TilePlanner | None = None,
    ) -> None:
        self._model = model
        self._planner = planner or TilePlanner()

    @property
    def planner(self) -> TilePlanner:
        """Return the configured tile planner."""
        return self._planner

    def predict(
        self,
        model_input: ModelInput,
        *,
        job_id: str | None = None,
        correlation_id: str | None = None,
        on_tile_completed: TileProgressCallback | None = None,
        should_cancel: CancellationCheck | None = None,
        max_abs_residual_m: float | None = None,
    ) -> TiledInferenceResult:
        """Run tiled inference and merge tile outputs into the original grid."""
        plan = self._planner.plan_for_input(model_input)
        if max_abs_residual_m is not None and (
            not isfinite(max_abs_residual_m) or max_abs_residual_m <= 0
        ):
            raise _invalid_tiling("Residual guard must be finite and positive.", {})
        logs: list[TiledInferenceLogEvent] = []
        if plan.config.merge_strategy not in {
            TileMergeStrategy.CROP_OVERLAP,
            TileMergeStrategy.AVERAGE,
            TileMergeStrategy.FEATHER,
            TileMergeStrategy.COSINE_FEATHER,
        }:  # pragma: no cover - protected by enum normalization.
            raise _invalid_tiling(
                "Unsupported tile merge strategy.",
                {"merge_strategy": plan.config.merge_strategy.value},
            )
        merged = _empty_grid(plan.height, plan.width)
        counts = _empty_int_grid(plan.height, plan.width)

        output_metadata: dict[str, Any] = {}
        model_id = "unknown"
        model_version = "unknown"
        raw_rejected_contributions = 0
        residual_guard_applied = False
        for window in plan.windows:
            _raise_if_canceled(should_cancel, job_id, correlation_id)
            logs.append(_log_event("tile_started", window, job_id, correlation_id))
            try:
                tile_input = _slice_model_input(model_input, window)
                tile_output = self._model.predict(tile_input)
                model_id = tile_output.model_id
                model_version = tile_output.model_version
                output_metadata.update(dict(tile_output.metadata))
                guard = max_abs_residual_m if not is_absolute_dem_output(tile_output) else None
                residual_guard_applied |= guard is not None
                raw_rejected_contributions += _merge_tile_output(
                    merged,
                    counts,
                    _to_float_grid(tile_output.values),
                    window,
                    plan.config.merge_strategy,
                    max_abs_residual_m=guard,
                )
            except Exception as exc:
                logs.append(
                    _log_event(
                        "tile_failed",
                        window,
                        job_id,
                        correlation_id,
                        {"error_type": type(exc).__name__, "error": str(exc)},
                    )
                )
                raise
            logs.append(_log_event("tile_succeeded", window, job_id, correlation_id))
            if on_tile_completed is not None:
                on_tile_completed(window.index + 1, plan.tile_count, window)
            _raise_if_canceled(should_cancel, job_id, correlation_id)

        no_accepted_prediction = sum(count == 0 for row in counts for count in row)
        # The completed TilePlan covers the full extent geometrically. A zero
        # accepted sum here is model abstention, not a missing/invalid DEM pixel.
        values = _finalize_merge(merged, counts, empty_as_zero=residual_guard_applied)
        metadata = {
            **output_metadata,
            "runner": "tiled",
            "tile_count": plan.tile_count,
            "tile_size": plan.config.tile_size,
            "overlap": plan.config.overlap,
            "merge_strategy": plan.config.merge_strategy.value,
            "estimated_max_tile_memory_bytes": plan.estimated_max_tile_memory_bytes,
            "residual_contribution_policy": (
                "PREMERGE_DROP_PLUS_POST" if residual_guard_applied else "LEGACY_UNGUARDED_MERGE"
            ),
            "max_abs_residual_m": max_abs_residual_m if residual_guard_applied else None,
            "raw_rejected_contributions": raw_rejected_contributions,
            "NO_ACCEPTED_MODEL_PREDICTION": no_accepted_prediction,
        }
        return TiledInferenceResult(
            output=ModelOutput(
                model_id=model_id,
                model_version=model_version,
                target_grid=model_input.target_grid,
                values=values,
                metadata=metadata,
            ),
            plan=plan,
            logs=tuple(logs),
        )


def _slice_model_input(model_input: ModelInput, window: TileWindow) -> ModelInput:
    tile_values = tuple(
        tuple(
            tuple(row[window.input_col_start : window.input_col_end])
            for row in channel[window.input_row_start : window.input_row_end]
        )
        for channel in model_input.values
    )
    return ModelInput(
        schema_version=model_input.schema_version,
        model_id=model_input.model_id,
        model_version=model_input.model_version,
        target_grid=_tile_grid(model_input.target_grid, window),
        values=tile_values,
        channel_order=model_input.channel_order,
        metadata={
            **dict(model_input.metadata),
            "tile_index": window.index,
            "tile_input_window": _window_dict(window),
        },
    )


def _tile_grid(grid: GridSpec, window: TileWindow) -> GridSpec:
    a, b, c, d, e, f = grid.transform
    transform: AffineTransform = (
        a,
        b,
        c + (window.input_col_start * a) + (window.input_row_start * b),
        d,
        e,
        f + (window.input_col_start * d) + (window.input_row_start * e),
    )
    return GridSpec(
        crs=grid.crs,
        transform=transform,
        width=window.input_width,
        height=window.input_height,
        resolution=grid.resolution,
    )


def _to_float_grid(values: Sequence[Sequence[int | float]]) -> ModelGrid:
    return tuple(tuple(float(value) for value in row) for row in values)


def _merge_tile_output(
    merged: list[list[float]],
    counts: list[list[float]],
    tile_values: ModelGrid,
    window: TileWindow,
    strategy: TileMergeStrategy,
    *,
    max_abs_residual_m: float | None = None,
) -> int:
    if strategy is TileMergeStrategy.CROP_OVERLAP:
        return _merge_core_tile_output(
            merged, counts, tile_values, window, max_abs_residual_m=max_abs_residual_m
        )
    if strategy is TileMergeStrategy.AVERAGE:
        return _merge_average_tile_output(
            merged, counts, tile_values, window, max_abs_residual_m=max_abs_residual_m
        )

    if strategy in {TileMergeStrategy.FEATHER, TileMergeStrategy.COSINE_FEATHER}:
        return _merge_feather_tile_output(
            merged,
            counts,
            tile_values,
            window,
            cosine=strategy is TileMergeStrategy.COSINE_FEATHER,
            max_abs_residual_m=max_abs_residual_m,
        )
    raise _invalid_tiling(
        "Unsupported tile merge strategy.",
        {"merge_strategy": strategy.value},
    )


def _merge_core_tile_output(
    merged: list[list[float]],
    counts: list[list[float]],
    tile_values: ModelGrid,
    window: TileWindow,
    *,
    max_abs_residual_m: float | None = None,
) -> int:
    rejected = 0
    for output_row in range(window.core_row_start, window.core_row_end):
        tile_row = window.core_row_offset + (output_row - window.core_row_start)
        for output_col in range(window.core_col_start, window.core_col_end):
            tile_col = window.core_col_offset + (output_col - window.core_col_start)
            value = tile_values[tile_row][tile_col]
            if max_abs_residual_m is not None and not accepts_residual_contribution(
                value, max_abs_residual_m
            ):
                rejected += 1
                continue
            merged[output_row][output_col] = value
            counts[output_row][output_col] += 1
    return rejected


def _merge_average_tile_output(
    merged: list[list[float]],
    counts: list[list[float]],
    tile_values: ModelGrid,
    window: TileWindow,
    *,
    max_abs_residual_m: float | None = None,
) -> int:
    rejected = 0
    for tile_row, output_row in enumerate(range(window.input_row_start, window.input_row_end)):
        for tile_col, output_col in enumerate(range(window.input_col_start, window.input_col_end)):
            value = tile_values[tile_row][tile_col]
            if max_abs_residual_m is not None and not accepts_residual_contribution(
                value, max_abs_residual_m
            ):
                rejected += 1
                continue
            merged[output_row][output_col] += value
            counts[output_row][output_col] += 1
    return rejected


def _merge_feather_tile_output(
    merged: list[list[float]],
    weights: list[list[float]],
    tile_values: ModelGrid,
    window: TileWindow,
    *,
    cosine: bool = False,
    max_abs_residual_m: float | None = None,
) -> int:
    rejected = 0
    # Geometry-only axis weights, evaluated once per tile. Keep FEATHER linear
    # for frozen baseline replay and explicit backward compatibility.
    row_weights = _axis_merge_weights(
        window.input_row_start,
        window.input_row_end,
        window.core_row_start,
        window.core_row_end,
        cosine=cosine,
    )
    col_weights = _axis_merge_weights(
        window.input_col_start,
        window.input_col_end,
        window.core_col_start,
        window.core_col_end,
        cosine=cosine,
    )
    for tile_row, output_row in enumerate(range(window.input_row_start, window.input_row_end)):
        row_weight = row_weights[tile_row]
        for tile_col, output_col in enumerate(range(window.input_col_start, window.input_col_end)):
            value = tile_values[tile_row][tile_col]
            if max_abs_residual_m is not None and not accepts_residual_contribution(
                value, max_abs_residual_m
            ):
                rejected += 1
                continue
            col_weight = col_weights[tile_col]
            weight = row_weight * col_weight
            merged[output_row][output_col] += value * weight
            weights[output_row][output_col] += weight
    return rejected


def _axis_merge_weights(
    input_start: int,
    input_end: int,
    core_start: int,
    core_end: int,
    *,
    cosine: bool,
) -> tuple[float, ...]:
    weights = tuple(
        _axis_feather_weight(
            position=p,
            input_start=input_start,
            input_end=input_end,
            core_start=core_start,
            core_end=core_end,
        )
        for p in range(input_start, input_end)
    )
    if not cosine:
        return weights
    return tuple((1.0 - cos(pi * weight)) / 2.0 for weight in weights)


def _axis_feather_weight(
    *,
    position: int,
    input_start: int,
    input_end: int,
    core_start: int,
    core_end: int,
) -> float:
    if core_start <= position < core_end:
        return 1.0

    if position < core_start:
        overlap = core_start - input_start

        if overlap <= 1:
            return 0.0

        return float(position - input_start) / float(overlap - 1)

    overlap = input_end - core_end

    if overlap <= 1:
        return 0.0

    return float(input_end - 1 - position) / float(overlap - 1)


def _finalize_merge(
    merged: list[list[float]], counts: list[list[float]], *, empty_as_zero: bool = False
) -> ModelGrid:
    rows: list[tuple[float, ...]] = []
    for row_index, row in enumerate(merged):
        output_row: list[float] = []
        for col_index, value in enumerate(row):
            count = counts[row_index][col_index]
            if count <= 0:
                if empty_as_zero and count == 0:
                    output_row.append(0.0)
                    continue
                raise _invalid_tiling(
                    "Tile merge did not cover the full output extent.",
                    {"row": row_index, "col": col_index},
                )
            output_row.append(value / count)
        rows.append(tuple(output_row))
    return tuple(rows)


def _empty_grid(height: int, width: int) -> list[list[float]]:
    return [[0.0 for _ in range(width)] for _ in range(height)]


def _empty_int_grid(height: int, width: int) -> list[list[float]]:
    return [[0.0 for _ in range(width)] for _ in range(height)]


def _estimate_tile_memory_bytes(
    *,
    channel_count: int,
    height: int,
    width: int,
    bytes_per_value: int,
) -> int:
    return channel_count * height * width * bytes_per_value


def _ensure_within_memory_limit(memory_bytes: int, config: TilePlannerConfig) -> None:
    if config.max_tile_memory_mb is None:
        return
    limit_bytes = int(config.max_tile_memory_mb * 1024 * 1024)
    if memory_bytes > limit_bytes:
        raise _invalid_tiling(
            "Estimated tile memory exceeds configured limit.",
            {
                "estimated_tile_memory_bytes": memory_bytes,
                "max_tile_memory_bytes": limit_bytes,
            },
        )


def _ensure_positive_dimension(value: int, field_name: str) -> None:
    if value <= 0:
        raise _invalid_tiling(
            f"{field_name} must be greater than zero.",
            {"field": field_name, "value": value},
        )


def _log_event(
    event: str,
    window: TileWindow,
    job_id: str | None,
    correlation_id: str | None,
    details: Mapping[str, Any] | None = None,
) -> TiledInferenceLogEvent:
    return TiledInferenceLogEvent(
        event=event,
        tile_index=window.index,
        job_id=job_id,
        correlation_id=correlation_id,
        details={
            "input_window": _window_dict(window),
            "estimated_memory_bytes": window.estimated_memory_bytes,
            **dict(details or {}),
        },
    )


def _window_dict(window: TileWindow) -> dict[str, int]:
    return {
        "input_row_start": window.input_row_start,
        "input_row_end": window.input_row_end,
        "input_col_start": window.input_col_start,
        "input_col_end": window.input_col_end,
        "core_row_start": window.core_row_start,
        "core_row_end": window.core_row_end,
        "core_col_start": window.core_col_start,
        "core_col_end": window.core_col_end,
    }


def _invalid_tiling(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_TILING_CONFIGURATION,
        message,
        details,
        retryable=False,
    )


def _raise_if_canceled(
    should_cancel: CancellationCheck | None,
    job_id: str | None,
    correlation_id: str | None,
) -> None:
    if should_cancel is None or not should_cancel():
        return
    raise ApplicationError(
        ApplicationErrorCode.JOB_CANCELED,
        "Job cancellation was requested.",
        {"job_id": job_id, "correlation_id": correlation_id},
        retryable=False,
    )


__all__ = [
    "DEFAULT_MAX_TILE_MEMORY_MB",
    "DEFAULT_TILE_BYTES_PER_VALUE",
    "DEFAULT_TILE_OVERLAP",
    "DEFAULT_TILE_SIZE",
    "TileMergeStrategy",
    "TilePlan",
    "TilePlanner",
    "TilePlannerConfig",
    "TileWindow",
    "TiledInferenceLogEvent",
    "TiledInferenceResult",
    "TiledSuperResolutionRunner",
    "TileProgressCallback",
]
