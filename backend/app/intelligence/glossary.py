"""Required terminology glossary checks and brand-name masking."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.placeholders import PlaceholderEngine, PlaceholderValidationResult
from app.translation.base import TranslationProvider


@dataclass(frozen=True)
class GlossaryRule:
    """Maps a required English source term to approved Tamil stems (suffix-tolerant)."""

    source_term: str
    allowed_tamil_stems: tuple[str, ...]
    note: str = ""


@dataclass(frozen=True)
class GlossaryIssue:
    """Represents a flagged missing glossary term (never auto-replaced)."""

    source_term: str
    expected_stems: tuple[str, ...]
    message: str


@dataclass
class BrandProtectedTranslation:
    """Result of translating with both `{var_name}` placeholders and brand names masked."""

    source_text: str
    translated_text: str
    brands_protected: list[str]
    placeholder_validation: PlaceholderValidationResult


DEFAULT_BRAND_NAMES: tuple[str, ...] = ("PayFlow",)

# Matches static alphanumeric codes such as `TXN99812`, `ORD-5520`, `REF_01`.
# Requires at least one uppercase ASCII letter AND at least one digit, only uppercase/digits/`-`/`_`.
STATIC_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9_{./:])(?=[A-Z0-9_-]*[A-Z])(?=[A-Z0-9_-]*\d)[A-Z0-9][A-Z0-9_-]{2,}(?![A-Za-z0-9_}])"
)
_ANY_PLACEHOLDER_SPAN = r"\$\{[^${}]*\}|\{\{[^{}]*\}\}|%\([^()]*\)s|\{[^{}]*\}"
_URL_EMAIL_PLACEHOLDER_RE = re.compile(
    rf"{_ANY_PLACEHOLDER_SPAN}|https?://[^\s<>\"{{}}|\\^`]+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{{2,}}"
)

# Small required glossary from Module 3 covering the 3 known 200M/1B vocabulary gaps.
# Tamil stems omit final mutable vowel endings where inflected suffixes attach
# (e.g. `கையிருப்ப` matches `கையிருப்பு`, `கையிருப்பை`, `கையிருப்பில்`).
DEFAULT_GLOSSARY_RULES: tuple[GlossaryRule, ...] = (
    GlossaryRule(
        source_term="refund",
        allowed_tamil_stems=(
            "பணம் திரும்ப",
            "திரும்பப் பெற",
            "திரும்பத் தொகை",
            "திருப்பித் தர",
            "திருப்பிச் செலுத்த",
            "ரீஃபண்ட",
        ),
        note="Use explicit refund terminology instead of omitting the word.",
    ),
    GlossaryRule(
        source_term="stock",
        allowed_tamil_stems=("கையிருப்ப", "ஸ்டாக்"),
        note="Use inventory `கையிருப்பு`, not share/portion `பங்கு`.",
    ),
    GlossaryRule(
        source_term="assignment",
        allowed_tamil_stems=("ஒப்படைப்ப", "பயிற்சி", "அசைன்மென்ட"),
        note="Use academic `ஒப்படைப்பு`/`பயிற்சி`/`அசைன்மென்ட்`, not generic `வேலை`.",
    ),
)

_TAMIL_WORD_START = r"(?:^|[\s.,:;!?\"'()\[\]/\-])"


def check_glossary(
    source_en: str,
    tamil_text: str,
    rules: tuple[GlossaryRule, ...] | list[GlossaryRule] = DEFAULT_GLOSSARY_RULES,
) -> list[GlossaryIssue]:
    """Flag required glossary terms present in `source_en` whose approved Tamil stems
    are absent in `tamil_text`. Allows any Tamil suffix attached to the stem.
    Does NOT modify `tamil_text`.
    """
    issues: list[GlossaryIssue] = []
    for rule in rules:
        src_pattern = re.compile(rf"\b{re.escape(rule.source_term)}\b", flags=re.IGNORECASE)
        if not src_pattern.search(source_en):
            continue

        matched = any(
            re.search(rf"{_TAMIL_WORD_START}{re.escape(stem)}", tamil_text)
            for stem in rule.allowed_tamil_stems
        )
        if not matched:
            issues.append(
                GlossaryIssue(
                    source_term=rule.source_term,
                    expected_stems=rule.allowed_tamil_stems,
                    message=(
                        f"Required glossary term '{rule.source_term}' missing approved Tamil stem "
                        f"({', '.join(rule.allowed_tamil_stems)}). {rule.note}".strip()
                    ),
                )
            )
    return issues


def extract_static_codes(text: str) -> list[str]:
    """Extract static alphanumeric codes (e.g. `TXN99812`, `ORD-5520`) outside
    `{placeholders}`, URLs, and emails. Ignores ordinary words and plain numbers.
    """
    scrubbed = _URL_EMAIL_PLACEHOLDER_RE.sub(" ", text)
    return STATIC_CODE_RE.findall(scrubbed)


def translate_with_brand_protection(
    text: str,
    provider: TranslationProvider,
    brand_names: tuple[str, ...] | list[str] = DEFAULT_BRAND_NAMES,
    engine: PlaceholderEngine | None = None,
    strategy: str = "opaque",
    protect_static_codes: bool = True,
    context: dict[str, Any] | None = None,
) -> BrandProtectedTranslation:
    """Mask `{var_name}` placeholders, brand names (like `PayFlow`), and static
    alphanumeric codes (like `TXN99812`) before translation, then restore all unchanged.
    """
    placeholder_engine = engine or PlaceholderEngine()
    protected_brands: list[str] = []
    token_map: dict[str, str] = {}

    static_codes = extract_static_codes(text) if protect_static_codes else []
    protected_literals = sorted(set(brand_names) | set(static_codes), key=len, reverse=True)

    temp_text = text
    if protected_literals:
        lit_alt = "|".join(re.escape(lit) for lit in protected_literals)
        scan_re = re.compile(
            rf"({_ANY_PLACEHOLDER_SPAN}|https?://[^\s<>\"{{}}|\\^`]+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{{2,}})|(?<![A-Za-z0-9_])({lit_alt})(?![A-Za-z0-9_])"
        )

        def _replace(m: re.Match[str]) -> str:
            if m.group(1) is not None:
                return m.group(1)
            literal = m.group(2)
            for tok, existing in token_map.items():
                if existing == literal:
                    return f"{{{tok}}}"
            tok = f"__lit_{len(token_map)}__"
            token_map[tok] = literal
            if literal in brand_names:
                protected_brands.append(literal)
            return f"{{{tok}}}"

        temp_text = scan_re.sub(_replace, text)

    val_res = placeholder_engine.translate_template(
        temp_text,
        provider,
        strategy=strategy,  # type: ignore[arg-type]
        strict=True,
        context=context,
    )

    final_text = val_res.restored_text
    for tok, literal in token_map.items():
        final_text = final_text.replace(f"{{{tok}}}", literal)

    return BrandProtectedTranslation(
        source_text=text,
        translated_text=final_text,
        brands_protected=protected_brands,
        placeholder_validation=val_res,
    )
