"""Multi-tenant API key authentication with hashed DB keys and bootstrap env fallback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import os
import secrets
from typing import Literal

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy import func, select

from app.database.models import Project, ProjectApiKey

API_KEY_ENV_VAR = "TAMIL_NOTIFY_API_KEY"
KEY_PREFIX_TAG = "tn_live_"
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_api_key(raw_key: str) -> str:
    """Return lowercase SHA-256 hex digest of an API key (raw secret is never persisted)."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new `(plaintext_key, key_prefix, key_hash)` triple."""
    raw = f"{KEY_PREFIX_TAG}{secrets.token_urlsafe(32)}"
    return raw, raw[:14], hash_api_key(raw)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated request identity scoped strictly to a single project workspace."""

    project_id: int
    project_key: str
    user_id: int | None
    auth_type: Literal["project_key", "bootstrap_env_key"]
    key_id: int | None = None


def require_auth_context(
    request: Request,
    api_key: str | None = Security(_api_key_header),
) -> AuthContext:
    """Authenticate `X-API-Key` against hashed `project_api_keys` or bootstrap `TAMIL_NOTIFY_API_KEY`.

    - Fails closed with HTTP `503` when neither `TAMIL_NOTIFY_API_KEY` nor any DB project key exists.
    - Rejects missing, wrong, or revoked keys with HTTP `401`.
    - Project-scoped keys grant access strictly to their owning `project_id`.
    - `TAMIL_NOTIFY_API_KEY` scopes data access strictly to the `'default'` workspace.
    """
    expected_env = os.getenv(API_KEY_ENV_VAR)
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session factory is not initialized.",
        )

    with session_factory() as db:
        has_db_keys = (db.scalar(select(func.count(ProjectApiKey.id))) or 0) > 0
        if not expected_env and not has_db_keys:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Server authentication is not configured "
                    f"({API_KEY_ENV_VAR} is unset and no project API keys exist)."
                ),
            )

        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing API key.",
            )

        candidate_hash = hash_api_key(api_key)
        key_row = db.scalar(
            select(ProjectApiKey).where(ProjectApiKey.key_hash == candidate_hash)
        )
        if key_row is not None and hmac.compare_digest(key_row.key_hash, candidate_hash):
            if not key_row.is_active or key_row.revoked_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="API key has been revoked or deactivated.",
                )
            proj = db.scalar(select(Project).where(Project.id == key_row.project_id))
            if proj is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Project for API key no longer exists.",
                )
            key_row.last_used_at = _utcnow()
            db.commit()
            return AuthContext(
                project_id=proj.id,
                project_key=proj.project_key,
                user_id=key_row.user_id,
                auth_type="project_key",
                key_id=key_row.id,
            )

        if expected_env and hmac.compare_digest(api_key, expected_env):
            default_proj = db.scalar(
                select(Project).where(Project.project_key == "default")
            )
            if default_proj is None:
                default_proj = Project(
                    project_key="default",
                    name="Default Workspace",
                    description="Default TamilNotify localization workspace.",
                )
                db.add(default_proj)
                db.commit()
                db.refresh(default_proj)
            return AuthContext(
                project_id=default_proj.id,
                project_key=default_proj.project_key,
                user_id=None,
                auth_type="bootstrap_env_key",
                key_id=None,
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )


def require_api_key(auth: AuthContext = Security(require_auth_context)) -> AuthContext:
    """Router-level auth dependency returning the resolved `AuthContext`."""
    return auth
