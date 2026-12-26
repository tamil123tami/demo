"""Reproducible automated metrics for TamilNotify Phase 8 evaluation.

Uses `sacrebleu` for standardized BLEU, chrF, and chrF++ alongside deterministic
placeholder, number/currency, URL/email, brand/static-code, and Tamil script
validation checks.

IMPORTANT LIMITATION:
- Automated string/rule metrics (`BLEU`, `chrF`, `chrF++`, lexical similarity,
  and deterministic invariants) NEVER measure true Tamil semantic accuracy,
  naturalness, or register on their own.
- Any reference with `reference_provenance != "human_reviewed"` is reported
  strictly as **UNVERIFIED**.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

from sacrebleu.metrics import BLEU, CHRF

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.intelligence.context import ContextAnalyzer  # noqa: E402
from app.intelligence.glossary import extract_static_codes  # noqa: E402
from app.placeholders import ALL_PLACEHOLDER_SYNTAXES, PlaceholderEngine  # noqa: E402
from app.placeholders.parser import EMAIL_PATTERN, URL_PATTERN  # noqa: E402
from app.validation import TranslationValidator  # noqa: E402

# Standalone Tamil vowel/consonant/aytham script range and entity patterns
_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
_URL_RE = re.compile(URL_PATTERN)
_EMAIL_RE = re.compile(EMAIL_PATTERN)
_CURRENCY_RE = re.compile(r"[₹$€£]")
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:,\d+)*(?:\.\d+)?(?![A-Za-z0-9_])")
_NON_PLACEHOLDER_RE = re.compile(r"\{\{[a-zA-Z_][a-zA-Z0-9_]*\}\}|\$\{[a-zA-Z_][a-zA-Z0-9_]*\}|%\([a-zA-Z_][a-zA-Z0-9_]*\)s|\{[a-zA-Z_][a-zA-Z0-9_]*\}")
_LATIN_WORD_RE = re.compile(r"\b[A-Za-z]{3,}\b")


def score_sentence_sacrebleu(hypothesis: str, reference: str) -> dict[str, float]:
    """Compute standardized sentence-level sacrebleu BLEU, chrF, and chrF++ (`word_order=2`)."""
    bleu_metric = BLEU(effective_order=True, tokenize="13a")
    chrf_metric = CHRF(word_order=0)
    chrfpp_metric = CHRF(word_order=2)
    return {
        "bleu": round(float(bleu_metric.sentence_score(hypothesis, [reference]).score), 2),
        "chrf": round(float(chrf_metric.sentence_score(hypothesis, [reference]).score), 2),
        "chrfpp": round(float(chrfpp_metric.sentence_score(hypothesis, [reference]).score), 2),
    }


def score_corpus_sacrebleu(
    hypotheses: Sequence[str],
    references: Sequence[str],
) -> dict[str, float | None]:
    """Compute standardized corpus-level sacrebleu BLEU, chrF, and chrF++ (`word_order=2`)."""
    if not hypotheses or not references or len(hypotheses) != len(references):
        return {"bleu": None, "chrf": None, "chrfpp": None}
    bleu_metric = BLEU(tokenize="13a")
    chrf_metric = CHRF(word_order=0)
    chrfpp_metric = CHRF(word_order=2)
    return {
        "bleu": round(float(bleu_metric.corpus_score(list(hypotheses), [list(references)]).score), 2),
        "chrf": round(float(chrf_metric.corpus_score(list(hypotheses), [list(references)]).score), 2),
        "chrfpp": round(float(chrfpp_metric.corpus_score(list(hypotheses), [list(references)]).score), 2),
    }


def _char_ngrams(text: str, n: int = 4) -> Counter[str]:
    compact = "".join(text.split())
    if len(compact) < n:
        return Counter([compact]) if compact else Counter()
    return Counter(compact[i : i + n] for i in range(len(compact) - n + 1))


def lexical_similarity_proxy(hypothesis: str, reference: str) -> float:
    """Lightweight non-neural surface similarity proxy (cosine over character 3/4-grams, 0.0-1.0).

    Note: Because `sentence-transformers` / neural cross-lingual embeddings (`LaBSE`, `COMET`)
    are not installed in this environment, this is strictly a character n-gram surface proxy
    useful only alongside a reference translation, never a substitute for semantic judgement.
    """
    h_vec = _char_ngrams(hypothesis, 3) + _char_ngrams(hypothesis, 4)
    r_vec = _char_ngrams(reference, 3) + _char_ngrams(reference, 4)
    if not h_vec or not r_vec:
        return 0.0
    dot = sum(h_vec[k] * r_vec[k] for k in h_vec.keys() & r_vec.keys())
    norm_h = sum(v * v for v in h_vec.values()) ** 0.5
    norm_r = sum(v * v for v in r_vec.values()) ** 0.5
    if norm_h == 0 or norm_r == 0:
        return 0.0
    return round(float(dot / (norm_h * norm_r)), 4)


def check_tamil_script(source_en: str, hypothesis_ta: str, brand_names: Sequence[str] = ()) -> dict[str, Any]:
    """Check Tamil Unicode presence, share of Tamil characters, and leaked English stopwords."""
    stripped = _NON_PLACEHOLDER_RE.sub("", hypothesis_ta)
    for b in brand_names:
        stripped = stripped.replace(b, "")
    for u in _URL_RE.findall(source_en) + _EMAIL_RE.findall(source_en) + extract_static_codes(source_en):
        stripped = stripped.replace(u, "")

    tamil_chars = len(_TAMIL_CHAR_RE.findall(stripped))
    alpha_chars = sum(1 for ch in stripped if ch.isalpha())
    # Exclude harmless common acronyms/units like OTP, UPI, PIN, API, PDF, MB, HTTP, SMS, ID
    allowed_acronyms = {"OTP", "UPI", "PIN", "API", "PDF", "MB", "HTTP", "SMS", "SSO", "KYC", "TDS", "EMI", "OPD", "PNR", "URL", "RAC"}
    leaked_latin = [
        w for w in _LATIN_WORD_RE.findall(stripped)
        if w.upper() not in allowed_acronyms and w not in brand_names
    ]
    return {
        "has_tamil_unicode": tamil_chars > 0,
        "tamil_char_count": tamil_chars,
        "tamil_alpha_ratio": round(tamil_chars / alpha_chars, 4) if alpha_chars else 0.0,
        "untranslated_latin_words": leaked_latin,
    }


def _entity_checks(
    source_en: str,
    hypothesis_ta: str,
    *,
    brand_names: Sequence[str],
    validator_report: Any,
) -> dict[str, bool]:
    error_codes = {e.code for e in validator_report.errors}
    ph_ok = not ({"placeholder_integrity", "subject_placeholder_integrity"} & error_codes)

    src_nums = _NUMBER_RE.findall(source_en)
    src_cur = _CURRENCY_RE.findall(source_en)
    num_cur_err_codes = {
        "missing_or_altered_number",
        "duplicated_or_extra_number",
        "subject_missing_or_altered_number",
        "subject_duplicated_or_extra_number",
        "missing_currency",
    }
    num_cur_ok = not (num_cur_err_codes & error_codes) if (src_nums or src_cur) else True

    src_urls_emails = _URL_RE.findall(source_en) + _EMAIL_RE.findall(source_en)
    url_email_ok = not ({"missing_url", "missing_email"} & error_codes) if src_urls_emails else True

    src_codes = extract_static_codes(source_en)
    brand_code_err_codes = {
        "brand_name_altered",
        "duplicated_or_extra_brand",
        "subject_brand_name_altered",
        "subject_duplicated_or_extra_brand",
        "static_code_altered",
        "duplicated_or_extra_static_code",
        "subject_static_code_altered",
        "subject_duplicated_or_extra_static_code",
    }
    brand_code_ok = not (brand_code_err_codes & error_codes) if (brand_names or src_codes) else True

    tamil_ok = not ({"missing_tamil_unicode", "empty_output", "unicode_replacement_char"} & error_codes)
    return {
        "placeholder_ok": ph_ok,
        "number_currency_ok": num_cur_ok,
        "url_email_ok": url_email_ok,
        "brand_code_ok": brand_code_ok,
        "tamil_script_ok": tamil_ok,
    }


def _aggregate_subset(
    rows: list[dict[str, Any]],
    *,
    provenance_label: str,
) -> dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "count": 0,
            "provenance": provenance_label,
            "verified": provenance_label == "human_reviewed",
            "corpus_bleu": None,
            "corpus_chrf": None,
            "corpus_chrfpp": None,
            "avg_lexical_similarity_proxy": None,
            "placeholder_preservation_rate": None,
            "number_currency_preservation_rate": None,
            "url_email_preservation_rate": None,
            "brand_code_preservation_rate": None,
            "tamil_script_valid_rate": None,
            "deterministic_validation_pass_rate": None,
        }

    hyps = [r["hypothesis_ta"] for r in rows]
    refs = [r["reference_ta"] for r in rows if r.get("reference_ta")]
    corpus = score_corpus_sacrebleu(hyps, refs) if len(refs) == n else {"bleu": None, "chrf": None, "chrfpp": None}
    lex_vals = [r["lexical_similarity_proxy"] for r in rows if r["lexical_similarity_proxy"] is not None]

    def _pct(key: str) -> float:
        return round(100.0 * sum(1 for r in rows if r[key]) / n, 2)

    return {
        "count": n,
        "provenance": provenance_label,
        "verified": provenance_label == "human_reviewed",
        "corpus_bleu": corpus["bleu"],
        "corpus_chrf": corpus["chrf"],
        "corpus_chrfpp": corpus["chrfpp"],
        "avg_lexical_similarity_proxy": round(sum(lex_vals) / len(lex_vals), 4) if lex_vals else None,
        "placeholder_preservation_rate": _pct("placeholder_ok"),
        "number_currency_preservation_rate": _pct("number_currency_ok"),
        "url_email_preservation_rate": _pct("url_email_ok"),
        "brand_code_preservation_rate": _pct("brand_code_ok"),
        "tamil_script_valid_rate": _pct("tamil_script_ok"),
        "deterministic_validation_pass_rate": _pct("validation_passed"),
    }


def evaluate_predictions(
    items: Sequence[dict[str, Any]],
    hypotheses: Sequence[str],
    *,
    latencies_ms: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Evaluate aligned source items and hypothesis Tamil outputs deterministically and via sacrebleu.

    Explicitly separates `human_reviewed` items from `ai_generated_unverified` items.
    """
    if len(items) != len(hypotheses):
        raise ValueError(f"Mismatched items ({len(items)}) and hypotheses ({len(hypotheses)}).")

    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    analyzer = ContextAnalyzer()
    validator = TranslationValidator(placeholder_engine=engine)

    evaluated_rows: list[dict[str, Any]] = []
    for idx, (item, hyp) in enumerate(zip(items, hypotheses)):
        source_en = item.get("source_en") or item.get("text", "")
        ref_ta = item.get("reference_ta", "")
        brands = item.get("brand_names", [])
        category = item.get("category", "general")
        tone = item.get("tone", "neutral")
        channel = item.get("channel", "sms")
        sample_vars = item.get("sample_vars", {})
        provenance = item.get("reference_provenance") or (
            "human_reviewed" if item.get("review_status") == "human_reviewed" else "ai_generated_unverified"
        )

        analyzed = analyzer.analyze(
            source_en,
            {"category": category, "tone": tone, "notification_type": item.get("notification_type", "general")},
        )
        rep = validator.validate(
            source_en,
            hyp,
            brand_names=brands,
            channel=channel,
            sample_vars=sample_vars,
            glossary_rules=analyzed.glossary_rules,
            context=analyzed.to_provider_context(),
        )
        checks = _entity_checks(source_en, hyp, brand_names=brands, validator_report=rep)
        script_info = check_tamil_script(source_en, hyp, brand_names=brands)
        sent_scores = (
            score_sentence_sacrebleu(hyp, ref_ta)
            if ref_ta
            else {"bleu": None, "chrf": None, "chrfpp": None}
        )
        lex_sim = lexical_similarity_proxy(hyp, ref_ta) if ref_ta else None

        evaluated_rows.append(
            {
                "id": item["id"],
                "category": category,
                "tone": tone,
                "channel": channel,
                "length_bucket": item.get("length_bucket", "short"),
                "difficulty_tags": item.get("difficulty_tags", []),
                "source_en": source_en,
                "reference_ta": ref_ta,
                "hypothesis_ta": hyp,
                "reference_provenance": provenance,
                "review_status": item.get("review_status", "unverified"),
                "sacrebleu_bleu": sent_scores["bleu"],
                "sacrebleu_chrf": sent_scores["chrf"],
                "sacrebleu_chrfpp": sent_scores["chrfpp"],
                "lexical_similarity_proxy": lex_sim,
                **checks,
                "tamil_script_info": script_info,
                "validation_passed": rep.passed,
                "errors": [e.code for e in rep.errors],
                "warnings": [w.code for w in rep.warnings],
                "latency_ms": round(float(latencies_ms[idx]), 2) if latencies_ms is not None else None,
            }
        )

    human_rows = [r for r in evaluated_rows if r["reference_provenance"] == "human_reviewed"]
    unverified_rows = [r for r in evaluated_rows if r["reference_provenance"] != "human_reviewed"]

    # Per-category summary
    categories: dict[str, Any] = {}
    for cat in sorted({r["category"] for r in evaluated_rows}):
        cat_rows = [r for r in evaluated_rows if r["category"] == cat]
        categories[cat] = _aggregate_subset(
            cat_rows,
            provenance_label="human_reviewed" if all(r["reference_provenance"] == "human_reviewed" for r in cat_rows) else "mixed_or_unverified",
        )

    return {
        "methodology_note": (
            "BLEU/chrF/chrF++ computed via sacrebleu; lexical_similarity_proxy is a surface "
            "character 3/4-gram cosine similarity (no neural LaBSE/COMET installed). Deterministic "
            "validation and automated string metrics do NOT verify Tamil semantic accuracy or fluency."
        ),
        "human_reviewed_metrics": _aggregate_subset(human_rows, provenance_label="human_reviewed"),
        "ai_generated_unverified_metrics": _aggregate_subset(
            unverified_rows, provenance_label="ai_generated_unverified"
        ),
        "by_category": categories,
        "items": evaluated_rows,
    }
