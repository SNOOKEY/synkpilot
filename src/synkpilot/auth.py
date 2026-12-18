"""Bearer-token authentication and role-based authorization."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from synkpilot.config import Principal, hash_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> Principal:
    """Authenticate caller from Authorization: Bearer <token>."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hashes: dict[str, Principal] = request.app.state.settings.token_hashes
    principal = token_hashes.get(hash_token(credentials.credentials))
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


def require_feed(principal: Annotated[Principal, Depends(get_current_principal)]) -> Principal:
    """Allow only feed identities to ingest events."""
    if principal.role != "feed":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Feed role required",
        )
    return principal


def require_reader(principal: Annotated[Principal, Depends(get_current_principal)]) -> Principal:
    """Allow only operations or finance readers to query answers."""
    if principal.role not in ("operations", "finance"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reader role required",
        )
    return principal
