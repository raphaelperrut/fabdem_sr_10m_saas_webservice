"""Minimal worker process entrypoint for containerized execution."""

from __future__ import annotations

import logging
import os
import signal
import time
from dataclasses import dataclass
from types import FrameType

_LOGGER = logging.getLogger("dtm_sr.interfaces.worker")


@dataclass(frozen=True, slots=True)
class WorkerRuntimeConfig:
    """Runtime options for the container worker process."""

    app_env: str = "development"
    poll_interval_seconds: float = 5.0
    run_once: bool = False

    @classmethod
    def from_env(cls) -> WorkerRuntimeConfig:
        """Create worker runtime configuration from environment variables."""
        return cls(
            app_env=os.getenv("APP_ENV", "development"),
            poll_interval_seconds=_positive_float_env("WORKER_POLL_INTERVAL_SECONDS", 5.0),
            run_once=_truthy(os.getenv("WORKER_RUN_ONCE", "false")),
        )


def main() -> int:
    """Run the worker process until it is stopped by the container runtime."""
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    config = WorkerRuntimeConfig.from_env()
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
            "poll_interval_seconds": config.poll_interval_seconds,
            "run_once": config.run_once,
        },
    )

    while not should_stop:
        _LOGGER.info("worker_poll_tick")
        if config.run_once:
            break
        time.sleep(config.poll_interval_seconds)

    _LOGGER.info("worker_stopped")
    return 0


def _positive_float_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = float(raw_value)
    except ValueError:
        return default
    return value if value > 0 else default


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}
