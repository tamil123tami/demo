"""Module 2 — Placeholder extraction, non-colliding masking, restoration, and validation."""

from .parser import (
    ALL_PLACEHOLDER_SYNTAXES,
    DEFAULT_PLACEHOLDER_SYNTAXES,
    DEFAULT_TYPE_HINTS,
    MULTI_SYNTAX_PLACEHOLDER_RE,
    MaskedTemplate,
    MaskStrategy,
    PlaceholderEngine,
    PlaceholderSpec,
    PlaceholderSyntax,
    PlaceholderValidationError,
    PlaceholderValidationResult,
    TemplateSyntaxError,
    extract_variable_names,
    replace_placeholders,
    strip_placeholders,
)

__all__ = [
    "ALL_PLACEHOLDER_SYNTAXES",
    "DEFAULT_PLACEHOLDER_SYNTAXES",
    "DEFAULT_TYPE_HINTS",
    "MULTI_SYNTAX_PLACEHOLDER_RE",
    "MaskStrategy",
    "MaskedTemplate",
    "PlaceholderEngine",
    "PlaceholderSpec",
    "PlaceholderSyntax",
    "PlaceholderValidationError",
    "PlaceholderValidationResult",
    "TemplateSyntaxError",
    "extract_variable_names",
    "replace_placeholders",
    "strip_placeholders",
]
