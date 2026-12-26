"""In-memory per-project sliding-window rate limiter for translation endpoints."""

from __future__ import annotations

from collections import deque
import os
import threading
import time

from fastapi import Depends, HTTPException, Request, status

from app.core.security import AuthContext, require_auth_context

RATE_LIMIT_REQUESTS_ENV = "TAMIL_NOTIFY_RATE_LIMIT_REQUESTS"
RATE_LIMIT_WINDOW_ENV = "TAMIL_NOTIFY_RATE_LIMIT_WINDOW_SECONDS"

DEFAULT_RATE_LIMIT_REQUESTS = 60
DEFAULT_RATE_LIMIT_WINDOW_SECONDS = 60


class SlidingWindowRateLimiter:
    """Thread-safe sliding window rate limiter keyed per `(project_id, bucket)`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[int, str], deque[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, project_id: int, bucket: str, max_requests: int, window_seconds: int) -> None:
        if max_requests <= 0 or window_seconds <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (project_id, bucket)

        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded ({max_requests} requests per {window_seconds}s).",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)


def rate_limit_translation(
    request: Request,
    auth: AuthContext = Depends(require_auth_context),
) -> None:
    """Enforce configurable per-project rate limiting on expensive translation endpoints."""
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        limiter = SlidingWindowRateLimiter()
        request.app.state.rate_limiter = limiter

    try:
        max_reqs = int(os.getenv(RATE_LIMIT_REQUESTS_ENV, str(DEFAULT_RATE_LIMIT_REQUESTS)))
    except ValueError:
        max_reqs = DEFAULT_RATE_LIMIT_REQUESTS
    try:
        window_sec = int(os.getenv(RATE_LIMIT_WINDOW_ENV, str(DEFAULT_RATE_LIMIT_WINDOW_SECONDS)))
    except ValueError:
        window_sec = DEFAULT_RATE_LIMIT_WINDOW_SECONDS

    limiter.check(auth.project_id, "translation", max_reqs, window_sec)
