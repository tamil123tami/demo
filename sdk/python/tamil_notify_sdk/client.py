"""Backward-compatible dict-returning client delegating to `tamilnotify.TamilNotify`."""

from __future__ import annotations

from typing import Any

import httpx

from tamilnotify.client import TamilNotify
from tamilnotify.exceptions import TamilNotifyAPIError, TamilNotifyError
from tamilnotify.renderer import render_template


class TamilNotifyClient:
    """Legacy compatible dict-returning client wrapping TamilNotify REST endpoints."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        timeout: float = 120.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._sdk = TamilNotify(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            http_client=http_client,
        )
        self.base_url = self._sdk.base_url

    def __enter__(self) -> TamilNotifyClient:
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()

    def close(self) -> None:
        self._sdk.close()

    def health(self) -> dict[str, Any]:
        return self._sdk.health().raw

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
        return self._sdk.create_template(
            template_key,
            name,
            content,
            subject=subject,
            category=category,
            notification_type=notification_type,
            tone=tone,
            context_description=context_description,
            channel=channel,
            brand_names=brand_names,
            sample_vars=sample_vars,
        ).raw

    def list_templates(
        self,
        *,
        query: str | None = None,
        category: str | None = None,
        channel: str | None = None,
        stale_only: bool = False,
    ) -> list[dict[str, Any]]:
        return [
            t.raw
            for t in self._sdk.list_templates(
                query=query, category=category, channel=channel, stale_only=stale_only
            )
        ]

    def get_template(self, identifier: int | str) -> dict[str, Any]:
        return self._sdk.get_template(identifier).raw

    def update_template(self, identifier: int | str, **fields: Any) -> dict[str, Any]:
        return self._sdk.update_template(identifier, **fields).raw

    def upsert_template(
        self,
        template_key: str,
        name: str,
        content: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return self._sdk.upsert_template(template_key, name, content, **kwargs).raw

    def delete_template(self, identifier: int | str) -> None:
        self._sdk.delete_template(identifier)

    def list_versions(self, identifier: int | str) -> list[dict[str, Any]]:
        return [v.raw for v in self._sdk.list_versions(identifier)]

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
        return self._sdk.translate(
            identifier=identifier,
            target_language=target_language,
            channel=channel,
            strategy=strategy,
            use_tm=use_tm,
            tm_threshold=tm_threshold,
            context=context,
        ).raw

    def list_translations(
        self, identifier: int | str, *, include_stale: bool = True
    ) -> list[dict[str, Any]]:
        return [t.raw for t in self._sdk.list_translations(identifier, include_stale=include_stale)]

    def validate(self, source_content: str, translated_content: str, **kwargs: Any) -> dict[str, Any]:
        return self._sdk.validate(source_content, translated_content, **kwargs).raw

    def edit_translation(
        self,
        translation_id: int,
        translated_content: str,
        *,
        translated_subject: str | None = None,
        actor: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        return self._sdk.edit_translation(
            translation_id,
            translated_content,
            translated_subject=translated_subject,
            actor=actor,
            notes=notes,
        ).raw

    def approve_translation(
        self, translation_id: int, *, actor: str | None = None, notes: str | None = None
    ) -> dict[str, Any]:
        return self._sdk.approve_translation(translation_id, actor=actor, notes=notes).raw

    def reject_translation(
        self, translation_id: int, *, actor: str | None = None, notes: str | None = None
    ) -> dict[str, Any]:
        return self._sdk.reject_translation(translation_id, actor=actor, notes=notes).raw

    def preview(
        self,
        identifier: int | str,
        *,
        sample_vars: dict[str, Any] | None = None,
        translation_id: int | None = None,
        channel: str | None = None,
    ) -> dict[str, Any]:
        return self._sdk.preview(
            identifier, sample_vars=sample_vars, translation_id=translation_id, channel=channel
        ).raw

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
        return self._sdk.fetch_runtime(
            identifier,
            variables=variables,
            target_language=target_language,
            channel=channel,
            fallback_content=fallback_content,
            fallback_subject=fallback_subject,
        ).raw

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
        return [
            g.raw
            for g in self._sdk.list_glossary(
                category=category, active_only=active_only, query=query
            )
        ]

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
        return self._sdk.create_glossary_term(
            source_term,
            allowed_tamil_stems,
            category=category,
            preferred_tamil=preferred_tamil,
            note=note,
            is_active=is_active,
        ).raw

    def update_glossary_term(self, term_id: int, **fields: Any) -> dict[str, Any]:
        return self._sdk.update_glossary_term(term_id, **fields).raw

    def delete_glossary_term(self, term_id: int) -> None:
        self._sdk.delete_glossary_term(term_id)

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
        return [
            m.raw
            for m in self._sdk.search_translation_memory(
                source_content,
                source_subject=source_subject,
                target_language=target_language,
                category=category,
                channel=channel,
                min_similarity=min_similarity,
                limit=limit,
            )
        ]


__all__ = ["TamilNotifyAPIError", "TamilNotifyClient", "TamilNotifyError"]
