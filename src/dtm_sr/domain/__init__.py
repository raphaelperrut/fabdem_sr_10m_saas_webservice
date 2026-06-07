"""Pure domain package boundary for the DTM-SR modular monolith."""

from dtm_sr.domain.errors import DomainError, DomainErrorCode
from dtm_sr.domain.geospatial import AreaOfInterest, GridSpec, NodataPolicy, RasterSpec
from dtm_sr.domain.jobs import FailureReason, Job, JobId, JobStatus, ProcessingStep

__all__ = [
    "AreaOfInterest",
    "DomainError",
    "DomainErrorCode",
    "FailureReason",
    "GridSpec",
    "Job",
    "JobId",
    "JobStatus",
    "NodataPolicy",
    "ProcessingStep",
    "RasterSpec",
]
