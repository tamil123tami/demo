"""Typed exception hierarchy for TamilNotify Python SDK."""

from __future__ import annotations

from typing import Any


def redact_secret(text: str, secret: str | None) -> str:
    """Ensure API credentials never leak into formatted error strings or logs."""
    if secret and len(secret) >= 4:
        return text.replace(secret, "[REDACTED]")
    return text


class TamilNotifyError(Exception):
    """Base exception for all TamilNotify SDK errors."""


class NetworkError(TamilNotifyError):
    """Raised on connection failures, DNS errors, or request/read timeouts."""


class TamilNotifyAPIError(TamilNotifyError):
    """Raised when the TamilNotify API responds with an HTTP 4xx or 5xx error."""

    def __init__(self, status_code: int, detail: Any, *, message: str | None = None) -> None:
        self.status_code = status_code
        self.detail = detail
        text = message or f"TamilNotify API error ({status_code}): {detail}"
        super().__init__(text)


class AuthenticationError(TamilNotifyAPIError):
    """Raised on HTTP 401/503 authentication failures or revoked/missing keys."""


class AuthorizationError(TamilNotifyAPIError):
    """Raised on HTTP 403 permission/scope violations."""


class NotFoundError(TamilNotifyAPIError):
    """Raised on HTTP 404 when a resource does not exist in the active project."""


class RateLimitError(TamilNotifyAPIError):
    """Raised on HTTP 429 when project rate limits are exceeded."""

    def __init__(
        self,
        status_code: int,
        detail: Any,
        *,
        retry_after: int | None = None,
    ) -> None:
        self.retry_after = retry_after
        super().__init__(status_code, detail)


class ValidationError(TamilNotifyAPIError):
    """Raised on HTTP 422 validation errors, missing render vars, or blocked approvals."""


class TranslationError(TamilNotifyAPIError):
    """Raised on translation pipeline failures (HTTP 502 or corrupted placeholders)."""


class ServerError(TamilNotifyAPIError):
    """Raised on unexpected HTTP 5xx server errors."""
