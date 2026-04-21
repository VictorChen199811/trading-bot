"""Dashboard authentication (optional JWT when credentials are configured)."""

from app.auth.deps import require_user
from app.auth.tokens import create_access_token, verify_access_token

__all__ = [
    "create_access_token",
    "require_user",
    "verify_access_token",
]
