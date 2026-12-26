"""Deterministic translation validator for Tamil notification templates."""

from __future__ import annotations

from collections import Counter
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
from app.placeholders import (
    ALL_PLACEHOLDER_SYNTAXES,
    MULTI_SYNTAX_PLACEHOLDER_RE,
    PlaceholderEngine,
    replace_placeholders,
    strip_placeholders,
)
from app.placeholders.parser import EMAIL_PATTERN, URL_PATTERN

SMS_SINGLE_UNICODE_LIMIT = 70
SMS_CONCAT_UNICODE_LIMIT = 67
PUSH_TITLE_LIMIT = 50
PUSH_BODY_LIMIT = 150
EMAIL_SUBJECT_LIMIT = 78
EMAIL_BODY_LIMIT = 2000

_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
_PLACEHOLDER_RE = MULTI_SYNTAX_PLACEHOLDER_RE
_URL_RE = re.compile(URL_PATTERN)
_EMAIL_RE = re.compile(EMAIL_PATTERN)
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
    """Remove placeholders, URLs, emails, static codes, and `hh:mm` time strings before scanning numbers."""
    s = strip_placeholders(text, " ")
    s = _URL_RE.sub(" ", s)
    s = _EMAIL_RE.sub(" ", s)
    s = _TIME_RE.sub(" ", s)
    for code in sorted(set(extract_static_codes(s)), key=len, reverse=True):
        s = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(code)}(?![A-Za-z0-9_])", " ", s)
    return s


def _strip_static_number_pair(source_en: str, translated_ta: str) -> tuple[str, str]:
    """Normalize source ordinal date suffixes and on-the-hour Tamil time renderings before
    counting static numbers so e.g. `8:00 PM` -> `8 மணிக்கு` or `Dec 1st` -> `டிசம்பர் 1`
    do not produce false positives, while all other numeric duplicates/mutations are caught.
    """
    src_norm = _TEXT_DATE_MD_RE.sub(
        lambda m: f"{m.group('month')} {int(m.group('day'))}"
        + (f" {m.group('year')}" if m.group("year") else ""),
        source_en,
    )
    src_norm = _TEXT_DATE_DM_RE.sub(
        lambda m: f"{int(m.group('day'))} {m.group('month')}"
        + (f" {m.group('year')}" if m.group("year") else ""),
        src_norm,
    )
    on_hour_matches = [
        str(int(m.group("hour")))
        for m in _TIME_RE.finditer(_URL_RE.sub(" ", _EMAIL_RE.sub(" ", src_norm)))
        if m.group("minute") == "00"
    ]
    src_static = _strip_dynamic_spans(src_norm)
    tgt_static = _strip_dynamic_spans(translated_ta)
    for hour_str in on_hour_matches:
        tgt_static = re.sub(
            rf"(?<!\d){re.escape(hour_str)}\s*மணி(?:க்கு|யளவில்|க்குள்)?",
            " ",
            tgt_static,
            count=1,
        )
    return src_static, tgt_static


def _check_number_parity(
    source_en: str,
    translated_ta: str,
    errors: list[ValidationIssue],
    *,
    code_prefix: str = "",
) -> None:
    """Compare exact number multiplicity between source and target."""
    src_static, tgt_static = _strip_static_number_pair(source_en, translated_ta)
    src_counts = Counter(_NUMBER_RE.findall(src_static))
    tgt_counts = Counter(_NUMBER_RE.findall(tgt_static))

    for num, expected_cnt in src_counts.items():
        actual_cnt = tgt_counts.get(num, 0)
        if actual_cnt < expected_cnt:
            errors.append(
                ValidationIssue(
                    code=f"{code_prefix}missing_or_altered_number",
                    severity="error",
                    message=(
                        f"Number '{num}' missing or altered in translation "
                        f"(expected {expected_cnt}, found {actual_cnt})."
                    ),
                    details={
                        "number": num,
                        "expected_count": expected_cnt,
                        "actual_count": actual_cnt,
                    },
                )
            )

    for num, actual_cnt in tgt_counts.items():
        expected_cnt = src_counts.get(num, 0)
        if actual_cnt > expected_cnt:
            errors.append(
                ValidationIssue(
                    code=f"{code_prefix}duplicated_or_extra_number",
                    severity="error",
                    message=(
                        f"Unexpected or duplicated number '{num}' in translation "
                        f"(expected {expected_cnt}, found {actual_cnt})."
                    ),
                    details={
                        "number": num,
                        "expected_count": expected_cnt,
                        "actual_count": actual_cnt,
                    },
                )
            )


def _strip_entity_noise(text: str) -> str:
    s = strip_placeholders(text, " ")
    s = _URL_RE.sub(" ", s)
    s = _EMAIL_RE.sub(" ", s)
    return s


def _check_protected_entities(
    source_en: str,
    translated_ta: str,
    brand_names: tuple[str, ...] | list[str],
    errors: list[ValidationIssue],
    *,
    is_subject: bool = False,
) -> None:
    """Verify exact occurrence parity for brand names and static alphanumeric codes."""
    src_clean = _strip_entity_noise(source_en)
    tgt_clean = _strip_entity_noise(translated_ta)
    prefix = "subject_" if is_subject else ""
    label = " in subject/title" if is_subject else ""

    for brand in brand_names:
        if not brand:
            continue
        pat = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(brand)}(?![A-Za-z0-9_])")
        src_cnt = len(pat.findall(src_clean))
        tgt_cnt = len(pat.findall(tgt_clean))
        if tgt_cnt < src_cnt:
            errors.append(
                ValidationIssue(
                    code=f"{prefix}brand_name_altered",
                    severity="error",
                    message=(
                        f"Brand name '{brand}' missing or altered{label} "
                        f"(expected {src_cnt}, found {tgt_cnt})."
                    ),
                    details={"brand": brand, "expected_count": src_cnt, "actual_count": tgt_cnt},
                )
            )
        elif tgt_cnt > src_cnt:
            errors.append(
                ValidationIssue(
                    code=f"{prefix}duplicated_or_extra_brand",
                    severity="error",
                    message=(
                        f"Brand name '{brand}' duplicated or unexpected{label} "
                        f"(expected {src_cnt}, found {tgt_cnt})."
                    ),
                    details={"brand": brand, "expected_count": src_cnt, "actual_count": tgt_cnt},
                )
            )

    src_codes = Counter(extract_static_codes(source_en))
    tgt_codes = Counter(extract_static_codes(translated_ta))
    for code, expected_cnt in src_codes.items():
        actual_cnt = tgt_codes.get(code, 0)
        if actual_cnt < expected_cnt:
            errors.append(
                ValidationIssue(
                    code=f"{prefix}static_code_altered",
                    severity="error",
                    message=(
                        f"Static code '{code}' missing or transliterated{label} "
                        f"(expected {expected_cnt}, found {actual_cnt})."
                    ),
                    details={"code": code, "expected_count": expected_cnt, "actual_count": actual_cnt},
                )
            )
    for code, actual_cnt in tgt_codes.items():
        expected_cnt = src_codes.get(code, 0)
        if actual_cnt > expected_cnt:
            errors.append(
                ValidationIssue(
                    code=f"{prefix}duplicated_or_extra_static_code",
                    severity="error",
                    message=(
                        f"Static code '{code}' duplicated or unexpected{label} "
                        f"(expected {expected_cnt}, found {actual_cnt})."
                    ),
                    details={"code": code, "expected_count": expected_cnt, "actual_count": actual_cnt},
                )
            )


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
        self.placeholder_engine = placeholder_engine or PlaceholderEngine(
            supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES
        )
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
        source_subject: str = "",
        translated_subject: str = "",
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

        # 6. Static numbers (multiplicity + Indian comma/decimal parity)
        _check_number_parity(source_en, translated_ta, errors)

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

        # 8. Brand names and static alphanumeric codes (exact count & token boundary parity)
        _check_protected_entities(
            source_en, translated_ta, brand_names, errors, is_subject=False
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

        # 10. Channel-specific length checks (rendered with `sample_vars` when supplied)
        def _render_for_len(text_val: str) -> str:
            if not sample_vars:
                return text_val
            return replace_placeholders(
                text_val,
                lambda name, raw: str(sample_vars[name])
                if name in sample_vars and sample_vars[name] is not None
                else raw,
            )

        raw_char_count = len(translated_ta)
        rendered_body = _render_for_len(translated_ta)
        char_count = len(rendered_body)
        rendered_subject = _render_for_len(translated_subject) if translated_subject else ""
        subject_char_count = len(rendered_subject)
        sms_parts = calculate_unicode_sms_parts(rendered_body) if channel == "sms" else None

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
        elif channel == "push":
            if rendered_subject and subject_char_count > PUSH_TITLE_LIMIT:
                warnings.append(
                    ValidationIssue(
                        code="push_title_length_exceeded",
                        severity="warning",
                        message=(
                            f"Push title length {subject_char_count} chars exceeds recommended "
                            f"limit ({PUSH_TITLE_LIMIT} chars)."
                        ),
                        details={
                            "subject_char_count": subject_char_count,
                            "limit": PUSH_TITLE_LIMIT,
                            "rendered_with_sample_vars": bool(sample_vars),
                        },
                    )
                )
            if char_count > PUSH_BODY_LIMIT:
                warnings.append(
                    ValidationIssue(
                        code="push_body_length_exceeded",
                        severity="warning",
                        message=(
                            f"Push body length {char_count} chars exceeds recommended "
                            f"limit ({PUSH_BODY_LIMIT} chars)."
                        ),
                        details={
                            "char_count": char_count,
                            "raw_char_count": raw_char_count,
                            "limit": PUSH_BODY_LIMIT,
                            "rendered_with_sample_vars": bool(sample_vars),
                        },
                    )
                )
        elif channel == "email":
            if rendered_subject and subject_char_count > EMAIL_SUBJECT_LIMIT:
                warnings.append(
                    ValidationIssue(
                        code="email_subject_length_exceeded",
                        severity="warning",
                        message=(
                            f"Email subject length {subject_char_count} chars exceeds recommended "
                            f"limit ({EMAIL_SUBJECT_LIMIT} chars)."
                        ),
                        details={
                            "subject_char_count": subject_char_count,
                            "limit": EMAIL_SUBJECT_LIMIT,
                            "rendered_with_sample_vars": bool(sample_vars),
                        },
                    )
                )
            if char_count > EMAIL_BODY_LIMIT:
                warnings.append(
                    ValidationIssue(
                        code="email_body_length_exceeded",
                        severity="warning",
                        message=(
                            f"Email body length {char_count} chars exceeds recommended "
                            f"limit ({EMAIL_BODY_LIMIT} chars)."
                        ),
                        details={
                            "char_count": char_count,
                            "raw_char_count": raw_char_count,
                            "limit": EMAIL_BODY_LIMIT,
                            "rendered_with_sample_vars": bool(sample_vars),
                        },
                    )
                )

        # 10b. Optional subject/title integrity validation (when source_subject is supplied)
        if source_subject and source_subject.strip():
            subj_no_ph = strip_placeholders(source_subject, " ")
            if not translated_subject or not translated_subject.strip():
                errors.append(
                    ValidationIssue(
                        code="empty_subject",
                        severity="error",
                        message="Translated subject/title is empty while source subject is set.",
                    )
                )
            else:
                if re.search(r"[A-Za-z]", subj_no_ph) and not _TAMIL_CHAR_RE.search(translated_subject):
                    errors.append(
                        ValidationIssue(
                            code="missing_tamil_unicode_subject",
                            severity="error",
                            message="Translated subject/title contains no Tamil script characters.",
                        )
                    )
                subj_masked = self.placeholder_engine.mask(source_subject)
                subj_ph = self.placeholder_engine.validate(subj_masked, translated_subject)
                if not subj_ph.valid:
                    errors.append(
                        ValidationIssue(
                            code="subject_placeholder_integrity",
                            severity="error",
                            message="Subject/title placeholder integrity check failed.",
                            details={
                                "missing": subj_ph.missing,
                                "duplicated": subj_ph.duplicated,
                                "unexpected": subj_ph.unexpected,
                                "unrestored_tags": subj_ph.unrestored_tags,
                            },
                        )
                    )
                _check_protected_entities(
                    source_subject,
                    translated_subject,
                    brand_names,
                    errors,
                    is_subject=True,
                )
                _check_number_parity(
                    source_subject,
                    translated_subject,
                    errors,
                    code_prefix="subject_",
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

        # 12. Tone & context ambiguity review triggers (kept separate from deterministic pass)
        tone = "neutral"
        ambiguous_count = 0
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
            if isinstance(context, dict):
                unresolved = [
                    item
                    for item in context.get("ambiguous_terms", [])
                    if isinstance(item, dict) and item.get("needs_disambiguation")
                ]
                if unresolved:
                    ambiguous_count = len(unresolved)
                    warnings.append(
                        ValidationIssue(
                            code="ambiguous_context",
                            severity="warning",
                            message=(
                                "Source contains ambiguous terms under 'general' context ("
                                + ", ".join(str(u.get("term", "")) for u in unresolved)
                                + "); human review recommended."
                            ),
                            details={"terms": unresolved},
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
                "subject_char_count": subject_char_count,
                "rendered_with_sample_vars": bool(sample_vars),
                "sms_parts": sms_parts,
                "source_line_breaks": src_nl,
                "target_line_breaks": tgt_nl,
                "placeholders_reordered": ph_res.reordered,
                "ambiguous_terms_flagged": ambiguous_count,
                "linguistic_quality_verified": False,
                "requires_human_review": True,
                "questionable_for_review": bool(errors or warnings),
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
