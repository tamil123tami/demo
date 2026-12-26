"""Typed HTTP client (`TamilNotify`) for the TamilNotify localization API."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any
from urllib.parse import quote

import httpx

from .exceptions import (
    AuthenticationError,
    AuthorizationError,
    NetworkError,
    NotFoundError,
    RateLimitError,
    ServerError,
    TamilNotifyAPIError,
    TranslationError,
    ValidationError,
    redact_secret,
)
from .models import (
    GlossaryTerm,
    HealthStatus,
    PreviewResult,
    Project,
    ProjectApiKeyCreated,
    ProjectApiKeyMetadata,
    RuntimeNotification,
    Template,
    TemplateVersion,
    TranslationJob,
    TranslationJobResult,
    TranslationMemoryMatch,
    TranslationResult,
    ValidationReport,
)
from .renderer import render_template

_RETRYABLE_STATUSES = {429, 502, 503, 504}


class TamilNotify:
    """Official typed Python SDK client for TamilNotify.

    Supports both:
    - Direct ad-hoc text translation (`client.translate(text=..., category=...)`)
    - Full template lifecycle, review, validation, runtime rendering, async jobs,
      glossaries, translation memory, and project API key management.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        timeout: float | httpx.Timeout | None = None,
        connect_timeout: float = 10.0,
        read_timeout: float = 120.0,
        max_retries: int = 2,
        backoff_factor: float = 0.25,
        http_client: httpx.Client | None = None,
    ) -> None:
        resolved_url = (
            base_url or os.getenv("TAMIL_NOTIFY_URL") or "http://127.0.0.1:8000"
        ).rstrip("/")
        resolved_key = (
            api_key if api_key is not None else os.getenv("TAMIL_NOTIFY_API_KEY", "")
        ).strip()
        if not resolved_key:
            raise ValueError(
                "API key must be provided via api_key or TAMIL_NOTIFY_API_KEY."
            )

        self.base_url = resolved_url
        self._api_key = resolved_key
        self._headers = {"X-API-Key": resolved_key}
        self.max_retries = max(0, max_retries)
        self.backoff_factor = max(0.0, backoff_factor)

        if timeout is None:
            resolved_timeout: float | httpx.Timeout = httpx.Timeout(
                connect=connect_timeout,
                read=read_timeout,
                write=30.0,
                pool=10.0,
            )
        else:
            resolved_timeout = timeout

        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=resolved_url,
            timeout=resolved_timeout,
        )

    def __repr__(self) -> str:
        return f"TamilNotify(base_url={self.base_url!r}, api_key='***')"

    def __enter__(self) -> TamilNotify:
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP client when owned by this SDK instance."""
        if self._owns_client:
            self._client.close()

    def _raise_for_response(self, resp: httpx.Response, path: str) -> None:
        try:
            body = resp.json()
            detail = body.get("detail", body) if isinstance(body, dict) else body
        except Exception:
            detail = resp.text

        safe_detail = (
            redact_secret(detail, self._api_key)
            if isinstance(detail, str)
            else json.loads(redact_secret(json.dumps(detail), self._api_key))
        )
        code = resp.status_code

        if code in (401, 503):
            raise AuthenticationError(code, safe_detail)
        if code == 403:
            raise AuthorizationError(code, safe_detail)
        if code == 404:
            raise NotFoundError(code, safe_detail)
        if code == 429:
            ra_header = resp.headers.get("Retry-After")
            retry_after = int(ra_header) if ra_header and ra_header.isdigit() else None
            raise RateLimitError(code, safe_detail, retry_after=retry_after)
        if code == 422:
            if path.endswith("/translate"):
                raise TranslationError(code, safe_detail)
            raise ValidationError(code, safe_detail)
        if code == 502 and path.endswith("/translate"):
            raise TranslationError(code, safe_detail)
        if code >= 500:
            raise ServerError(code, safe_detail)
        raise TamilNotifyAPIError(code, safe_detail)

    def _request_raw(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
        idempotent: bool = False,
    ) -> Any:
        """Execute an HTTP call; retries are restricted strictly to idempotent requests."""
        attempts = (1 + self.max_retries) if idempotent else 1
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                resp = self._client.request(
                    method,
                    path,
                    headers=self._headers,
                    json=json_body,
                    params=params,
                )
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    time.sleep(self.backoff_factor * (2**attempt))
                    continue
                raise NetworkError(
                    redact_secret(f"Network error contacting TamilNotify: {exc}", self._api_key)
                ) from exc

            if resp.status_code < 400:
                if resp.status_code == 204 or not resp.content:
                    return None
                return resp.json()

            if (
                idempotent
                and resp.status_code in _RETRYABLE_STATUSES
                and attempt + 1 < attempts
            ):
                ra = resp.headers.get("Retry-After")
                delay = float(ra) if ra and ra.isdigit() else self.backoff_factor * (2**attempt)
                time.sleep(min(delay, 5.0))
                continue

            self._raise_for_response(resp, path)

        raise NetworkError(
            redact_secret(f"Request failed after retries: {last_exc}", self._api_key)
        )

    # ------------------------------------------------------------------
    # System & Projects / API Keys
    # ------------------------------------------------------------------

    def health(self) -> HealthStatus:
        return HealthStatus.from_dict(self._request_raw("GET", "/health", idempotent=True))

    def list_projects(self) -> list[Project]:
        rows = self._request_raw("GET", "/api/v1/projects", idempotent=True)
        return [Project.from_dict(r) for r in rows]

    def get_project(self, project_id: int) -> Project:
        return Project.from_dict(
            self._request_raw("GET", f"/api/v1/projects/{project_id}", idempotent=True)
        )

    def create_project(
        self,
        project_key: str,
        name: str,
        *,
        description: str = "",
        owner_id: int | None = None,
    ) -> Project:
        body: dict[str, Any] = {
            "project_key": project_key,
            "name": name,
            "description": description,
        }
        if owner_id is not None:
            body["owner_id"] = owner_id
        return Project.from_dict(
            self._request_raw("POST", "/api/v1/projects", json_body=body)
        )

    def list_project_keys(self, project_id: int) -> list[ProjectApiKeyMetadata]:
        rows = self._request_raw(
            "GET", f"/api/v1/projects/{project_id}/keys", idempotent=True
        )
        return [ProjectApiKeyMetadata.from_dict(r) for r in rows]

    def create_project_key(
        self, project_id: int, *, name: str = "default", user_id: int | None = None
    ) -> ProjectApiKeyCreated:
        body: dict[str, Any] = {"name": name}
        if user_id is not None:
            body["user_id"] = user_id
        return ProjectApiKeyCreated.from_dict(
            self._request_raw("POST", f"/api/v1/projects/{project_id}/keys", json_body=body)
        )

    def rotate_project_key(self, project_id: int, key_id: int) -> ProjectApiKeyCreated:
        return ProjectApiKeyCreated.from_dict(
            self._request_raw("POST", f"/api/v1/projects/{project_id}/keys/{key_id}/rotate")
        )

    def revoke_project_key(self, project_id: int, key_id: int) -> ProjectApiKeyMetadata:
        return ProjectApiKeyMetadata.from_dict(
            self._request_raw("POST", f"/api/v1/projects/{project_id}/keys/{key_id}/revoke")
        )

    # ------------------------------------------------------------------
    # Templates
    # ------------------------------------------------------------------

    def create_template(
        self,
        template_key: str,
        name: str,
        content: str,
        *,
        subject: str = "",
        category: str = "general",
        notification_type: str = "general",
        tone: str = "neutral",
        context_description: str = "",
        channel: str = "sms",
        brand_names: list[str] | None = None,
        sample_vars: dict[str, Any] | None = None,
    ) -> Template:
        data = self._request_raw(
            "POST",
            "/api/v1/templates",
            json_body={
                "template_key": template_key,
                "name": name,
                "subject": subject,
                "content": content,
                "category": category,
                "notification_type": notification_type,
                "tone": tone,
                "context_description": context_description,
                "channel": channel,
                "brand_names": list(brand_names or []),
                "sample_vars": dict(sample_vars or {}),
            },
        )
        return Template.from_dict(data)

    def list_templates(
        self,
        *,
        query: str | None = None,
        category: str | None = None,
        channel: str | None = None,
        stale_only: bool = False,
    ) -> list[Template]:
        params: dict[str, Any] = {}
        if query:
            params["query"] = query
        if category:
            params["category"] = category
        if channel:
            params["channel"] = channel
        if stale_only:
            params["stale_only"] = "true"
        rows = self._request_raw("GET", "/api/v1/templates", params=params, idempotent=True)
        return [Template.from_dict(r) for r in rows]

    def get_template(self, identifier: int | str) -> Template:
        ident = quote(str(identifier), safe="")
        return Template.from_dict(
            self._request_raw("GET", f"/api/v1/templates/{ident}", idempotent=True)
        )

    def update_template(self, identifier: int | str, **fields: Any) -> Template:
        ident = quote(str(identifier), safe="")
        return Template.from_dict(
            self._request_raw("PUT", f"/api/v1/templates/{ident}", json_body=fields)
        )

    def upsert_template(
        self,
        template_key: str,
        name: str,
        content: str,
        **kwargs: Any,
    ) -> Template:
        try:
            self.get_template(template_key)
        except NotFoundError:
            return self.create_template(template_key, name, content, **kwargs)
        return self.update_template(template_key, name=name, content=content, **kwargs)

    def delete_template(self, identifier: int | str) -> None:
        ident = quote(str(identifier), safe="")
        self._request_raw("DELETE", f"/api/v1/templates/{ident}")

    def list_versions(self, identifier: int | str) -> list[TemplateVersion]:
        ident = quote(str(identifier), safe="")
        rows = self._request_raw("GET", f"/api/v1/templates/{ident}/versions", idempotent=True)
        return [TemplateVersion.from_dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Translation, Validation & Review
    # ------------------------------------------------------------------

    def _build_adhoc_key(
        self,
        text: str,
        subject: str,
        category: str,
        channel: str,
        tone: str,
        brand_names: list[str] | None,
    ) -> str:
        digest = hashlib.sha256(
            json.dumps(
                {
                    "text": text,
                    "subject": subject,
                    "category": category,
                    "channel": channel,
                    "tone": tone,
                    "brands": sorted(brand_names or []),
                },
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()[:12]
        return f"adhoc_{digest}"

    def translate(
        self,
        identifier: int | str | None = None,
        *,
        text: str | None = None,
        subject: str = "",
        category: str | None = None,
        notification_type: str | None = None,
        tone: str = "neutral",
        context_description: str = "",
        channel: str | None = None,
        brand_names: list[str] | None = None,
        target_language: str = "ta",
        strategy: str = "opaque",
        use_tm: bool = True,
        tm_threshold: float = 0.85,
        context: dict[str, Any] | None = None,
    ) -> TranslationResult:
        """Translate either an existing template (`identifier`) or ad-hoc notification `text`."""
        resolved_key: str | int
        if identifier is not None:
            resolved_key = identifier
        elif text is not None:
            eff_cat = (category or "general").strip().lower() or "general"
            eff_channel = channel or "sms"
            adhoc_key = self._build_adhoc_key(
                text, subject, eff_cat, eff_channel, tone, brand_names
            )
            try:
                self.create_template(
                    template_key=adhoc_key,
                    name=f"Ad-hoc ({eff_cat})",
                    subject=subject,
                    content=text,
                    category=eff_cat,
                    notification_type=notification_type or "general",
                    tone=tone,
                    context_description=context_description,
                    channel=eff_channel,
                    brand_names=brand_names,
                )
            except TamilNotifyAPIError as exc:
                if exc.status_code != 409:
                    raise
            resolved_key = adhoc_key
        else:
            raise ValueError("Provide either 'identifier' (template key/ID) or 'text'.")

        ident = quote(str(resolved_key), safe="")
        eff_ctx: dict[str, Any] = dict(context or {})
        if category is not None and "category" not in eff_ctx:
            eff_ctx["category"] = category
        if notification_type is not None and "notification_type" not in eff_ctx:
            eff_ctx["notification_type"] = notification_type
        if tone and "tone" not in eff_ctx:
            eff_ctx["tone"] = tone
        if context_description and "description" not in eff_ctx:
            eff_ctx["description"] = context_description

        body: dict[str, Any] = {
            "target_language": target_language,
            "channel": channel,
            "strategy": strategy,
            "use_tm": use_tm,
            "tm_threshold": tm_threshold,
        }
        if eff_ctx:
            body["context"] = eff_ctx

        data = self._request_raw("POST", f"/api/v1/templates/{ident}/translate", json_body=body)
        return TranslationResult.from_dict(data, template_key=str(resolved_key))

    def list_translations(
        self, identifier: int | str, *, include_stale: bool = True
    ) -> list[TranslationResult]:
        ident = quote(str(identifier), safe="")
        rows = self._request_raw(
            "GET",
            f"/api/v1/templates/{ident}/translations",
            params={"include_stale": "true" if include_stale else "false"},
            idempotent=True,
        )
        return [TranslationResult.from_dict(r) for r in rows]

    def validate(
        self,
        source_content: str,
        translated_content: str,
        *,
        source_subject: str = "",
        translated_subject: str = "",
        category: str = "general",
        notification_type: str = "general",
        tone: str = "neutral",
        context_description: str = "",
        channel: str = "sms",
        brand_names: list[str] | None = None,
        sample_vars: dict[str, Any] | None = None,
        glossary: dict[str, list[str]] | None = None,
    ) -> ValidationReport:
        data = self._request_raw(
            "POST",
            "/api/v1/validate",
            json_body={
                "source_content": source_content,
                "translated_content": translated_content,
                "source_subject": source_subject,
                "translated_subject": translated_subject,
                "category": category,
                "notification_type": notification_type,
                "tone": tone,
                "context_description": context_description,
                "channel": channel,
                "brand_names": list(brand_names or []),
                "sample_vars": dict(sample_vars or {}),
                "glossary": dict(glossary or {}),
            },
            idempotent=True,
        )
        return ValidationReport.from_dict(data)

    def validate_translation(self, translation_id: int) -> ValidationReport:
        data = self._request_raw("POST", f"/api/v1/translations/{translation_id}/validate")
        return ValidationReport.from_dict(data)

    def edit_translation(
        self,
        translation_id: int,
        translated_content: str,
        *,
        translated_subject: str | None = None,
        actor: str | None = None,
        notes: str | None = None,
    ) -> TranslationResult:
        body: dict[str, Any] = {"translated_content": translated_content}
        if translated_subject is not None:
            body["translated_subject"] = translated_subject
        if actor is not None:
            body["actor"] = actor
        if notes is not None:
            body["notes"] = notes
        return TranslationResult.from_dict(
            self._request_raw("PUT", f"/api/v1/translations/{translation_id}", json_body=body)
        )

    def approve_translation(
        self, translation_id: int, *, actor: str | None = None, notes: str | None = None
    ) -> TranslationResult:
        return TranslationResult.from_dict(
            self._request_raw(
                "POST",
                f"/api/v1/translations/{translation_id}/approve",
                json_body={"actor": actor, "notes": notes},
            )
        )

    def reject_translation(
        self, translation_id: int, *, actor: str | None = None, notes: str | None = None
    ) -> TranslationResult:
        return TranslationResult.from_dict(
            self._request_raw(
                "POST",
                f"/api/v1/translations/{translation_id}/reject",
                json_body={"actor": actor, "notes": notes},
            )
        )

    def preview(
        self,
        identifier: int | str,
        *,
        sample_vars: dict[str, Any] | None = None,
        translation_id: int | None = None,
        channel: str | None = None,
    ) -> PreviewResult:
        ident = quote(str(identifier), safe="")
        data = self._request_raw(
            "POST",
            f"/api/v1/templates/{ident}/preview",
            json_body={
                "sample_vars": sample_vars or {},
                "translation_id": translation_id,
                "channel": channel,
            },
            idempotent=True,
        )
        return PreviewResult.from_dict(data)

    def fetch_runtime(
        self,
        identifier: int | str,
        *,
        variables: dict[str, Any] | None = None,
        target_language: str = "ta",
        channel: str | None = None,
        fallback_content: str | None = None,
        fallback_subject: str | None = None,
    ) -> RuntimeNotification:
        ident = quote(str(identifier), safe="")
        try:
            data = self._request_raw(
                "POST",
                f"/api/v1/templates/{ident}/runtime",
                json_body={
                    "variables": variables or {},
                    "target_language": target_language,
                    "channel": channel,
                },
                idempotent=True,
            )
            return RuntimeNotification.from_dict(data)
        except NotFoundError:
            if fallback_content is None:
                raise
            rendered_subject = (
                render_template(fallback_subject, variables or {}, strict=True)
                if fallback_subject
                else ""
            )
            rendered_content = render_template(
                fallback_content, variables or {}, strict=True
            )
            payload: dict[str, Any] = {
                "template_key": str(identifier),
                "source_version": 0,
                "target_language": "en",
                "channel": channel or "sms",
                "translation_id": None,
                "translated_subject": fallback_subject or "",
                "rendered_subject": rendered_subject,
                "translated_content": fallback_content,
                "rendered_content": rendered_content,
                "fallback": True,
            }
            return RuntimeNotification.from_dict(payload)

    @staticmethod
    def render_local(template_text: str, variables: dict[str, Any] | None = None) -> str:
        return render_template(template_text, variables, strict=True)

    # ------------------------------------------------------------------
    # Glossary, Translation Memory & Async Jobs
    # ------------------------------------------------------------------

    def list_glossary(
        self,
        *,
        category: str | None = None,
        active_only: bool = False,
        query: str | None = None,
    ) -> list[GlossaryTerm]:
        params: dict[str, Any] = {}
        if category:
            params["category"] = category
        if active_only:
            params["active_only"] = "true"
        if query:
            params["query"] = query
        rows = self._request_raw("GET", "/api/v1/glossary", params=params, idempotent=True)
        return [GlossaryTerm.from_dict(r) for r in rows]

    def create_glossary_term(
        self,
        source_term: str,
        allowed_tamil_stems: list[str],
        *,
        category: str = "global",
        preferred_tamil: str | None = None,
        note: str = "",
        is_active: bool = True,
    ) -> GlossaryTerm:
        data = self._request_raw(
            "POST",
            "/api/v1/glossary",
            json_body={
                "source_term": source_term,
                "allowed_tamil_stems": allowed_tamil_stems,
                "category": category,
                "preferred_tamil": preferred_tamil,
                "note": note,
                "is_active": is_active,
            },
        )
        return GlossaryTerm.from_dict(data)

    def update_glossary_term(self, term_id: int, **fields: Any) -> GlossaryTerm:
        data = self._request_raw("PUT", f"/api/v1/glossary/{term_id}", json_body=fields)
        return GlossaryTerm.from_dict(data)

    def delete_glossary_term(self, term_id: int) -> None:
        self._request_raw("DELETE", f"/api/v1/glossary/{term_id}")

    def search_translation_memory(
        self,
        source_content: str,
        *,
        source_subject: str = "",
        target_language: str = "ta",
        category: str | None = None,
        channel: str | None = None,
        min_similarity: float = 0.6,
        limit: int = 5,
    ) -> list[TranslationMemoryMatch]:
        rows = self._request_raw(
            "POST",
            "/api/v1/translation-memory/search",
            json_body={
                "source_content": source_content,
                "source_subject": source_subject,
                "target_language": target_language,
                "category": category,
                "channel": channel,
                "min_similarity": min_similarity,
                "limit": limit,
            },
            idempotent=True,
        )
        return [TranslationMemoryMatch.from_dict(r) for r in rows]

    def submit_job(
        self,
        identifier: int | str,
        *,
        target_language: str = "ta",
        channel: str | None = None,
        strategy: str = "opaque",
        use_tm: bool = True,
        tm_threshold: float = 0.85,
        context: dict[str, Any] | None = None,
    ) -> TranslationJob:
        ident = quote(str(identifier), safe="")
        body: dict[str, Any] = {
            "target_language": target_language,
            "channel": channel,
            "strategy": strategy,
            "use_tm": use_tm,
            "tm_threshold": tm_threshold,
        }
        if context is not None:
            body["context"] = context
        return TranslationJob.from_dict(
            self._request_raw("POST", f"/api/v1/templates/{ident}/translate-async", json_body=body)
        )

    def list_jobs(self, *, status: str | None = None) -> list[TranslationJob]:
        params = {"status": status} if status else None
        rows = self._request_raw("GET", "/api/v1/jobs", params=params, idempotent=True)
        return [TranslationJob.from_dict(r) for r in rows]

    def get_job(self, job_id: int) -> TranslationJob:
        return TranslationJob.from_dict(
            self._request_raw("GET", f"/api/v1/jobs/{job_id}", idempotent=True)
        )

    def get_job_result(self, job_id: int) -> TranslationJobResult:
        return TranslationJobResult.from_dict(
            self._request_raw("GET", f"/api/v1/jobs/{job_id}/result", idempotent=True)
        )

    def retry_job(self, job_id: int) -> TranslationJob:
        return TranslationJob.from_dict(
            self._request_raw("POST", f"/api/v1/jobs/{job_id}/retry")
        )
