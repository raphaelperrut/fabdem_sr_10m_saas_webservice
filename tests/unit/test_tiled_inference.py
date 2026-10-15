"""Tests for tile planning and tiled super-resolution inference."""

from __future__ import annotations

from dtm_sr.application import (
    ModelInput,
    ModelOutput,
    SuperResolutionModel,
    TiledSuperResolutionRunner,
    TileMergeStrategy,
    TilePlanner,
    TilePlannerConfig,
)
from dtm_sr.application.model_contracts import EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
from dtm_sr.domain import GridSpec
from dtm_sr.ml import FakeSuperResolutionModel

TARGET_GRID = GridSpec(
    crs="EPSG:31983",
    transform=(10.0, 0.0, 500_000.0, 0.0, -10.0, 7_500_000.0),
    width=4,
    height=4,
    resolution=(10.0, 10.0),
)


def make_model_input(height: int = 4, width: int = 4) -> ModelInput:
    target_grid = GridSpec(
        crs=TARGET_GRID.crs,
        transform=TARGET_GRID.transform,
        width=width,
        height=height,
        resolution=TARGET_GRID.resolution,
    )
    values: list[tuple[tuple[float, ...], ...]] = []
    for channel_index, channel_name in enumerate(EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER):
        if channel_name == "nodata_mask":
            values.append(tuple(tuple(1.0 for _ in range(width)) for _ in range(height)))
            continue
        values.append(
            tuple(
                tuple(float(channel_index + row + col) for col in range(width))
                for row in range(height)
            )
        )
    return ModelInput(
        schema_version="deepdem-fabdem-s2-input-schema/v0.1.0",
        model_id="deepdem-fabdem-s2",
        model_version="0.1.0-poc",
        target_grid=target_grid,
        values=tuple(values),
        channel_order=EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER,
    )


class BorderArtifactModel(SuperResolutionModel):
    """Fake model that creates tile-border artifacts for overlap tests."""

    def predict(self, model_input: ModelInput) -> ModelOutput:
        height = model_input.target_grid.height
        width = model_input.target_grid.width
        rows: list[tuple[float, ...]] = []
        for row_index in range(height):
            row: list[float] = []
            for col_index in range(width):
                is_border = (
                    row_index == 0
                    or col_index == 0
                    or row_index == height - 1
                    or col_index == width - 1
                )
                row.append(10.0 if is_border else 1.0)
            rows.append(tuple(row))
        return ModelOutput(
            model_id="border-artifact-model",
            model_version="0.1.0-test",
            target_grid=model_input.target_grid,
            values=tuple(rows),
        )


def test_tile_planner_covers_full_extent() -> None:
    model_input = make_model_input(height=5, width=6)
    planner = TilePlanner(TilePlannerConfig(tile_size=2, overlap=1))

    plan = planner.plan_for_input(model_input)

    coverage = [[0 for _ in range(plan.width)] for _ in range(plan.height)]
    for window in plan.windows:
        for row in range(window.core_row_start, window.core_row_end):
            for col in range(window.core_col_start, window.core_col_end):
                coverage[row][col] += 1

    assert plan.tile_count == 9
    assert all(count == 1 for row in coverage for count in row)
    assert plan.estimated_max_tile_memory_bytes > 0


def test_default_tiling_uses_cosine_feather_and_32_pixel_overlap() -> None:
    config = TilePlannerConfig()

    assert config.overlap == 32
    assert config.merge_strategy is TileMergeStrategy.COSINE_FEATHER


def test_tile_merge_preserves_shape() -> None:
    model_input = make_model_input()
    runner = TiledSuperResolutionRunner(
        FakeSuperResolutionModel(),
        TilePlanner(
            TilePlannerConfig(
                tile_size=2,
                overlap=1,
                merge_strategy=TileMergeStrategy.FEATHER,
            )
        ),
    )

    result = runner.predict(model_input, job_id="job_tiles", correlation_id="corr_tiles")

    assert result.output.metadata["merge_strategy"] == "feather"
    assert result.output.shape == (4, 4)
    assert result.output.target_grid == TARGET_GRID
    assert result.plan.tile_count == 4
    assert len(result.logs) == result.plan.tile_count * 2
    assert {event.correlation_id for event in result.logs} == {"corr_tiles"}


def test_feather_overlap_reduces_border_artifacts_in_fake_case() -> None:
    model_input = make_model_input()

    no_overlap_runner = TiledSuperResolutionRunner(
        BorderArtifactModel(),
        TilePlanner(
            TilePlannerConfig(
                tile_size=2,
                overlap=0,
                merge_strategy=TileMergeStrategy.CROP_OVERLAP,
            )
        ),
    )

    feather_runner = TiledSuperResolutionRunner(
        BorderArtifactModel(),
        TilePlanner(
            TilePlannerConfig(
                tile_size=2,
                overlap=1,
                merge_strategy=TileMergeStrategy.FEATHER,
            )
        ),
    )

    no_overlap_result = no_overlap_runner.predict(model_input)
    feather_result = feather_runner.predict(model_input)

    assert no_overlap_result.output.values[1][1] == 10.0
    assert feather_result.output.values[1][1] == 1.0

    assert feather_result.output.shape == no_overlap_result.output.shape

    assert feather_result.output.metadata["merge_strategy"] == "feather"


def test_feather_merge_covers_every_output_pixel() -> None:
    model_input = make_model_input(
        height=7,
        width=7,
    )

    runner = TiledSuperResolutionRunner(
        BorderArtifactModel(),
        TilePlanner(
            TilePlannerConfig(
                tile_size=4,
                overlap=2,
                merge_strategy=TileMergeStrategy.FEATHER,
            )
        ),
    )

    result = runner.predict(model_input)

    assert result.output.shape == (7, 7)

    values = [value for row in result.output.values for value in row]

    assert len(values) == 49

    # BorderArtifactModel produz apenas 1 ou 10.
    # Portanto nenhum pixel deveria terminar vazio/zero.
    assert all(value > 0.0 for value in values)

    assert result.output.metadata["merge_strategy"] == "feather"


def test_crop_overlap_merge_remains_supported() -> None:
    model_input = make_model_input()

    runner = TiledSuperResolutionRunner(
        FakeSuperResolutionModel(),
        TilePlanner(
            TilePlannerConfig(
                tile_size=2,
                overlap=1,
                merge_strategy=TileMergeStrategy.CROP_OVERLAP,
            )
        ),
    )

    result = runner.predict(model_input)

    assert result.output.shape == (4, 4)

    assert result.output.metadata["merge_strategy"] == "crop_overlap"


def test_contiguous_average_merge_preserves_shape() -> None:
    model_input = make_model_input()
    runner = TiledSuperResolutionRunner(
        FakeSuperResolutionModel(),
        TilePlanner(
            TilePlannerConfig(
                tile_size=2,
                overlap=1,
                merge_strategy=TileMergeStrategy.AVERAGE,
            )
        ),
    )

    result = runner.predict(model_input)

    assert result.output.shape == (4, 4)
    assert result.output.metadata["merge_strategy"] == "average"
