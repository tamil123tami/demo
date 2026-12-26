"""Module 3 — Context analyzer, domain glossary rules, and brand/static-code protection."""

from __future__ import annotations

from .context import (
    AMBIGUOUS_TERMS,
    TONE_GUIDANCE,
    VALID_TONES,
    AnalyzedContext,
    ContextAnalyzer,
    NotificationContext,
    ToneType,
    coerce_notification_context,
    merge_glossary_rules,
    normalize_tone,
)
from .glossary import (
    DEFAULT_BRAND_NAMES,
    DEFAULT_GLOSSARY_RULES,
    BrandProtectedTranslation,
    GlossaryIssue,
    GlossaryRule,
    check_glossary,
    extract_static_codes,
    translate_with_brand_protection,
)
from .glossary_service import (
    DuplicateGlossaryTermError,
    GlossaryManager,
    GlossaryTermNotFoundError,
)
from .translation_memory import (
    DEFAULT_TM_THRESHOLD,
    TranslationMemory,
    TranslationMemoryMatch,
)

__all__ = [
    "AMBIGUOUS_TERMS",
    "DEFAULT_BRAND_NAMES",
    "DEFAULT_GLOSSARY_RULES",
    "DEFAULT_TM_THRESHOLD",
    "TONE_GUIDANCE",
    "VALID_TONES",
    "AnalyzedContext",
    "BrandProtectedTranslation",
    "ContextAnalyzer",
    "DuplicateGlossaryTermError",
    "GlossaryIssue",
    "GlossaryManager",
    "GlossaryRule",
    "GlossaryTermNotFoundError",
    "NotificationContext",
    "ToneType",
    "TranslationMemory",
    "TranslationMemoryMatch",
    "check_glossary",
    "coerce_notification_context",
    "extract_static_codes",
    "merge_glossary_rules",
    "normalize_tone",
    "translate_with_brand_protection",
]
