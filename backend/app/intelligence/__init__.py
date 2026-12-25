"""Small domain glossary & brand protection utilities (subset from Module 3)."""

from __future__ import annotations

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

__all__ = [
    "DEFAULT_BRAND_NAMES",
    "DEFAULT_GLOSSARY_RULES",
    "BrandProtectedTranslation",
    "GlossaryIssue",
    "GlossaryRule",
    "check_glossary",
    "extract_static_codes",
    "translate_with_brand_protection",
]
