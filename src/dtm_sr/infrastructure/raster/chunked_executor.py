"""Rasterio-backed spatial chunk executor for memory-bounded real pipeline runs."""

from __future__ import annotations

import tempfile
from collections.abc import Mapping
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelOutput
from dtm_sr.application.processing import (
    SpatialChunk,
    SpatialChunkPlanner,
    SpatialChunkPlannerConfig,
)
from dtm_sr.application.workers.real_pipeline_execution import (
    CancellationCheck,
    RealPipelineCostEstimate,
    RealPipelineExecutionRequest,
    RealPipelineExecutionResult,
    RealPipelineExecutor,
    RealPipelineProgressCallback,
    RealPipelineStepCallback,
)
from dtm_sr.domain import AreaOfInterest, GridSpec, ProcessingStep
from dtm_sr.infrastructure.raster.aoi_transform import transform_aoi_to_wgs84
from dtm_sr.infrastructure.raster.cog_exporter import CogExporter


class RasterioChunkedRealPipelineExecutor:
    """Run the real pipeline one WGS84 AOI chunk at a time and mosaic final chunks."""

    def __init__(
        self,
        delegate: RealPipelineExecutor,
        *,
        planner_config: SpatialChunkPlannerConfig | None = None,
    ) -> None:
        self._delegate = delegate
        self._planner = SpatialChunkPlanner(planner_config)

    def execute(
        self,
        request: RealPipelineExecutionRequest,
        *,
        on_step_completed: RealPipelineStepCallback | None = None,
        on_progress: RealPipelineProgressCallback | None = None,
        should_cancel: CancellationCheck | None = None,
    ) -> RealPipelineExecutionResult:
        """Execute chunks when the FABDEM WGS84 AOI exceeds the configured chunk size."""
        if request.processing_aoi_override is not None or request.stac_aoi_override is not None:
            return self._delegate.execute(
                request,
                on_step_completed=on_step_completed,
                on_progress=on_progress,
                should_cancel=should_cancel,
            )

        source_aoi = _fabdem_aoi_wgs84(request.fabdem_path)
        chunks = self._planner.plan(source_aoi)
        if len(chunks) <= 1:
            return self._delegate.execute(
                request,
                on_step_completed=on_step_completed,
                on_progress=on_progress,
                should_cancel=should_cancel,
            )

        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        with tempfile.TemporaryDirectory(prefix="dtm_sr_chunks_") as temp_dir:
            temp_root = Path(temp_dir)
            cropped_paths: list[Path] = []
            first_result: RealPipelineExecutionResult | None = None
            for chunk in chunks:
                _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
                result = self._delegate.execute(
                    RealPipelineExecutionRequest(
                        fabdem_path=request.fabdem_path,
                        job_id=request.job_id,
                        correlation_id=request.correlation_id,
                        stac_aoi_override=chunk.expanded_aoi,
                        processing_aoi_override=chunk.expanded_aoi,
                        execution_config_override=request.execution_config_override,
                    ),
                    on_step_completed=_chunk_step_callback(on_step_completed, chunk),
                    on_progress=on_progress,
                    should_cancel=should_cancel,
                )
                first_result = first_result or result
                chunk_path = temp_root / f"chunk_{chunk.index:05d}.tif"
                chunk_path.write_bytes(result.output_export.content)
                cropped_path = temp_root / f"chunk_{chunk.index:05d}_core.tif"
                _crop_chunk_to_core(chunk_path, cropped_path, chunk.core_aoi)
                cropped_paths.append(cropped_path)
                if on_progress is not None:
                    on_progress(
                        ProcessingStep.INFERENCING,
                        chunk.index + 1,
                        len(chunks),
                        {"progress_kind": "spatial_chunk", "chunk_index": chunk.index},
                    )

            if first_result is None:  # pragma: no cover - protected by len(chunks) check.
                raise _chunk_error("No spatial chunks were executed.", {})

            model_output = _mosaic_outputs(
                cropped_paths,
                first_result.model_output.model_id,
                first_result.model_output.model_version,
                source_aoi,
                len(chunks),
            )
            output_export = CogExporter().export(model_output)
            return replace(
                first_result,
                model_output=model_output,
                output_export=output_export,
                stac_aoi=source_aoi,
                processing_aoi=None,
                cost_estimate=_cost_estimate_for_output(model_output),
            )


def _chunk_step_callback(
    callback: RealPipelineStepCallback | None,
    chunk: SpatialChunk,
) -> RealPipelineStepCallback | None:
    if callback is None:
        return None

    def wrapped(step: ProcessingStep, details: Mapping[str, Any]) -> None:
        callback(
            step,
            {
                **dict(details),
                "spatial_chunk_index": chunk.index,
                "spatial_chunk_core_aoi": chunk.core_aoi.bounds,
                "spatial_chunk_expanded_aoi": chunk.expanded_aoi.bounds,
            },
        )

    return wrapped


def _fabdem_aoi_wgs84(path: Path) -> AreaOfInterest:
    rasterio = _rasterio()
    with rasterio.open(path) as dataset:
        if dataset.crs is None:
            raise _chunk_error(
                "FABDEM CRS is required before planning spatial chunks.",
                {"path": str(path)},
            )
        source = AreaOfInterest(
            bounds=(
                float(dataset.bounds.left),
                float(dataset.bounds.bottom),
                float(dataset.bounds.right),
                float(dataset.bounds.top),
            ),
            crs=str(dataset.crs),
        )
    return transform_aoi_to_wgs84(source)


def _crop_chunk_to_core(input_path: Path, output_path: Path, core_aoi: AreaOfInterest) -> None:
    rasterio = _rasterio()
    warp = import_module("rasterio.warp")
    windows = import_module("rasterio.windows")
    with rasterio.open(input_path) as dataset:
        core_bounds = warp.transform_bounds(
            core_aoi.crs,
            dataset.crs,
            core_aoi.min_x,
            core_aoi.min_y,
            core_aoi.max_x,
            core_aoi.max_y,
            densify_pts=21,
        )
        window = windows.from_bounds(*core_bounds, transform=dataset.transform)
        window = window.round_offsets().round_lengths()
        window = _clamp_window(window, dataset.width, dataset.height)
        if int(window.width) <= 0 or int(window.height) <= 0:
            raise _chunk_error(
                "Spatial chunk core produced an empty output window.",
                {"input_path": str(input_path), "core_aoi": core_aoi.bounds},
            )
        data = dataset.read(1, window=window)
        profile = dataset.profile.copy()
        profile.update(
            height=int(window.height),
            width=int(window.width),
            transform=dataset.window_transform(window),
        )
        with rasterio.open(output_path, "w", **profile) as output:
            output.write(data, 1)


def _clamp_window(window: Any, width: int, height: int) -> Any:
    windows = import_module("rasterio.windows")
    col_off = max(0, int(window.col_off))
    row_off = max(0, int(window.row_off))
    col_end = min(width, int(window.col_off + window.width))
    row_end = min(height, int(window.row_off + window.height))
    return windows.Window(col_off, row_off, max(0, col_end - col_off), max(0, row_end - row_off))


def _mosaic_outputs(
    paths: list[Path],
    model_id: str,
    model_version: str,
    source_aoi: AreaOfInterest,
    chunk_count: int,
) -> ModelOutput:
    rasterio = _rasterio()
    merge = import_module("rasterio.merge")
    datasets = [rasterio.open(path) for path in paths]
    try:
        mosaic, transform = merge.merge(datasets, method="first")
        first = datasets[0]
        affine_transform = (
            float(transform.a),
            float(transform.b),
            float(transform.c),
            float(transform.d),
            float(transform.e),
            float(transform.f),
        )
        grid = GridSpec(
            crs=str(first.crs),
            transform=affine_transform,
            width=int(mosaic.shape[2]),
            height=int(mosaic.shape[1]),
            resolution=(abs(float(transform.a)), abs(float(transform.e))),
        )
        values = tuple(tuple(float(value) for value in row) for row in mosaic[0].tolist())
    finally:
        for dataset in datasets:
            dataset.close()

    return ModelOutput(
        model_id=model_id,
        model_version=model_version,
        target_grid=grid,
        values=values,
        metadata={
            "runner": "spatial_chunked",
            "output_semantics": "absolute_dem_meters",
            "spatial_chunking": {
                "chunk_count": chunk_count,
                "source_aoi": {"bounds": source_aoi.bounds, "crs": source_aoi.crs},
            },
        },
    )


def _cost_estimate_for_output(output: ModelOutput) -> RealPipelineCostEstimate:
    pixel_count = output.target_grid.width * output.target_grid.height
    return RealPipelineCostEstimate(
        target_grid_width=output.target_grid.width,
        target_grid_height=output.target_grid.height,
        target_pixel_count=pixel_count,
        channel_count=7,
        estimated_output_bytes=pixel_count * 4,
        estimated_input_stack_bytes=0,
        export_input_stack=False,
    )


def _raise_if_canceled(
    should_cancel: CancellationCheck | None,
    job_id: str,
    correlation_id: str,
) -> None:
    if should_cancel is None or not should_cancel():
        return
    raise ApplicationError(
        ApplicationErrorCode.JOB_CANCELED,
        "Job cancellation was requested.",
        {"job_id": job_id, "correlation_id": correlation_id},
        retryable=False,
    )


def _rasterio() -> Any:
    try:
        return import_module("rasterio")
    except ImportError as exc:  # pragma: no cover - depends on optional geo extra.
        raise _chunk_error(
            "Rasterio is required for spatial chunked real pipeline execution.",
            {"extra": "geo"},
        ) from exc


def _chunk_error(message: str, details: dict[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_REQUEST,
        message,
        details,
        retryable=False,
    )


__all__ = ["RasterioChunkedRealPipelineExecutor"]
