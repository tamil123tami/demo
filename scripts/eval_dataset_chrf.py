"""Evaluate TamilNotify on the 120-template dataset (chrF, BLEU, placeholder rate, validation pass rate)."""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.intelligence import ContextAnalyzer, translate_with_brand_protection  # noqa: E402
from app.placeholders import ALL_PLACEHOLDER_SYNTAXES, PlaceholderEngine, PlaceholderValidationError  # noqa: E402
from app.translation.base import TranslationProvider  # noqa: E402
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402
from app.validation import TranslationValidator  # noqa: E402


def compute_chrf(hypothesis: str, reference: str, max_n: int = 6, beta: float = 2.0) -> float:
    """Compute Popovic (2015) character n-gram F-score (`chrF`, 0.0-100.0)."""
    hyp_clean = "".join(hypothesis.split())
    ref_clean = "".join(reference.split())
    if not hyp_clean or not ref_clean:
        return 0.0

    order_scores: list[float] = []
    beta2 = beta * beta
    for n in range(1, max_n + 1):
        hyp_grams = Counter(hyp_clean[i : i + n] for i in range(max(0, len(hyp_clean) - n + 1)))
        ref_grams = Counter(ref_clean[i : i + n] for i in range(max(0, len(ref_clean) - n + 1)))
        if not hyp_grams or not ref_grams:
            continue
        overlap = sum((hyp_grams & ref_grams).values())
        prec = overlap / sum(hyp_grams.values())
        rec = overlap / sum(ref_grams.values())
        if prec + rec == 0:
            order_scores.append(0.0)
        else:
            f_n = (1.0 + beta2) * prec * rec / (beta2 * prec + rec)
            order_scores.append(f_n)

    if not order_scores:
        return 0.0
    return round(100.0 * sum(order_scores) / len(order_scores), 2)


def compute_sentence_bleu(hypothesis: str, reference: str, max_n: int = 4) -> float:
    """Compute smoothed sentence-level BLEU (0.0-100.0) over whitespace tokens."""
    hyp_toks = hypothesis.strip().split()
    ref_toks = reference.strip().split()
    if not hyp_toks or not ref_toks:
        return 0.0

    eff_max_n = min(max_n, len(hyp_toks), len(ref_toks))
    precisions: list[float] = []
    for n in range(1, eff_max_n + 1):
        hyp_ng = Counter(tuple(hyp_toks[i : i + n]) for i in range(len(hyp_toks) - n + 1))
        ref_ng = Counter(tuple(ref_toks[i : i + n]) for i in range(len(ref_toks) - n + 1))
        total = sum(hyp_ng.values())
        overlap = sum((hyp_ng & ref_ng).values())
        if overlap == 0:
            precisions.append(1.0 / (total * (2**n)))
        else:
            precisions.append(overlap / total)

    log_avg = sum(math.log(max(p, 1e-12)) for p in precisions) / eff_max_n
    bp = 1.0 if len(hyp_toks) >= len(ref_toks) else math.exp(1.0 - (len(ref_toks) / len(hyp_toks)))
    return round(100.0 * bp * math.exp(log_avg), 2)


def evaluate_dataset(
    dataset_path: Path,
    provider: TranslationProvider,
    *,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run pipeline + chrF/BLEU + deterministic validation across the dataset."""
    items = json.loads(dataset_path.read_text(encoding="utf-8"))
    if limit is not None:
        items = items[:limit]

    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    analyzer = ContextAnalyzer()
    validator = TranslationValidator(placeholder_engine=engine)

    provider.load()
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    rows: list[dict[str, Any]] = []
    ph_preserved = 0
    val_passed = 0
    total_chrf = 0.0
    total_bleu = 0.0
    total_ms = 0.0

    for item in items:
        source_en = item["source_en"]
        ref_ta = item["reference_ta"]
        category = item.get("category", "general")
        channel = item.get("channel", "sms")
        tone = item.get("tone", "neutral")
        brands = item.get("brand_names", [])

        analyzed = analyzer.analyze(
            source_en,
            {"category": category, "tone": tone, "notification_type": item.get("notification_type", "general")},
        )
        t0 = time.perf_counter()
        ph_ok = True
        try:
            prot = translate_with_brand_protection(
                source_en,
                provider,
                brand_names=brands,
                engine=engine,
                context=analyzed.to_provider_context(),
            )
            hyp_ta = prot.translated_text
        except PlaceholderValidationError as exc:
            ph_ok = False
            hyp_ta = exc.result.restored_text
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        rep = validator.validate(
            source_en,
            hyp_ta,
            brand_names=brands,
            channel=channel,
            glossary_rules=analyzed.glossary_rules,
            context=analyzed.to_provider_context(),
        )
        chrf = compute_chrf(hyp_ta, ref_ta)
        bleu = compute_sentence_bleu(hyp_ta, ref_ta)

        if ph_ok:
            ph_preserved += 1
        if rep.passed:
            val_passed += 1
        total_chrf += chrf
        total_bleu += bleu
        total_ms += elapsed_ms

        rows.append(
            {
                "id": item["id"],
                "category": category,
                "channel": channel,
                "source_en": source_en,
                "reference_ta": ref_ta,
                "hypothesis_ta": hyp_ta,
                "chrf": chrf,
                "bleu": bleu,
                "placeholder_preserved": ph_ok,
                "validation_passed": rep.passed,
                "errors": [e.code for e in rep.errors],
                "warnings": [w.code for w in rep.warnings],
                "latency_ms": round(elapsed_ms, 2),
            }
        )

    peak_vram_mb = (
        round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2)
        if torch.cuda.is_available()
        else 0.0
    )
    count = len(rows) or 1
    return {
        "summary": {
            "total": len(rows),
            "model_name": getattr(provider, "model_name", provider.__class__.__name__),
            "reference_translations_author": (
                "AI-generated (assistant-authored starter references; not reviewed by a human native Tamil annotator)"
            ),
            "reference_metrics_verified": False,
            "placeholder_preservation_rate": round(100.0 * ph_preserved / count, 2),
            "validation_pass_rate": round(100.0 * val_passed / count, 2),
            "avg_chrf_unverified": round(total_chrf / count, 2),
            "avg_bleu_unverified": round(total_bleu / count, 2),
            "avg_latency_ms": round(total_ms / count, 2),
            "peak_vram_mb": peak_vram_mb,
        },
        "items": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate TamilNotify on 120-template dataset")
    parser.add_argument(
        "--dataset",
        default=str(ROOT / "datasets" / "notifications_eval_120.json"),
    )
    parser.add_argument(
        "--out-json",
        default=str(ROOT / "outputs" / "eval_120_report.json"),
    )
    parser.add_argument(
        "--out-md",
        default=str(ROOT / "outputs" / "eval_120_report.md"),
    )
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    provider = IndicTrans2Provider()
    report = evaluate_dataset(Path(args.dataset), provider, limit=args.limit)

    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    s = report["summary"]
    md_lines = [
        "# 120-Template Evaluation Report",
        "",
        f"- **Model:** `{s['model_name']}`",
        f"- **Samples:** {s['total']}",
        f"- **Reference Translations Author:** {s['reference_translations_author']}",
        "- **Metric Verification Status:** **UNVERIFIED** (computed against AI-generated references, not independent human Tamil references)",
        f"- **Placeholder Preservation Rate:** {s['placeholder_preservation_rate']}%",
        f"- **Validation Pass Rate (0 hard errors):** {s['validation_pass_rate']}%",
        f"- **Average chrF (unverified):** {s['avg_chrf_unverified']}",
        f"- **Average BLEU (unverified):** {s['avg_bleu_unverified']}",
        f"- **Average Latency / Item:** {s['avg_latency_ms']} ms",
        f"- **Peak VRAM:** {s['peak_vram_mb']} MB",
        "",
    ]
    Path(args.out_md).write_text("\n".join(md_lines), encoding="utf-8")
    print(json.dumps(s, indent=2))


if __name__ == "__main__":
    main()
