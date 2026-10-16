"""Analytical safety controls: guard location, exact normal case, shared threshold."""

from __future__ import annotations

import importlib
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from dtm_sr.application.errors import ApplicationError
from dtm_sr.application.model_contracts import EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
from dtm_sr.application.ports import ModelInput, ModelOutput
from dtm_sr.application.processing.residual_acceptance import (
    DEFAULT_MAX_ABS_RESIDUAL_M,
    accepts_residual_contribution,
)
from dtm_sr.application.processing.tiling import (
    TiledSuperResolutionRunner,
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
    _finalize_merge,
    _merge_tile_output,
)
from dtm_sr.application.workers.real_pipeline_execution import finalize_residual_model_output
from dtm_sr.domain import GridSpec

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
diagnostic = importlib.import_module("ablate_sr_residual_rejection")


def model_input(height=6, width=6):
    grid = GridSpec(
        crs="EPSG:3857",
        transform=(10, 0, 0, 0, -10, 0),
        width=width,
        height=height,
        resolution=(10, 10),
    )
    return ModelInput(
        schema_version="1.0.0",
        model_id="deepdem-fabdem-s2-v0",
        model_version="fixture",
        target_grid=grid,
        channel_order=EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER,
        values=[[[1.0] * width for _ in range(height)] for _ in range(7)],
    )


class TileModel:
    def __init__(self, values, *, absolute=False):
        self.values = values
        self.absolute = absolute

    def predict(self, mi):
        value = self.values[mi.metadata["tile_index"] % len(self.values)]
        return ModelOutput(
            model_id="fixture-residual",
            model_version="fixture",
            target_grid=mi.target_grid,
            values=np.full(mi.shape[1:], value).tolist(),
            metadata={
                "output_semantics": "absolute_dem_meters"
                if self.absolute
                else "residual_dem_meters"
            },
        )


def runner(values, *, absolute=False, strategy=TileMergeStrategy.COSINE_FEATHER):
    return TiledSuperResolutionRunner(
        TileModel(values, absolute=absolute),
        TilePlanner(TilePlannerConfig(tile_size=3, overlap=2, merge_strategy=strategy)),
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, True),
        (49.99, True),
        (50, True),
        (-50, True),
        (51, False),
        (-51, False),
        (50.00001, False),
        (-50.00001, False),
        (float("nan"), False),
        (float("inf"), False),
        (float("-inf"), False),
    ],
)
def test_contribution_boundary_and_finitude(value, expected):
    assert accepts_residual_contribution(value, DEFAULT_MAX_ABS_RESIDUAL_M) is expected


@pytest.mark.parametrize("strategy", list(TileMergeStrategy))
def test_normal_case_is_exact_for_every_merge_strategy(strategy):
    mi = model_input()
    engine = runner([0.125, -0.25, 0.3, -0.1], strategy=strategy)
    old = engine.predict(mi).output.values
    new = engine.predict(mi, max_abs_residual_m=50).output.values
    assert np.array_equal(old, new)
    assert TilePlannerConfig().merge_strategy is TileMergeStrategy.COSINE_FEATHER


@pytest.mark.parametrize(("height", "width", "tiles"), [(3, 3, 1), (3, 6, 2), (6, 6, 4)])
@pytest.mark.parametrize("bad", [51.0, -51.0, 100.0, -100.0, 1000.0])
def test_extreme_tiles_drop_and_normalize_for_1_2_4_contributions(height, width, tiles, bad):
    mi = model_input(height, width)
    engine = runner([bad] + [-5.0] * (tiles - 1))
    result = engine.predict(mi, max_abs_residual_m=50)
    reference = engine.predict(mi, max_abs_residual_m=50)
    p = np.asarray(result.output.values)
    assert np.array_equal(p, reference.output.values)
    assert np.isfinite(p).all()
    assert ((p == 0) | (p == -5)).all()
    assert result.output.metadata["raw_rejected_contributions"] > 0
    assert result.output.metadata["NO_ACCEPTED_MODEL_PREDICTION"] > 0
    assert p[0, 0] == 0  # external border: no acceptable neighbor means abstention.


def test_drop_is_not_zero_or_clipping_and_p0_preserves_known_leakage():
    mi = model_input(3, 6)
    engine = runner([51.0, -5.0])
    old = np.asarray(engine.predict(mi).output.values)
    new = np.asarray(engine.predict(mi, max_abs_residual_m=50).output.values)
    assert ((old > 0) & (old < 50)).any()
    assert ((new == 0) | (new == -5)).all()
    assert (new[:, 2:] == -5).any()


@pytest.mark.parametrize("value", [50.0, -50.0])
def test_exact_endpoints_remain_accepted(value):
    result = runner([value]).predict(model_input(3, 3), max_abs_residual_m=50)
    assert (np.asarray(result.output.values) == value).all()
    assert result.output.metadata["raw_rejected_contributions"] == 0


def test_all_rejected_is_zero_not_nodata_and_post_guard_stays_active():
    mi = model_input(3, 3)
    p = runner([1000.0]).predict(mi, max_abs_residual_m=50).output
    invalid = np.zeros((3, 3), dtype=bool)
    invalid[0, 0] = True
    stack = SimpleNamespace(
        target_grid=mi.target_grid,
        channel_order=("dem_base",),
        values=(np.full((3, 3), 100.0),),
        invalid_mask=invalid,
    )
    final = finalize_residual_model_output(stack=stack, raw_output=p)
    assert final.values[0][0] == -9999
    assert final.values[1][1] == 100
    outlier = ModelOutput(
        model_id="residual",
        model_version="fixture",
        target_grid=mi.target_grid,
        values=np.full((3, 3), 51.0).tolist(),
    )
    guarded = finalize_residual_model_output(stack=stack, raw_output=outlier)
    assert guarded.values[1][1] == 100


def test_custom_guard_shared_with_downstream_and_absolute_models_are_preserved():
    mi = model_input(3, 3)
    assert (np.asarray(runner([3.0]).predict(mi, max_abs_residual_m=2).output.values) == 0).all()
    absolute = runner([1000.0], absolute=True).predict(mi, max_abs_residual_m=50)
    assert (np.asarray(absolute.output.values) == 1000).all()
    assert absolute.output.metadata["residual_contribution_policy"] == "LEGACY_UNGUARDED_MERGE"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_real_dto_fails_before_merge_and_direct_merge_defense_is_finite(value):
    with pytest.raises(ApplicationError, match="NaN or Inf"):
        runner([value]).predict(model_input(3, 3), max_abs_residual_m=50)
    window = (
        TilePlanner(TilePlannerConfig(tile_size=3, overlap=0))
        .plan(channel_count=7, height=3, width=3)
        .windows[0]
    )
    merged = [[0.0] * 3 for _ in range(3)]
    weights = [[0.0] * 3 for _ in range(3)]
    rejected = _merge_tile_output(
        merged,
        weights,
        [[value] * 3 for _ in range(3)],
        window,
        TileMergeStrategy.COSINE_FEATHER,
        max_abs_residual_m=50,
    )
    assert rejected == 9
    assert np.array_equal(_finalize_merge(merged, weights, empty_as_zero=True), np.zeros((3, 3)))


def test_synthetic_experiment_differentiates_policies_without_real_occurrence_claim():
    from dtm_sr.application.processing import tiling

    results = diagnostic.synthetic_cases(tiling)
    assert results["classification"] == "ROBUSTNESS_TEST_NOT_REAL_OCCURRENCE"
    assert results["P0_known_leakage_pixels_synthetic_repeated_observations"] > 0
    assert results["P1_EXTREME_CONTRIBUTION_LEAKAGE"] == 0


def test_productive_cosine_fractional_weights_match_drop_reference():
    from dtm_sr.application.processing import tiling

    shape = (256, 256)
    plan = TilePlanner(TilePlannerConfig(tile_size=128, overlap=16)).plan(
        channel_count=7, height=shape[0], width=shape[1]
    )
    values = [1000.0, -5.0, 3.0, 1.0]
    tiles = [
        (w, np.full((w.input_height, w.input_width), v))
        for w, v in zip(plan.windows, values, strict=True)
    ]
    expected, _ = diagnostic.merge_policy(tiles, shape, "P1", tiling)
    merged = [[0.0] * shape[1] for _ in range(shape[0])]
    weights = [[0.0] * shape[1] for _ in range(shape[0])]
    for w, raw in tiles:
        _merge_tile_output(
            merged,
            weights,
            raw.tolist(),
            w,
            TileMergeStrategy.COSINE_FEATHER,
            max_abs_residual_m=50,
        )
    actual = _finalize_merge(merged, weights, empty_as_zero=True)
    assert np.array_equal(actual, expected)


def test_actual_executor_wires_same_nondefault_guard_before_and_after_merge(tmp_path):
    from dtm_sr.application.workers.real_pipeline_execution import (
        RealPipelineExecutionConfig,
        RealPipelineExecutionRequest,
    )
    from tests.unit.test_sr_controlled_replay_diagnostics import small_executor

    executor, _, source = small_executor(tmp_path)
    executor._tiled_runner._model = TileModel([3.0])
    config = RealPipelineExecutionConfig(
        temporal_start=date(2026, 8, 1),
        temporal_end=date(2026, 8, 31),
        dem_vertical_scale=0.01,
        max_abs_residual_m=2.0,
    )
    result = executor.execute(
        RealPipelineExecutionRequest(
            fabdem_path=source,
            job_id="guard-wiring",
            correlation_id="guard-wiring",
            execution_config_override=config,
        )
    )
    assert result.tiled_result.output.metadata["max_abs_residual_m"] == 2
    assert result.tiled_result.output.metadata["raw_rejected_contributions"] > 0
    assert (np.asarray(result.tiled_result.output.values) == 0).all()
    assert result.model_output.metadata["postprocessing"]["max_abs_residual_m"] == 2
