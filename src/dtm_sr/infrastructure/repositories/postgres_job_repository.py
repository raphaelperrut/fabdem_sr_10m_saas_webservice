"""Persistent job repository adapter for PostgreSQL-compatible runtimes.

The production path uses ``psycopg`` with a PostgreSQL URL. The adapter also
accepts SQLite URLs for repository contract tests, keeping unit tests fast and
independent from a running database while exercising the same serialization
logic and SQL boundaries.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ArtifactMetadata
from dtm_sr.domain import FailureReason, Job, JobId, JobStatus, ProcessingStep


@dataclass(frozen=True, slots=True)
class DatabaseConfig:
    """Database configuration used by the persistent job repository."""

    url: str
    run_migrations: bool = True


class PostgresJobRepository:
    """JobRepository adapter backed by PostgreSQL-compatible tables.

    The class name reflects the production target. SQLite support is limited to
    tests and local smoke validation; production compose uses PostgreSQL.
    """

    def __init__(self, config: DatabaseConfig | str) -> None:
        resolved = config if isinstance(config, DatabaseConfig) else DatabaseConfig(config)
        self._config = resolved
        self._connection = _connect(resolved.url)
        self._dialect = _dialect_for_url(resolved.url)
        if resolved.run_migrations:
            run_migrations(self._connection, self._dialect)

    @classmethod
    def for_sqlite_memory(cls) -> PostgresJobRepository:
        """Build a repository backed by an in-memory SQLite database for tests."""
        return cls(DatabaseConfig("sqlite:///:memory:"))

    def save(self, job: Job, *, owner_id: str | None = None) -> None:
        """Persist a job snapshot and optional owner association."""
        row = _job_to_row(job, owner_id)
        self._execute(
            f"""
            INSERT INTO jobs (
                job_id, owner_id, status, current_step, created_at, updated_at,
                started_at, completed_at, failure_code, failure_message,
                failure_retryable, failure_details_json, progress_percent,
                progress_completed_units, progress_total_units, eta_seconds,
                progress_message
            ) VALUES ({self._placeholders(17)})
            ON CONFLICT(job_id) DO UPDATE SET
                owner_id = COALESCE(excluded.owner_id, jobs.owner_id),
                status = excluded.status,
                current_step = excluded.current_step,
                created_at = excluded.created_at,
                updated_at = excluded.updated_at,
                started_at = excluded.started_at,
                completed_at = excluded.completed_at,
                failure_code = excluded.failure_code,
                failure_message = excluded.failure_message,
                failure_retryable = excluded.failure_retryable,
                failure_details_json = excluded.failure_details_json,
                progress_percent = excluded.progress_percent,
                progress_completed_units = excluded.progress_completed_units,
                progress_total_units = excluded.progress_total_units,
                eta_seconds = excluded.eta_seconds,
                progress_message = excluded.progress_message
            """,
            row,
        )
        self._record_event(str(job.job_id), "job_saved", {"status": job.status.value})
        self._commit()

    def get(self, job_id: JobId) -> Job:
        """Return a detached job aggregate snapshot or raise JOB_NOT_FOUND."""
        row = self._fetchone("SELECT * FROM jobs WHERE job_id = ?", (str(job_id),))
        if row is None:
            raise _job_not_found(str(job_id))
        return _job_from_row(row)

    def get_owner(self, job_id: JobId) -> str | None:
        """Return the job owner id, if recorded."""
        row = self._fetchone("SELECT owner_id FROM jobs WHERE job_id = ?", (str(job_id),))
        if row is None:
            raise _job_not_found(str(job_id))
        owner = row.get("owner_id")
        return str(owner) if owner is not None else None

    def list_by_owner(self, owner_id: str) -> tuple[Job, ...]:
        """Return detached job snapshots associated with an owner."""
        normalized_owner_id = _normalize_owner_id(owner_id)
        rows = self._fetchall(
            """
            SELECT * FROM jobs
            WHERE owner_id = ?
            ORDER BY created_at ASC, job_id ASC
            """,
            (normalized_owner_id,),
        )
        return tuple(_job_from_row(row) for row in rows)

    def list_by_status(self, status: JobStatus, *, limit: int | None = None) -> tuple[Job, ...]:
        """Return detached job snapshots matching one lifecycle status."""
        sql = """
            SELECT * FROM jobs
            WHERE status = ?
            ORDER BY created_at ASC, job_id ASC
        """
        params: tuple[object, ...]
        if limit is not None:
            sql = f"{sql} LIMIT ?"
            params = (status.value, max(0, limit))
        else:
            params = (status.value,)
        rows = self._fetchall(sql, params)
        return tuple(_job_from_row(row) for row in rows)

    def add_artifact(self, job_id: JobId, artifact: ArtifactMetadata) -> None:
        """Register artifact metadata for an existing job."""
        if self._fetchone("SELECT job_id FROM jobs WHERE job_id = ?", (str(job_id),)) is None:
            raise _job_not_found(str(job_id))
        self._execute(
            f"""
            INSERT INTO job_artifacts (
                artifact_id, job_id, artifact_type, filename, content_type,
                size_bytes, checksum_sha256, uri, metadata_json
            ) VALUES ({self._placeholders(9)})
            ON CONFLICT(artifact_id) DO UPDATE SET
                job_id = excluded.job_id,
                artifact_type = excluded.artifact_type,
                filename = excluded.filename,
                content_type = excluded.content_type,
                size_bytes = excluded.size_bytes,
                checksum_sha256 = excluded.checksum_sha256,
                uri = excluded.uri,
                metadata_json = excluded.metadata_json
            """,
            (
                artifact.artifact_id,
                artifact.job_id,
                artifact.artifact_type,
                artifact.filename,
                artifact.content_type,
                artifact.size_bytes,
                artifact.checksum_sha256,
                artifact.uri,
                _json_dumps(artifact.metadata or {}),
            ),
        )
        self._record_event(
            str(job_id),
            "artifact_registered",
            {"artifact_id": artifact.artifact_id, "artifact_type": artifact.artifact_type},
        )
        self._commit()

    def list_artifacts(self, job_id: JobId) -> tuple[ArtifactMetadata, ...]:
        """List artifact metadata for an existing job."""
        if self._fetchone("SELECT job_id FROM jobs WHERE job_id = ?", (str(job_id),)) is None:
            raise _job_not_found(str(job_id))
        rows = self._fetchall(
            """
            SELECT * FROM job_artifacts
            WHERE job_id = ?
            ORDER BY artifact_id ASC
            """,
            (str(job_id),),
        )
        return tuple(_artifact_from_row(row) for row in rows)

    def _record_event(self, job_id: str, event_type: str, payload: Mapping[str, Any]) -> None:
        self._execute(
            f"""
            INSERT INTO job_events (job_id, event_type, payload_json, created_at)
            VALUES ({self._placeholders(4)})
            """,
            (job_id, event_type, _json_dumps(payload), datetime.now(UTC).isoformat()),
        )

    def _execute(self, sql: str, params: Sequence[object] = ()) -> None:
        cursor = self._connection.cursor()
        cursor.execute(self._sql(sql), tuple(params))
        cursor.close()

    def _fetchone(self, sql: str, params: Sequence[object] = ()) -> dict[str, object] | None:
        cursor = self._connection.cursor()
        cursor.execute(self._sql(sql), tuple(params))
        row = cursor.fetchone()
        if row is None:
            cursor.close()
            return None
        result = _row_to_dict(cursor, row)
        cursor.close()
        return result

    def _fetchall(self, sql: str, params: Sequence[object] = ()) -> tuple[dict[str, object], ...]:
        cursor = self._connection.cursor()
        cursor.execute(self._sql(sql), tuple(params))
        rows = cursor.fetchall()
        result = tuple(_row_to_dict(cursor, row) for row in rows)
        cursor.close()
        return result

    def _sql(self, sql: str) -> str:
        return sql if self._dialect.placeholder == "?" else sql.replace("?", "%s")

    def _placeholders(self, count: int) -> str:
        return ", ".join([self._dialect.placeholder] * count)

    def _commit(self) -> None:
        self._connection.commit()


@dataclass(frozen=True, slots=True)
class _Dialect:
    name: str
    placeholder: str
    identity_type: str


def run_migrations(connection: Any, dialect: _Dialect | None = None) -> None:
    """Create required tables for the persistent repository.

    This bootstrap migration is intentionally small and idempotent. It is enough
    for the beta compose stack; a full Alembic chain can replace it later without
    changing application use cases.
    """
    resolved = dialect or _Dialect("sqlite", "?", "INTEGER PRIMARY KEY AUTOINCREMENT")
    cursor = connection.cursor()
    for statement in _migration_statements(resolved):
        cursor.execute(statement)
    cursor.close()
    _ensure_job_progress_columns(connection, resolved)
    _ensure_artifact_metadata_column(connection, resolved)
    connection.commit()


def _migration_statements(dialect: _Dialect) -> tuple[str, ...]:
    return (
        """
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            owner_id TEXT,
            status TEXT NOT NULL,
            current_step TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            started_at TEXT,
            completed_at TEXT,
            failure_code TEXT,
            failure_message TEXT,
            failure_retryable INTEGER NOT NULL DEFAULT 0,
            failure_details_json TEXT NOT NULL DEFAULT '{}',
            progress_percent INTEGER,
            progress_completed_units INTEGER,
            progress_total_units INTEGER,
            eta_seconds REAL,
            progress_message TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_jobs_owner_id ON jobs(owner_id)",
        """
        CREATE TABLE IF NOT EXISTS job_artifacts (
            artifact_id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            artifact_type TEXT NOT NULL,
            filename TEXT NOT NULL,
            content_type TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            checksum_sha256 TEXT NOT NULL,
            uri TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY(job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_job_artifacts_job_id ON job_artifacts(job_id)",
        f"""
        CREATE TABLE IF NOT EXISTS job_events (
            id {dialect.identity_type},
            job_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_job_events_job_id ON job_events(job_id)",
    )


def _ensure_job_progress_columns(connection: Any, dialect: _Dialect) -> None:
    columns = {
        "progress_percent": "INTEGER",
        "progress_completed_units": "INTEGER",
        "progress_total_units": "INTEGER",
        "eta_seconds": "REAL" if dialect.name == "sqlite" else "DOUBLE PRECISION",
        "progress_message": "TEXT",
    }
    if dialect.name == "sqlite":
        existing = _sqlite_columns(connection, "jobs")
        cursor = connection.cursor()
        for name, column_type in columns.items():
            if name not in existing:
                cursor.execute(f"ALTER TABLE jobs ADD COLUMN {name} {column_type}")
        cursor.close()
        return

    cursor = connection.cursor()
    for name, column_type in columns.items():
        cursor.execute(f"ALTER TABLE jobs ADD COLUMN IF NOT EXISTS {name} {column_type}")
    cursor.close()


def _sqlite_columns(connection: Any, table_name: str) -> set[str]:
    cursor = connection.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    rows = cursor.fetchall()
    cursor.close()
    return {str(row[1]) for row in rows}


def _ensure_artifact_metadata_column(connection: Any, dialect: _Dialect) -> None:
    if dialect.name == "sqlite":
        existing = _sqlite_columns(connection, "job_artifacts")
        if "metadata_json" not in existing:
            cursor = connection.cursor()
            cursor.execute(
                "ALTER TABLE job_artifacts ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'"
            )
            cursor.close()
        return

    cursor = connection.cursor()
    cursor.execute(
        "ALTER TABLE job_artifacts ADD COLUMN IF NOT EXISTS metadata_json "
        "TEXT NOT NULL DEFAULT '{}'"
    )
    cursor.close()


def _connect(url: str) -> Any:
    if url.startswith("sqlite://"):
        path = url.removeprefix("sqlite://")
        if path in {"", "/:memory:", ":memory:"}:
            connection = sqlite3.connect(":memory:", check_same_thread=False)
        else:
            db_path = Path(path)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(db_path, check_same_thread=False)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection
    if url.startswith(("postgresql://", "postgres://")):
        try:
            import psycopg
        except ImportError as exc:  # pragma: no cover - depends on persistence extra.
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                "psycopg is required for PostgreSQL persistence.",
                {"extras": "persistence"},
                retryable=False,
            ) from exc
        return psycopg.connect(url)
    raise ApplicationError(
        ApplicationErrorCode.INVALID_REQUEST,
        "Unsupported job repository database URL.",
        {"url_prefix": url.split(":", 1)[0]},
        retryable=False,
    )


def _dialect_for_url(url: str) -> _Dialect:
    if url.startswith("sqlite://"):
        return _Dialect("sqlite", "?", "INTEGER PRIMARY KEY AUTOINCREMENT")
    return _Dialect("postgres", "%s", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")


def _row_to_dict(cursor: Any, row: Any) -> dict[str, object]:
    if isinstance(row, sqlite3.Row):
        return dict(row)
    if isinstance(row, Mapping):
        return dict(row)
    columns = [str(description[0]) for description in cursor.description]
    return dict(zip(columns, row, strict=True))


def _job_to_row(job: Job, owner_id: str | None) -> tuple[object, ...]:
    reason = job.failure_reason
    return (
        str(job.job_id),
        _normalize_owner_id(owner_id) if owner_id is not None else None,
        job.status.value,
        job.current_step.value if job.current_step is not None else None,
        _datetime_to_text(job.created_at),
        _datetime_to_text(job.updated_at),
        _datetime_to_text(job.started_at),
        _datetime_to_text(job.completed_at),
        reason.code if reason is not None else None,
        reason.message if reason is not None else None,
        bool(reason.retryable) if reason is not None else False,
        _json_dumps(reason.details if reason is not None else {}),
        job.progress_percent,
        job.progress_completed_units,
        job.progress_total_units,
        job.eta_seconds,
        job.progress_message,
    )


def _job_from_row(row: Mapping[str, object]) -> Job:
    reason = _failure_reason_from_row(row)
    return Job(
        job_id=JobId(str(row["job_id"])),
        status=JobStatus(str(row["status"])),
        created_at=_datetime_from_text(row["created_at"]),
        updated_at=_datetime_from_text(row["updated_at"]),
        current_step=_optional_processing_step(row.get("current_step")),
        failure_reason=reason,
        started_at=_optional_datetime_from_text(row.get("started_at")),
        completed_at=_optional_datetime_from_text(row.get("completed_at")),
        progress_percent=_optional_int(row.get("progress_percent")),
        progress_completed_units=_optional_int(row.get("progress_completed_units")),
        progress_total_units=_optional_int(row.get("progress_total_units")),
        eta_seconds=_optional_float(row.get("eta_seconds")),
        progress_message=_optional_str(row.get("progress_message")),
    )


def _optional_processing_step(value: object | None) -> ProcessingStep | None:
    return ProcessingStep(str(value)) if value is not None else None


def _failure_reason_from_row(row: Mapping[str, object]) -> FailureReason | None:
    code = row.get("failure_code")
    message = row.get("failure_message")
    if code is None or message is None:
        return None
    return FailureReason(
        code=str(code),
        message=str(message),
        retryable=bool(row.get("failure_retryable")),
        details=_json_loads_dict(row.get("failure_details_json")),
    )


def _artifact_from_row(row: Mapping[str, object]) -> ArtifactMetadata:
    return ArtifactMetadata(
        artifact_id=str(row["artifact_id"]),
        job_id=str(row["job_id"]),
        artifact_type=str(row["artifact_type"]),
        filename=str(row["filename"]),
        content_type=str(row["content_type"]),
        size_bytes=_required_int(row["size_bytes"], "size_bytes"),
        checksum_sha256=str(row["checksum_sha256"]),
        uri=str(row["uri"]),
        metadata=_json_loads_dict(row.get("metadata_json")),
    )


def _normalize_owner_id(owner_id: str | None) -> str:
    normalized = (owner_id or "").strip()
    if not normalized:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Job owner id must not be empty.",
            {"field": "owner_id"},
            retryable=False,
        )
    return normalized


def _datetime_to_text(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _datetime_from_text(value: object) -> datetime:
    return datetime.fromisoformat(str(value))


def _optional_datetime_from_text(value: object | None) -> datetime | None:
    return datetime.fromisoformat(str(value)) if value is not None else None


def _json_dumps(value: Mapping[str, Any]) -> str:
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"))


def _json_loads_dict(value: object | None) -> dict[str, Any]:
    if value is None:
        return {}
    loaded = json.loads(str(value))
    return loaded if isinstance(loaded, dict) else {}


def _required_int(value: object, field_name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{field_name} must be an integer, got bool.")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value)
    if isinstance(value, bytes | bytearray):
        return int(value.decode("utf-8"))
    raise TypeError(f"{field_name} must be an integer-compatible value.")


def _optional_int(value: object | None) -> int | None:
    if value is None:
        return None
    return _required_int(value, "optional_int")


def _optional_float(value: object | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, int | float | str):
        return float(value)
    if isinstance(value, bytes | bytearray):
        return float(value.decode("utf-8"))
    raise TypeError("optional_float must be a float-compatible value.")


def _optional_str(value: object | None) -> str | None:
    return str(value) if value is not None else None


def _job_not_found(job_id: str) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.JOB_NOT_FOUND,
        "Job was not found.",
        {"job_id": job_id},
        retryable=False,
    )


__all__ = ["DatabaseConfig", "PostgresJobRepository", "run_migrations"]
