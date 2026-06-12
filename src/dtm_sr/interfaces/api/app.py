"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from dtm_sr import __version__
from dtm_sr.application import ApplicationError, ApplicationErrorCode
from dtm_sr.interfaces.api.dependencies import AppContainer, build_container
from dtm_sr.interfaces.api.routes import router as api_router
from dtm_sr.interfaces.api.settings import AppSettings


def create_app(
    *,
    settings: AppSettings | None = None,
    container: AppContainer | None = None,
) -> FastAPI:
    """Create a FastAPI app with injectable dependencies for tests."""
    resolved_container = container or build_container(settings)
    resolved_settings = resolved_container.settings
    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        debug=not resolved_settings.is_production,
    )
    app.state.container = resolved_container
    if resolved_settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved_settings.cors_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
        )
    app.add_exception_handler(ApplicationError, _application_error_handler)
    app.add_exception_handler(RequestValidationError, _request_validation_error_handler)
    app.include_router(api_router, prefix=resolved_settings.api_prefix)
    return app


def _status_code_for_application_error(error: ApplicationError) -> int:
    if error.code is ApplicationErrorCode.UNAUTHENTICATED:
        return status.HTTP_401_UNAUTHORIZED
    if error.code is ApplicationErrorCode.UPLOAD_TOO_LARGE:
        return status.HTTP_413_CONTENT_TOO_LARGE
    if error.code is ApplicationErrorCode.QUOTA_EXCEEDED:
        return status.HTTP_429_TOO_MANY_REQUESTS
    if error.code is ApplicationErrorCode.JOB_CANCELED:
        return status.HTTP_409_CONFLICT
    if error.code in {ApplicationErrorCode.INVALID_RASTER, ApplicationErrorCode.INVALID_REQUEST}:
        return 422
    if error.code in {ApplicationErrorCode.JOB_NOT_FOUND, ApplicationErrorCode.ARTIFACT_NOT_FOUND}:
        return status.HTTP_404_NOT_FOUND
    return status.HTTP_400_BAD_REQUEST


async def _request_validation_error_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    request_error = exc if isinstance(exc, RequestValidationError) else None
    if request_error is None:  # pragma: no cover - FastAPI dispatch guard
        return _internal_error_response()
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder(
            {
                "error": {
                    "code": ApplicationErrorCode.INVALID_REQUEST.value,
                    "message": "Request validation failed.",
                    "details": {"errors": request_error.errors()},
                    "retryable": False,
                }
            }
        ),
    )


async def _application_error_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = exc if isinstance(exc, ApplicationError) else None
    if error is None:  # pragma: no cover - FastAPI dispatch guard
        return _internal_error_response()
    return JSONResponse(
        status_code=_status_code_for_application_error(error),
        content={"error": error.as_dict()},
    )


def _internal_error_response() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Unexpected application error.",
                "details": {},
                "retryable": False,
            }
        },
    )
