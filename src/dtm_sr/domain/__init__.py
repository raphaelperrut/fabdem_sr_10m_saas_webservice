"""Pure domain package boundary for the DTM-SR modular monolith."""

from dtm_sr.domain.errors import DomainError, DomainErrorCode
from dtm_sr.domain.geospatial import AreaOfInterest, GridSpec, NodataPolicy, RasterSpec

__all__ = [
    "AreaOfInterest",
    "DomainError",
    "DomainErrorCode",
    "GridSpec",
    "NodataPolicy",
    "RasterSpec",
]
