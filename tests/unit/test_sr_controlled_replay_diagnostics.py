"""Offline observational invariance, captured tensors and real raster stage mathematics."""

from __future__ import annotations

import importlib.util
import inspect
import json
import math
import subprocess
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.io import MemoryFile
from rasterio.windows import Window

from dtm_sr.application.errors import ApplicationError
from dtm_sr.application.model_contracts import load_default_input_schema
from dtm_sr.application.ports import (
    BandAsset,
    ModelInput,
    ModelOutput,
    ProviderError,
    ProviderErrorCode,
    SceneMetadata,
)
from dtm_sr.application.processing import (
    InputStack,
    StackChannel,
    TiledSuperResolutionRunner,
    TilePlanner,
    TilePlannerConfig,
)
from dtm_sr.application.workers.real_pipeline_execution import (
    RealPipelineExecutionConfig,
    RealPipelineExecutionRequest,
    RealPipelineExecutor,
    finalize_residual_model_output,
)
from dtm_sr.domain import AreaOfInterest, GridSpec
from dtm_sr.infrastructure.raster import (
    RasterioAoiToWgs84Transformer,
    RasterioRealInputStackBuilder,
)
from dtm_sr.infrastructure.raster import chunked_executor as production
from dtm_sr.infrastructure.raster.cog_exporter import CogExporter
from dtm_sr.infrastructure.raster.sr_controlled_replay_diagnostics import (
    ObservedModel,
    ReplayObserver,
    captured_tensor_replay,
    closure_statistics,
    compare_stage_overlap,
    diagnose_controlled_replay,
    difference_statistics,
    finalize_saved_replay,
    grid_dict,
    load_captured_tensor,
    raw_effective_correlation,
    roi_match,
    save_tensor,
    source_window_copy,
    stage_statistics,
    tensor_hash,
    write_json,
    write_replay_reports,
    write_stage_tiffs,
)
from dtm_sr.infrastructure.raster.sr_structure_diagnostics import file_identity
from dtm_sr.infrastructure.raster.sr_terrain_diagnostics import classify_terrain

spec = importlib.util.spec_from_file_location(
    "controlled_replay_legacy",
    Path(__file__).parents[1] / "fixtures/controlled_replay_pre_observer.py",
)
assert spec is not None
assert spec.loader is not None
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
NAMES = load_default_input_schema().channel_order


def grid(width: int = 3, height: int = 2) -> GridSpec:
    return GridSpec(
        crs="EPSG:3857",
        transform=(10, 0, 1000, 0, -10, -3200000),
        width=width,
        height=height,
        resolution=(10, 10),
    )


def stack(base: Any, invalid: Any | None = None) -> InputStack:
    values = np.asarray(base, dtype="float64")
    invalid = (
        np.zeros(values.shape, dtype=bool) if invalid is None else np.asarray(invalid, dtype=bool)
    )
    arrays = [
        values,
        *[np.full(values.shape, v) for v in (0.2, 0.15, 0.1, 0.6, 0.5)],
        (~invalid).astype(float),
    ]
    schema = load_default_input_schema()
    return InputStack(
        schema_version="1.0.0",
        model_id="synthetic-residual",
        model_version="fixture",
        target_grid=grid(values.shape[1], values.shape[0]),
        channels=tuple(
            StackChannel(
                index=s.index,
                name=s.name,
                dtype=s.dtype,
                values=tuple(tuple(float(v) for v in row) for row in arrays[i]),
            )
            for i, s in enumerate(schema.channels)
        ),
        invalid_mask=tuple(tuple(bool(v) for v in row) for row in invalid),
    )


def raw_output(s: InputStack, values: Any) -> ModelOutput:
    return ModelOutput(
        model_id="synthetic-residual",
        model_version="fixture",
        target_grid=s.target_grid,
        values=np.asarray(values, dtype="float64").tolist(),
        values_already_validated=True,
        metadata={"output_semantics": "residual_dem_meters"},
    )


class Tensor:
    def __init__(self, values: Any) -> None:
        self.values = np.asarray(values, dtype="float32")
        self.shape = self.values.shape
        self.device = "cpu"
        self.requires_grad = False

    def detach(self) -> Tensor:
        return self

    def cpu(self) -> Tensor:
        return self

    def numpy(self) -> Any:
        return self.values


class Hook:
    def __init__(self, hooks: list[Any], callback: Any) -> None:
        self.hooks, self.callback = hooks, callback

    def remove(self) -> None:
        self.hooks.remove(self.callback)


class ToyModule:
    """Simple algebraic fixture, not a DeepDEM architecture or scientific input substitute."""

    def __init__(self, value: float = 0.1234) -> None:
        self.training = False
        self.value = value
        self.pre: list[Any] = []
        self.post: list[Any] = []

    def eval(self) -> ToyModule:
        self.training = False
        return self

    def register_forward_pre_hook(self, callback: Any) -> Hook:
        self.pre.append(callback)
        return Hook(self.pre, callback)

    def register_forward_hook(self, callback: Any) -> Hook:
        self.post.append(callback)
        return Hook(self.post, callback)

    def __call__(self, tensor: Tensor) -> Tensor:
        for callback in self.pre:
            assert callback(self, (tensor,)) is None
        output = Tensor(np.full((1, 1, *tensor.shape[-2:]), self.value))
        for callback in self.post:
            assert callback(self, (tensor,), output) is None
        return output


class ToyRunner:
    def __init__(self, value: float = 0.1234) -> None:
        self.module = ToyModule(value)
        self.calls = 0

    def _load_model(self) -> Any:
        return SimpleNamespace(model=self.module)

    def predict(self, mi: ModelInput) -> ModelOutput:
        self.calls += 1
        raw = self.module(Tensor([mi.values]))
        return ModelOutput(
            model_id="synthetic-residual",
            model_version="fixture",
            target_grid=mi.target_grid,
            values=raw.values[0, 0].tolist(),
            metadata={
                "checkpoint_sha256": "synthetic_fixture",
                "output_semantics": "residual_dem_meters",
            },
        )


def raster(
    path: Path,
    values: Any,
    *,
    transform: Affine | None = None,
    nodata: float | None = None,
    mask: Any | None = None,
) -> Path:
    values = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=values.shape[1],
        height=values.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:3857",
        transform=transform or Affine(*grid().transform),
        nodata=nodata,
    ) as writer:
        writer.write(values, 1)
        if mask is not None:
            writer.write_mask(np.asarray(mask, dtype="uint8") * 255)
    return path


def small_executor(
    tmp_path: Path,
    observer: ReplayObserver | None = None,
    *,
    source_values: Any | None = None,
    provider: Any | None = None,
) -> tuple[Any, ToyRunner, Path]:
    transform = Affine(30, 0, 1000, 0, -30, -3200000)
    values = np.full((5, 7), 10000) if source_values is None else np.asarray(source_values)
    source = raster(tmp_path / "source.tif", values, transform=transform)
    paths = {
        band: raster(
            tmp_path / f"{band}.tif",
            np.full(values.shape, value),
            transform=transform,
            nodata=-9999,
        )
        for band, value in (("B02", 1000), ("B03", 1500), ("B04", 2000), ("B08", 6000))
    }
    scene = SceneMetadata(
        provider="synthetic_fixture",
        scene_id="fixture",
        acquired_at=date(2026, 8, 1),
        cloud_cover_percent=0,
        bands={
            band: BandAsset(
                band_id=band,
                uri=str(path),
                resolution_m=10,
                scale_factor=0.0001,
                unit="surface_reflectance",
                nodata_value=-9999,
            )
            for band, path in paths.items()
        },
    )

    class Provider:
        def fetch_sentinel2(self, _query: Any) -> Any:
            return scene

    model = ToyRunner()
    model_wrapper = ObservedModel(model, observer)
    executor = RealPipelineExecutor(
        imagery_provider=provider or Provider(),
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(
            model_wrapper, TilePlanner(TilePlannerConfig(tile_size=8, overlap=2))
        ),
        output_exporter=CogExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=RealPipelineExecutionConfig(
            temporal_start=date(2026, 8, 1), temporal_end=date(2026, 8, 31), dem_vertical_scale=0.01
        ),
        diagnostic_observer=observer,
    )
    return executor, model, source


@pytest.mark.parametrize(
    ("value", "applied", "rejected"),
    [
        (-51, 0, True),
        (-50, -50, False),
        (-49.999, -49.999, False),
        (-0.005, -0.005, False),
        (0, 0, False),
        (0.005, 0.005, False),
        (49.999, 49.999, False),
        (50, 50, False),
        (50.00001, 0, True),
        (51, 0, True),
        (math.nan, 0, True),
        (math.inf, 0, True),
        (-math.inf, 0, True),
    ],
)
def test_frozen_before_refactor_equals_optional_observer(
    value: float, applied: float, rejected: bool
) -> None:
    s = stack([[100.123]])
    raw = raw_output(s, [[value]])
    before = legacy.finalize_residual_model_output(stack=s, raw_output=raw)
    disabled = finalize_residual_model_output(stack=s, raw_output=raw, diagnostic_observer=None)
    records = []
    observed = finalize_residual_model_output(
        stack=s,
        raw_output=raw,
        diagnostic_observer=lambda event, data: records.append((event, data)),
    )
    assert before.values == disabled.values == observed.values
    record = records[0][1]
    assert record["B_current"] == ((100.123,),)
    assert record["A_local"] == ((applied,),)
    assert record["rejected"] == ((rejected,),)
    assert record["accepted"] == ((not rejected,),)
    assert observed.values == ((round(100.123 + applied, 2),),)


def test_source_invalid_precedes_threshold_guard() -> None:
    s = stack([[0]], [[True]])
    records = []
    output = finalize_residual_model_output(
        stack=s,
        raw_output=raw_output(s, [[100]]),
        diagnostic_observer=lambda _, data: records.append(data),
    )
    assert output.values == ((-9999.0,),)
    assert records[0]["accepted"] == records[0]["rejected"] == ((False,),)
    assert records[0]["A_local"] == ((0,),)
    assert np.isnan(records[0]["U"][0][0])


@pytest.mark.parametrize("invalid", [False, True])
def test_zero_source_is_not_automatically_ocean_mask(invalid: bool) -> None:
    s = stack([[0]], [[invalid]])
    output = finalize_residual_model_output(stack=s, raw_output=raw_output(s, [[0.5]]))
    assert output.values == ((-9999.0 if invalid else 0.5,),)
    assert s.values[-1] == ((0.0 if invalid else 1.0,),)


def test_raw_zero_unmasked_output_and_composition_closure() -> None:
    s = stack([[123.456]])
    output = finalize_residual_model_output(stack=s, raw_output=raw_output(s, [[0]]))
    assert output.values == ((123.46,),)
    assert (
        closure_statistics(np.array([123.456]), np.array([123.456]) + 0, np.array([True]))[
            "max_abs_closure_error"
        ]
        == 0
    )


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_normal_model_dto_refuses_nonfinite_before_finalizer(value: float) -> None:
    with pytest.raises(ApplicationError, match="NaN or Inf"):
        ModelOutput(
            model_id="residual", model_version="fixture", target_grid=grid(1, 1), values=[[value]]
        )


def test_observed_model_none_returns_exact_same_output_once() -> None:
    mi = ModelInput.from_stack(stack([[0]]))
    expected = raw_output(stack([[0]]), [[1]])

    class Delegate:
        def predict(self, model_input: ModelInput) -> ModelOutput:
            assert model_input is mi
            return expected

    assert ObservedModel(Delegate(), None).predict(mi) is expected


def test_exact_forward_capture_channels_tensor_manifest_and_replay(tmp_path: Path) -> None:
    obs = ReplayObserver(tmp_path, {"checkpoint_sha256": "synthetic_fixture"})
    model = ToyRunner()
    obs.attach(model)
    mi = ModelInput.from_stack(stack([[100, 0], [101, 102]], [[False, True], [False, False]]))
    result = ObservedModel(model, obs).predict(mi)
    obs.close()
    record = obs.forward_records[0]
    assert record["shape"] == [1, 7, 2, 2]
    assert record["dtype"] == "float32"
    assert record["channel_order"] == list(NAMES)
    assert record["channels"][-1]["schema_dtype"] == "uint8"
    assert record["channels"][-1]["tensor_dtype"] == "float32"
    assert record["channels"][-1]["min"] == 0
    assert record["channels"][-1]["max"] == 1
    assert record["output_shape"] == [1, 1, 2, 2]
    assert record["P_raw"]["count"] == 4
    assert record["P_raw_model_valid"]["count"] == 3
    assert (
        json.loads((tmp_path / "chunk_00000/tiles/forward_00000/input_manifest.json").read_text())[
            "tensor_logical_sha256"
        ]
        == record["tensor_logical_sha256"]
    )
    repeat = captured_tensor_replay(record, model)
    assert repeat["same_tensor_delivered"] is True
    assert repeat["exact_equal"] is True
    assert repeat["max_abs_difference"] == 0
    assert np.array_equal(np.asarray(result.values), np.full((2, 2), np.float32(0.1234)))
    assert not model.module.pre
    assert not model.module.post


def test_tensor_hash_distinguishes_shape_dtype_and_value_and_refuses_pickle(tmp_path: Path) -> None:
    values = np.zeros((1, 7, 2, 3), dtype="float32")
    hashes = {
        tensor_hash(values),
        tensor_hash(values.reshape(1, 7, 3, 2)),
        tensor_hash(values.astype("float64")),
        tensor_hash(values + 1),
    }
    assert len(hashes) == 4
    record = save_tensor(tmp_path / "input.npz", values, NAMES, {"grid": grid_dict(grid())})
    copied, _ = load_captured_tensor(tmp_path / "input.npz", record["tensor_logical_sha256"])
    assert np.array_equal(values, copied)
    assert copied.dtype == values.dtype
    with np.load(tmp_path / "input.npz", allow_pickle=False) as saved:
        assert set(saved.files) == {"tensor", "channel_names", "shape", "dtype", "metadata_json"}
    with pytest.raises(ValueError, match="hash/shape/dtype"):
        load_captured_tensor(tmp_path / "input.npz", "wrong")


def test_tensor_writer_no_overwrite_or_checkpoint_copy(tmp_path: Path) -> None:
    checkpoint = tmp_path / "checkpoint.ckpt"
    checkpoint.write_bytes(b"fixture checkpoint untouched")
    before = file_identity(checkpoint)
    values = np.zeros((1, 7, 2, 3), dtype="float32")
    save_tensor(tmp_path / "input.npz", values, NAMES, {"checkpoint_sha256": before["sha256"]})
    assert file_identity(checkpoint) == before
    with pytest.raises(FileExistsError):
        save_tensor(tmp_path / "input.npz", values, NAMES, {})
    with pytest.raises(ValueError, match="exactly"):
        save_tensor(tmp_path / "bad.npz", values[0], NAMES, {})


def test_stage_tiff_writer_grid_dtype_bands_and_overwrite(tmp_path: Path) -> None:
    g = grid()
    surfaces = {"B_current": np.ones((2, 3)) * 100, "A_effective": np.full((2, 3), 0.25)}
    masks = {"model_mask": np.ones((2, 3), dtype="uint8")}
    write_stage_tiffs(tmp_path, g, surfaces, masks)
    with rasterio.open(tmp_path / "stages_float.tif") as dataset:
        assert dataset.descriptions == ("B_current", "A_effective")
        assert dataset.dtypes == ("float32", "float32")
        assert dataset.transform == Affine(*g.transform)
        assert str(dataset.crs) == g.crs
    with rasterio.open(tmp_path / "stages_masks.tif") as dataset:
        assert dataset.dtypes == ("uint8",)
    with pytest.raises(ValueError, match="already exists"):
        write_stage_tiffs(tmp_path, g, surfaces, masks)


def test_observer_budget_checked_before_tensor_materialization(tmp_path: Path) -> None:
    obs = ReplayObserver(tmp_path, {}, max_pixels=4)
    obs.active_input = ModelInput.from_stack(stack([[1, 1, 1], [1, 1, 1]]))

    class Oversized:
        shape = (1, 7, 100000, 100000)

        def detach(self) -> Any:
            raise AssertionError("Whole mosaic tensor must never be copied")

    with pytest.raises(ValueError, match="bounded"):
        obs.forward_input(SimpleNamespace(training=False), (Oversized(),))
    with pytest.raises(ValueError, match="bounded"):
        obs.mosaic_begin({"grid": grid(100000, 100000), "chunks": ()})
    assert obs.forward_records == []
    assert obs.pending is None


def test_stages_statistics_finitude_thresholds_quantization_and_closure() -> None:
    stats = stage_statistics([0, 0.01, 0.1, 50, 50.1, np.nan, np.inf])
    assert stats["nan_count"] == stats["inf_count"] == 1
    assert stats["count"] == 5
    assert stats["count_abs_gt_50"] == 1
    assert stats["count_exact_zero"] == 1
    for key in ("mean", "mean_abs", "std_population", "rmse", "P01", "P05", "P50", "P95", "P99"):
        assert stats[key] is not None
    u = np.array([100.0049, 100.0051, 100.1234])
    c = np.asarray([round(float(v), 2) for v in u], dtype="float32").astype("float64")
    q = c - u
    assert np.max(np.abs(q)) < 0.00501
    valid = np.ones(3, dtype=bool)
    assert closure_statistics(c, u + q, valid)["max_abs_closure_error"] == 0
    assert difference_statistics(c, c)["exact_equal"] is True


def test_report_renderer_handles_numpy_boolean_without_overwriting(tmp_path: Path) -> None:
    report = {
        "status": "succeeded",
        "provenance_status": "exact_current_pipeline_replay",
        "ROIs": [],
        "questions": {"14": {"increasing": np.bool_(False)}},
        "limitations": [],
    }
    write_replay_reports(report, tmp_path)
    assert json.loads((tmp_path / "controlled_replay.json").read_text())["questions"]["14"] == {
        "increasing": False
    }
    assert "false" in (tmp_path / "controlled_replay.md").read_text()
    with pytest.raises(FileExistsError):
        write_replay_reports(report, tmp_path)


def test_saved_report_finalization_refuses_existing_products(tmp_path: Path) -> None:
    (tmp_path / "controlled_replay.md").write_text("Earlier evidence")
    with pytest.raises(ValueError, match="never overwrite"):
        finalize_saved_replay(tmp_path)


def test_stage_overlap_identifies_first_differing_stage_without_resampling(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    g = grid()
    for folder, correction in ((first, 0), (second, 0.01)):
        write_stage_tiffs(
            folder,
            g,
            {"B_current": np.full((2, 3), 100), "A_effective": np.full((2, 3), correction)},
            {"output_valid_mask": np.ones((2, 3), dtype="uint8")},
        )
    comparison = compare_stage_overlap(first, second)
    assert comparison["stages"]["B_current"]["exact_equal"] is True
    assert comparison["stages"]["A_effective"]["max_abs_difference"] == pytest.approx(0.01)
    assert comparison["mask_changed_counts"]["output_valid_mask"] == 0


def test_full_synthetic_current_pipeline_capture_none_invariance_partial_edges(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "capture"
    folder.mkdir()
    obs = ReplayObserver(folder, {"fixture_only": True})
    executor, runner, source = small_executor(tmp_path, obs)
    obs.attach(runner)
    config = RealPipelineExecutionConfig(
        temporal_start=date(2026, 8, 1), temporal_end=date(2026, 8, 31), dem_vertical_scale=0.01
    )
    request = RealPipelineExecutionRequest(
        fabdem_path=source,
        job_id="fixture",
        correlation_id="test",
        execution_config_override=config,
    )
    result = executor.execute(request)
    obs.close()
    executor._diagnostic_observer = None
    executor._tiled_runner._model = runner
    unobserved = executor.execute(request)
    assert result.model_output.values == unobserved.model_output.values
    assert obs.chunk_records[0]["closure"]["composition"]["max_abs_closure_error"] == 0
    assert obs.chunk_records[0]["closure"]["rounding"]["max_abs_closure_error"] == 0
    assert obs.chunk_records[0]["channel_order"] == list(NAMES)
    assert obs.chunk_records[0]["masks"]["source_invalid_count"] == 0
    assert obs.chunk_records[0]["rejection"]["rejected_count"] == 0
    assert obs.chunk_records[0]["output_valid_count"] == 15 * 21
    assert len(obs.forward_records) > 1
    assert any(r["shape"][-1] < 12 or r["shape"][-2] < 12 for r in obs.forward_records)
    assert obs.pending is None
    assert obs.max_forward_pixels <= 12 * 12
    assert obs.chunk_records[0]["tile_plan"]["config"]["merge_strategy"] == "cosine_feather"


def test_observer_defaults_are_none() -> None:
    for function in (
        RealPipelineExecutor.__init__,
        production.RasterioChunkedRealPipelineExecutor.__init__,
        production._blend_chunk_with_feather,
        production._mosaic_outputs,
        production._repair_mosaic_with_reference_dem,
        finalize_residual_model_output,
    ):
        assert inspect.signature(function).parameters["diagnostic_observer"].default is None


def test_actual_bbox_boundary_uses_source_lattice_without_manual_tensor_crop(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "capture"
    folder.mkdir()
    obs = ReplayObserver(folder, {"fixture_only": True})
    executor, runner, source = small_executor(tmp_path, obs)
    obs.attach(runner)
    result = executor.execute(
        RealPipelineExecutionRequest(
            fabdem_path=source,
            job_id="fixture",
            correlation_id="test",
            processing_aoi_override=AreaOfInterest(
                bounds=(990, -3200140, 1115, -3199990), crs="EPSG:3857"
            ),
        )
    )
    obs.close()
    target = result.model_output.target_grid
    transform = Affine(*target.transform)
    with rasterio.open(source) as dataset:
        bounds = rasterio.transform.array_bounds(target.height, target.width, transform)
        assert bounds[0] >= dataset.bounds.left
        assert bounds[1] >= dataset.bounds.bottom
        assert bounds[2] <= dataset.bounds.right
        assert bounds[3] <= dataset.bounds.top
    assert (transform.c - 1000) % 10 == 0
    assert (transform.f + 3200000) % 10 == 0
    assert target.width < 21
    assert target.height <= 15
    assert obs.chunk_records[0]["grid"] == grid_dict(target)


@pytest.mark.parametrize("invalid_source", [False, True])
def test_actual_source_and_sentinel_masks_remain_distinct(
    tmp_path: Path, invalid_source: bool
) -> None:
    folder = tmp_path / "capture"
    folder.mkdir()
    obs = ReplayObserver(folder, {"fixture_only": True})
    executor, runner, source = small_executor(tmp_path, obs)
    with rasterio.open(source, "r+") as writer:
        mask = np.ones((5, 7), dtype="uint8") * 255
        if invalid_source:
            mask[2, 3] = 0
        writer.write_mask(mask)
    with rasterio.open(tmp_path / "B04.tif", "r+") as writer:
        values = writer.read(1)
        values[2, 3] = -9999
        writer.write(values, 1)
    obs.attach(runner)
    result = executor.execute(
        RealPipelineExecutionRequest(fabdem_path=source, job_id="fixture", correlation_id="test")
    )
    obs.close()
    record = obs.chunk_records[0]
    masks = record["masks"]
    assert masks["spectral_invalid_counts"]["red"] > 0
    assert (masks["source_invalid_count"] > 0) == invalid_source
    with rasterio.open(folder / "chunk_00000/stages_masks.tif") as dataset:
        source_valid = dataset.read(dataset.descriptions.index("source_valid_mask") + 1)
        model_mask = dataset.read(dataset.descriptions.index("model_mask") + 1)
        output_valid = dataset.read(dataset.descriptions.index("output_valid_mask") + 1)
    assert np.array_equal(source_valid, model_mask)
    assert np.array_equal(source_valid, output_valid)
    if not invalid_source:
        assert masks["spectral_invalid_but_dem_valid"]["red"] > 0
        assert np.all(source_valid == 1)
    with MemoryFile(result.output_export.content) as memory, memory.open() as dataset:
        assert np.array_equal(dataset.read_masks(1) > 0, output_valid > 0)


def test_raw_above_threshold_can_influence_accepted_tile_merge() -> None:
    s = stack(np.full((1, 6), 100))

    class Model:
        def predict(self, mi: ModelInput) -> ModelOutput:
            value = 51 if mi.metadata["tile_index"] == 0 else -5
            return ModelOutput(
                model_id="residual",
                model_version="fixture",
                target_grid=mi.target_grid,
                values=np.full(mi.shape[1:], value).tolist(),
            )

    runner = TiledSuperResolutionRunner(
        Model(), TilePlanner(TilePlannerConfig(tile_size=3, overlap=2))
    )
    merged = runner.predict(ModelInput.from_stack(s)).output
    events = []
    final = finalize_residual_model_output(
        stack=s, raw_output=merged, diagnostic_observer=lambda _, payload: events.append(payload)
    )
    assert any(0 < value < 50 for value in merged.values[0])
    assert final.values[0][0] == 100  # unblended 51 is rejected
    assert final.values[0][2] > 100  # raw 51 participated in an accepted merge
    assert events[0]["accepted"][0][2] is True


def test_source_window_preserves_native_values_mask_and_grid(tmp_path: Path) -> None:
    values = np.arange(100, dtype="float32").reshape(10, 10)
    valid = np.ones(values.shape, dtype=bool)
    valid[4, 5] = False
    source = raster(tmp_path / "original.tif", values, mask=valid)
    before = file_identity(source)
    with rasterio.open(source) as dataset:
        result = source_window_copy(dataset, Window(2, 3, 4, 5), tmp_path / "window.tif")
    with rasterio.open(tmp_path / "window.tif") as dataset:
        assert np.array_equal(dataset.read(1), values[3:8, 2:6])
        assert np.array_equal(dataset.read_masks(1) > 0, valid[3:8, 2:6])
        assert dataset.transform == Affine(*grid().transform) * Affine.translation(2, 3)
    assert result["samples_and_masks_exact_equal"] is True
    assert file_identity(source) == before


@pytest.mark.parametrize("strategy", ["none", "observed"])
def test_frozen_feather_array_equal_overlap_and_bounded_snapshot(
    tmp_path: Path, strategy: str
) -> None:
    values = np.full((8, 12), 100, dtype="float32")
    values[0, :] = 0
    path = raster(tmp_path / "chunk.tif", values, nodata=-9999)
    g = grid(12, 8)
    bounds = rasterio.transform.array_bounds(8, 12, Affine(*g.transform))
    aoi = AreaOfInterest(bounds=bounds, crs=g.crs)
    outputs = []
    events = []
    for function in (legacy._blend_chunk_with_feather, production._blend_chunk_with_feather):
        mosaic = np.full((8, 12), -9999, dtype="float32")
        filled = np.zeros((8, 12), dtype=bool)
        weights = np.zeros((8, 12), dtype="float32")
        kwargs = {}
        if function is production._blend_chunk_with_feather and strategy == "observed":
            kwargs["diagnostic_observer"] = lambda event, data: events.append(data)
        with rasterio.open(path) as dataset:
            for _ in range(2):
                function(
                    dataset=dataset,
                    chunk_aoi=aoi,
                    target_grid=g,
                    mosaic=mosaic,
                    filled=filled,
                    weight_sums=weights,
                    nodata=-9999,
                    **kwargs,
                )
        outputs.append((mosaic, filled, weights))
    for old, new in zip(outputs[0], outputs[1], strict=True):
        assert np.array_equal(old, new)
    assert np.max(outputs[1][2]) > 2
    if events:
        assert events[0]["near_zero_artifact"][0].all()
        assert events[0]["destination_weight"].flags.writeable is False
        snapshot = events[0]["destination_weight"]
        snapshot.setflags(write=True)
        snapshot[:] = 0
        assert np.max(outputs[1][2]) > 2


def test_multichunk_expanded_composition_weights_repair_and_rounding(tmp_path: Path) -> None:
    obs = ReplayObserver(tmp_path, {})
    g = grid(3, 2)
    obs.mosaic_begin({"grid": g, "chunks": ()})
    # Independent two-chunk linear mixture, explicit local quantization and float32 accumulation.
    weights = np.full((2, 3), 4.0)
    base = np.full((2, 3), 100.125)
    applied = np.full((2, 3), 0.1234)
    quant = np.full((2, 3), 0.0016)
    obs.mosaic["weight_sum"] = weights
    obs.mosaic["base_sum"] = base * weights
    obs.mosaic["applied_sum"] = applied * weights
    obs.mosaic["quant_sum"] = quant * weights
    observed = (base + applied + quant).astype("float32")
    obs.mosaic["observed_blend"] = observed.astype("float64")
    obs.mosaic["contribution_count"][:] = 2
    repair = np.zeros((2, 3), dtype=bool)
    repair[0, 0] = True
    obs(
        "mosaic_repair",
        {
            "window": Window(0, 0, 3, 2),
            "repair_mask": repair,
            "reference": np.full((2, 3), 200),
            "target_unfilled": repair,
            "target_near_zero": ~repair,
        },
    )
    u = observed.copy()
    u[0, 0] = 200
    obs.mosaic_pre_round(
        {
            "U": u,
            "output_valid": np.ones((2, 3), dtype=bool),
            "sum_weights": weights,
            "rounding_decimals": 2,
            "rounding_dtype": "float32 numpy.round",
        }
    )
    check = obs.mosaic["blend_check"]
    assert check["expanded_composition_closure"]["max_abs_closure_error"] < 1e-12
    assert check["sum_weights_closure"]["max_abs_difference"] == 0
    assert check["fallback_reference_repair_count"] == 1
    assert check["overlap_pixels"] == 6
    assert obs.mosaic["arrays"]["B_current"][0, 0] == 200
    assert obs.mosaic["arrays"]["A_effective"][0, 0] == 0
    assert obs.mosaic["arrays"]["A_model_effective"][0, 0] == 0
    assert check["effective_minus_expected_weighted_model_correction"]["max_abs_difference"] < 0.002


def test_pixel_compatible_raw_effective_correlation(tmp_path: Path) -> None:
    obs = ReplayObserver(tmp_path, {})
    model = ToyRunner(0.5)
    obs.attach(model)
    ObservedModel(model, obs).predict(ModelInput.from_stack(stack([[1, 2, 3], [4, 5, 6]])))
    obs.close()
    result = raw_effective_correlation(
        obs, grid(), np.full((2, 3), 0.5), np.ones((2, 3), dtype=bool)
    )
    assert result["status"] == "executed"
    assert result["count"] == 6
    assert result["pearson"] is None
    different = GridSpec(**{**asdict(grid()), "transform": (10, 0, 1005, 0, -10, -3200000)})
    assert (
        raw_effective_correlation(obs, different, np.ones((2, 3)), np.ones((2, 3), dtype=bool))[
            "status"
        ]
        == "not_executed"
    )


@pytest.mark.parametrize(
    "name", ["ocean_core", "flat_land", "moderate_slope", "steep_rough", "valley_like"]
)
def test_selection_reuses_exact_terrain_classifier(name: str) -> None:
    attrs = {
        key: np.array([[value]], dtype="float64")
        for key, value in {
            "elevation": 100,
            "slope": 1,
            "roughness": 1,
            "curvature": 0,
            "tpi_local": 0,
            "tpi_intermediate": 0,
        }.items()
    }
    if name == "ocean_core":
        attrs["elevation"][:] = 0
    if name == "moderate_slope":
        attrs["slope"][:] = 10
        attrs["roughness"][:] = 5
    if name == "steep_rough":
        attrs["slope"][:] = 30
        attrs["roughness"][:] = 20
    if name == "valley_like":
        attrs["slope"][:] = 10
        attrs["curvature"][:] = 0.01
        attrs["tpi_intermediate"][:] = -1
    classes = classify_terrain(attrs, (-0.001, 0.001), (2, 10), 0.1)
    assert roi_match(name, attrs, classes)[0, 0]


def test_blocked_stac_does_not_infer_or_use_alternate_data(tmp_path: Path) -> None:
    class Blocked:
        def fetch_sentinel2(self, _query: Any) -> Any:
            raise ProviderError(
                ProviderErrorCode.NO_VALID_SENTINEL_SCENE,
                "fixture acquisition blocked",
                {},
                retryable=True,
            )

    executor, runner, source = small_executor(tmp_path, provider=Blocked())
    with pytest.raises(ProviderError, match="blocked"):
        executor.execute(
            RealPipelineExecutionRequest(
                fabdem_path=source, job_id="fixture", correlation_id="test"
            )
        )
    assert runner.calls == 0


def test_output_overwrite_protection_precedes_network_checkpoint(tmp_path: Path) -> None:
    out = tmp_path / "old"
    out.mkdir()
    (out / "keep.json").write_text("preserve")
    with pytest.raises(ValueError, match="never overwrite"):
        diagnose_controlled_replay(
            tmp_path / "dem",
            tmp_path / "sr",
            tmp_path / "baseline",
            tmp_path / "checkpoint",
            out,
            source_dem_vertical_scale=0.01,
            temporal_start="2026-08-01",
            temporal_end="2026-08-31",
            stac_api_url="https://example.invalid",
        )
    assert (out / "keep.json").read_text() == "preserve"


def test_manifest_json_preserves_complete_metadata_and_rejects_overwrite(tmp_path: Path) -> None:
    payload = {
        "source_dem_sha256": "fixture",
        "checkpoint_sha256": "fixture",
        "git_commit": "fixture",
        "Sentinel_item_ids": ["fixture"],
        "assets": {"B04": "fixture"},
        "bbox": [0, 0, 1, 1],
        "target_grid": grid_dict(grid()),
        "channel_order": list(NAMES),
        "dtype": "float32",
        "tensor_sha256": "fixture",
        "inference_parameters": {"tile_size": 128, "overlap": 16, "threshold": 50},
    }
    write_json(tmp_path / "manifest.json", payload)
    assert json.loads((tmp_path / "manifest.json").read_text())["channel_order"] == list(NAMES)
    with pytest.raises(FileExistsError):
        write_json(tmp_path / "manifest.json", {})


def test_cli_requires_explicit_acquisition_and_cpu_only() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/diagnose_sr_controlled_replay.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "--temporal-start" in result.stdout
    assert "--stac-api-url" in result.stdout
    result = subprocess.run(
        [sys.executable, "scripts/diagnose_sr_controlled_replay.py", "--device", "cuda"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
