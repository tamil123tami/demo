"""Template CRUD, English version history, stale detection, and translation review service."""

from __future__ import annotations

import hashlib
from dataclasses import asdict
from typing import Any, Literal

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import (
    Project,
    Template,
    TemplateVersion,
    Translation,
    TranslationReview,
)
from app.intelligence import (
    DEFAULT_TM_THRESHOLD,
    AnalyzedContext,
    ContextAnalyzer,
    GlossaryManager,
    NotificationContext,
    TranslationMemory,
    normalize_tone,
)
from app.placeholders import (
    ALL_PLACEHOLDER_SYNTAXES,
    PlaceholderEngine,
)
from app.translation.base import TranslationProvider
from app.translation.pipeline import TranslationPipeline
from app.validation import TranslationValidator, ValidationIssue, ValidationReport

Channel = Literal["sms", "push", "email"]
VALID_CHANNELS = ("sms", "push", "email")


class DuplicateTemplateError(ValueError):
    """Raised when creating a template with an existing `template_key`."""


class TemplateNotFoundError(LookupError):
    """Raised when a requested template does not exist."""


class TranslationNotFoundError(LookupError):
    """Raised when a requested translation does not exist."""


class ApprovalBlockedError(ValueError):
    """Raised when trying to approve a stale translation or one with validation errors."""


def _hash_content(content: str, subject: str = "") -> str:
    payload = content if not subject else f"{subject}\x00{content}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _serialize_issues(issues: list[ValidationIssue]) -> list[dict]:
    return [asdict(issue) for issue in issues]


class TemplateManager:
    """Service layer managing project-scoped versioned templates and validated translations."""

    def __init__(
        self,
        session: Session,
        placeholder_engine: PlaceholderEngine | None = None,
        validator: TranslationValidator | None = None,
        context_analyzer: ContextAnalyzer | None = None,
        project_id: int | None = None,
    ) -> None:
        self.session = session
        self.project_id = project_id
        self.placeholder_engine = placeholder_engine or PlaceholderEngine(
            supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES
        )
        self.validator = validator or TranslationValidator(
            placeholder_engine=self.placeholder_engine
        )
        self.context_analyzer = context_analyzer or ContextAnalyzer()
        resolved_pid = self._resolve_project_id()
        self.glossary_manager = GlossaryManager(session, project_id=resolved_pid)
        self.translation_memory = TranslationMemory(session, project_id=resolved_pid)
        self.pipeline = TranslationPipeline(
            placeholder_engine=self.placeholder_engine,
            context_analyzer=self.context_analyzer,
            validator=self.validator,
        )

    def _resolve_project_id(self) -> int | None:
        if self.project_id is not None:
            return self.project_id
        default_proj = self.session.scalar(
            select(Project).where(Project.project_key == "default")
        )
        return default_proj.id if default_proj is not None else None

    @staticmethod
    def _validate_channel(channel: str) -> str:
        if channel not in VALID_CHANNELS:
            raise ValueError(f"Unsupported channel {channel!r}; expected one of {VALID_CHANNELS}")
        return channel

    def create_template(
        self,
        template_key: str,
        name: str,
        content: str,
        category: str = "general",
        channel: Channel = "sms",
        brand_names: list[str] | tuple[str, ...] = (),
        sample_vars: dict[str, str] | None = None,
        source_language: str = "en",
        notification_type: str = "general",
        tone: str = "neutral",
        context_description: str = "",
        subject: str = "",
    ) -> Template:
        """Create a new template and record its immutable version 1."""
        self._validate_channel(channel)
        clean_tone = normalize_tone(tone)
        clean_category = (category or "general").strip().lower() or "general"
        clean_subject = (subject or "").strip()
        # Enforce supported placeholder syntax at creation time.
        if clean_subject:
            self.placeholder_engine.parse(clean_subject)
        self.placeholder_engine.parse(content)
        content_hash = _hash_content(content, clean_subject)

        pid = self._resolve_project_id()
        template = Template(
            project_id=pid,
            template_key=template_key,
            name=name,
            category=clean_category,
            notification_type=(notification_type or "general").strip() or "general",
            tone=clean_tone,
            context_description=(context_description or "").strip(),
            channel=channel,
            source_language=source_language,
            current_version=1,
            subject=clean_subject,
            content=content,
            content_hash=content_hash,
            brand_names=list(brand_names),
            sample_vars=dict(sample_vars or {}),
        )
        self.session.add(template)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicateTemplateError(
                f"Template with key {template_key!r} already exists."
            ) from exc

        version = TemplateVersion(
            template_id=template.id,
            version_number=1,
            subject=clean_subject,
            content=content,
            content_hash=content_hash,
        )
        self.session.add(version)
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(template)
        return template

    def get_template(self, identifier: int | str) -> Template:
        """Fetch a project-scoped template by numeric primary key or string `template_key`."""
        pid = self._resolve_project_id()
        stmt = (
            select(Template).where(Template.id == identifier)
            if isinstance(identifier, int)
            else select(Template).where(Template.template_key == identifier)
        )
        if pid is not None:
            stmt = stmt.where(Template.project_id == pid)
        template = self.session.scalar(stmt)
        if template is None:
            raise TemplateNotFoundError(f"Template {identifier!r} not found.")
        return template

    def get_versions(self, identifier: int | str) -> list[TemplateVersion]:
        """Return every saved English version of a template in ascending order."""
        template = self.get_template(identifier)
        stmt = (
            select(TemplateVersion)
            .where(TemplateVersion.template_id == template.id)
            .order_by(TemplateVersion.version_number.asc())
        )
        return list(self.session.scalars(stmt).all())

    def update_template(
        self,
        identifier: int | str,
        *,
        content: str | None = None,
        subject: str | None = None,
        name: str | None = None,
        category: str | None = None,
        channel: Channel | None = None,
        brand_names: list[str] | tuple[str, ...] | None = None,
        sample_vars: dict[str, str] | None = None,
        notification_type: str | None = None,
        tone: str | None = None,
        context_description: str | None = None,
    ) -> Template:
        """Update template metadata and/or English content.
        - If `content` changes, increments `current_version`, saves a new immutable
          `TemplateVersion`, and marks all older translations as `is_stale = True`.
        - If `brand_names` changes, reruns validation on all existing translations and
          returns them to `pending_review`.
        """
        template = self.get_template(identifier)
        brands_changed = False

        if name is not None:
            template.name = name
        if category is not None:
            template.category = category.strip().lower() or "general"
        if notification_type is not None:
            template.notification_type = notification_type.strip() or "general"
        if tone is not None:
            template.tone = normalize_tone(tone)
        if context_description is not None:
            template.context_description = context_description.strip()
        if channel is not None:
            template.channel = self._validate_channel(channel)
        if sample_vars is not None:
            template.sample_vars = dict(sample_vars)
        if brand_names is not None:
            new_brands = list(brand_names)
            if new_brands != list(template.brand_names):
                brands_changed = True
                template.brand_names = new_brands

        if content is not None or subject is not None:
            next_subject = template.subject if subject is None else subject.strip()
            next_content = template.content if content is None else content
            if next_subject:
                self.placeholder_engine.parse(next_subject)
            self.placeholder_engine.parse(next_content)
            new_hash = _hash_content(next_content, next_subject)
            if new_hash != template.content_hash:
                template.current_version += 1
                template.subject = next_subject
                template.content = next_content
                template.content_hash = new_hash
                self.session.add(
                    TemplateVersion(
                        template_id=template.id,
                        version_number=template.current_version,
                        subject=next_subject,
                        content=next_content,
                        content_hash=new_hash,
                    )
                )
                self.session.execute(
                    update(Translation)
                    .where(
                        Translation.template_id == template.id,
                        Translation.source_version < template.current_version,
                    )
                    .values(is_stale=True)
                )

        if brands_changed:
            existing_translations = list(
                self.session.scalars(
                    select(Translation).where(Translation.template_id == template.id)
                ).all()
            )
            for tr in existing_translations:
                self._revalidate_translation_row(
                    template,
                    tr,
                    notes="Brand names updated; returned to pending_review",
                    force_demote=True,
                )

        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(template)
        return template

    def _revalidate_translation_row(
        self,
        template: Template,
        tr: Translation,
        *,
        notes: str,
        actor: str | None = None,
        force_demote: bool = False,
        demote_on_glossary_or_regression: bool = False,
    ) -> bool:
        """Re-run deterministic validation on an existing translation row and log audit history."""
        ver_row = self._get_version_row(template.id, tr.source_version)
        analyzed = self._analyze_context_for_template(template, ver_row.content)
        context_payload = analyzed.to_provider_context()
        report = self.validator.validate(
            ver_row.content,
            tr.translated_content,
            brand_names=template.brand_names,
            channel=tr.channel,  # type: ignore[arg-type]
            sample_vars=template.sample_vars or None,
            glossary_rules=analyzed.glossary_rules,
            context=context_payload,
            source_subject=ver_row.subject,
            translated_subject=tr.translated_subject,
        )
        new_errors = _serialize_issues(report.errors)
        new_warnings = _serialize_issues(report.warnings)
        old_errors = list(tr.validation_errors or [])
        old_warnings = list(tr.validation_warnings or [])
        changed = (
            report.passed != tr.validation_passed
            or new_errors != old_errors
            or new_warnings != old_warnings
        )

        has_glossary_issue = any(
            w.code == "missing_glossary_term" for w in report.warnings
        )
        has_new_issue = any(e not in old_errors for e in new_errors) or any(
            w not in old_warnings for w in new_warnings
        )
        should_demote = force_demote or (
            demote_on_glossary_or_regression
            and tr.status == "approved"
            and (not report.passed or has_glossary_issue or has_new_issue)
        )

        if not changed and not should_demote:
            return False

        tr.validation_passed = report.passed
        tr.validation_errors = new_errors
        tr.validation_warnings = new_warnings
        tr.context_used = context_payload

        review_note = notes
        if should_demote:
            tr.status = "pending_review"
            if not force_demote:
                review_note = f"{notes}; demoted from approved to pending_review"

        self.session.add(
            TranslationReview(
                translation_id=tr.id,
                action="revalidate",
                actor=actor,
                notes=review_note,
            )
        )
        return True

    def revalidate_for_glossary_categories(
        self,
        categories: set[str] | list[str] | tuple[str, ...],
        *,
        reason: str = "Glossary updated",
        actor: str | None = None,
    ) -> int:
        """Revalidate affected translations after glossary create/update/delete.
        Demotes any `approved` translation that fails updated rules back to `pending_review`
        while preserving `TemplateVersion` history and logging `TranslationReview` entries.
        """
        norm_cats = {c.strip().lower() for c in categories if c and c.strip()}
        if not norm_cats:
            return 0

        pid = self._resolve_project_id()
        stmt = select(Template)
        if pid is not None:
            stmt = stmt.where(Template.project_id == pid)
        if "global" not in norm_cats:
            stmt = stmt.where(Template.category.in_(sorted(norm_cats)))
        templates = list(self.session.scalars(stmt.order_by(Template.id.asc())).all())

        updated_count = 0
        try:
            for tpl in templates:
                rows = list(
                    self.session.scalars(
                        select(Translation).where(
                            Translation.template_id == tpl.id,
                            Translation.status != "superseded",
                        )
                    ).all()
                )
                for tr in rows:
                    if self._revalidate_translation_row(
                        tpl,
                        tr,
                        notes=reason,
                        actor=actor,
                        demote_on_glossary_or_regression=True,
                    ):
                        updated_count += 1

            if updated_count > 0:
                self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return updated_count

    def delete_template(self, identifier: int | str) -> None:
        """Delete a template along with its versions, translations, and review history."""
        template = self.get_template(identifier)
        try:
            self.session.delete(template)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def list_templates(
        self,
        *,
        query: str | None = None,
        category: str | None = None,
        channel: Channel | None = None,
        stale_only: bool = False,
    ) -> list[Template]:
        """List and search project-scoped templates by query, category, channel, or stale status."""
        pid = self._resolve_project_id()
        stmt = select(Template)
        if pid is not None:
            stmt = stmt.where(Template.project_id == pid)
        if query:
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    Template.template_key.ilike(pattern),
                    Template.name.ilike(pattern),
                    Template.content.ilike(pattern),
                )
            )
        if category:
            stmt = stmt.where(Template.category == category)
        if channel:
            self._validate_channel(channel)
            stmt = stmt.where(Template.channel == channel)
        if stale_only:
            stale_ids = select(Translation.template_id).where(Translation.is_stale.is_(True))
            stmt = stmt.where(Template.id.in_(stale_ids))

        stmt = stmt.order_by(Template.id.asc())
        return list(self.session.scalars(stmt).all())

    def _get_version_row(self, template_id: int, version_number: int) -> TemplateVersion:
        ver = self.session.scalar(
            select(TemplateVersion).where(
                TemplateVersion.template_id == template_id,
                TemplateVersion.version_number == version_number,
            )
        )
        if ver is None:
            raise TemplateNotFoundError(
                f"Version {version_number} not found for template_id={template_id}."
            )
        return ver

    def _analyze_context_for_template(
        self,
        template: Template,
        source_content: str,
        request_context: NotificationContext | dict[str, Any] | None = None,
    ) -> AnalyzedContext:
        requested_category = template.category
        if isinstance(request_context, NotificationContext) and request_context.category:
            requested_category = request_context.category
        elif isinstance(request_context, dict) and request_context.get("category"):
            requested_category = str(request_context["category"])
        db_rules = self.glossary_manager.get_rules_for_category(requested_category)
        return self.context_analyzer.analyze(
            source_content,
            request_context,
            db_rules=db_rules,
            default_category=template.category,
            default_notification_type=template.notification_type,
            default_tone=template.tone,
            default_description=template.context_description,
        )

    def _persist_translation(
        self,
        *,
        template: Template,
        effective_version: int,
        effective_channel: str,
        target_language: str,
        translated_subject: str,
        translated_content: str,
        model_name: str,
        report: ValidationReport,
        context_payload: dict[str, Any],
        tm_hit: bool = False,
        tm_similarity: float | None = None,
        tm_source_translation_id: int | None = None,
    ) -> Translation:
        translation = Translation(
            template_id=template.id,
            source_version=effective_version,
            target_language=target_language,
            channel=effective_channel,
            translated_subject=translated_subject,
            translated_content=translated_content,
            model_name=model_name,
            status="pending_review",
            is_stale=effective_version < template.current_version,
            validation_passed=report.passed,
            validation_errors=_serialize_issues(report.errors),
            validation_warnings=_serialize_issues(report.warnings),
            context_used=context_payload,
            tm_hit=tm_hit,
            tm_similarity=tm_similarity,
            tm_source_translation_id=tm_source_translation_id,
        )
        self.session.add(translation)
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(translation)
        return translation

    def add_translation(
        self,
        identifier: int | str,
        translated_content: str,
        *,
        translated_subject: str = "",
        target_language: str = "ta",
        channel: Channel | None = None,
        model_name: str = "manual",
        source_version: int | None = None,
        sample_vars: dict[str, str] | None = None,
        context: NotificationContext | dict[str, Any] | None = None,
        tm_hit: bool = False,
        tm_similarity: float | None = None,
        tm_source_translation_id: int | None = None,
    ) -> Translation:
        """Validate and store a Tamil translation with `status='pending_review'`."""
        template = self.get_template(identifier)
        effective_channel = self._validate_channel(channel or template.channel)
        effective_version = source_version or template.current_version
        effective_sample_vars = sample_vars if sample_vars is not None else (template.sample_vars or None)
        ver_row = self._get_version_row(template.id, effective_version)
        analyzed = self._analyze_context_for_template(template, ver_row.content, context)
        context_payload = analyzed.to_provider_context()

        report = self.validator.validate(
            ver_row.content,
            translated_content,
            brand_names=template.brand_names,
            channel=effective_channel,  # type: ignore[arg-type]
            sample_vars=effective_sample_vars,
            glossary_rules=analyzed.glossary_rules,
            context=context_payload,
            source_subject=ver_row.subject,
            translated_subject=translated_subject,
        )

        return self._persist_translation(
            template=template,
            effective_version=effective_version,
            effective_channel=effective_channel,
            target_language=target_language,
            translated_subject=translated_subject,
            translated_content=translated_content,
            model_name=model_name,
            report=report,
            context_payload=context_payload,
            tm_hit=tm_hit,
            tm_similarity=tm_similarity,
            tm_source_translation_id=tm_source_translation_id,
        )

    def translate_and_save(
        self,
        identifier: int | str,
        provider: TranslationProvider,
        *,
        target_language: str = "ta",
        channel: Channel | None = None,
        strategy: str = "opaque",
        raise_on_placeholder_error: bool = False,
        context: NotificationContext | dict[str, Any] | None = None,
        use_tm: bool = True,
        tm_threshold: float = DEFAULT_TM_THRESHOLD,
        fallback_provider: TranslationProvider | None = None,
    ) -> Translation:
        """Translate current English template with TM reuse (when eligible) or the
        9-stage TranslationPipeline (with optional fallback), validate, and save as
        `pending_review`.
        """
        template = self.get_template(identifier)
        effective_channel = self._validate_channel(channel or template.channel)
        analyzed = self._analyze_context_for_template(template, template.content, context)
        context_payload = analyzed.to_provider_context()

        if use_tm:
            tm_match = self.translation_memory.find_best_match(
                template.content,
                source_subject=template.subject,
                target_language=target_language,
                category=analyzed.category,
                channel=effective_channel,
                brand_names=template.brand_names,
                threshold=tm_threshold,
            )
            if tm_match is not None:
                context_payload["tm_match"] = {
                    "match_type": tm_match.match_type,
                    "similarity": tm_match.similarity,
                    "source_translation_id": tm_match.source_translation_id,
                    "source_template_key": tm_match.source_template_key,
                }
                return self.add_translation(
                    template.id,
                    tm_match.translated_content,
                    translated_subject=tm_match.translated_subject,
                    target_language=target_language,
                    channel=effective_channel,  # type: ignore[arg-type]
                    model_name=f"translation_memory ({tm_match.original_model_name})",
                    source_version=template.current_version,
                    context=context,
                    tm_hit=True,
                    tm_similarity=tm_match.similarity,
                    tm_source_translation_id=tm_match.source_translation_id,
                )

        db_rules = self.glossary_manager.get_rules_for_category(analyzed.category)
        pipe_res = self.pipeline.run(
            template.content,
            provider,
            source_subject=template.subject,
            channel=effective_channel,  # type: ignore[arg-type]
            brand_names=template.brand_names,
            sample_vars=template.sample_vars or None,
            context=context,
            db_rules=db_rules,
            default_category=template.category,
            default_notification_type=template.notification_type,
            default_tone=template.tone,
            default_description=template.context_description,
            strategy=strategy,  # type: ignore[arg-type]
            tgt_lang="tam_Taml" if target_language == "ta" else target_language,
            strict_placeholders=raise_on_placeholder_error,
            fallback_provider=fallback_provider,
        )
        final_ctx = pipe_res.analyzed_context.to_provider_context()
        if pipe_res.used_fallback:
            final_ctx["used_fallback"] = True
            if pipe_res.primary_error:
                final_ctx["primary_error"] = pipe_res.primary_error

        return self._persist_translation(
            template=template,
            effective_version=template.current_version,
            effective_channel=effective_channel,
            target_language=target_language,
            translated_subject=pipe_res.translated_subject,
            translated_content=pipe_res.translated_text,
            model_name=pipe_res.model_name,
            report=pipe_res.validation_report,
            context_payload=final_ctx,
        )

    def get_translation(self, translation_id: int) -> Translation:
        """Fetch a project-scoped translation by ID."""
        pid = self._resolve_project_id()
        stmt = (
            select(Translation)
            .join(Template, Translation.template_id == Template.id)
            .where(Translation.id == translation_id)
        )
        if pid is not None:
            stmt = stmt.where(Template.project_id == pid)
        translation = self.session.scalar(stmt)
        if translation is None:
            raise TranslationNotFoundError(f"Translation {translation_id} not found.")
        return translation

    def revalidate_translation(
        self,
        translation_id: int,
        *,
        actor: str | None = None,
        notes: str = "Manual validation requested",
    ) -> tuple[Translation, ValidationReport]:
        """Re-run deterministic validation on a persisted translation row."""
        translation = self.get_translation(translation_id)
        template = self.get_template(translation.template_id)
        ver_row = self._get_version_row(template.id, translation.source_version)
        analyzed = self._analyze_context_for_template(template, ver_row.content)
        context_payload = analyzed.to_provider_context()
        report = self.validator.validate(
            ver_row.content,
            translation.translated_content,
            brand_names=template.brand_names,
            channel=translation.channel,  # type: ignore[arg-type]
            sample_vars=template.sample_vars or None,
            glossary_rules=analyzed.glossary_rules,
            context=context_payload,
            source_subject=ver_row.subject,
            translated_subject=translation.translated_subject,
        )
        translation.validation_passed = report.passed
        translation.validation_errors = _serialize_issues(report.errors)
        translation.validation_warnings = _serialize_issues(report.warnings)
        translation.context_used = context_payload
        if translation.status == "approved" and not report.passed:
            translation.status = "pending_review"
        self.session.add(
            TranslationReview(
                translation_id=translation.id,
                action="validate",
                actor=actor,
                notes=notes,
            )
        )
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(translation)
        return translation, report

    def list_translations(
        self,
        identifier: int | str,
        *,
        include_stale: bool = True,
    ) -> list[Translation]:
        """List translations for a template."""
        template = self.get_template(identifier)
        stmt = select(Translation).where(Translation.template_id == template.id)
        if not include_stale:
            stmt = stmt.where(Translation.is_stale.is_(False))
        stmt = stmt.order_by(Translation.id.desc())
        return list(self.session.scalars(stmt).all())

    def edit_translation(
        self,
        translation_id: int,
        new_translated_content: str,
        *,
        new_translated_subject: str | None = None,
        actor: str | None = None,
        notes: str | None = None,
        sample_vars: dict[str, str] | None = None,
    ) -> Translation:
        """Edit a translation's Tamil text/subject, rerun validation, and log the edit."""
        translation = self.get_translation(translation_id)
        template = self.get_template(translation.template_id)
        ver_row = self._get_version_row(template.id, translation.source_version)
        effective_sample_vars = sample_vars if sample_vars is not None else (template.sample_vars or None)

        previous_content = translation.translated_content
        effective_subject = (
            translation.translated_subject if new_translated_subject is None else new_translated_subject
        )
        # Preserve tone/notification_type/description from template while re-resolving live DB glossary rules.
        analyzed = self._analyze_context_for_template(template, ver_row.content)
        context_payload = analyzed.to_provider_context()
        report = self.validator.validate(
            ver_row.content,
            new_translated_content,
            brand_names=template.brand_names,
            channel=translation.channel,  # type: ignore[arg-type]
            sample_vars=effective_sample_vars,
            glossary_rules=analyzed.glossary_rules,
            context=context_payload,
            source_subject=ver_row.subject,
            translated_subject=effective_subject,
        )

        translation.translated_subject = effective_subject
        translation.translated_content = new_translated_content
        translation.validation_passed = report.passed
        translation.validation_errors = _serialize_issues(report.errors)
        translation.validation_warnings = _serialize_issues(report.warnings)
        translation.context_used = context_payload
        translation.status = "pending_review"

        self.session.add(
            TranslationReview(
                translation_id=translation.id,
                action="edit",
                previous_content=previous_content,
                new_content=new_translated_content,
                actor=actor,
                notes=notes,
            )
        )
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(translation)
        return translation

    def approve_translation(
        self,
        translation_id: int,
        *,
        actor: str | None = None,
        notes: str | None = None,
    ) -> Translation:
        """Approve a translation only if it is non-stale and has zero validation errors.
        Ensures at most one active `approved` translation per (template, version, language, channel)
        by marking any previously approved one as `superseded`.
        """
        translation = self.get_translation(translation_id)
        if translation.is_stale:
            raise ApprovalBlockedError(
                f"Cannot approve stale translation {translation.id} "
                f"(source_version={translation.source_version})."
            )
        if translation.validation_errors or not translation.validation_passed:
            codes = [e.get("code", "error") for e in translation.validation_errors]
            raise ApprovalBlockedError(
                f"Cannot approve translation {translation.id} while validation errors remain: {codes}"
            )

        prior_approved = list(
            self.session.scalars(
                select(Translation).where(
                    Translation.template_id == translation.template_id,
                    Translation.source_version == translation.source_version,
                    Translation.target_language == translation.target_language,
                    Translation.channel == translation.channel,
                    Translation.status == "approved",
                    Translation.id != translation.id,
                )
            ).all()
        )
        for prev in prior_approved:
            prev.status = "superseded"
            self.session.add(
                TranslationReview(
                    translation_id=prev.id,
                    action="supersede",
                    actor=actor,
                    notes=f"Superseded by approved translation {translation.id}",
                )
            )

        translation.status = "approved"
        translation.reviewed_by = actor
        translation.review_notes = notes

        self.session.add(
            TranslationReview(
                translation_id=translation.id,
                action="approve",
                actor=actor,
                notes=notes,
            )
        )
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(translation)
        return translation

    def reject_translation(
        self,
        translation_id: int,
        *,
        actor: str | None = None,
        notes: str | None = None,
    ) -> Translation:
        """Reject a translation and log the review decision."""
        translation = self.get_translation(translation_id)
        translation.status = "rejected"
        translation.reviewed_by = actor
        translation.review_notes = notes

        self.session.add(
            TranslationReview(
                translation_id=translation.id,
                action="reject",
                actor=actor,
                notes=notes,
            )
        )
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(translation)
        return translation

    def get_runtime_translation(
        self,
        identifier: int | str,
        *,
        target_language: str = "ta",
        channel: Channel | None = None,
    ) -> Translation | None:
        """Fetch an approved, non-stale, error-free translation for the latest English version.
        Returns `None` if no eligible runtime translation exists.
        """
        template = self.get_template(identifier)
        stmt = (
            select(Translation)
            .where(
                Translation.template_id == template.id,
                Translation.target_language == target_language,
                Translation.source_version == template.current_version,
                Translation.status == "approved",
                Translation.is_stale.is_(False),
                Translation.validation_passed.is_(True),
            )
            .order_by(Translation.id.desc())
        )
        if channel is not None:
            self._validate_channel(channel)
            stmt = stmt.where(Translation.channel == channel)
        return self.session.scalar(stmt)
