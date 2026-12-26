"""Deterministic translation validator for Tamil notification templates."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.intelligence.context import coerce_notification_context
from app.intelligence.glossary import (
    DEFAULT_GLOSSARY_RULES,
    GlossaryRule,
    check_glossary,
    extract_static_codes,
)
from app.placeholders import PlaceholderEngine

SMS_SINGLE_UNICODE_LIMIT = 70
SMS_CONCAT_UNICODE_LIMIT = 67

_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
_URL_RE = re.compile(r"https?://[^\s<>\"{}|\\^`]+")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:,\d+)*(?:\.\d+)?(?![A-Za-z0-9_])")
_TIME_RE = re.compile(r"\b(?P<hour>\d{1,2}):(?P<minute>\d{2})(?:\s*(?:AM|PM))?\b", flags=re.IGNORECASE)
_NUMERIC_DATE_RE = re.compile(r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b")

_MONTH_MAP: dict[str, tuple[str, ...]] = {
    "jan": ("ஜனவரி", "jan"),
    "january": ("ஜனவரி", "january"),
    "feb": ("பிப்ரவரி", "feb"),
    "february": ("பிப்ரவரி", "february"),
    "mar": ("மார்ச்", "mar"),
    "march": ("மார்ச்", "march"),
    "apr": ("ஏப்ரல்", "apr"),
    "april": ("ஏப்ரல்", "april"),
    "may": ("மே", "may"),
    "jun": ("ஜூன்", "jun"),
    "june": ("ஜூன்", "june"),
    "jul": ("ஜூலை", "jul"),
    "july": ("ஜூலை", "july"),
    "aug": ("ஆகஸ்ட்", "aug"),
    "august": ("ஆகஸ்ட்", "august"),
    "sep": ("செப்டம்பர்", "sep"),
    "sept": ("செப்டம்பர்", "sept"),
    "september": ("செப்டம்பர்", "september"),
    "oct": ("அக்டோபர்", "oct"),
    "october": ("அக்டோபர்", "october"),
    "nov": ("நவம்பர்", "nov"),
    "november": ("நவம்பர்", "november"),
    "dec": ("டிசம்பர்", "dec"),
    "december": ("டிசம்பர்", "december"),
}

_MONTH_NAMES_ALT = "|".join(sorted(_MONTH_MAP.keys(), key=len, reverse=True))
_TEXT_DATE_MD_RE = re.compile(
    rf"\b(?P<month>{_MONTH_NAMES_ALT})\.?\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<year>\d{{4}}))?\b",
    flags=re.IGNORECASE,
)
_TEXT_DATE_DM_RE = re.compile(
    rf"\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<month>{_MONTH_NAMES_ALT})\.?(?:,?\s+(?P<year>\d{{4}}))?\b",
    flags=re.IGNORECASE,
)

_CURRENCY_TAMIL_WORDS: dict[str, tuple[str, ...]] = {
    "₹": ("ரூபாய்", "ரூ.", "ரூ"),
    "$": ("டாலர்", "USD"),
    "€": ("யூரோ", "EUR"),
    "£": ("பவுண்ட்", "GBP"),
}


@dataclass(frozen=True)
class ValidationIssue:
    """Single validation error or warning."""

    code: str
    severity: Literal["error", "warning"]
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationReport:
    """Validation output separating hard errors from soft warnings.
    Every translation remains `pending_review` regardless of automated pass status.
    """

    passed: bool
    status: Literal["pending_review"]
    errors: list[ValidationIssue]
    warnings: list[ValidationIssue]
    metrics: dict[str, Any]


def calculate_unicode_sms_parts(text: str) -> int:
    """Calculate UCS-2 Unicode SMS part count: 70 chars for 1 part, 67 per part after."""
    length = len(text)
    if length == 0:
        return 0
    if length <= SMS_SINGLE_UNICODE_LIMIT:
        return 1
    return math.ceil(length / SMS_CONCAT_UNICODE_LIMIT)


def _strip_dynamic_spans(text: str) -> str:
    """Remove `{var_name}`, URLs, emails, and `hh:mm` time strings before scanning static numbers."""
    s = _PLACEHOLDER_RE.sub(" ", text)
    s = _URL_RE.sub(" ", s)
    s = _EMAIL_RE.sub(" ", s)
    s = _TIME_RE.sub(" ", s)
    return s


_TAMIL_INFORMAL_PRONOUN_RE = re.compile(
    r"(?:^|[\s.,:;!?\"'()\[\]/\-])(நீ|உன்|உன்னை|உன்னுடைய|உனக்கு)(?=$|[\s.,:;!?\"'()\[\]/\-])"
)


def _clean_url(url: str) -> str:
    return url.rstrip(".,;:!?)]")


class TranslationValidator:
    """Deterministic checks for Module 4 (does not mutate translated text)."""

    def __init__(
        self,
        placeholder_engine: PlaceholderEngine | None = None,
        glossary_rules: tuple[GlossaryRule, ...] | list[GlossaryRule] = DEFAULT_GLOSSARY_RULES,
    ) -> None:
        self.placeholder_engine = placeholder_engine or PlaceholderEngine()
        self.glossary_rules = tuple(glossary_rules)

    def validate(
        self,
        source_en: str,
        translated_ta: str,
        brand_names: tuple[str, ...] | list[str] = (),
        channel: Literal["sms", "push", "email"] = "sms",
        sample_vars: dict[str, Any] | None = None,
        glossary_rules: tuple[GlossaryRule, ...] | list[GlossaryRule] | None = None,
        context: dict[str, Any] | Any | None = None,
    ) -> ValidationReport:
        """Run all deterministic validation rules and return errors + warnings separately.
        SMS length is checked only when `channel == "sms"` (using rendered text when
        `sample_vars` is provided). `status` is always `'pending_review'`.
        """
        if channel not in ("sms", "push", "email"):
            raise ValueError(f"Unsupported channel: {channel!r}")

        errors: list[ValidationIssue] = []
        warnings: list[ValidationIssue] = []

        # 1. Empty / invalid Unicode / Tamil presence
        if not translated_ta or not translated_ta.strip():
            errors.append(
                ValidationIssue(
                    code="empty_output",
                    severity="error",
                    message="Translated output is empty.",
                )
            )
            return ValidationReport(
                passed=False,
                status="pending_review",
                errors=errors,
                warnings=warnings,
                metrics={"char_count": 0, "sms_parts": 0},
            )

        if "\ufffd" in translated_ta:
            errors.append(
                ValidationIssue(
                    code="unicode_replacement_char",
                    severity="error",
                    message="Translated output contains Unicode replacement character U+FFFD.",
                )
            )

        if re.search(r"[A-Za-z]", source_en) and not _TAMIL_CHAR_RE.search(translated_ta):
            errors.append(
                ValidationIssue(
                    code="missing_tamil_unicode",
                    severity="error",
                    message="Translated output contains no Tamil script characters.",
                )
            )

        # 2. Placeholder integrity
        masked = self.placeholder_engine.mask(source_en)
        ph_res = self.placeholder_engine.validate(masked, translated_ta)
        if not ph_res.valid:
            errors.append(
                ValidationIssue(
                    code="placeholder_integrity",
                    severity="error",
                    message="Placeholder integrity check failed.",
                    details={
                        "missing": ph_res.missing,
                        "duplicated": ph_res.duplicated,
                        "unexpected": ph_res.unexpected,
                        "unrestored_tags": ph_res.unrestored_tags,
                    },
                )
            )

        # 3. URLs
        src_no_ph = _PLACEHOLDER_RE.sub(" ", source_en)
        for raw_url in _URL_RE.findall(src_no_ph):
            url = _clean_url(raw_url)
            if url not in translated_ta:
                errors.append(
                    ValidationIssue(
                        code="missing_url",
                        severity="error",
                        message=f"URL '{url}' missing or altered in translation.",
                        details={"url": url},
                    )
                )

        # 4. Emails
        for email in _EMAIL_RE.findall(src_no_ph):
            if email not in translated_ta:
                errors.append(
                    ValidationIssue(
                        code="missing_email",
                        severity="error",
                        message=f"Email '{email}' missing or altered in translation.",
                        details={"email": email},
                    )
                )

        # 5. Dates (text dates like Dec 28 and numeric dates like 2026-12-25)
        for m in _TEXT_DATE_MD_RE.finditer(src_no_ph):
            self._check_text_date(
                m.group("month"), m.group("day"), m.group("year"), translated_ta, errors
            )
        for m in _TEXT_DATE_DM_RE.finditer(src_no_ph):
            self._check_text_date(
                m.group("month"), m.group("day"), m.group("year"), translated_ta, errors
            )
        for num_date in _NUMERIC_DATE_RE.findall(src_no_ph):
            if num_date not in translated_ta:
                errors.append(
                    ValidationIssue(
                        code="missing_numeric_date",
                        severity="error",
                        message=f"Numeric date '{num_date}' missing or altered in translation.",
                        details={"date": num_date},
                    )
                )

        # 5b. Time expressions (`8:00 PM` allows Tamil `8 மணிக்கு`; `10:30 AM` requires both `10` and `30`)
        for tm in _TIME_RE.finditer(src_no_ph):
            hour = str(int(tm.group("hour")))
            minute = tm.group("minute")
            has_hour = bool(re.search(rf"(?<!\d){re.escape(hour)}(?!\d)", translated_ta))
            has_min = True if minute == "00" else bool(re.search(rf"(?<!\d){re.escape(minute)}(?!\d)", translated_ta))
            if not (has_hour and has_min):
                errors.append(
                    ValidationIssue(
                        code="missing_or_corrupted_time",
                        severity="error",
                        message=f"Time '{tm.group(0)}' missing or altered in translation.",
                        details={"time": tm.group(0)},
                    )
                )

        # 6. Static numbers (outside placeholders, URLs, emails)
        src_static = _strip_dynamic_spans(source_en)
        tgt_static = _strip_dynamic_spans(translated_ta)
        for num in _NUMBER_RE.findall(src_static):
            if num not in tgt_static:
                errors.append(
                    ValidationIssue(
                        code="missing_or_altered_number",
                        severity="error",
                        message=f"Number '{num}' missing or altered in translation.",
                        details={"number": num},
                    )
                )

        # 7. Currency symbols
        for sym, alt_words in _CURRENCY_TAMIL_WORDS.items():
            if sym in src_no_ph and sym not in translated_ta:
                if any(w.lower() in translated_ta.lower() for w in alt_words):
                    warnings.append(
                        ValidationIssue(
                            code="currency_symbol_converted",
                            severity="warning",
                            message=f"Currency symbol '{sym}' was replaced with text ({'/'.join(alt_words)}).",
                            details={"symbol": sym},
                        )
                    )
                else:
                    errors.append(
                        ValidationIssue(
                            code="missing_currency",
                            severity="error",
                            message=f"Currency '{sym}' missing from translation.",
                            details={"symbol": sym},
                        )
                    )

        # 8. Brand names unchanged
        for brand in brand_names:
            if re.search(rf"\b{re.escape(brand)}\b", src_no_ph) and brand not in translated_ta:
                errors.append(
                    ValidationIssue(
                        code="brand_name_altered",
                        severity="error",
                        message=f"Brand name '{brand}' was altered or transliterated.",
                        details={"brand": brand},
                    )
                )

        # 8b. Static alphanumeric codes (e.g. TXN99812, ORD-5520) unchanged
        for code in extract_static_codes(source_en):
            if code not in translated_ta:
                errors.append(
                    ValidationIssue(
                        code="static_code_altered",
                        severity="error",
                        message=f"Static code '{code}' missing or transliterated in translation.",
                        details={"code": code},
                    )
                )

        # 9. Line breaks
        src_nl = source_en.count("\n")
        tgt_nl = translated_ta.count("\n")
        if src_nl != tgt_nl:
            warnings.append(
                ValidationIssue(
                    code="line_break_mismatch",
                    severity="warning",
                    message=f"Line break count mismatch (source={src_nl}, translation={tgt_nl}).",
                    details={"source_line_breaks": src_nl, "target_line_breaks": tgt_nl},
                )
            )

        # 10. Unicode SMS length (only when channel == "sms": 70 chars single, 67/part after)
        # When `sample_vars` is supplied, measure length on the rendered SMS text.
        raw_char_count = len(translated_ta)
        sms_text = translated_ta
        if channel == "sms" and sample_vars:
            sms_text = _PLACEHOLDER_RE.sub(
                lambda m: str(sample_vars[m.group(1)])
                if m.group(1) in sample_vars and sample_vars[m.group(1)] is not None
                else m.group(0),
                translated_ta,
            )
        char_count = len(sms_text)
        sms_parts = calculate_unicode_sms_parts(sms_text) if channel == "sms" else None
        if channel == "sms" and char_count > SMS_SINGLE_UNICODE_LIMIT:
            warnings.append(
                ValidationIssue(
                    code="sms_length_exceeded",
                    severity="warning",
                    message=(
                        f"Unicode SMS length {char_count} chars exceeds single-SMS limit "
                        f"({SMS_SINGLE_UNICODE_LIMIT}); splits into {sms_parts} parts "
                        f"({SMS_CONCAT_UNICODE_LIMIT} chars/part)."
                    ),
                    details={
                        "char_count": char_count,
                        "raw_char_count": raw_char_count,
                        "rendered_with_sample_vars": bool(sample_vars),
                        "sms_parts": sms_parts,
                    },
                )
            )

        # 11. Required glossary terms (flag only; never auto-replace)
        effective_glossary = (
            tuple(glossary_rules) if glossary_rules is not None else self.glossary_rules
        )
        for g_issue in check_glossary(src_no_ph, translated_ta, rules=effective_glossary):
            warnings.append(
                ValidationIssue(
                    code="missing_glossary_term",
                    severity="warning",
                    message=g_issue.message,
                    details={
                        "source_term": g_issue.source_term,
                        "expected_stems": list(g_issue.expected_stems),
                    },
                )
            )

        # 12. Formal tone check (warn if casual second-person Tamil pronouns appear)
        tone = "neutral"
        if context is not None:
            ctx_obj = coerce_notification_context(context)
            tone = ctx_obj.tone
            if tone == "formal":
                informal_match = _TAMIL_INFORMAL_PRONOUN_RE.search(translated_ta)
                if informal_match:
                    warnings.append(
                        ValidationIssue(
                            code="tone_mismatch",
                            severity="warning",
                            message=(
                                f"Template tone is 'formal', but informal pronoun "
                                f"'{informal_match.group(1)}' was detected (prefer நீங்கள்/உங்கள்)."
                            ),
                            details={"tone": tone, "found": informal_match.group(1)},
                        )
                    )

        return ValidationReport(
            passed=len(errors) == 0,
            status="pending_review",
            errors=errors,
            warnings=warnings,
            metrics={
                "channel": channel,
                "char_count": char_count,
                "raw_char_count": raw_char_count,
                "rendered_with_sample_vars": bool(channel == "sms" and sample_vars),
                "sms_parts": sms_parts,
                "source_line_breaks": src_nl,
                "target_line_breaks": tgt_nl,
                "placeholders_reordered": ph_res.reordered,
            },
        )

    @staticmethod
    def _check_text_date(
        month_raw: str,
        day: str,
        year: str | None,
        translated_ta: str,
        errors: list[ValidationIssue],
    ) -> None:
        expected_months = _MONTH_MAP[month_raw.lower()]
        day_norm = str(int(day))
        has_day = bool(re.search(rf"(?<!\d){re.escape(day_norm)}(?!\d)", translated_ta))
        has_month = any(m.lower() in translated_ta.lower() for m in expected_months)
        has_year = True if year is None else (year in translated_ta)
        if not (has_day and has_month and has_year):
            raw = f"{month_raw} {day}" + (f" {year}" if year else "")
            errors.append(
                ValidationIssue(
                    code="missing_or_corrupted_date",
                    severity="error",
                    message=f"Date '{raw}' missing or corrupted in translation.",
                    details={"date": raw, "has_day": has_day, "has_month": has_month},
                )
            )
