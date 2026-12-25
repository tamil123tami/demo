"""Module 2 — Template Parser, Placeholder Masking, Restoration, and Validation."""

from .parser import (
    MaskedTemplate,
    PlaceholderEngine,
    PlaceholderSpec,
    PlaceholderValidationError,
    PlaceholderValidationResult,
    TemplateSyntaxError,
)

__all__ = [
    "MaskedTemplate",
    "PlaceholderEngine",
    "PlaceholderSpec",
    "PlaceholderValidationError",
    "PlaceholderValidationResult",
    "TemplateSyntaxError",
]
