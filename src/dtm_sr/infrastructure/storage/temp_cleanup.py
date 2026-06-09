"""Safe cleanup utilities for local temporary runtime files."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class TemporaryCleanupResult:
    """Summary of a local temporary-file cleanup operation."""

    deleted_paths: tuple[str, ...]
    deleted_file_count: int
    deleted_dir_count: int
    skipped_paths: tuple[str, ...] = ()
    errors: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable summary."""
        return {
            "deleted_paths": list(self.deleted_paths),
            "deleted_file_count": self.deleted_file_count,
            "deleted_dir_count": self.deleted_dir_count,
            "skipped_paths": list(self.skipped_paths),
            "errors": [dict(error) for error in self.errors],
        }


class TemporaryFileCleaner:
    """Delete contents of explicitly configured local temp directories only."""

    def __init__(self, roots: tuple[Path, ...]) -> None:
        self._roots = tuple(Path(root) for root in roots)

    def cleanup(self) -> TemporaryCleanupResult:
        """Remove children under configured temp roots and return a summary."""
        deleted_paths: list[str] = []
        skipped_paths: list[str] = []
        errors: list[dict[str, Any]] = []
        deleted_file_count = 0
        deleted_dir_count = 0

        for root in self._roots:
            resolved_root = root.expanduser().resolve()
            if not resolved_root.exists():
                skipped_paths.append(str(resolved_root))
                continue
            if not resolved_root.is_dir():
                skipped_paths.append(str(resolved_root))
                continue

            for child in resolved_root.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                        deleted_dir_count += 1
                    else:
                        child.unlink()
                        deleted_file_count += 1
                    deleted_paths.append(str(child))
                except OSError as exc:
                    errors.append(
                        {
                            "path": str(child),
                            "error_type": exc.__class__.__name__,
                            "message": str(exc),
                        }
                    )

        return TemporaryCleanupResult(
            deleted_paths=tuple(deleted_paths),
            deleted_file_count=deleted_file_count,
            deleted_dir_count=deleted_dir_count,
            skipped_paths=tuple(skipped_paths),
            errors=tuple(errors),
        )


__all__ = ["TemporaryCleanupResult", "TemporaryFileCleaner"]
