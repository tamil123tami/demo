"""HTTP client for the TamilNotify REST API."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx

from .renderer import render_template


class TamilNotifyError(Exception):
    """Base SDK error."""


class TamilNotifyAPIError(TamilNotifyError):
    """Raised when the TamilNotify server returns a 4xx or 5xx error response."""

    def __init__(self, status_code: int, detail: Any) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"TamilNotify API error ({status_code}): {detail}")


class TamilNotifyClient:
    """Synchronous client wrapping TamilNotify templates, translations, glossary, and runtime."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        timeout: float = 120.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        resolved_url = (base_url or os.getenv("TAMIL_NOTIFY_URL") or "http://127.0.0.1:8000").rstrip("/")
        resolved_key = api_key if api_key is not None else os.getenv("TAMIL_NOTIFY_API_KEY", "")
        if not resolved_key:
            raise ValueError("API key must be provided via api_key or TAMIL_NOTIFY_API_KEY.")

        self.base_url = resolved_url
        self._headers = {"X-API-Key": resolved_key}
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(base_url=resolved_url, timeout=timeout)

    def __enter__(self) -> TamilNotifyClient:
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        resp = self._client.request(
            method,
            path,
            headers=self._headers,
            json=json_body,
            params=params,
        )
        if resp.status_code >= 400:
            try:
                body = resp.json()
                detail = body.get("detail", body) if isinstance(body, dict) else body
            except Exception:
                detail = resp.text
            raise TamilNotifyAPIError(resp.status_code, detail)
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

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
    ) -> dict[str, Any]:
        return self._request(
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
                "brand_names": brand_names or [],
                "sample_vars": sample_vars or {},
            },
        )

    def get_template(self, identifier: int | str) -> dict[str, Any]:
        ident = quote(str(identifier), safe="")
        return self._request("GET", f"/api/v1/templates/{ident}")

    def list_templates(
        self,
        *,
        query: str | None = None,
        category: str | None = None,
        channel: str | None = None,
        stale_only: bool = False,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if query:
            params["query"] = query
        if category:
            params["category"] = category
        if channel:
            params["channel"] = channel
        if stale_only:
            params["stale_only"] = "true"
        return self._request("GET", "/api/v1/templates", params=params)

    def update_template(self, identifier: int | str, **fields: Any) -> dict[str, Any]:
        ident = quote(str(identifier), safe="")
        return self._request("PUT", f"/api/v1/templates/{ident}", json_body=fields)

    def upsert_template(
        self,
        template_key: str,
        name: str,
        content: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Create template if missing, or update existing template in place."""
        try:
            self.get_template(template_key)
        except TamilNotifyAPIError as exc:
            if exc.status_code != 404:
                raise
            return self.create_template(template_key, name, content, **kwargs)
        update_fields = {"name": name, "content": content, **kwargs}
        return self.update_template(template_key, **update_fields)

    def delete_template(self, identifier: int | str) -> None:
        ident = quote(str(identifier), safe="")
        self._request("DELETE", f"/api/v1/templates/{ident}")

    def list_versions(self, identifier: int | str) -> list[dict[str, Any]]:
        ident = quote(str(identifier), safe="")
        return self._request("GET", f"/api/v1/templates/{ident}/versions")

    def translate(
        self,
        identifier: int | str,
        *,
        target_language: str = "ta",
        channel: str | None = None,
        strategy: str = "opaque",
        use_tm: bool = True,
        tm_threshold: float = 0.85,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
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
        return self._request("POST", f"/api/v1/templates/{ident}/translate", json_body=body)

    def list_translations(
        self, identifier: int | str, *, include_stale: bool = True
    ) -> list[dict[str, Any]]:
        ident = quote(str(identifier), safe="")
        return self._request(
            "GET",
            f"/api/v1/templates/{ident}/translations",
            params={"include_stale": "true" if include_stale else "false"},
        )

    def edit_translation(
        self,
        translation_id: int,
        translated_content: str,
        *,
        translated_subject: str | None = None,
        actor: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"translated_content": translated_content}
        if translated_subject is not None:
            body["translated_subject"] = translated_subject
        if actor is not None:
            body["actor"] = actor
        if notes is not None:
            body["notes"] = notes
        return self._request("PUT", f"/api/v1/translations/{translation_id}", json_body=body)

    def approve_translation(
        self, translation_id: int, *, actor: str | None = None, notes: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/translations/{translation_id}/approve",
            json_body={"actor": actor, "notes": notes},
        )

    def reject_translation(
        self, translation_id: int, *, actor: str | None = None, notes: str | None = None
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/translations/{translation_id}/reject",
            json_body={"actor": actor, "notes": notes},
        )

    def preview(
        self,
        identifier: int | str,
        *,
        sample_vars: dict[str, Any] | None = None,
        translation_id: int | None = None,
        channel: str | None = None,
    ) -> dict[str, Any]:
        ident = quote(str(identifier), safe="")
        return self._request(
            "POST",
            f"/api/v1/templates/{ident}/preview",
            json_body={
                "sample_vars": sample_vars or {},
                "translation_id": translation_id,
                "channel": channel,
            },
        )

    def fetch_runtime(
        self,
        identifier: int | str,
        *,
        variables: dict[str, Any] | None = None,
        target_language: str = "ta",
        channel: str | None = None,
        fallback_content: str | None = None,
        fallback_subject: str | None = None,
    ) -> dict[str, Any]:
        """Fetch and render an approved, non-stale translation, with optional English fallback."""
        ident = quote(str(identifier), safe="")
        try:
            return self._request(
                "POST",
                f"/api/v1/templates/{ident}/runtime",
                json_body={
                    "variables": variables or {},
                    "target_language": target_language,
                    "channel": channel,
                },
            )
        except TamilNotifyAPIError as exc:
            if exc.status_code == 404 and fallback_content is not None:
                return {
                    "template_key": str(identifier),
                    "source_version": 0,
                    "target_language": "en",
                    "channel": channel or "sms",
                    "translation_id": None,
                    "translated_subject": fallback_subject or "",
                    "rendered_subject": (
                        render_template(fallback_subject, variables or {}, strict=True)
                        if fallback_subject
                        else ""
                    ),
                    "translated_content": fallback_content,
                    "rendered_content": render_template(fallback_content, variables or {}, strict=True),
                    "fallback": True,
                }
            raise

    @staticmethod
    def render_local(template_text: str, variables: dict[str, Any] | None = None) -> str:
        return render_template(template_text, variables, strict=True)

    def list_glossary(
        self,
        *,
        category: str | None = None,
        active_only: bool = False,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if category:
            params["category"] = category
        if active_only:
            params["active_only"] = "true"
        if query:
            params["query"] = query
        return self._request("GET", "/api/v1/glossary", params=params)

    def create_glossary_term(
        self,
        source_term: str,
        allowed_tamil_stems: list[str],
        *,
        category: str = "global",
        preferred_tamil: str | None = None,
        note: str = "",
        is_active: bool = True,
    ) -> dict[str, Any]:
        return self._request(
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

    def delete_glossary_term(self, term_id: int) -> None:
        self._request("DELETE", f"/api/v1/glossary/{term_id}")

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
    ) -> list[dict[str, Any]]:
        return self._request(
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
        )
