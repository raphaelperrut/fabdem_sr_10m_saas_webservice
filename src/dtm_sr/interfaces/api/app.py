"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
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
    app.add_exception_handler(ApplicationError, _application_error_handler)
    app.include_router(api_router, prefix=resolved_settings.api_prefix)
    return app


def _status_code_for_application_error(error: ApplicationError) -> int:
    if error.code is ApplicationErrorCode.INVALID_RASTER:
        return 422
    if error.code is ApplicationErrorCode.JOB_NOT_FOUND:
        return status.HTTP_404_NOT_FOUND
    return status.HTTP_400_BAD_REQUEST


async def _application_error_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    error = exc if isinstance(exc, ApplicationError) else None
    if error is None:  # pragma: no cover - FastAPI dispatch guard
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
    return JSONResponse(
        status_code=_status_code_for_application_error(error),
        content={"error": error.as_dict()},
    )
