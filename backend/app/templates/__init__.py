"""Module 5 — Template Management, Versioning, and Review Lifecycle."""

from __future__ import annotations

from .renderer import MissingVariableError, extract_variables, render_template
from .service import (
    ApprovalBlockedError,
    DuplicateTemplateError,
    TemplateManager,
    TemplateNotFoundError,
    TranslationNotFoundError,
)

__all__ = [
    "ApprovalBlockedError",
    "DuplicateTemplateError",
    "MissingVariableError",
    "TemplateManager",
    "TemplateNotFoundError",
    "TranslationNotFoundError",
    "extract_variables",
    "render_template",
]
