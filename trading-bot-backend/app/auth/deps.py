"""HTTP Bearer dependency for protected REST routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette import status

from app.auth.tokens import verify_access_token
from app.config import settings

security = HTTPBearer(auto_error=False)


class AuthUser:
    __slots__ = ("username",)

    def __init__(self, username: str) -> None:
        self.username = username


async def require_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
) -> AuthUser:
    if not settings.auth_enabled:
        return AuthUser(username="anonymous")
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        username = verify_access_token(creds.credentials)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from None
    return AuthUser(username=username)
