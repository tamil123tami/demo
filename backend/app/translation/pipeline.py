"""Explicit 9-stage English-to-Tamil notification translation pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Sequence

from app.intelligence.context import AnalyzedContext, ContextAnalyzer, NotificationContext
from app.intelligence.glossary import (
    GlossaryRule,
    extract_static_codes,
    mask_protected_literals,
    restore_protected_literals,
)
from app.placeholders import (
    ALL_PLACEHOLDER_SYNTAXES,
    MaskStrategy,
    PlaceholderEngine,
    PlaceholderValidationError,
    PlaceholderValidationResult,
)
from app.translation.base import TranslationProvider, TranslationResult
from app.translation.postprocess_fix import normalize_tamil_postprocess
from app.validation import TranslationValidator, ValidationReport

VALID_CHANNELS = ("sms", "push", "email")


class TranslationPipelineError(RuntimeError):
    """Raised when primary (and optional fallback) translation provider execution fails."""


@dataclass
class PipelineResult:
    """Structured output capturing all 9 pipeline stages cleanly."""

    source_text: str
    source_subject: str
    translated_text: str
    translated_subject: str
    model_name: str
    used_fallback: bool
    primary_error: str | None
    analyzed_context: AnalyzedContext
    protected_brands: list[str]
    protected_static_codes: list[str]
    placeholder_validation: PlaceholderValidationResult
    subject_placeholder_validation: PlaceholderValidationResult | None
    validation_report: ValidationReport
    status: Literal["pending_review"] = "pending_review"
    stages_executed: tuple[str, ...] = field(
        default_factory=lambda: (
            "input_validation",
            "context_analysis",
            "protected_entity_extraction",
            "placeholder_masking",
            "translation",
            "restoration",
            "post_processing",
            "deterministic_validation",
            "review_status",
        )
    )


class TranslationPipeline:
    """Orchestrates:
    Input validation -> Context analysis -> Protected entity extraction -> Placeholder masking
    -> Translation -> Restoration -> Post-processing -> Deterministic validation -> Review status.
    """

    def __init__(
        self,
        placeholder_engine: PlaceholderEngine | None = None,
        context_analyzer: ContextAnalyzer | None = None,
        validator: TranslationValidator | None = None,
    ) -> None:
        self.placeholder_engine = placeholder_engine or PlaceholderEngine(
            supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES
        )
        self.context_analyzer = context_analyzer or ContextAnalyzer()
        self.validator = validator or TranslationValidator(
            placeholder_engine=self.placeholder_engine
        )

    def _translate_segment(
        self,
        text: str,
        provider: TranslationProvider,
        *,
        brand_names: Sequence[str],
        strategy: MaskStrategy,
        context_payload: dict[str, Any],
        src_lang: str,
        tgt_lang: str,
        strict_placeholders: bool,
        fallback_provider: TranslationProvider | None = None,
    ) -> tuple[str, PlaceholderValidationResult, str, bool, str | None, list[str]]:
        # Stage 3 & 4: Protected entity extraction & placeholder masking
        temp_text, token_map, brands_found = mask_protected_literals(
            text,
            brand_names=list(brand_names),
            protect_static_codes=True,
        )
        masked = self.placeholder_engine.mask(temp_text, strategy=strategy)

        # Stage 5: Translation with optional fallback
        used_fallback = False
        primary_error: str | None = None
        provider_result: TranslationResult
        try:
            provider_result = provider.translate(
                masked.masked_text,
                context=context_payload,
                src_lang=src_lang,
                tgt_lang=tgt_lang,
            )
            active_model = provider_result.model_name or getattr(
                provider, "model_name", provider.__class__.__name__
            )
        except Exception as primary_exc:
            if fallback_provider is None:
                raise TranslationPipelineError(
                    f"Translation failed for provider {getattr(provider, 'model_name', provider.__class__.__name__)}: {primary_exc}"
                ) from primary_exc
            primary_error = str(primary_exc)
            used_fallback = True
            try:
                provider_result = fallback_provider.translate(
                    masked.masked_text,
                    context=context_payload,
                    src_lang=src_lang,
                    tgt_lang=tgt_lang,
                )
                active_model = provider_result.model_name or getattr(
                    fallback_provider, "model_name", fallback_provider.__class__.__name__
                )
            except Exception as fallback_exc:
                raise TranslationPipelineError(
                    f"Primary ({primary_error}) and fallback ({fallback_exc}) translation providers failed."
                ) from fallback_exc

        # Stage 6: Restoration
        ph_res = self.placeholder_engine.restore_and_validate(
            masked, provider_result.translated_text, strict=False
        )
        restored = restore_protected_literals(ph_res.restored_text, token_map)
        ph_res.restored_text = restored
        if strict_placeholders and not ph_res.valid:
            raise PlaceholderValidationError(ph_res)

        # Stage 7: Post-processing (idempotent colon/split-number normalization)
        postprocessed = (
            normalize_tamil_postprocess(text, restored)
            if tgt_lang == "tam_Taml"
            else restored
        )
        return postprocessed, ph_res, active_model, used_fallback, primary_error, brands_found

    def run(
        self,
        source_text: str,
        provider: TranslationProvider,
        *,
        source_subject: str = "",
        channel: Literal["sms", "push", "email"] = "sms",
        brand_names: Sequence[str] = (),
        sample_vars: dict[str, Any] | None = None,
        context: NotificationContext | dict[str, Any] | None = None,
        db_rules: Sequence[GlossaryRule] | None = None,
        default_category: str = "general",
        default_notification_type: str = "general",
        default_tone: str = "neutral",
        default_description: str = "",
        strategy: MaskStrategy = "opaque",
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
        strict_placeholders: bool = False,
        fallback_provider: TranslationProvider | None = None,
    ) -> PipelineResult:
        """Execute all 9 translation & validation stages cleanly."""
        # Stage 1: Input validation
        if not source_text or not source_text.strip():
            raise ValueError("source_text must not be empty.")
        if channel not in VALID_CHANNELS:
            raise ValueError(f"Unsupported channel {channel!r}; expected one of {VALID_CHANNELS}")
        self.placeholder_engine.parse(source_text)
        clean_subject = (source_subject or "").strip()
        if clean_subject:
            self.placeholder_engine.parse(clean_subject)

        # Stage 2: Context analysis
        analyzed = self.context_analyzer.analyze(
            source_text,
            context,
            db_rules=db_rules,
            default_category=default_category,
            default_notification_type=default_notification_type,
            default_tone=default_tone,
            default_description=default_description,
        )
        context_payload = analyzed.to_provider_context()
        static_codes = extract_static_codes(source_text)

        # Stages 3-7 for body
        (
            translated_text,
            body_ph_res,
            model_name,
            used_fallback,
            primary_error,
            brands_found,
        ) = self._translate_segment(
            source_text,
            provider,
            brand_names=brand_names,
            strategy=strategy,
            context_payload=context_payload,
            src_lang=src_lang,
            tgt_lang=tgt_lang,
            strict_placeholders=strict_placeholders,
            fallback_provider=fallback_provider,
        )

        # Stages 3-7 for optional subject/title
        translated_subject = ""
        subj_ph_res: PlaceholderValidationResult | None = None
        if clean_subject:
            (
                translated_subject,
                subj_ph_res,
                _subj_model,
                subj_fb,
                subj_err,
                subj_brands,
            ) = self._translate_segment(
                clean_subject,
                provider,
                brand_names=brand_names,
                strategy=strategy,
                context_payload=context_payload,
                src_lang=src_lang,
                tgt_lang=tgt_lang,
                strict_placeholders=strict_placeholders,
                fallback_provider=fallback_provider,
            )
            used_fallback = used_fallback or subj_fb
            primary_error = primary_error or subj_err
            for b in subj_brands:
                if b not in brands_found:
                    brands_found.append(b)
            for code in extract_static_codes(clean_subject):
                if code not in static_codes:
                    static_codes.append(code)

        # Stage 8: Deterministic validation
        report = self.validator.validate(
            source_text,
            translated_text,
            brand_names=list(brand_names),
            channel=channel,
            sample_vars=sample_vars,
            glossary_rules=analyzed.glossary_rules,
            context=context_payload,
            source_subject=clean_subject,
            translated_subject=translated_subject,
        )

        # Stage 9: Review status (always pending_review; linguistic quality unverified)
        return PipelineResult(
            source_text=source_text,
            source_subject=clean_subject,
            translated_text=translated_text,
            translated_subject=translated_subject,
            model_name=model_name,
            used_fallback=used_fallback,
            primary_error=primary_error,
            analyzed_context=analyzed,
            protected_brands=brands_found,
            protected_static_codes=static_codes,
            placeholder_validation=body_ph_res,
            subject_placeholder_validation=subj_ph_res,
            validation_report=report,
            status="pending_review",
        )
