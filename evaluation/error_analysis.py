"""Phase 8 Error Analysis Taxonomy & Diagnostic Classifier for Tamil Notification Translations."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from typing import Any, Sequence

ERROR_TAXONOMY: dict[str, str] = {
    "literal_translation": "Word-for-word calque yielding unidiomatic Tamil (e.g., 'out for delivery' -> 'டெலிவரிக்கு வெளியே உள்ளது').",
    "incorrect_meaning": "Semantic inversion, dropped key clause, or wrong polarity (e.g., missing 'refund', 'to' -> 'from', 'about to be paid' vs 'must be paid').",
    "incorrect_tamil_suffix": "Wrong Tamil case suffix attachment or missing space/hyphen before suffix (e.g., attaching '-க்கு' to {user_name} instead of PayFlow).",
    "wrong_grammatical_structure": "Broken sentence flow, mismatched verb agreement, or awkward word ordering.",
    "wrong_formality": "Register mismatch (e.g., 1st-person 'வரவேற்கிறேன்' or casual imperative on formal bank/auth notices, or user-blaming phrasing).",
    "incorrect_domain_terminology": "Polysemous term mapped to wrong domain sense (e.g., inventory 'stock' -> 'பங்கு', academic 'assignment' -> 'வேலை').",
    "placeholder_placement_problem": "Missing, duplicated, mutated, or grammatically misplaced placeholder slot.",
    "currency_or_number_error": "Dropped currency symbol '₹', replaced '₹' with text 'ரூபாய்', altered comma grouping/decimals, or missing/wrong numeric multiplicity.",
    "ambiguous_english_source": "Underspecified source notification whose English syntax permits multiple incompatible readings without context.",
    "brand_name_corruption": "Protected brand name or static alphanumeric code altered, omitted, or transliterated into Tamil.",
}

_DIRECT_DELIVERY_CALQUE_RE = re.compile(r"டெலிவரிக்கு\s*வெளியே")
_ORDER_PLACED_CALQUE_RE = re.compile(r"வெற்றிகரமாக\s+வைக்கப்பட்டுள்ளது")
_FIRST_PERSON_WELCOME_RE = re.compile(r"வரவேற்கிறேன்")
_BILL_ABOUT_TO_PAID_RE = re.compile(r"செலுத்தப்பட\s+உள்ளது")
_MONEY_VERB_ON_BOOK_RE = re.compile(r"செலுத்தப்பட\s+வேண்டும்|செலுத்த\s+வேண்டும்")
_SCAN_SEQUENCE_RE = re.compile(r"ஸ்கேன்\s+வரிசை")
_BATTERY_FEE_RE = re.compile(r"பேட்டரி\s+கட்டணம்")
_LEAVE_MONEY_RE = re.compile(r"விடுப்பு\s+நிலுவைத்\s+தொகை")
_REMINDER_IMPERATIVE_RE = re.compile(r"நினைவூட்டுங்கள்")
_USER_BLAMING_FAILED_RE = re.compile(r"நீங்கள்\s+.*செலுத்தத்?\s*தவறிவிட்டீர்கள்")
_STOCK_AS_SHARE_RE = re.compile(r"பங்கு\s+(?:தீரும்|முடிவதற்குள்|முடிவதற்கு)")
_ASSIGNMENT_AS_JOB_RE = re.compile(r"வேலை(?:யை|யும்|கள்)")
_WELCOME_SUFFIX_ON_VAR_RE = re.compile(r"\{[a-zA-Z0-9_]+\}\s*(?:-?\s*க்கு|க்குப்)\s+வரவேற்கிறோம்")
_SPLIT_CURRENCY_SPACE_RE = re.compile(r"[₹$€£]\s+\d")


@dataclass(frozen=True)
class ErrorAnnotation:
    item_id: str
    category: str
    error_type: str
    severity: str  # high | medium | low
    source_en: str
    hypothesis_ta: str
    evidence: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_prediction_errors(eval_row: dict[str, Any]) -> list[ErrorAnnotation]:
    """Run automated structural + linguistic pattern diagnostics across an evaluated item row.

    NOTE: Pattern heuristics identify known/observable failure classes reliably when present,
    but cannot catch every nuanced semantic or grammatical error (which requires human review).
    """
    item_id = str(eval_row["id"])
    category = str(eval_row.get("category", "general"))
    src = str(eval_row.get("source_en", ""))
    hyp = str(eval_row.get("hypothesis_ta", ""))
    errors = set(eval_row.get("errors") or [])
    warnings = set(eval_row.get("warnings") or [])
    tone = str(eval_row.get("tone", "neutral"))

    found: list[ErrorAnnotation] = []

    def _add(err_type: str, severity: str, evidence: str) -> None:
        assert err_type in ERROR_TAXONOMY, f"Unknown taxonomy key {err_type}"
        found.append(
            ErrorAnnotation(
                item_id=item_id,
                category=category,
                error_type=err_type,
                severity=severity,
                source_en=src,
                hypothesis_ta=hyp,
                evidence=evidence,
            )
        )

    # 1. Placeholder & URL-placeholder integrity
    if {"placeholder_integrity", "subject_placeholder_integrity"} & errors:
        _add("placeholder_placement_problem", "high", f"Validator error(s): {sorted(errors)}")
    if "missing_url" in errors:
        _add("placeholder_placement_problem", "high", "URL corrupted or dropped (e.g., space inserted before path placeholder or IndicProcessor URL tag dropped).")
    if _WELCOME_SUFFIX_ON_VAR_RE.search(hyp):
        _add(
            "incorrect_tamil_suffix",
            "high",
            "Dative suffix '-க்கு' attached to user placeholder before 'வரவேற்கிறோம்' (welcoming TO user instead of TO app).",
        )

    # 2. Brand / static code corruption
    if {"brand_name_altered", "duplicated_or_extra_brand", "static_code_altered", "duplicated_or_extra_static_code"} & errors:
        _add("brand_name_corruption", "high", f"Protected brand/static code error: {sorted(errors)}")

    # 3. Currency / number errors
    if {"missing_or_altered_number", "duplicated_or_extra_number", "missing_currency"} & errors:
        _add("currency_or_number_error", "high", f"Number/currency error: {sorted(errors)}")
    elif "currency_symbol_converted" in warnings:
        _add("currency_or_number_error", "medium", "Currency symbol ₹ converted to Tamil word 'ரூபாய்'.")
    elif _SPLIT_CURRENCY_SPACE_RE.search(hyp) and re.search(r"[₹$€£]\d", src):
        _add("currency_or_number_error", "low", "Unexpected space inserted between currency symbol and amount.")

    # 4. Glossary / domain terminology
    if "missing_glossary_term" in warnings:
        _add("incorrect_domain_terminology", "high", "Validator flagged missing required domain glossary term.")
    if category in ("ecommerce", "shipping_delivery") and _STOCK_AS_SHARE_RE.search(hyp):
        _add("incorrect_domain_terminology", "high", "Inventory 'stock' rendered as equity share 'பங்கு'.")
    if category == "education" and "assignment" in src.lower() and _ASSIGNMENT_AS_JOB_RE.search(hyp):
        _add("incorrect_domain_terminology", "high", "Academic 'assignment' rendered as generic job 'வேலை'.")

    # 5. Literal calques
    if _DIRECT_DELIVERY_CALQUE_RE.search(hyp):
        _add("literal_translation", "medium", "Literal calque 'டெலிவரிக்கு வெளியே உள்ளது' for 'out for delivery'.")
    if _ORDER_PLACED_CALQUE_RE.search(hyp) and "order" in src.lower() and "placed" in src.lower():
        _add("literal_translation", "medium", "Literal calque 'ஆர்டர் ... வைக்கப்பட்டுள்ளது' for 'order placed'.")

    # 6. Incorrect meaning / modal drift / tag collisions
    if _BILL_ABOUT_TO_PAID_RE.search(hyp) and ("due" in src.lower() or "must be paid" in src.lower()):
        _add("incorrect_meaning", "high", "Modal obligation 'due/must be paid' translated as 'செலுத்தப்பட உள்ளது' ('about to be paid').")
    if category == "education" and "book" in src.lower() and _MONEY_VERB_ON_BOOK_RE.search(hyp):
        _add("incorrect_meaning", "high", "Library book 'is due on' translated with monetary payment verb ('செலுத்தப்பட வேண்டும்') instead of return.")
    if category == "healthcare_admin" and _SCAN_SEQUENCE_RE.search(hyp):
        _add("incorrect_meaning", "high", "Diagnostic scan 'order' translated as sequence/queue ('வரிசை').")
    if _BATTERY_FEE_RE.search(hyp):
        _add("incorrect_meaning", "high", "Electrical 'battery charge' mistranslated as payment fee ('பேட்டரி கட்டணம்').")
    if _LEAVE_MONEY_RE.search(hyp):
        _add("incorrect_meaning", "medium", "'Leave balance' (days remaining) mistranslated as monetary arrears ('விடுப்பு நிலுவைத் தொகை').")
    if "refund" in src.lower() and not any(st in hyp for st in ("திரும்ப", "ரீஃபண்ட", "திருப்பி")):
        _add("incorrect_meaning", "high", "Source mentions 'refund' but Tamil output omits refund semantics.")
    if "<https://" in hyp or "<http://" in hyp:
        _add("incorrect_meaning", "high", "IndicProcessor URL/number tag collision corrupted text into malformed `<https://...>` token.")

    # 7. Formality & register
    if _FIRST_PERSON_WELCOME_RE.search(hyp):
        _add("wrong_formality", "medium", "Uses 1st-person singular 'வரவேற்கிறேன்' instead of inclusive 'வரவேற்கிறோம்' / 'நல்வரவு'.")
    if _USER_BLAMING_FAILED_RE.search(hyp):
        _add("wrong_formality", "medium", "User-blaming phrasing 'நீங்கள் ... தவறிவிட்டீர்கள்' for payment failure.")
    if tone == "formal" and _REMINDER_IMPERATIVE_RE.search(hyp):
        _add("wrong_formality", "medium", "Noun 'Reminder:' translated as imperative verb request 'நினைவூட்டுங்கள்:'.")

    # 8. Wrong grammatical structure / leaked untranslated English words
    leaked = (eval_row.get("tamil_script_info") or {}).get("untranslated_latin_words") or []
    if leaked:
        _add("wrong_grammatical_structure", "medium", f"Untranslated Latin words remain in Tamil output: {leaked[:5]}")
    if "மதிப்பு ₹" in hyp and "மதிப்புள்ள" not in hyp:
        _add("wrong_grammatical_structure", "low", "Nominal phrase 'மதிப்பு ₹...' misses adjectival 'மதிப்புள்ள' before order noun.")

    # 9. Ambiguous English source contributing to semantic/domain errors
    diff_tags = set(eval_row.get("difficulty_tags") or [])
    if "ambiguous_term" in diff_tags and any(
        a.error_type in {"incorrect_meaning", "incorrect_domain_terminology"} for a in found
    ):
        _add(
            "ambiguous_english_source",
            "medium",
            "Source contains polysemous notification word ('stock'/'charge'/'balance'/'due'/'order'/'assignment') without explicit model-side disambiguation.",
        )

    return found


def summarize_errors(
    annotations: Sequence[ErrorAnnotation],
    *,
    total_items: int,
) -> dict[str, Any]:
    """Summarize error counts by taxonomy class, category, and severity with concrete examples."""
    by_type = Counter(a.error_type for a in annotations)
    by_cat = Counter(a.category for a in annotations)
    examples_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in annotations:
        if len(examples_by_type[a.error_type]) < 3:
            examples_by_type[a.error_type].append(a.to_dict())

    affected_items = len({a.item_id for a in annotations})
    return {
        "total_items": total_items,
        "items_with_detected_errors": affected_items,
        "total_annotations": len(annotations),
        "counts_by_error_type": dict(by_type.most_common()),
        "counts_by_category": dict(by_cat.most_common()),
        "examples_by_error_type": dict(examples_by_type),
    }
