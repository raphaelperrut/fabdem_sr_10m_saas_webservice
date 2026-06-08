"""Upload hardening helpers for the FastAPI boundary."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode

UPLOAD_CHUNK_SIZE_BYTES = 1024 * 1024
DEFAULT_UPLOAD_MAX_SIZE_BYTES = 500 * 1024 * 1024
_ARCHIVE_EXTENSIONS = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"}
_ARCHIVE_CONTENT_TYPES = {
    "application/zip",
    "application/x-zip-compressed",
    "application/x-tar",
    "application/gzip",
    "application/x-gzip",
    "application/x-7z-compressed",
    "application/vnd.rar",
}
_ARCHIVE_MAGIC_SIGNATURES = (
    b"PK\x03\x04",
    b"PK\x05\x06",
    b"PK\x07\x08",
    b"\x1f\x8b\x08",
    b"7z\xbc\xaf\x27\x1c",
    b"Rar!\x1a\x07\x00",
    b"Rar!\x1a\x07\x01\x00",
)


@dataclass(frozen=True, slots=True)
class HardenedUpload:
    """Uploaded file materialized in an isolated temporary directory."""

    path: Path
    original_filename: str
    content_type: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class UploadHardeningPolicy:
    """Interface-boundary upload limits and temporary directory settings."""

    max_size_bytes: int = DEFAULT_UPLOAD_MAX_SIZE_BYTES
    temp_root: Path | None = None

    def __post_init__(self) -> None:
        if self.max_size_bytes <= 0:
            raise ValueError("max_size_bytes must be greater than zero.")


@contextmanager
def hardened_upload_file(
    upload: UploadFile,
    policy: UploadHardeningPolicy,
) -> Iterator[HardenedUpload]:
    """Materialize an upload safely and remove temporary files on exit.

    MIME type and filename are treated as secondary signals only. Real raster
    validation remains delegated to the input raster validator after the file is
    written to an isolated temporary directory.
    """
    original_filename = _display_filename(upload.filename)
    content_type = _content_type(upload.content_type)
    _reject_compressed_upload(original_filename, content_type, first_bytes=b"")

    temp_parent = _prepare_temp_parent(policy.temp_root)
    with tempfile.TemporaryDirectory(prefix="dtm-sr-upload-", dir=temp_parent) as temporary_dir:
        temporary_path = Path(temporary_dir) / f"input{_safe_suffix(original_filename)}"
        size_bytes, first_bytes = _write_limited_upload(upload, temporary_path, policy)
        _reject_compressed_upload(original_filename, content_type, first_bytes=first_bytes)
        yield HardenedUpload(
            path=temporary_path,
            original_filename=original_filename,
            content_type=content_type,
            size_bytes=size_bytes,
        )


def _write_limited_upload(
    upload: UploadFile,
    destination: Path,
    policy: UploadHardeningPolicy,
) -> tuple[int, bytes]:
    size_bytes = 0
    first_chunks = bytearray()
    try:
        with destination.open("wb") as temporary_file:
            while chunk := upload.file.read(UPLOAD_CHUNK_SIZE_BYTES):
                size_bytes += len(chunk)
                if size_bytes > policy.max_size_bytes:
                    raise ApplicationError(
                        ApplicationErrorCode.UPLOAD_TOO_LARGE,
                        "Upload exceeds the configured size limit.",
                        {
                            "max_size_bytes": policy.max_size_bytes,
                            "observed_size_bytes": size_bytes,
                        },
                        retryable=False,
                    )
                if len(first_chunks) < 512:
                    first_chunks.extend(chunk[: 512 - len(first_chunks)])
                temporary_file.write(chunk)
    except ApplicationError:
        raise
    except OSError as exc:  # pragma: no cover - platform-dependent filesystem failure.
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Upload could not be written to an isolated temporary file.",
            {},
            retryable=True,
        ) from exc

    return size_bytes, bytes(first_chunks)


def _prepare_temp_parent(temp_root: Path | None) -> str | None:
    if temp_root is None:
        return None
    resolved = temp_root.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def _display_filename(filename: str | None) -> str:
    display_name = Path(filename or "input.tif").name.strip()
    return display_name or "input.tif"


def _safe_suffix(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if not suffix or len(suffix) > 16:
        return ".tif"
    if not suffix.startswith(".") or any(char in suffix for char in {"/", "\\", "\x00"}):
        return ".tif"
    return suffix


def _content_type(content_type: str | None) -> str:
    normalized = (content_type or "application/octet-stream").strip().lower()
    return normalized or "application/octet-stream"


def _reject_compressed_upload(
    filename: str,
    content_type: str,
    *,
    first_bytes: bytes,
) -> None:
    suffix = Path(filename).suffix.lower()
    if (
        suffix in _ARCHIVE_EXTENSIONS
        or content_type in _ARCHIVE_CONTENT_TYPES
        or any(first_bytes.startswith(signature) for signature in _ARCHIVE_MAGIC_SIGNATURES)
    ):
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Compressed uploads are not supported in the MVP.",
            {
                "filename": filename,
                "content_type": content_type,
                "blocked_reason": "compressed_upload",
            },
            retryable=False,
        )


__all__ = [
    "DEFAULT_UPLOAD_MAX_SIZE_BYTES",
    "HardenedUpload",
    "UPLOAD_CHUNK_SIZE_BYTES",
    "UploadHardeningPolicy",
    "hardened_upload_file",
]
