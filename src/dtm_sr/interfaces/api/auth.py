"""Authentication and authorization helpers for the FastAPI boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode
from dtm_sr.interfaces.api.dependencies import AppContainer, get_container

_AUTH_SCHEME = "bearer"


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Authenticated principal resolved from an internal MVP token."""

    owner_id: str


def get_current_user(
    container: Annotated[AppContainer, Depends(get_container)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> AuthenticatedUser:
    """Resolve the current user from an Authorization bearer token.

    Sprint 09 deliberately starts with an internal static-token strategy. The
    token-to-owner mapping is configured at the interface boundary and never
    reaches domain objects or logs.
    """
    if not container.settings.auth_required:
        return AuthenticatedUser(owner_id=container.settings.default_owner_id)

    token = _extract_bearer_token(authorization)
    owners_by_token = _parse_internal_tokens(container.settings.internal_auth_tokens)
    owner_id = owners_by_token.get(token)
    if owner_id is None:
        raise _unauthenticated("Authorization token is invalid.")
    return AuthenticatedUser(owner_id=owner_id)


def _extract_bearer_token(authorization: str | None) -> str:
    if authorization is None or not authorization.strip():
        raise _unauthenticated("Authorization bearer token is required.")

    parts = authorization.strip().split(maxsplit=1)
    if len(parts) != 2 or parts[0].lower() != _AUTH_SCHEME or not parts[1].strip():
        raise _unauthenticated("Authorization header must use Bearer token syntax.")
    return parts[1].strip()


def _parse_internal_tokens(raw_tokens: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for entry in raw_tokens.split(","):
        normalized = entry.strip()
        if not normalized:
            continue
        token, separator, owner_id = normalized.partition(":")
        if not separator or not token.strip() or not owner_id.strip():
            continue
        parsed[token.strip()] = owner_id.strip()
    return parsed


def _unauthenticated(message: str) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.UNAUTHENTICATED,
        message,
        {},
        retryable=False,
    )


__all__ = ["AuthenticatedUser", "get_current_user"]
