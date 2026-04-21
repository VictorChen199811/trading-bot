"""JWT access tokens for dashboard sessions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.config import settings


def create_access_token(*, subject: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.auth_token_expire_hours)
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(
        payload,
        settings.auth_jwt_secret,
        algorithm="HS256",
    )


def verify_access_token(token: str) -> str:
    try:
        payload = jwt.decode(
            token,
            settings.auth_jwt_secret,
            algorithms=["HS256"],
        )
    except JWTError as e:  # noqa: PERF203
        raise ValueError("invalid token") from e
    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub:
        raise ValueError("invalid token subject")
    return sub
