"""Job use cases that are independent from HTTP, queue and database adapters."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from dtm_sr.application.dtos import (
    ArtifactDownloadDTO,
    ArtifactDTO,
    JobCreationDTO,
    JobDTO,
    ValidationIssueDTO,
)
from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.application.ports import ArtifactStorage, JobQueue, JobRepository
from dtm_sr.application.quotas import QuotaCheckRequest, QuotaService
from dtm_sr.application.validation import InputRasterValidator, InputValidationReport
from dtm_sr.domain import FailureReason, Job, JobId, JobStatus


@dataclass(frozen=True, slots=True)
class CreateJobCommand:
    """Command for creating a job.

    The optional job_id exists for deterministic tests and future idempotent flows.
    Interfaces normally omit it and let the domain generate an opaque id.
    """

    job_id: str | None = None
    owner_id: str | None = None


class CreateJob:
    """Create and persist a new job aggregate in its initial state."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, command: CreateJobCommand | None = None) -> JobDTO:
        """Create a job and return an immutable application DTO."""
        command = command or CreateJobCommand()
        job_id = JobId(command.job_id) if command.job_id is not None else None
        job = Job.create(job_id)
        self._repository.save(job, owner_id=command.owner_id)
        return JobDTO.from_domain(job)


@dataclass(frozen=True, slots=True)
class CreateRasterJobCommand:
    """Command for validating and creating a raster processing job."""

    input_path: Path
    original_filename: str
    content_type: str
    correlation_id: str | None = None
    owner_id: str | None = None
    sentinel_temporal_start: date | None = None
    sentinel_temporal_end: date | None = None
    sentinel_max_cloud_cover_percent: float | None = None
    dem_vertical_scale: float = 1.0
    dem_zero_is_nodata: bool = False
    reference_path: Path | None = None
    reference_original_filename: str | None = None
    reference_content_type: str | None = None


class CreateRasterJob:
    """Validate an uploaded raster, persist its input artifact and enqueue a job.

    This use case deliberately stops at the queue boundary. It does not acquire
    Sentinel-2 data, build stacks or run inference inside the HTTP request path.
    """

    def __init__(
        self,
        repository: JobRepository,
        artifact_storage: ArtifactStorage,
        validator: InputRasterValidator,
        job_queue: JobQueue | None = None,
        quota_service: QuotaService | None = None,
    ) -> None:
        self._repository = repository
        self._artifact_storage = artifact_storage
        self._validator = validator
        self._job_queue = job_queue
        self._quota_service = quota_service

    def execute(self, command: CreateRasterJobCommand) -> JobCreationDTO:
        """Create a queued job from a validated raster upload."""
        processing_options = _processing_options_from_command(command)
        upload_size_bytes = command.input_path.stat().st_size
        owner_id = command.owner_id or "anonymous"
        if self._quota_service is not None:
            self._quota_service.ensure_upload_size(
                QuotaCheckRequest(
                    owner_id=owner_id,
                    upload_size_bytes=upload_size_bytes,
                )
            )

        validation_report = self._validator.validate(command.input_path)
        warnings = tuple(
            ValidationIssueDTO.from_validation_issue(issue) for issue in validation_report.warnings
        )
        if not validation_report.accepted:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_RASTER,
                "Input raster failed validation.",
                {
                    "errors": [issue.as_dict() for issue in validation_report.errors],
                    "warnings": [issue.as_dict() for issue in validation_report.warnings],
                },
                retryable=False,
            )

        if self._quota_service is not None:
            self._quota_service.ensure_can_submit(
                QuotaCheckRequest(
                    owner_id=owner_id,
                    upload_size_bytes=upload_size_bytes,
                    area_square_units=_area_from_validation_report(validation_report),
                )
            )

        job = Job.create()
        job.mark_validating()
        input_artifact = self._artifact_storage.save_bytes(
            job_id=str(job.job_id),
            artifact_type="input_raster",
            filename=_display_filename(command.original_filename),
            content=command.input_path.read_bytes(),
            content_type=command.content_type or "application/octet-stream",
            metadata=processing_options,
        )
        reference_artifact = None
        if command.reference_path is not None:
            reference_validation_report = self._validator.validate(command.reference_path)
            if not reference_validation_report.accepted:
                raise ApplicationError(
                    ApplicationErrorCode.INVALID_RASTER,
                    "Reference DEM raster failed validation.",
                    {
                        "errors": [issue.as_dict() for issue in reference_validation_report.errors],
                        "warnings": [
                            issue.as_dict() for issue in reference_validation_report.warnings
                        ],
                    },
                    retryable=False,
                )
            reference_artifact = self._artifact_storage.save_bytes(
                job_id=str(job.job_id),
                artifact_type="reference_dem",
                filename=_display_filename(
                    command.reference_original_filename or "reference_dem.tif"
                ),
                content=command.reference_path.read_bytes(),
                content_type=command.reference_content_type or "application/octet-stream",
                metadata={
                    "role": "scientific_reference_dem",
                    "qa_usage": "benchmark_sr_bilinear_bicubic_against_reference",
                },
            )
        job.enqueue()
        self._repository.save(job, owner_id=owner_id)
        self._repository.add_artifact(job.job_id, input_artifact)
        if reference_artifact is not None:
            self._repository.add_artifact(job.job_id, reference_artifact)
        if self._job_queue is not None:
            self._job_queue.enqueue(
                job.job_id,
                correlation_id=command.correlation_id or str(job.job_id),
            )

        return JobCreationDTO(
            job=JobDTO.from_domain(job),
            warnings=warnings,
            input_artifact=ArtifactDTO.from_metadata(input_artifact),
        )


@dataclass(frozen=True, slots=True)
class GetJobQuery:
    """Query for retrieving a job by its public id."""

    job_id: str
    owner_id: str | None = None


class GetJob:
    """Retrieve a job from the configured repository."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, query: GetJobQuery) -> JobDTO:
        """Return the job DTO or raise a stable application error."""
        job_id = JobId(query.job_id)
        job = self._repository.get(job_id)
        _ensure_authorized_job_owner(self._repository, job_id, query.owner_id)
        return JobDTO.from_domain(job)


@dataclass(frozen=True, slots=True)
class CancelJobCommand:
    """Command for canceling a pending or running job."""

    job_id: str
    owner_id: str | None = None


class CancelJob:
    """Cancel a job cooperatively through the repository state."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, command: CancelJobCommand) -> JobDTO:
        """Mark a cancellable job as canceled and return its new status."""
        job_id = JobId(command.job_id)
        job = self._repository.get(job_id)
        _ensure_authorized_job_owner(self._repository, job_id, command.owner_id)

        if job.status is JobStatus.CANCELED:
            return JobDTO.from_domain(job)
        if job.status in {JobStatus.SUCCEEDED, JobStatus.FAILED}:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                "Only pending or running jobs can be canceled.",
                {"job_id": command.job_id, "status": job.status.value},
                retryable=False,
            )

        job.cancel()
        self._repository.save(job)
        return JobDTO.from_domain(job)


@dataclass(frozen=True, slots=True)
class RetryJobCommand:
    """Command for requeueing one recoverable failed job."""

    job_id: str
    owner_id: str | None = None
    correlation_id: str | None = None
    sentinel_max_cloud_cover_percent: float | None = None
    recover_running: bool = False


class RetryJob:
    """Requeue a retryable failure while retaining its input and chunk cache."""

    def __init__(self, repository: JobRepository, job_queue: JobQueue | None = None) -> None:
        self._repository = repository
        self._job_queue = job_queue

    def execute(self, command: RetryJobCommand) -> JobDTO:
        job_id = JobId(command.job_id)
        job = self._repository.get(job_id)
        _ensure_authorized_job_owner(self._repository, job_id, command.owner_id)
        if job.status is JobStatus.RUNNING and command.recover_running:
            job.fail(
                FailureReason(
                    code="WORKER_INTERRUPTED",
                    message="Worker stopped before recording a recoverable processing failure.",
                    retryable=True,
                    details={"step": job.current_step.value if job.current_step else "unknown"},
                )
            )
        if (
            job.status is not JobStatus.FAILED
            or job.failure_reason is None
            or not (
                job.failure_reason.retryable
                or _is_recoverable_empty_dem_chunk_failure(job.failure_reason)
            )
        ):
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                "Only failed jobs with a retryable failure can be retried.",
                {"job_id": command.job_id, "status": job.status.value},
                retryable=False,
            )
        if command.sentinel_max_cloud_cover_percent is not None:
            _relax_retry_cloud_cover(
                self._repository,
                job_id,
                command.sentinel_max_cloud_cover_percent,
            )
        if job.failure_reason is not None and _is_recoverable_empty_dem_chunk_failure(
            job.failure_reason
        ):
            job.failure_reason = replace(job.failure_reason, retryable=True)
        job.retry()
        self._repository.save(job)
        if self._job_queue is not None:
            self._job_queue.enqueue(
                job_id,
                correlation_id=command.correlation_id or command.job_id,
            )
        return JobDTO.from_domain(job)


def _is_recoverable_empty_dem_chunk_failure(reason: FailureReason) -> bool:
    """Allow retries of historical failures now handled as empty coastal chunks."""
    if reason.code != ApplicationErrorCode.INVALID_OUTPUT_RASTER.value:
        return False
    errors = reason.details.get("errors")
    return isinstance(errors, list) and any(
        isinstance(item, dict) and item.get("code") == "NO_VALID_PIXELS" for item in errors
    )


def _relax_retry_cloud_cover(
    repository: JobRepository,
    job_id: JobId,
    requested_cloud_cover: float,
) -> None:
    requested = float(requested_cloud_cover)
    if not 0.0 <= requested <= 100.0:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Sentinel-2 maximum cloud cover must be between 0 and 100.",
            {"sentinel_max_cloud_cover_percent": requested},
            retryable=False,
        )
    input_artifact = next(
        (
            item
            for item in repository.list_artifacts(job_id)
            if item.artifact_type == "input_raster"
        ),
        None,
    )
    if input_artifact is None:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "The job input artifact is unavailable for a parameterized retry.",
            {"job_id": str(job_id)},
            retryable=False,
        )
    metadata = dict(input_artifact.metadata)
    sentinel = dict(metadata.get("sentinel") or {})
    previous = float(sentinel.get("max_cloud_cover_percent", requested))
    if requested < previous:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "A resumed job can only relax the Sentinel-2 cloud-cover limit.",
            {"previous": previous, "requested": requested},
            retryable=False,
        )
    sentinel["max_cloud_cover_percent"] = requested
    metadata["sentinel"] = sentinel
    repository.add_artifact(job_id, replace(input_artifact, metadata=metadata))


@dataclass(frozen=True, slots=True)
class ListArtifactsQuery:
    """Query for listing artifact metadata by job id."""

    job_id: str
    owner_id: str | None = None


class ListArtifacts:
    """List artifacts already registered for a job."""

    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def execute(self, query: ListArtifactsQuery) -> tuple[ArtifactDTO, ...]:
        """Return immutable artifact DTOs or raise a stable application error."""
        job_id = JobId(query.job_id)
        _ensure_authorized_job_owner(self._repository, job_id, query.owner_id)
        artifacts = self._repository.list_artifacts(job_id)
        return tuple(ArtifactDTO.from_metadata(artifact) for artifact in artifacts)


@dataclass(frozen=True, slots=True)
class DownloadArtifactQuery:
    """Query for authorizing and loading one artifact by public ids."""

    job_id: str
    artifact_id: str
    owner_id: str | None = None


class DownloadArtifact:
    """Authorize and load an artifact without exposing storage internals.

    Authorization is scoped to the job boundary: the artifact must be registered
    for the requested job before storage is asked for bytes. This keeps clients
    from probing artifacts that belong to another job or storage location.
    """

    def __init__(self, repository: JobRepository, artifact_storage: ArtifactStorage) -> None:
        self._repository = repository
        self._artifact_storage = artifact_storage

    def execute(self, query: DownloadArtifactQuery) -> ArtifactDownloadDTO:
        """Return download bytes and public metadata or raise a stable not-found error."""
        job_id = JobId(query.job_id)
        _ensure_authorized_job_owner(self._repository, job_id, query.owner_id)
        artifacts = self._repository.list_artifacts(job_id)
        artifact = next(
            (candidate for candidate in artifacts if candidate.artifact_id == query.artifact_id),
            None,
        )
        if artifact is None:
            raise _artifact_not_found(query.job_id, query.artifact_id)

        content = self._artifact_storage.load_bytes(
            job_id=query.job_id,
            artifact_id=query.artifact_id,
        )
        return ArtifactDownloadDTO(
            artifact=ArtifactDTO.from_metadata(artifact),
            content=content,
        )


def _ensure_authorized_job_owner(
    repository: JobRepository,
    job_id: JobId,
    owner_id: str | None,
) -> None:
    """Hide jobs from callers that do not own them."""
    if owner_id is None:
        return
    recorded_owner = repository.get_owner(job_id)
    if recorded_owner != owner_id:
        raise ApplicationError(
            ApplicationErrorCode.JOB_NOT_FOUND,
            "Job was not found.",
            {"job_id": str(job_id)},
            retryable=False,
        )


def _display_filename(filename: str) -> str:
    normalized = Path(filename).name.strip()
    return normalized or "input.tif"


def _processing_options_from_command(command: CreateRasterJobCommand) -> dict[str, Any]:
    has_start = command.sentinel_temporal_start is not None
    has_end = command.sentinel_temporal_end is not None
    if has_start != has_end:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "Sentinel temporal window requires both start and end dates.",
            {
                "sentinel_temporal_start": (
                    command.sentinel_temporal_start.isoformat()
                    if command.sentinel_temporal_start is not None
                    else None
                ),
                "sentinel_temporal_end": (
                    command.sentinel_temporal_end.isoformat()
                    if command.sentinel_temporal_end is not None
                    else None
                ),
            },
            retryable=False,
        )

    sentinel: dict[str, Any] = {}
    if command.sentinel_temporal_start is not None and command.sentinel_temporal_end is not None:
        if command.sentinel_temporal_start > command.sentinel_temporal_end:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                "Sentinel temporal start must be before or equal to temporal end.",
                {
                    "sentinel_temporal_start": command.sentinel_temporal_start.isoformat(),
                    "sentinel_temporal_end": command.sentinel_temporal_end.isoformat(),
                },
                retryable=False,
            )
        sentinel["temporal_start"] = command.sentinel_temporal_start.isoformat()
        sentinel["temporal_end"] = command.sentinel_temporal_end.isoformat()

    if command.sentinel_max_cloud_cover_percent is not None:
        cloud_cover = float(command.sentinel_max_cloud_cover_percent)
        if not 0.0 <= cloud_cover <= 100.0:
            raise ApplicationError(
                ApplicationErrorCode.INVALID_REQUEST,
                "Sentinel maximum cloud cover must be between 0 and 100 percent.",
                {"sentinel_max_cloud_cover_percent": cloud_cover},
                retryable=False,
            )
        sentinel["max_cloud_cover_percent"] = cloud_cover

    vertical_scale = float(command.dem_vertical_scale)
    if vertical_scale <= 0.0:
        raise ApplicationError(
            ApplicationErrorCode.INVALID_REQUEST,
            "DEM vertical scale must be greater than zero.",
            {"dem_vertical_scale": vertical_scale},
            retryable=False,
        )
    options: dict[str, Any] = {
        "dem": {
            "vertical_scale": vertical_scale,
            "zero_is_nodata": bool(command.dem_zero_is_nodata),
            "output_precision_decimals": 2,
            "max_abs_residual_m": 50.0,
        }
    }
    if sentinel:
        options["sentinel"] = sentinel
    return options


def _artifact_not_found(job_id: str, artifact_id: str) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.ARTIFACT_NOT_FOUND,
        "Artifact was not found.",
        {"job_id": job_id, "artifact_id": artifact_id},
        retryable=False,
    )


def _area_from_validation_report(validation_report: InputValidationReport) -> float | None:
    inspection = validation_report.inspection
    if inspection is None:
        return None
    return inspection.spec.aoi.area
