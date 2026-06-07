"""Domain-level errors with stable machine-readable codes."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Any


class DomainErrorCode(StrEnum):
    """Stable error codes emitted by pure domain objects."""

    INVALID_BOUNDS = "INVALID_BOUNDS"
    INVALID_CRS = "INVALID_CRS"
    INVALID_DIMENSIONS = "INVALID_DIMENSIONS"
    INVALID_NODATA_POLICY = "INVALID_NODATA_POLICY"
    INVALID_RESOLUTION = "INVALID_RESOLUTION"
    INVALID_TRANSFORM = "INVALID_TRANSFORM"
    INVALID_JOB_ID = "INVALID_JOB_ID"
    INVALID_JOB_STATE_TRANSITION = "INVALID_JOB_STATE_TRANSITION"
    INVALID_FAILURE_REASON = "INVALID_FAILURE_REASON"
    MISSING_FAILURE_REASON = "MISSING_FAILURE_REASON"


class DomainError(ValueError):
    """Base exception for domain invariant violations."""

    def __init__(
        self,
        code: DomainErrorCode,
        message: str,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = MappingProxyType(dict(details or {}))
        super().__init__(f"{code.value}: {message}")

    def as_dict(self) -> dict[str, Any]:
        """Return a serializable representation for later interface mapping."""
        return {
            "code": self.code.value,
            "message": self.message,
            "details": dict(self.details),
        }
