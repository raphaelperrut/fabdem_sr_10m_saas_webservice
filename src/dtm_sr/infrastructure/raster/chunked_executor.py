"""Rasterio-backed spatial chunk executor for memory-bounded real pipeline runs."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from importlib import import_module
from math import ceil, floor, sqrt
from pathlib import Path
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ModelOutput
from dtm_sr.application.processing import (
    GridAlignmentService,
    SpatialChunk,
    SpatialChunkPlanner,
    SpatialChunkPlannerConfig,
)
from dtm_sr.application.workers.real_pipeline_execution import (
    CancellationCheck,
    RealPipelineCostEstimate,
    RealPipelineDiagnosticObserver,
    RealPipelineExecutionRequest,
    RealPipelineExecutionResult,
    RealPipelineExecutor,
    RealPipelineProgressCallback,
    RealPipelineStepCallback,
)
from dtm_sr.domain import AreaOfInterest, GridSpec, NodataPolicy, ProcessingStep, RasterSpec
from dtm_sr.infrastructure.raster.aoi_transform import transform_aoi_to_wgs84
from dtm_sr.infrastructure.raster.cog_exporter import CogExporter
from dtm_sr.infrastructure.raster.crs_utils import (
    crs_equivalent,
    ensure_rasterio_proj_data,
    normalize_crs_for_rasterio,
)

DEFAULT_MOSAIC_NODATA = -9999.0
DEFAULT_MOSAIC_EDGE_NODATA_WIDTH_PIXELS = 32
DEFAULT_MOSAIC_NEAR_ZERO_NODATA_FLOOR = 0.1
DEFAULT_MOSAIC_NEAR_ZERO_NODATA_MAX = 5.0
DEFAULT_SCIENTIFIC_QA_MAX_SAMPLES = 200_000
DEFAULT_SCIENTIFIC_QA_DELTA_THRESHOLD_METERS = 0.5
SCIENTIFIC_QA_SCHEMA_VERSION = "sr-scientific-validation.v1"


def _observe_array_stage(
    observer: RealPipelineDiagnosticObserver | None,
    event: str,
    **payload: Any,
) -> None:
    """Snapshot arrays only for opt-in observation, protecting production buffers."""
    if observer is None:
        return
    snapshots = {}
    for key, value in payload.items():
        if hasattr(value, "setflags"):
            value = value.copy()
            value.setflags(write=False)
        snapshots[key] = value
    observer(event, snapshots)


class RasterioChunkedRealPipelineExecutor:
    """Run the real pipeline one WGS84 AOI chunk at a time and mosaic final chunks."""

    def __init__(
        self,
        delegate: RealPipelineExecutor,
        *,
        planner_config: SpatialChunkPlannerConfig | None = None,
        cache_root: Path | None = None,
        diagnostic_observer: RealPipelineDiagnosticObserver | None = None,
    ) -> None:
        self._delegate = delegate
        self._planner = SpatialChunkPlanner(planner_config)
        self._cache_root = cache_root
        self._diagnostic_observer = diagnostic_observer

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
        target_grid = _fabdem_target_grid(request.fabdem_path)
        chunks = self._planner.plan(source_aoi)
        if len(chunks) <= 1:
            return self._delegate.execute(
                request,
                on_step_completed=on_step_completed,
                on_progress=on_progress,
                should_cancel=should_cancel,
            )

        _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
        with _chunk_workspace(
            cache_root=self._cache_root,
            request=request,
            chunks=chunks,
            planner_config=self._planner.config,
        ) as temp_root:
            chunk_paths: list[Path] = []
            first_result: RealPipelineExecutionResult | None = None
            cached_paths = [temp_root / f"chunk_{chunk.index:05d}.tif" for chunk in chunks]
            all_chunks_cached = all(_valid_cached_chunk(path) for path in cached_paths)
            for chunk in chunks:
                _raise_if_canceled(should_cancel, request.job_id, request.correlation_id)
                if self._diagnostic_observer is not None:
                    self._diagnostic_observer("chunk_begin", {"chunk": chunk})
                chunk_path = temp_root / f"chunk_{chunk.index:05d}.tif"
                use_cached = _valid_cached_chunk(chunk_path) and not (
                    all_chunks_cached and first_result is None
                )
                if use_cached:
                    chunk_paths.append(chunk_path)
                    if on_progress is not None:
                        on_progress(
                            ProcessingStep.INFERENCING,
                            chunk.index + 1,
                            len(chunks),
                            {
                                "progress_kind": "spatial_chunk",
                                "chunk_index": chunk.index,
                                "chunk_number": chunk.index + 1,
                                "chunk_count": len(chunks),
                                "resumed_from_cache": True,
                            },
                        )
                    continue
                chunk_request = RealPipelineExecutionRequest(
                    fabdem_path=request.fabdem_path,
                    job_id=request.job_id,
                    correlation_id=request.correlation_id,
                    stac_aoi_override=chunk.expanded_aoi,
                    processing_aoi_override=chunk.expanded_aoi,
                    execution_config_override=request.execution_config_override,
                    reference_dem_path=request.reference_dem_path,
                    output_filename=request.output_filename,
                )
                try:
                    result = self._delegate.execute(
                        chunk_request,
                        on_step_completed=_chunk_step_callback(
                            on_step_completed, chunk, len(chunks)
                        ),
                        on_progress=_chunk_progress_callback(on_progress, chunk, len(chunks)),
                        should_cancel=should_cancel,
                    )
                except ApplicationError as exc:
                    empty_chunk = _empty_nodata_chunk_for_expected_failure(chunk_request, exc)
                    if empty_chunk is None:
                        raise
                    _write_chunk_atomically(chunk_path, empty_chunk)
                    chunk_paths.append(chunk_path)
                    if on_progress is not None:
                        on_progress(
                            ProcessingStep.INFERENCING,
                            chunk.index + 1,
                            len(chunks),
                            {
                                "progress_kind": "spatial_chunk",
                                "chunk_index": chunk.index,
                                "chunk_number": chunk.index + 1,
                                "chunk_count": len(chunks),
                                "resumed_from_cache": False,
                                "empty_dem_chunk": True,
                            },
                        )
                    continue
                first_result = first_result or result
                if self._diagnostic_observer is not None:
                    self._diagnostic_observer("chunk_result", {"chunk": chunk, "result": result})
                _write_chunk_atomically(chunk_path, result.output_export.content)
                chunk_paths.append(chunk_path)
                if on_progress is not None:
                    on_progress(
                        ProcessingStep.INFERENCING,
                        chunk.index + 1,
                        len(chunks),
                        {
                            "progress_kind": "spatial_chunk",
                            "chunk_index": chunk.index,
                            "chunk_number": chunk.index + 1,
                            "chunk_count": len(chunks),
                            "resumed_from_cache": False,
                        },
                    )

            if first_result is None:  # pragma: no cover - protected by len(chunks) check.
                raise _chunk_error("No spatial chunks were executed.", {})

            model_output = _mosaic_outputs(
                chunk_paths,
                chunks,
                first_result.model_output.model_id,
                first_result.model_output.model_version,
                source_aoi,
                target_grid,
                self._planner.config,
                request.fabdem_path,
                request.reference_dem_path,
                dem_vertical_scale=(
                    request.execution_config_override.dem_vertical_scale
                    if request.execution_config_override is not None
                    else 1.0
                ),
                dem_zero_is_nodata=(
                    request.execution_config_override.dem_zero_is_nodata
                    if request.execution_config_override is not None
                    else False
                ),
                output_precision_decimals=(
                    request.execution_config_override.output_precision_decimals
                    if request.execution_config_override is not None
                    else 2
                ),
                diagnostic_observer=self._diagnostic_observer,
            )
            output_export = CogExporter().export(
                model_output,
                filename=request.output_filename,
            )
            if self._diagnostic_observer is not None:
                self._diagnostic_observer(
                    "mosaic_export", {"output": model_output, "export": output_export}
                )
            return replace(
                first_result,
                model_output=model_output,
                output_export=output_export,
                stac_aoi=source_aoi,
                processing_aoi=None,
                cost_estimate=_cost_estimate_for_output(model_output),
            )


@contextmanager
def _chunk_workspace(
    *,
    cache_root: Path | None,
    request: RealPipelineExecutionRequest,
    chunks: tuple[SpatialChunk, ...],
    planner_config: SpatialChunkPlannerConfig,
) -> Iterator[Path]:
    """Yield a temporary or durable, fingerprinted workspace for spatial chunks."""
    if cache_root is None:
        with tempfile.TemporaryDirectory(prefix="dtm_sr_chunks_") as temp_dir:
            yield Path(temp_dir)
        return

    safe_job_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.job_id).strip("._") or "job"
    job_root = cache_root.expanduser().resolve() / safe_job_id
    manifest_path = job_root / "manifest.json"
    manifest = _chunk_manifest(request, chunks, planner_config)
    existing = _read_json_object(manifest_path)
    if (
        existing != manifest
        and job_root.exists()
        and not _compatible_cloud_cover_relaxation(existing, manifest)
    ):
        shutil.rmtree(job_root)
    job_root.mkdir(parents=True, exist_ok=True)
    if existing != manifest:
        _write_json_atomically(manifest_path, manifest)
    yield job_root


def _compatible_cloud_cover_relaxation(
    existing: Mapping[str, Any] | None,
    requested: Mapping[str, Any],
) -> bool:
    """Keep completed chunks when only the cloud limit is relaxed.

    Existing chunks remain scientifically valid under a less restrictive limit;
    only missing chunks are processed with the new value. Tightening the limit or
    changing any other input still invalidates the workspace.
    """
    if existing is None:
        return False
    previous = dict(existing)
    current = dict(requested)
    previous_execution = previous.get("execution")
    current_execution = current.get("execution")
    if not isinstance(previous_execution, dict) or not isinstance(current_execution, dict):
        return False
    previous_cloud = previous_execution.get("max_cloud_cover_percent")
    current_cloud = current_execution.get("max_cloud_cover_percent")
    if not isinstance(previous_cloud, int | float) or not isinstance(current_cloud, int | float):
        return False
    previous["execution"] = {**previous_execution, "max_cloud_cover_percent": current_cloud}
    return float(current_cloud) >= float(previous_cloud) and previous == current


def _chunk_manifest(
    request: RealPipelineExecutionRequest,
    chunks: tuple[SpatialChunk, ...],
    planner_config: SpatialChunkPlannerConfig,
) -> dict[str, Any]:
    config = request.execution_config_override
    return {
        "schema_version": "real-pipeline-chunk-cache.v1",
        "job_id": request.job_id,
        "fabdem_sha256": _sha256_file(request.fabdem_path),
        "chunk_size_arc_minutes": planner_config.chunk_size_arc_minutes,
        "chunk_overlap_arc_seconds": planner_config.overlap_arc_seconds,
        "chunks": [
            {
                "index": chunk.index,
                "core": list(chunk.core_aoi.bounds),
                "expanded": list(chunk.expanded_aoi.bounds),
            }
            for chunk in chunks
        ],
        "execution": {
            "temporal_start": str(config.temporal_start) if config is not None else None,
            "temporal_end": str(config.temporal_end) if config is not None else None,
            "max_cloud_cover_percent": (
                config.max_cloud_cover_percent if config is not None else None
            ),
            "dem_vertical_scale": config.dem_vertical_scale if config is not None else None,
            "dem_zero_is_nodata": config.dem_zero_is_nodata if config is not None else None,
            "output_precision_decimals": (
                config.output_precision_decimals if config is not None else None
            ),
            "max_abs_residual_m": config.max_abs_residual_m if config is not None else None,
        },
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json_object(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _write_json_atomically(path: Path, value: Mapping[str, Any]) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def _write_chunk_atomically(path: Path, content: bytes) -> None:
    temporary = path.with_suffix(".tif.tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def _empty_nodata_chunk_for_expected_failure(
    request: RealPipelineExecutionRequest,
    error: ApplicationError,
) -> bytes | None:
    """Return a valid nodata chunk only when its aligned DEM is entirely invalid."""
    if error.code is not ApplicationErrorCode.INVALID_OUTPUT_RASTER:
        return None
    errors = error.details.get("errors")
    if not isinstance(errors, list) or not any(
        isinstance(item, Mapping) and item.get("code") == "NO_VALID_PIXELS" for item in errors
    ):
        return None
    config = request.execution_config_override
    from dtm_sr.infrastructure.raster.real_input_alignment import read_fabdem

    fabdem = read_fabdem(
        request.fabdem_path,
        processing_aoi=request.processing_aoi_override,
        vertical_scale=config.dem_vertical_scale if config is not None else 1.0,
        zero_is_nodata=config.dem_zero_is_nodata if config is not None else False,
    )
    invalid_mask = _numpy().asarray(fabdem.dem_base.invalid_mask, dtype=bool)
    if invalid_mask.size == 0 or not bool(invalid_mask.all()):
        return None
    nodata_values = _numpy().full(
        (fabdem.target_grid.height, fabdem.target_grid.width),
        DEFAULT_MOSAIC_NODATA,
        dtype="float32",
    )
    nodata_values.setflags(write=False)
    output = ModelOutput(
        model_id="empty-dem-chunk",
        model_version="1",
        target_grid=fabdem.target_grid,
        values=nodata_values,
        values_already_validated=True,
        metadata={
            "output_semantics": "absolute_dem_meters",
            "empty_dem_chunk": True,
            "empty_dem_reason": "all_pixels_invalid_after_dem_mask",
        },
    )
    return CogExporter().export(output, filename=request.output_filename).content


def _valid_cached_chunk(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size <= 0:
        return False
    try:
        with _rasterio().open(path) as dataset:
            return bool(dataset.width > 0 and dataset.height > 0 and dataset.count == 1)
    except Exception:
        return False


def _chunk_step_callback(
    callback: RealPipelineStepCallback | None,
    chunk: SpatialChunk,
    chunk_count: int,
) -> RealPipelineStepCallback | None:
    if callback is None:
        return None

    def wrapped(step: ProcessingStep, details: Mapping[str, Any]) -> None:
        callback(
            step,
            {
                **dict(details),
                "spatial_chunk_index": chunk.index,
                "spatial_chunk_number": chunk.index + 1,
                "spatial_chunk_count": chunk_count,
                "spatial_chunk_core_aoi": chunk.core_aoi.bounds,
                "spatial_chunk_expanded_aoi": chunk.expanded_aoi.bounds,
            },
        )

    return wrapped


def _chunk_progress_callback(
    callback: RealPipelineProgressCallback | None,
    chunk: SpatialChunk,
    chunk_count: int,
) -> RealPipelineProgressCallback | None:
    if callback is None:
        return None

    def wrapped(
        step: ProcessingStep,
        completed_units: int,
        total_units: int,
        details: Mapping[str, Any],
    ) -> None:
        callback(
            step,
            completed_units,
            total_units,
            {
                **dict(details),
                "spatial_chunk_index": chunk.index,
                "spatial_chunk_number": chunk.index + 1,
                "spatial_chunk_count": chunk_count,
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
            crs=normalize_crs_for_rasterio(str(dataset.crs)),
        )
    return transform_aoi_to_wgs84(source)


def _fabdem_target_grid(path: Path) -> GridSpec:
    rasterio = _rasterio()
    with rasterio.open(path) as dataset:
        if dataset.crs is None:
            raise _chunk_error(
                "FABDEM CRS is required before planning the final mosaic grid.",
                {"path": str(path)},
            )
        transform = dataset.transform
        bounds = dataset.bounds
        raster_spec = RasterSpec(
            crs=normalize_crs_for_rasterio(str(dataset.crs)),
            transform=(
                float(transform.a),
                float(transform.b),
                float(transform.c),
                float(transform.d),
                float(transform.e),
                float(transform.f),
            ),
            width=int(dataset.width),
            height=int(dataset.height),
            resolution=(abs(float(dataset.res[0])), abs(float(dataset.res[1]))),
            bounds=(
                float(bounds.left),
                float(bounds.bottom),
                float(bounds.right),
                float(bounds.top),
            ),
            nodata_policy=NodataPolicy(
                nodata_value=(float(dataset.nodata) if dataset.nodata is not None else None),
                nodata_ratio=0.0,
            ),
        )
    return GridAlignmentService().build_target_grid(raster_spec).grid


def _mosaic_outputs(
    paths: list[Path],
    chunks: tuple[SpatialChunk, ...],
    model_id: str,
    model_version: str,
    source_aoi: AreaOfInterest,
    target_grid: GridSpec,
    planner_config: SpatialChunkPlannerConfig,
    reference_dem_path: Path | None = None,
    benchmark_reference_dem_path: Path | None = None,
    dem_vertical_scale: float = 1.0,
    dem_zero_is_nodata: bool = False,
    output_precision_decimals: int = 2,
    diagnostic_observer: RealPipelineDiagnosticObserver | None = None,
) -> ModelOutput:
    if len(paths) != len(chunks):
        raise _chunk_error(
            "Spatial chunk mosaic received a mismatched path/chunk count.",
            {"path_count": len(paths), "chunk_count": len(chunks)},
        )

    rasterio = _rasterio()
    np = _numpy()
    nodata = DEFAULT_MOSAIC_NODATA
    mosaic = np.full((target_grid.height, target_grid.width), nodata, dtype="float32")
    filled = np.zeros((target_grid.height, target_grid.width), dtype=bool)
    weight_sums = np.zeros(
        (target_grid.height, target_grid.width),
        dtype="float32",
    )
    if diagnostic_observer is not None:
        diagnostic_observer("mosaic_begin", {"grid": target_grid, "chunks": chunks})

    datasets = [rasterio.open(path) for path in paths]
    try:
        for dataset, chunk in zip(datasets, chunks, strict=True):
            _blend_chunk_with_feather(
                dataset=dataset,
                chunk_aoi=chunk.expanded_aoi,
                target_grid=target_grid,
                mosaic=mosaic,
                filled=filled,
                weight_sums=weight_sums,
                nodata=nodata,
                diagnostic_observer=diagnostic_observer,
            )

        _observe_array_stage(
            diagnostic_observer,
            "mosaic_blended",
            mosaic=mosaic,
            filled=filled,
            sum_weights=weight_sums,
        )

        repair_stats = (
            _repair_mosaic_with_reference_dem(
                mosaic=mosaic,
                filled=filled,
                reference_dem_path=reference_dem_path,
                target_grid=target_grid,
                nodata=nodata,
                vertical_scale=dem_vertical_scale,
                zero_is_nodata=dem_zero_is_nodata,
                diagnostic_observer=diagnostic_observer,
            )
            if reference_dem_path is not None
            else _empty_reference_repair_stats()
        )

        protected_source_mask_pixel_count = (
            _apply_original_dem_mask_to_mosaic(
                mosaic=mosaic,
                filled=filled,
                reference_dem_path=reference_dem_path,
                target_grid=target_grid,
                nodata=nodata,
                zero_is_nodata=dem_zero_is_nodata,
            )
            if reference_dem_path is not None
            else 0
        )

        target_pixel_count = int(np.size(filled))
        filled_pixel_count = int(np.count_nonzero(filled))
        unfilled_pixel_count = target_pixel_count - filled_pixel_count
        coverage_ratio = (
            float(filled_pixel_count / target_pixel_count) if target_pixel_count > 0 else 0.0
        )
        scientific_validation = _build_scientific_validation(
            mosaic=mosaic,
            target_grid=target_grid,
            input_dem_path=reference_dem_path,
            benchmark_reference_dem_path=benchmark_reference_dem_path,
            nodata=nodata,
            repair_stats=repair_stats,
            input_dem_vertical_scale=dem_vertical_scale,
            input_dem_zero_is_nodata=dem_zero_is_nodata,
        )
        valid_mosaic = np.isfinite(mosaic) & (mosaic != nodata)
        _observe_array_stage(
            diagnostic_observer,
            "mosaic_pre_round",
            grid=target_grid,
            U=mosaic,
            output_valid=valid_mosaic,
            filled=filled,
            sum_weights=weight_sums,
            repair_stats=repair_stats,
            rounding_decimals=output_precision_decimals,
            rounding_dtype="float32 numpy.round",
        )
        mosaic[valid_mosaic] = np.round(mosaic[valid_mosaic], output_precision_decimals)
        mosaic.setflags(write=False)
    finally:
        for dataset in datasets:
            dataset.close()

    return ModelOutput(
        model_id=model_id,
        model_version=model_version,
        target_grid=target_grid,
        values=mosaic,
        values_already_validated=True,
        metadata={
            "runner": "spatial_chunked",
            "output_semantics": "absolute_dem_meters",
            "spatial_chunking": {
                "chunk_count": len(chunks),
                "chunk_size_arc_minutes": planner_config.chunk_size_arc_minutes,
                "overlap_arc_seconds": planner_config.overlap_arc_seconds,
                "mosaic_strategy": "expanded_overlap_distance_weighted_feather",
                "near_zero_value_policy": "treated_as_missing_in_chunk_mosaic",
                "edge_nodata_width_pixels": DEFAULT_MOSAIC_EDGE_NODATA_WIDTH_PIXELS,
                "protected_source_mask_pixel_count": (protected_source_mask_pixel_count),
                "reference_dem_repair_policy": (
                    "replace_unfilled_or_near_zero_pixels_when_reference_dem_is_significant"
                ),
                **repair_stats,
                "target_pixel_count": target_pixel_count,
                "filled_pixel_count": filled_pixel_count,
                "unfilled_pixel_count": unfilled_pixel_count,
                "coverage_ratio": coverage_ratio,
                "source_aoi": {"bounds": source_aoi.bounds, "crs": source_aoi.crs},
            },
            "scientific_validation": scientific_validation,
        },
    )


def _blend_chunk_with_feather(
    *,
    dataset: Any,
    chunk_aoi: AreaOfInterest,
    target_grid: GridSpec,
    mosaic: Any,
    filled: Any,
    weight_sums: Any,
    nodata: float,
    diagnostic_observer: RealPipelineDiagnosticObserver | None = None,
) -> None:
    """Blend one expanded chunk using distance-to-edge feather weights."""
    np = _numpy()
    warp = _rasterio_warp()
    features = import_module("rasterio.features")
    windows = import_module("rasterio.windows")
    enums = import_module("rasterio.enums")

    source_nodata = float(dataset.nodata) if dataset.nodata is not None else nodata

    source_data = dataset.read(
        1,
        out_dtype="float32",
    )

    near_zero_threshold = _near_zero_missing_threshold(
        source_data,
        source_nodata,
        np,
    )

    source_edge_distance = _edge_distance_grid(
        int(dataset.height),
        int(dataset.width),
        np,
    )

    edge_region = source_edge_distance <= DEFAULT_MOSAIC_EDGE_NODATA_WIDTH_PIXELS

    near_zero_artifact = edge_region & (np.abs(source_data) <= near_zero_threshold)

    source_valid = np.isfinite(source_data) & (source_data != source_nodata) & ~near_zero_artifact

    source_bounds = _aoi_bounds_for_crs(
        chunk_aoi,
        str(dataset.crs),
    )

    source_mask = features.geometry_mask(
        [_bounds_polygon(source_bounds)],
        out_shape=(
            int(dataset.height),
            int(dataset.width),
        ),
        transform=dataset.transform,
        invert=True,
        all_touched=True,
    )

    source_valid &= source_mask

    source = np.where(
        source_valid,
        source_data,
        nodata,
    ).astype("float32")

    # Quanto mais distante da borda do chunk,
    # maior a confiança/peso da predição.
    source_weight = np.where(
        source_valid,
        source_edge_distance + 1.0,
        0.0,
    ).astype("float32")

    target_bounds = _aoi_bounds_for_crs(
        chunk_aoi,
        target_grid.crs,
    )

    window = _window_for_bounds(
        target_bounds,
        target_grid,
    )

    if int(window.width) <= 0 or int(window.height) <= 0:
        return

    target_transform = windows.transform(
        window,
        _affine_from_grid(target_grid),
    )

    destination = np.full(
        (int(window.height), int(window.width)),
        nodata,
        dtype="float32",
    )

    destination_weight = np.zeros(
        (int(window.height), int(window.width)),
        dtype="float32",
    )

    warp.reproject(
        source=source,
        destination=destination,
        src_transform=dataset.transform,
        src_crs=normalize_crs_for_rasterio(str(dataset.crs)),
        src_nodata=nodata,
        dst_transform=target_transform,
        dst_crs=normalize_crs_for_rasterio(target_grid.crs),
        dst_nodata=nodata,
        resampling=enums.Resampling.nearest,
    )

    warp.reproject(
        source=source_weight,
        destination=destination_weight,
        src_transform=dataset.transform,
        src_crs=normalize_crs_for_rasterio(str(dataset.crs)),
        src_nodata=0.0,
        dst_transform=target_transform,
        dst_crs=normalize_crs_for_rasterio(target_grid.crs),
        dst_nodata=0.0,
        resampling=enums.Resampling.bilinear,
    )

    row_start = int(window.row_off)
    row_end = row_start + int(window.height)
    col_start = int(window.col_off)
    col_end = col_start + int(window.width)

    valid = (
        np.isfinite(destination)
        & (destination != nodata)
        & np.isfinite(destination_weight)
        & (destination_weight > 0.0)
    )
    _observe_array_stage(
        diagnostic_observer,
        "chunk_blend",
        path=str(dataset.name),
        source_grid={
            "crs": str(dataset.crs),
            "transform": tuple(dataset.transform)[:6],
            "width": dataset.width,
            "height": dataset.height,
        },
        window=window,
        target_transform=target_transform,
        target_crs=target_grid.crs,
        source_valid=source_valid,
        source_weight=source_weight,
        near_zero_artifact=near_zero_artifact,
        near_zero_threshold=near_zero_threshold,
        destination=destination,
        destination_weight=destination_weight,
        valid=valid,
    )

    if not bool(valid.any()):
        return

    target = mosaic[
        row_start:row_end,
        col_start:col_end,
    ]

    target_filled = filled[
        row_start:row_end,
        col_start:col_end,
    ]

    target_weight_sums = weight_sums[
        row_start:row_end,
        col_start:col_end,
    ]

    old_weight = target_weight_sums[valid]
    new_weight = destination_weight[valid]

    old_value = np.where(
        target_filled[valid],
        target[valid],
        0.0,
    )

    combined_weight = old_weight + new_weight

    target[valid] = ((old_value * old_weight) + (destination[valid] * new_weight)) / combined_weight

    target_weight_sums[valid] = combined_weight
    target_filled[valid] = True


def _near_zero_missing_threshold(source_data: Any, source_nodata: float, np: Any) -> float:
    finite = np.isfinite(source_data) & (source_data != source_nodata)
    if not bool(finite.any()):
        return DEFAULT_MOSAIC_NEAR_ZERO_NODATA_FLOOR

    values = np.abs(source_data[finite])
    non_zero_values = values[values > DEFAULT_MOSAIC_NEAR_ZERO_NODATA_FLOOR]
    if int(non_zero_values.size) < 16:
        return DEFAULT_MOSAIC_NEAR_ZERO_NODATA_FLOOR

    low_percentile = float(np.percentile(non_zero_values, 5))
    median = float(np.percentile(non_zero_values, 50))
    if median < 5.0 or low_percentile < 1.0:
        return DEFAULT_MOSAIC_NEAR_ZERO_NODATA_FLOOR

    return min(
        DEFAULT_MOSAIC_NEAR_ZERO_NODATA_MAX,
        max(DEFAULT_MOSAIC_NEAR_ZERO_NODATA_FLOOR, low_percentile * 0.1),
    )


def _repair_mosaic_with_reference_dem(
    *,
    mosaic: Any,
    filled: Any,
    reference_dem_path: Path,
    target_grid: GridSpec,
    nodata: float,
    vertical_scale: float = 1.0,
    zero_is_nodata: bool = False,
    diagnostic_observer: RealPipelineDiagnosticObserver | None = None,
) -> dict[str, int]:
    np = _numpy()
    rasterio = _rasterio()
    enums = import_module("rasterio.enums")
    io_module = import_module("rasterio.io")
    vrt_module = import_module("rasterio.vrt")
    windows = import_module("rasterio.windows")
    repair_block_size = 1024
    repaired_pixels = 0
    repaired_unfilled_pixels = 0
    repaired_near_zero_pixels = 0

    with rasterio.open(reference_dem_path) as source:
        source_data = source.read(1, out_dtype="float32")
        source_valid = source.read_masks(1) > 0
        source_valid &= np.isfinite(source_data)

        if source.nodata is not None:
            source_valid &= source_data != float(source.nodata)

        if zero_is_nodata:
            source_valid &= source_data != 0.0

        # Mesma ordem usada no read_fabdem:
        # escala primeiro, arredondamento depois.
        source_data = source_data * float(vertical_scale)
        source_data = np.round(source_data, 2)

        # A máscara original é materializada como nodata antes do warp.
        prepared = np.where(
            source_valid,
            source_data,
            nodata,
        ).astype("float32")

        with io_module.MemoryFile() as memory_file:
            with memory_file.open(
                driver="GTiff",
                height=int(source.height),
                width=int(source.width),
                count=1,
                dtype="float32",
                crs=source.crs,
                transform=source.transform,
                nodata=nodata,
            ) as prepared_source:
                prepared_source.write(prepared, 1)

            with (
                memory_file.open() as prepared_source,
                vrt_module.WarpedVRT(
                    prepared_source,
                    crs=normalize_crs_for_rasterio(target_grid.crs),
                    transform=_affine_from_grid(target_grid),
                    width=target_grid.width,
                    height=target_grid.height,
                    resampling=enums.Resampling.bilinear,
                    src_nodata=nodata,
                    nodata=nodata,
                ) as vrt,
            ):
                for row_start in range(
                    0,
                    target_grid.height,
                    repair_block_size,
                ):
                    row_end = min(
                        target_grid.height,
                        row_start + repair_block_size,
                    )

                    for col_start in range(
                        0,
                        target_grid.width,
                        repair_block_size,
                    ):
                        col_end = min(
                            target_grid.width,
                            col_start + repair_block_size,
                        )

                        window = windows.Window(
                            col_start,
                            row_start,
                            col_end - col_start,
                            row_end - row_start,
                        )

                        reference = vrt.read(
                            1,
                            window=window,
                            out_dtype="float32",
                        )

                        reference_valid = np.isfinite(reference) & (reference != nodata)

                        target = mosaic[
                            row_start:row_end,
                            col_start:col_end,
                        ]

                        target_filled = filled[
                            row_start:row_end,
                            col_start:col_end,
                        ]

                        reference_valid &= np.abs(reference) > DEFAULT_MOSAIC_NEAR_ZERO_NODATA_MAX

                        target_near_zero = (
                            target_filled
                            & np.isfinite(target)
                            & (np.abs(target) <= DEFAULT_MOSAIC_NEAR_ZERO_NODATA_MAX)
                        )

                        target_unfilled = ~target_filled

                        repair_mask = reference_valid & (target_unfilled | target_near_zero)

                        if not bool(repair_mask.any()):
                            continue

                        _observe_array_stage(
                            diagnostic_observer,
                            "mosaic_repair",
                            window=window,
                            reference=reference,
                            repair_mask=repair_mask,
                            target_unfilled=target_unfilled,
                            target_near_zero=target_near_zero,
                        )

                        repaired_unfilled_pixels += int(
                            np.count_nonzero(repair_mask & target_unfilled)
                        )

                        repaired_near_zero_pixels += int(
                            np.count_nonzero(repair_mask & target_near_zero)
                        )

                        repaired_pixels += int(np.count_nonzero(repair_mask))

                        target[repair_mask] = reference[repair_mask]

                        target_filled[repair_mask] = True

    return {
        "reference_dem_repaired_pixel_count": repaired_pixels,
        "reference_dem_repaired_unfilled_pixel_count": (repaired_unfilled_pixels),
        "reference_dem_repaired_near_zero_pixel_count": (repaired_near_zero_pixels),
    }


def _apply_original_dem_mask_to_mosaic(
    *,
    mosaic: Any,
    filled: Any,
    reference_dem_path: Path,
    target_grid: GridSpec,
    nodata: float,
    zero_is_nodata: bool = False,
) -> int:
    """Reapply the original DEM validity mask to the final SR mosaic."""
    np = _numpy()
    rasterio = _rasterio()
    enums = import_module("rasterio.enums")
    io_module = import_module("rasterio.io")
    vrt_module = import_module("rasterio.vrt")
    windows = import_module("rasterio.windows")

    block_size = 1024
    masked_pixels = 0

    with rasterio.open(reference_dem_path) as source:
        source_data = source.read(
            1,
            out_dtype="float32",
        )

        source_valid = source.read_masks(1) > 0
        source_valid &= np.isfinite(source_data)

        if source.nodata is not None:
            source_valid &= source_data != float(source.nodata)

        if zero_is_nodata:
            source_valid &= source_data != 0.0

        source_mask = np.where(
            source_valid,
            255,
            0,
        ).astype("uint8")

        with io_module.MemoryFile() as memory_file:
            with memory_file.open(
                driver="GTiff",
                height=int(source.height),
                width=int(source.width),
                count=1,
                dtype="uint8",
                crs=source.crs,
                transform=source.transform,
                nodata=0,
            ) as mask_source:
                mask_source.write(source_mask, 1)

            with (
                memory_file.open() as mask_source,
                vrt_module.WarpedVRT(
                    mask_source,
                    crs=normalize_crs_for_rasterio(target_grid.crs),
                    transform=_affine_from_grid(target_grid),
                    width=target_grid.width,
                    height=target_grid.height,
                    resampling=enums.Resampling.nearest,
                    src_nodata=0,
                    nodata=0,
                ) as vrt,
            ):
                for row_start in range(
                    0,
                    target_grid.height,
                    block_size,
                ):
                    row_end = min(
                        target_grid.height,
                        row_start + block_size,
                    )

                    for col_start in range(
                        0,
                        target_grid.width,
                        block_size,
                    ):
                        col_end = min(
                            target_grid.width,
                            col_start + block_size,
                        )

                        window = windows.Window(
                            col_start,
                            row_start,
                            col_end - col_start,
                            row_end - row_start,
                        )

                        invalid = (
                            vrt.read(
                                1,
                                window=window,
                            )
                            == 0
                        )

                        if not bool(invalid.any()):
                            continue

                        target = mosaic[
                            row_start:row_end,
                            col_start:col_end,
                        ]

                        target_filled = filled[
                            row_start:row_end,
                            col_start:col_end,
                        ]

                        target[invalid] = nodata
                        target_filled[invalid] = False

                        masked_pixels += int(np.count_nonzero(invalid))

    return masked_pixels


def _empty_reference_repair_stats() -> dict[str, int]:
    return {
        "reference_dem_repaired_pixel_count": 0,
        "reference_dem_repaired_unfilled_pixel_count": 0,
        "reference_dem_repaired_near_zero_pixel_count": 0,
    }


def _build_scientific_validation(
    *,
    mosaic: Any,
    target_grid: GridSpec,
    input_dem_path: Path | None,
    benchmark_reference_dem_path: Path | None,
    nodata: float,
    repair_stats: Mapping[str, int],
    input_dem_vertical_scale: float = 1.0,
    input_dem_zero_is_nodata: bool = False,
) -> dict[str, Any]:
    if input_dem_path is None:
        return {
            "schema_version": SCIENTIFIC_QA_SCHEMA_VERSION,
            "available": False,
            "reason": "input_dem_path_not_available",
        }

    np = _numpy()
    rasterio = _rasterio()
    enums = import_module("rasterio.enums")
    vrt_module = import_module("rasterio.vrt")
    windows = import_module("rasterio.windows")
    sample_step = _scientific_sample_step(target_grid)
    block_size = 1024
    sr_vs_bilinear: list[float] = []
    sr_vs_bicubic: list[float] = []
    sr_vs_reference: list[float] = []
    bilinear_vs_reference: list[float] = []
    bicubic_vs_reference: list[float] = []
    sample_count = 0

    with rasterio.open(input_dem_path) as source:
        source_nodata = (
            0.0
            if input_dem_zero_is_nodata
            else (float(source.nodata) if source.nodata is not None else nodata)
        )
        with (
            vrt_module.WarpedVRT(
                source,
                crs=normalize_crs_for_rasterio(target_grid.crs),
                transform=_affine_from_grid(target_grid),
                width=target_grid.width,
                height=target_grid.height,
                resampling=enums.Resampling.bilinear,
                src_nodata=source_nodata,
                nodata=nodata,
            ) as bilinear_vrt,
            vrt_module.WarpedVRT(
                source,
                crs=normalize_crs_for_rasterio(target_grid.crs),
                transform=_affine_from_grid(target_grid),
                width=target_grid.width,
                height=target_grid.height,
                resampling=enums.Resampling.cubic,
                src_nodata=source_nodata,
                nodata=nodata,
            ) as bicubic_vrt,
        ):
            reference_context = (
                _reference_vrt_context(
                    benchmark_reference_dem_path=benchmark_reference_dem_path,
                    target_grid=target_grid,
                    nodata=nodata,
                )
                if benchmark_reference_dem_path is not None
                else None
            )
            if reference_context is None:
                for window, row_offsets, col_offsets in _scientific_sample_windows(
                    target_grid,
                    windows,
                    sample_step,
                    block_size,
                    np,
                ):
                    sample_count += _collect_interpolation_deltas(
                        mosaic=mosaic,
                        bilinear_vrt=bilinear_vrt,
                        bicubic_vrt=bicubic_vrt,
                        reference_vrt=None,
                        window=window,
                        row_offsets=row_offsets,
                        col_offsets=col_offsets,
                        nodata=nodata,
                        input_dem_vertical_scale=input_dem_vertical_scale,
                        np=np,
                        sr_vs_bilinear=sr_vs_bilinear,
                        sr_vs_bicubic=sr_vs_bicubic,
                        sr_vs_reference=sr_vs_reference,
                        bilinear_vs_reference=bilinear_vs_reference,
                        bicubic_vs_reference=bicubic_vs_reference,
                    )
            else:
                with reference_context as reference_vrt:
                    for window, row_offsets, col_offsets in _scientific_sample_windows(
                        target_grid,
                        windows,
                        sample_step,
                        block_size,
                        np,
                    ):
                        sample_count += _collect_interpolation_deltas(
                            mosaic=mosaic,
                            bilinear_vrt=bilinear_vrt,
                            bicubic_vrt=bicubic_vrt,
                            reference_vrt=reference_vrt,
                            window=window,
                            row_offsets=row_offsets,
                            col_offsets=col_offsets,
                            nodata=nodata,
                            input_dem_vertical_scale=input_dem_vertical_scale,
                            np=np,
                            sr_vs_bilinear=sr_vs_bilinear,
                            sr_vs_bicubic=sr_vs_bicubic,
                            sr_vs_reference=sr_vs_reference,
                            bilinear_vs_reference=bilinear_vs_reference,
                            bicubic_vs_reference=bicubic_vs_reference,
                        )

    repaired_pixels = int(repair_stats.get("reference_dem_repaired_pixel_count", 0))
    target_pixel_count = int(target_grid.width * target_grid.height)
    effective_sr_pixel_ratio = (
        float(max(0, target_pixel_count - repaired_pixels) / target_pixel_count)
        if target_pixel_count > 0
        else 0.0
    )
    interpolation = {
        "bilinear": _delta_metrics(sr_vs_bilinear),
        "bicubic": _delta_metrics(sr_vs_bicubic),
    }
    validation: dict[str, Any] = {
        "schema_version": SCIENTIFIC_QA_SCHEMA_VERSION,
        "available": sample_count > 0,
        "validation_mode": (
            "sampled_with_reference"
            if benchmark_reference_dem_path is not None
            else "sampled_interpolation_difference"
        ),
        "sample_strategy": "regular_grid",
        "max_samples": DEFAULT_SCIENTIFIC_QA_MAX_SAMPLES,
        "sample_step_pixels": sample_step,
        "sample_count": sample_count,
        "interpolation_difference": interpolation,
        "effective_sr_pixel_ratio": effective_sr_pixel_ratio,
        "fallback_repair": dict(repair_stats),
        "decision": _scientific_decision(interpolation),
        "interpretation": (
            "Measures whether the SR output differs from interpolation-only baselines. "
            "Superiority requires an independent reference DEM."
        ),
    }
    if benchmark_reference_dem_path is not None:
        sr_reference_metrics = _error_metrics(sr_vs_reference)
        bilinear_reference_metrics = _error_metrics(bilinear_vs_reference)
        bicubic_reference_metrics = _error_metrics(bicubic_vs_reference)
        reference_metrics = {
            "available": bool(sr_vs_reference),
            "reference_path": str(benchmark_reference_dem_path),
            "sr": sr_reference_metrics,
            "bilinear": bilinear_reference_metrics,
            "bicubic": bicubic_reference_metrics,
        }
        reference_metrics["sr_gain_over_bicubic_rmse_percent"] = _rmse_gain_percent(
            sr_reference_metrics,
            bicubic_reference_metrics,
        )
        reference_metrics["sr_gain_over_bilinear_rmse_percent"] = _rmse_gain_percent(
            sr_reference_metrics,
            bilinear_reference_metrics,
        )
        validation["reference_benchmark"] = reference_metrics
    else:
        validation["reference_benchmark"] = {
            "available": False,
            "reason": "reference_dem_not_provided",
        }
    return validation


@contextmanager
def _reference_vrt_context(
    *,
    benchmark_reference_dem_path: Path,
    target_grid: GridSpec,
    nodata: float,
) -> Iterator[Any]:
    rasterio = _rasterio()
    enums = import_module("rasterio.enums")
    vrt_module = import_module("rasterio.vrt")
    with rasterio.open(benchmark_reference_dem_path) as source:
        source_nodata = float(source.nodata) if source.nodata is not None else nodata
        with vrt_module.WarpedVRT(
            source,
            crs=normalize_crs_for_rasterio(target_grid.crs),
            transform=_affine_from_grid(target_grid),
            width=target_grid.width,
            height=target_grid.height,
            resampling=enums.Resampling.bilinear,
            src_nodata=source_nodata,
            nodata=nodata,
        ) as vrt:
            yield vrt


def _scientific_sample_step(target_grid: GridSpec) -> int:
    pixel_count = max(1, int(target_grid.width) * int(target_grid.height))
    return max(1, int(ceil(sqrt(pixel_count / DEFAULT_SCIENTIFIC_QA_MAX_SAMPLES))))


def _scientific_sample_windows(
    target_grid: GridSpec,
    windows: Any,
    sample_step: int,
    block_size: int,
    np: Any,
) -> Any:
    for row_start in range(0, target_grid.height, block_size):
        row_end = min(target_grid.height, row_start + block_size)
        row_positions = np.arange(row_start, row_end)
        row_offsets = np.nonzero((row_positions % sample_step) == 0)[0]
        if int(row_offsets.size) == 0:
            continue
        for col_start in range(0, target_grid.width, block_size):
            col_end = min(target_grid.width, col_start + block_size)
            col_positions = np.arange(col_start, col_end)
            col_offsets = np.nonzero((col_positions % sample_step) == 0)[0]
            if int(col_offsets.size) == 0:
                continue
            yield (
                windows.Window(col_start, row_start, col_end - col_start, row_end - row_start),
                row_offsets,
                col_offsets,
            )


def _collect_interpolation_deltas(
    *,
    mosaic: Any,
    bilinear_vrt: Any,
    bicubic_vrt: Any,
    reference_vrt: Any | None,
    window: Any,
    row_offsets: Any,
    col_offsets: Any,
    nodata: float,
    input_dem_vertical_scale: float,
    np: Any,
    sr_vs_bilinear: list[float],
    sr_vs_bicubic: list[float],
    sr_vs_reference: list[float],
    bilinear_vs_reference: list[float],
    bicubic_vs_reference: list[float],
) -> int:
    row_start = int(window.row_off)
    row_end = row_start + int(window.height)
    col_start = int(window.col_off)
    col_end = col_start + int(window.width)
    sample_index = np.ix_(row_offsets, col_offsets)
    sr = mosaic[row_start:row_end, col_start:col_end][sample_index]
    bilinear = bilinear_vrt.read(1, window=window, out_dtype="float32")[sample_index]
    bicubic = bicubic_vrt.read(1, window=window, out_dtype="float32")[sample_index]
    interpolation_valid = (
        np.isfinite(bilinear) & np.isfinite(bicubic) & (bilinear != nodata) & (bicubic != nodata)
    )
    if input_dem_vertical_scale != 1.0:
        bilinear = bilinear * input_dem_vertical_scale
        bicubic = bicubic * input_dem_vertical_scale
    valid = np.isfinite(sr) & (sr != nodata) & interpolation_valid
    if not bool(valid.any()):
        return 0

    sr_vs_bilinear.extend((sr[valid] - bilinear[valid]).astype("float64").tolist())
    sr_vs_bicubic.extend((sr[valid] - bicubic[valid]).astype("float64").tolist())
    if reference_vrt is not None:
        reference = reference_vrt.read(1, window=window, out_dtype="float32")[sample_index]
        reference_valid = valid & np.isfinite(reference) & (reference != nodata)
        if bool(reference_valid.any()):
            sr_vs_reference.extend(
                (sr[reference_valid] - reference[reference_valid]).astype("float64").tolist()
            )
            bilinear_vs_reference.extend(
                (bilinear[reference_valid] - reference[reference_valid]).astype("float64").tolist()
            )
            bicubic_vs_reference.extend(
                (bicubic[reference_valid] - reference[reference_valid]).astype("float64").tolist()
            )
    return int(np.count_nonzero(valid))


def _delta_metrics(values: list[float]) -> dict[str, Any]:
    if not values:
        return _empty_metric_payload()
    np = _numpy()
    arr = np.asarray(values, dtype="float64")
    abs_arr = np.abs(arr)
    return {
        "sample_count": int(arr.size),
        "mean_delta_m": float(np.mean(arr)),
        "mean_abs_delta_m": float(np.mean(abs_arr)),
        "rmse_delta_m": float(np.sqrt(np.mean(arr * arr))),
        "median_abs_delta_m": float(np.percentile(abs_arr, 50)),
        "p95_abs_delta_m": float(np.percentile(abs_arr, 95)),
        "max_abs_delta_m": float(np.max(abs_arr)),
        "changed_pixel_ratio_abs_gt_0_5m": float(
            np.count_nonzero(abs_arr > DEFAULT_SCIENTIFIC_QA_DELTA_THRESHOLD_METERS) / arr.size
        ),
        "changed_pixel_ratio_abs_gt_1m": float(np.count_nonzero(abs_arr > 1.0) / arr.size),
    }


def _error_metrics(values: list[float]) -> dict[str, Any]:
    if not values:
        return _empty_metric_payload()
    np = _numpy()
    arr = np.asarray(values, dtype="float64")
    abs_arr = np.abs(arr)
    return {
        "sample_count": int(arr.size),
        "mae_m": float(np.mean(abs_arr)),
        "rmse_m": float(np.sqrt(np.mean(arr * arr))),
        "median_error_m": float(np.percentile(arr, 50)),
        "median_abs_error_m": float(np.percentile(abs_arr, 50)),
        "p95_abs_error_m": float(np.percentile(abs_arr, 95)),
    }


def _empty_metric_payload() -> dict[str, Any]:
    return {
        "sample_count": 0,
        "available": False,
    }


def _scientific_decision(interpolation: Mapping[str, Mapping[str, Any]]) -> str:
    bicubic = interpolation.get("bicubic", {})
    p95 = float(bicubic.get("p95_abs_delta_m", 0.0) or 0.0)
    changed_ratio = float(bicubic.get("changed_pixel_ratio_abs_gt_0_5m", 0.0) or 0.0)
    if p95 > DEFAULT_SCIENTIFIC_QA_DELTA_THRESHOLD_METERS or changed_ratio > 0.01:
        return "different_from_interpolation"
    return "similar_to_interpolation_warning"


def _rmse_gain_percent(
    sr_metrics: Mapping[str, Any],
    baseline_metrics: Mapping[str, Any],
) -> float | None:
    sr_rmse = sr_metrics.get("rmse_m")
    baseline_rmse = baseline_metrics.get("rmse_m")
    if not isinstance(sr_rmse, int | float) or not isinstance(baseline_rmse, int | float):
        return None
    if float(baseline_rmse) <= 0:
        return None
    return float(((float(baseline_rmse) - float(sr_rmse)) / float(baseline_rmse)) * 100.0)


def _edge_distance_grid(height: int, width: int, np: Any) -> Any:
    rows = np.arange(height, dtype="float32")[:, None]
    cols = np.arange(width, dtype="float32")[None, :]
    return np.minimum(
        np.minimum(rows, float(height - 1) - rows),
        np.minimum(cols, float(width - 1) - cols),
    )


def _window_for_bounds(bounds: tuple[float, float, float, float], grid: GridSpec) -> Any:
    windows = import_module("rasterio.windows")
    raw_window = windows.from_bounds(*bounds, transform=_affine_from_grid(grid))
    col_start = max(0, floor(float(raw_window.col_off)))
    row_start = max(0, floor(float(raw_window.row_off)))
    col_end = min(grid.width, ceil(float(raw_window.col_off + raw_window.width)))
    row_end = min(grid.height, ceil(float(raw_window.row_off + raw_window.height)))
    return windows.Window(
        col_start,
        row_start,
        max(0, col_end - col_start),
        max(0, row_end - row_start),
    )


def _aoi_bounds_for_crs(aoi: AreaOfInterest, target_crs: str) -> tuple[float, float, float, float]:
    if _same_crs(aoi.crs, target_crs):
        return aoi.bounds
    transformed = _rasterio_warp().transform_bounds(
        normalize_crs_for_rasterio(aoi.crs),
        normalize_crs_for_rasterio(target_crs),
        aoi.min_x,
        aoi.min_y,
        aoi.max_x,
        aoi.max_y,
        densify_pts=21,
    )
    return (
        float(transformed[0]),
        float(transformed[1]),
        float(transformed[2]),
        float(transformed[3]),
    )


def _bounds_polygon(bounds: tuple[float, float, float, float]) -> dict[str, Any]:
    min_x, min_y, max_x, max_y = bounds
    return {
        "type": "Polygon",
        "coordinates": [
            [
                (min_x, min_y),
                (min_x, max_y),
                (max_x, max_y),
                (max_x, min_y),
                (min_x, min_y),
            ]
        ],
    }


def _same_crs(left: str, right: str) -> bool:
    return crs_equivalent(left, right)


def _affine_from_grid(grid: GridSpec) -> Any:
    affine_module = import_module("affine")
    return affine_module.Affine(*grid.transform)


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
        rasterio = import_module("rasterio")
        ensure_rasterio_proj_data(rasterio)
        return rasterio
    except ImportError as exc:  # pragma: no cover - depends on optional geo extra.
        raise _chunk_error(
            "Rasterio is required for spatial chunked real pipeline execution.",
            {"extra": "geo"},
        ) from exc


def _rasterio_warp() -> Any:
    try:
        ensure_rasterio_proj_data()
        return import_module("rasterio.warp")
    except ImportError as exc:  # pragma: no cover - depends on optional geo extra.
        raise _chunk_error(
            "Rasterio warp support is required for spatial chunked real pipeline execution.",
            {"extra": "geo"},
        ) from exc


def _numpy() -> Any:
    try:
        return import_module("numpy")
    except ImportError as exc:  # pragma: no cover - depends on optional geo extra.
        raise _chunk_error(
            "NumPy is required for spatial chunked real pipeline mosaics.",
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
