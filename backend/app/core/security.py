"""API key authentication reading the expected secret from `TAMIL_NOTIFY_API_KEY`."""

from __future__ import annotations

import hmac
import os

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

API_KEY_ENV_VAR = "TAMIL_NOTIFY_API_KEY"
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(api_key: str | None = Security(_api_key_header)) -> str:
    """Validate `X-API-Key` against `TAMIL_NOTIFY_API_KEY`. Fails closed if unset."""
    expected = os.getenv(API_KEY_ENV_VAR)
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Server authentication is not configured ({API_KEY_ENV_VAR} is unset).",
        )
    if not api_key or not hmac.compare_digest(api_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )
    return api_key
