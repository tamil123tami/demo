"""General post-processing normalizers for IndicTrans2 Tamil outputs.

Addresses two systematic IndicProcessor / UnicodeIndicTransliterator issues:
1. Devanagari visarga (`ः`, U+0903) -> Tamil aytham (`ஃ`, U+0B83) when used as a colon `:`.
   Only converts trailing punctuation `ஃ` when the English source has non-numeric
   colons to account for it.
2. Split comma-formatted numbers (e.g. `₹2, 500.00` instead of `₹2,500.00`) caused by
   IndicProcessor's `_URL_PATTERN` matching `500.00` before `_NUMERAL_PATTERN`.
"""

from __future__ import annotations

import re

# Matches word-final Tamil aytham `ஃ` acting as a punctuation colon (preceded by a
# non-whitespace character and followed by whitespace or end-of-string), while
# preserving word-medial `ஃ` (e.g. `எஃகு`, `அஃது`) and word-initial loan `ஃ` (e.g. `ஃபோன்`).
_PUNCTUATION_AYTHAM_RE = re.compile(r"(?<=\S)ஃ(?=\s|$)")

# Matches punctuation colons in English source (excluding colons inside times/ratios like 10:30
# and URL schemes like https://).
_SOURCE_PUNCT_COLON_RE = re.compile(r"(?<!\d):(?!/)|\:(?!\d|/)")

# Matches formatted numbers in the English source that contain comma grouping
# (e.g., `2,500.00`, `1,00,000.50`, `1,499`).
_SOURCE_COMMA_NUMBER_RE = re.compile(r"\b\d+(?:,\d+)+(?:\.\d+)?\b")


def count_source_punctuation_colons(source_en: str) -> int:
    """Count non-time, non-URL colons in the English source text."""
    # Strip URL schemes and digit:digit pairs (like 10:30) before counting colons.
    cleaned = re.sub(r"https?://", "", source_en)
    cleaned = re.sub(r"\d:\d", "", cleaned)
    return cleaned.count(":")


def fix_colon_aytham(source_en: str, tamil_text: str) -> str:
    """Restore `ஃ` used as a trailing punctuation colon back to `:` only up to the
    number of punctuation colons present in `source_en`.

    Does NOT touch any `ஃ` when `source_en` has no colons, and preserves genuine
    word-medial/loanword Tamil `ஃ` (`எஃகு`, `அஃது`, `ஃபோன்`) in all cases.
    """
    colon_budget = count_source_punctuation_colons(source_en)
    if colon_budget <= 0:
        return tamil_text
    return _PUNCTUATION_AYTHAM_RE.sub(":", tamil_text, count=colon_budget)


def fix_split_source_numbers(source_en: str, tamil_text: str) -> str:
    """Restore comma-grouped numbers present in `source_en` when IndicProcessor or
    the NMT model inserts spaces or shifts commas (e.g. `2, 500.00` or `100, 000.50`
    for Indian lakh `1,00,000.50`).

    Only matches numbers that already contain at least one comma/space separator and
    match the exact digit + decimal sequence of a formatted number in `source_en`.
    """
    result = tamil_text
    for num in set(_SOURCE_COMMA_NUMBER_RE.findall(source_en)):
        int_part, _, dec_part = num.partition(".")
        int_digits = int_part.replace(",", "")
        int_pattern = r"[,\s]*".join(re.escape(d) for d in int_digits)
        if dec_part:
            full_pattern = re.compile(
                rf"(?<!\d)(?=\d+[,\s]){int_pattern}\.{re.escape(dec_part)}(?!\d)"
            )
        else:
            full_pattern = re.compile(
                rf"(?<!\d)(?=\d+[,\s]){int_pattern}(?![\d.])"
            )
        result = full_pattern.sub(num, result)
    return result


def normalize_tamil_postprocess(source_en: str, tamil_text: str) -> str:
    """Apply general deterministic post-process fixes to IndicTrans2 Tamil output."""
    fixed = fix_colon_aytham(source_en, tamil_text)
    fixed = fix_split_source_numbers(source_en, fixed)
    return fixed
