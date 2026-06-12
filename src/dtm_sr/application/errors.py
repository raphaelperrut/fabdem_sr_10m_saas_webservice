"""Application-level errors for use cases and ports."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Any


class ApplicationErrorCode(StrEnum):
    """Stable error codes emitted by the application layer."""

    INVALID_REQUEST = "INVALID_REQUEST"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    UPLOAD_TOO_LARGE = "UPLOAD_TOO_LARGE"
    JOB_NOT_FOUND = "JOB_NOT_FOUND"
    JOB_CANCELED = "JOB_CANCELED"
    SATELLITE_PROVIDER_ERROR = "SATELLITE_PROVIDER_ERROR"
    INVALID_NDVI_INPUT = "INVALID_NDVI_INPUT"
    INVALID_MODEL_INPUT_SCHEMA = "INVALID_MODEL_INPUT_SCHEMA"
    INVALID_GRID_ALIGNMENT = "INVALID_GRID_ALIGNMENT"
    INVALID_INPUT_STACK = "INVALID_INPUT_STACK"
    INVALID_MODEL_INPUT = "INVALID_MODEL_INPUT"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    MODEL_LOAD_ERROR = "MODEL_LOAD_ERROR"
    MODEL_INFERENCE_ERROR = "MODEL_INFERENCE_ERROR"
    INPUT_STACK_EXPORT_ERROR = "INPUT_STACK_EXPORT_ERROR"
    COG_EXPORT_ERROR = "COG_EXPORT_ERROR"
    INVALID_OUTPUT_RASTER = "INVALID_OUTPUT_RASTER"
    INVALID_TILING_CONFIGURATION = "INVALID_TILING_CONFIGURATION"
    INVALID_ARTIFACT_REFERENCE = "INVALID_ARTIFACT_REFERENCE"
    INVALID_RASTER = "INVALID_RASTER"
    ARTIFACT_STORAGE_ERROR = "ARTIFACT_STORAGE_ERROR"
    ARTIFACT_NOT_FOUND = "ARTIFACT_NOT_FOUND"


class ApplicationError(RuntimeError):
    """Base exception for application-layer failures with stable codes."""

    def __init__(
        self,
        code: ApplicationErrorCode,
        message: str,
        details: Mapping[str, Any] | None = None,
        *,
        retryable: bool = False,
    ) -> None:
        self.code = code
        self.message = message
        self.details = MappingProxyType(dict(details or {}))
        self.retryable = retryable
        super().__init__(f"{code.value}: {message}")

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation for later interface mapping."""
        return {
            "code": self.code.value,
            "message": self.message,
            "details": dict(self.details),
            "retryable": self.retryable,
        }
