"""HTTP DTOs for the FastAPI interface."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from dtm_sr.application import JobCreationDTO, ValidationIssueDTO


class HealthResponse(BaseModel):
    """Healthcheck response that does not touch external providers."""

    model_config = ConfigDict(frozen=True)

    status: str
    service: str
    environment: str


class ValidationIssueResponse(BaseModel):
    """Validation warning or error serialized for HTTP clients."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: str
    message: str
    details: dict[str, Any]

    @classmethod
    def from_dto(cls, issue: ValidationIssueDTO) -> ValidationIssueResponse:
        """Build a response schema from an application validation issue DTO."""
        return cls(
            code=issue.code,
            severity=issue.severity,
            message=issue.message,
            details=dict(issue.details),
        )


class JobCreateLinksResponse(BaseModel):
    """Links returned after a job is accepted."""

    model_config = ConfigDict(frozen=True)

    self: str
    status: str
    artifacts: str


class JobCreateResponse(BaseModel):
    """Response returned by POST /jobs when work is accepted."""

    model_config = ConfigDict(frozen=True)

    job_id: str
    status: str
    status_url: str
    warnings: list[ValidationIssueResponse]
    links: JobCreateLinksResponse

    @classmethod
    def from_dto(
        cls,
        dto: JobCreationDTO,
        *,
        api_prefix: str,
    ) -> JobCreateResponse:
        """Build a response schema from the application job creation DTO."""
        job_url = f"{api_prefix}/jobs/{dto.job.job_id}"
        return cls(
            job_id=dto.job.job_id,
            status=dto.job.status.value,
            status_url=job_url,
            warnings=[ValidationIssueResponse.from_dto(issue) for issue in dto.warnings],
            links=JobCreateLinksResponse(
                self=job_url,
                status=job_url,
                artifacts=f"{job_url}/artifacts",
            ),
        )


class ApiErrorBody(BaseModel):
    """Machine-readable API error payload."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    details: dict[str, Any]
    retryable: bool


class ApiErrorResponse(BaseModel):
    """Standard API error envelope."""

    model_config = ConfigDict(frozen=True)

    error: ApiErrorBody
