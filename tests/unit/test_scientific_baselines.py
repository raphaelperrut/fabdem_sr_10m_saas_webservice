"""Tests for deterministic scientific interpolation baselines."""

from __future__ import annotations

from dtm_sr.application.science import (
    BaselineConfig,
    BaselineMethod,
    DEMBaselineBuilder,
    HydroConditioningMethod,
)
from dtm_sr.domain import GridSpec


def grid(width: int, height: int, resolution: float) -> GridSpec:
    return GridSpec(
        crs="EPSG:31983",
        transform=(resolution, 0.0, 0.0, 0.0, -resolution, 0.0),
        width=width,
        height=height,
        resolution=(resolution, resolution),
    )


def test_baseline_output_grid_matches_model_grid() -> None:
    source = ((100.0, 110.0), (120.0, 130.0))
    target_grid = grid(width=6, height=6, resolution=10.0)

    result = DEMBaselineBuilder().run(
        source_values=source,
        source_grid=grid(width=2, height=2, resolution=30.0),
        target_grid=target_grid,
        config=BaselineConfig(method=BaselineMethod.BILINEAR),
    )

    assert result.output.target_grid == target_grid
    assert result.output.shape == (6, 6)
    assert result.metadata["interpolation_method"] == "bilinear"
    assert result.metadata["hydro_conditioning"] == "none"


def test_baseline_is_deterministic_given_seed_config() -> None:
    source = ((10.0, 20.0, 30.0), (20.0, 30.0, 40.0), (30.0, 40.0, 50.0))
    config = BaselineConfig(
        method=BaselineMethod.BICUBIC,
        hydro_conditioning=HydroConditioningMethod.SIMPLE_DEPRESSION_FILL,
        seed=123,
    )
    builder = DEMBaselineBuilder()

    first = builder.run(
        source_values=source,
        source_grid=grid(width=3, height=3, resolution=30.0),
        target_grid=grid(width=9, height=9, resolution=10.0),
        config=config,
    )
    second = builder.run(
        source_values=source,
        source_grid=grid(width=3, height=3, resolution=30.0),
        target_grid=grid(width=9, height=9, resolution=10.0),
        config=config,
    )

    assert first.output.values == second.output.values
    assert first.metadata == second.metadata
    assert first.metadata["seed"] == 123
