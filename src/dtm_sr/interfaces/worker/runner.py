"""Worker process entrypoint for local fake and real pipeline execution."""

from __future__ import annotations

import logging
import os
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from types import FrameType

from dtm_sr.application.processing import (
    DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS,
    DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
)
from dtm_sr.application.workers import FakeJobWorker, RealPipelineWorker, RealPipelineWorkerConfig
from dtm_sr.domain import JobStatus
from dtm_sr.interfaces.api.dependencies import AppContainer, build_container
from dtm_sr.interfaces.api.settings import AppSettings

_LOGGER = logging.getLogger("dtm_sr.interfaces.worker")


@dataclass(frozen=True, slots=True)
class WorkerRuntimeConfig:
    """Runtime options for the container/local worker process."""

    app_env: str = "development"
    worker_mode: str = "fake"
    poll_interval_seconds: float = 5.0
    run_once: bool = False
    max_jobs_per_tick: int = 1
    model_checkpoint_path: Path | None = None
    model_device: str = "cpu"
    sentinel_window_days: int = 365
    max_cloud_cover_percent: float = 30.0
    export_input_stack: bool = False
    chunk_size_arc_minutes: float = DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES
    chunk_overlap_arc_seconds: float = DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS
    chunk_cache_root: Path = Path("var/cache/real_pipeline_chunks")

    @classmethod
    def from_env(cls) -> WorkerRuntimeConfig:
        """Create worker runtime configuration from environment variables."""
        checkpoint = os.getenv("MODEL_CHECKPOINT_PATH") or os.getenv("MODEL_PATH")
        return cls(
            app_env=os.getenv("APP_ENV", "development"),
            worker_mode=os.getenv("WORKER_MODE", "fake").strip().lower() or "fake",
            poll_interval_seconds=_positive_float_env("WORKER_POLL_INTERVAL_SECONDS", 5.0),
            run_once=_truthy(os.getenv("WORKER_RUN_ONCE", "false")),
            max_jobs_per_tick=_positive_int_env("WORKER_MAX_JOBS_PER_TICK", 1),
            model_checkpoint_path=Path(checkpoint) if checkpoint else None,
            model_device=os.getenv("MODEL_DEVICE", "cpu"),
            sentinel_window_days=_positive_int_env("DEFAULT_SENTINEL_WINDOW_DAYS", 365),
            max_cloud_cover_percent=_positive_float_env("STAC_MAX_CLOUD_COVER", 30.0),
            export_input_stack=_truthy(os.getenv("EXPORT_INPUT_STACK", "false")),
            chunk_size_arc_minutes=_positive_float_env(
                "REAL_PIPELINE_CHUNK_SIZE_ARC_MINUTES",
                DEFAULT_SPATIAL_CHUNK_SIZE_ARC_MINUTES,
            ),
            chunk_overlap_arc_seconds=_non_negative_float_env(
                "REAL_PIPELINE_CHUNK_OVERLAP_ARC_SECONDS",
                DEFAULT_SPATIAL_CHUNK_OVERLAP_ARC_SECONDS,
            ),
            chunk_cache_root=Path(
                os.getenv("REAL_PIPELINE_CHUNK_CACHE_ROOT", "var/cache/real_pipeline_chunks")
            ),
        )


def main() -> int:
    """Run the worker process until it is stopped by the runtime."""
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    config = WorkerRuntimeConfig.from_env()
    processor = _build_processor(config)
    should_stop = False

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        nonlocal should_stop
        should_stop = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    _LOGGER.info(
        "worker_started",
        extra={
            "app_env": config.app_env,
            "worker_mode": config.worker_mode,
            "poll_interval_seconds": config.poll_interval_seconds,
            "run_once": config.run_once,
            "max_jobs_per_tick": config.max_jobs_per_tick,
        },
    )

    while not should_stop:
        processed = processor(config.max_jobs_per_tick)
        _LOGGER.info(
            "worker_poll_tick",
            extra={"worker_mode": config.worker_mode, "processed_job_count": processed},
        )
        if config.run_once:
            break
        time.sleep(config.poll_interval_seconds)

    _LOGGER.info("worker_stopped")
    return 0


def _build_processor(config: WorkerRuntimeConfig) -> Callable[[int], int]:
    container = build_container(AppSettings(app_env=config.app_env))
    if config.worker_mode == "real":
        worker = _build_real_worker(config, container)

        def process_real(limit: int) -> int:
            return len(worker.poll_once(limit=limit))

        return process_real

    fake_worker = FakeJobWorker(container.job_repository)

    def process_fake(limit: int) -> int:
        jobs = container.job_repository.list_by_status(JobStatus.QUEUED, limit=limit)
        for job in jobs:
            fake_worker.process(job.job_id, correlation_id=str(job.job_id))
        return len(jobs)

    return process_fake


def _build_real_worker(config: WorkerRuntimeConfig, container: AppContainer) -> RealPipelineWorker:
    if config.model_checkpoint_path is None:
        raise RuntimeError(
            "WORKER_MODE=real requires MODEL_CHECKPOINT_PATH or MODEL_PATH to point to the "
            "DeepDEM checkpoint."
        )

    from dtm_sr.application.processing import TiledSuperResolutionRunner
    from dtm_sr.application.processing.spatial_chunking import SpatialChunkPlannerConfig
    from dtm_sr.application.validation import OutputValidator
    from dtm_sr.application.workers import RealPipelineExecutionConfig, RealPipelineExecutor
    from dtm_sr.infrastructure.raster import (
        CogExporter,
        RasterioAoiToWgs84Transformer,
        RasterioChunkedRealPipelineExecutor,
        RasterioInputStackGeoTiffExporter,
        RasterioRealInputStackBuilder,
    )
    from dtm_sr.ml import DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE, PyTorchModelRunner
    from dtm_sr.ml.pytorch_model_runner import PyTorchModelRunnerConfig

    today = date.today()
    temporal_start = today - timedelta(days=config.sentinel_window_days)
    model = PyTorchModelRunner(
        config=PyTorchModelRunnerConfig.from_values(
            checkpoint_path=config.model_checkpoint_path,
            device=config.model_device,
            architecture=DEEPDEM_SMP_UNET_RESNET34_ARCHITECTURE,
        )
    )
    real_executor = RealPipelineExecutor(
        imagery_provider=container.satellite_provider,
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(model),
        output_exporter=CogExporter(),
        output_validator=OutputValidator(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        config=RealPipelineExecutionConfig(
            temporal_start=temporal_start,
            temporal_end=today,
            max_cloud_cover_percent=config.max_cloud_cover_percent,
            export_input_stack=config.export_input_stack,
        ),
    )
    chunked_executor = RasterioChunkedRealPipelineExecutor(
        real_executor,
        planner_config=SpatialChunkPlannerConfig(
            chunk_size_arc_minutes=config.chunk_size_arc_minutes,
            overlap_arc_seconds=config.chunk_overlap_arc_seconds,
        ),
        cache_root=config.chunk_cache_root,
    )
    return RealPipelineWorker(
        repository=container.job_repository,
        storage=container.artifact_storage,
        imagery_provider=container.satellite_provider,
        input_stack_builder=RasterioRealInputStackBuilder(),
        tiled_runner=TiledSuperResolutionRunner(model),
        output_exporter=CogExporter(),
        output_validator=OutputValidator(),
        input_stack_exporter=RasterioInputStackGeoTiffExporter(),
        aoi_transformer=RasterioAoiToWgs84Transformer(),
        executor=chunked_executor,
        config=RealPipelineWorkerConfig(
            temporal_start=temporal_start,
            temporal_end=today,
            max_cloud_cover_percent=config.max_cloud_cover_percent,
            export_input_stack=config.export_input_stack,
        ),
    )


def _positive_float_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = float(raw_value)
    except ValueError:
        return default
    return value if value > 0 else default


def _non_negative_float_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = float(raw_value)
    except ValueError:
        return default
    return value if value >= 0 else default


def _positive_int_env(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except ValueError:
        return default
    return value if value > 0 else default


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}
