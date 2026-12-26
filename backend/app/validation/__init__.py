"""Module 4 — Deterministic Translation Validation Engine."""

from __future__ import annotations

from .validator import (
    EMAIL_BODY_LIMIT,
    EMAIL_SUBJECT_LIMIT,
    PUSH_BODY_LIMIT,
    PUSH_TITLE_LIMIT,
    SMS_CONCAT_UNICODE_LIMIT,
    SMS_SINGLE_UNICODE_LIMIT,
    TranslationValidator,
    ValidationIssue,
    ValidationReport,
    calculate_unicode_sms_parts,
)

__all__ = [
    "EMAIL_BODY_LIMIT",
    "EMAIL_SUBJECT_LIMIT",
    "PUSH_BODY_LIMIT",
    "PUSH_TITLE_LIMIT",
    "SMS_CONCAT_UNICODE_LIMIT",
    "SMS_SINGLE_UNICODE_LIMIT",
    "TranslationValidator",
    "ValidationIssue",
    "ValidationReport",
    "calculate_unicode_sms_parts",
]
