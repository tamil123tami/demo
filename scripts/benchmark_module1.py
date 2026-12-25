"""Module 1 Baseline Benchmark & Sentinel Survival Experiment (IndicTrans2 EN -> TA).

1. Runs 20 sample notifications (filled English -> Tamil) and records:
   - Single-item latency, batch latency, model load time, peak VRAM (MB)
   - Review CSV (`outputs/module1_review.csv`) with empty columns for human review:
     meaning correct, sounds natural, my correction
   - Baseline Markdown/JSON reports
2. Runs a separate 10-sentence experiment comparing placeholder/sentinel survival
   across `{var_name}`, `__VAR_0__`, `[[0]]`, and `<ID1>`.
"""

from __future__ import annotations

import csv
import json
import re
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")


def fill_sample_vars(text: str, sample_vars: dict[str, str]) -> str:
    """Substitute sample values into template to test plain-text translation quality."""
    return PLACEHOLDER_RE.sub(lambda m: str(sample_vars.get(m.group(1), m.group(0))), text)


def make_sentinel_variant(text: str, style: str) -> tuple[str, list[str]]:
    """Replace `{var}` placeholders with one of the tested sentinel styles."""
    expected_tokens: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        idx = len(expected_tokens)
        var_name = match.group(1)
        if style == "raw":
            token = f"{{{var_name}}}"
        elif style == "underscore":
            token = f"__VAR_{idx}__"
        elif style == "bracket":
            token = f"[[{idx}]]"
        elif style == "xml_id":
            token = f"<ID{idx + 1}>"
        else:
            raise ValueError(f"Unknown sentinel style: {style}")
        expected_tokens.append(token)
        return token

    return PLACEHOLDER_RE.sub(_replace, text), expected_tokens


def has_tamil(text: str) -> bool:
    return bool(TAMIL_CHAR_RE.search(text))


def run_sentinel_experiment(
    provider: IndicTrans2Provider,
    items: list[dict],
    out_dir: Path,
) -> dict:
    """Compare `{var_name}`, `__VAR_0__`, `[[0]]`, and `<ID1>` on 10 sentences."""
    subset = items[:10]
    styles = [
        ("raw", "{var_name}"),
        ("underscore", "__VAR_0__"),
        ("bracket", "[[0]]"),
        ("xml_id", "<ID1>"),
    ]

    summary_counts: dict[str, int] = {label: 0 for _, label in styles}
    detailed_rows: list[dict] = []

    for item in subset:
        template = item["text"]
        per_style: dict[str, dict] = {}
        for style_key, style_label in styles:
            masked_en, expected_tokens = make_sentinel_variant(template, style_key)
            res = provider.translate(masked_en)
            ta_out = res.translated_text
            survived = all(tok in ta_out for tok in expected_tokens)
            if survived:
                summary_counts[style_label] += 1
            per_style[style_label] = {
                "input_en": masked_en,
                "expected_tokens": expected_tokens,
                "output_ta": ta_out,
                "survived_unchanged": survived,
            }
        detailed_rows.append(
            {
                "id": item["id"],
                "template_en": template,
                "variants": per_style,
            }
        )

    exp_payload = {
        "sample_count": len(subset),
        "survival_counts": summary_counts,
        "rows": detailed_rows,
    }
    (out_dir / "module1_sentinel_experiment.json").write_text(
        json.dumps(exp_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_lines = [
        "# Module 1 Sentinel Survival Experiment (10 Sentences)",
        "",
        "## Survival Rates (All placeholders in sentence preserved unchanged)",
        "",
        "| Format | Survived Unchanged (out of 10) |",
        "|---|---|",
    ]
    for _, style_label in styles:
        md_lines.append(f"| `{style_label}` | {summary_counts[style_label]}/10 |")

    md_lines.extend(["", "## Per-Sentence Details", ""])
    for row in detailed_rows:
        md_lines.append(f"### `{row['id']}`: `{row['template_en']}`")
        for _, style_label in styles:
            info = row["variants"][style_label]
            status = "PASS" if info["survived_unchanged"] else "FAIL"
            md_lines.append(
                f"- **`{style_label}` [{status}]** `{info['input_en']}` -> `{info['output_ta']}`"
            )
        md_lines.append("")

    (out_dir / "module1_sentinel_experiment.md").write_text(
        "\n".join(md_lines),
        encoding="utf-8",
    )
    return exp_payload


def main() -> None:
    dataset_path = ROOT / "datasets" / "sample_notifications.json"
    out_dir = ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    with dataset_path.open("r", encoding="utf-8") as f:
        items = json.load(f)

    provider = IndicTrans2Provider()
    print(f"Loading model: {provider.model_name} on device={provider.device} ...")
    if provider.device == "cuda":
        torch.cuda.reset_peak_memory_stats()

    provider.load()
    print(f"Model loaded in {provider.load_time_ms:.1f} ms")

    # Warm-up run so first-inference CUDA setup does not skew per-item latency.
    _ = provider.translate("Your order has been shipped.")

    results = []
    tamil_present = 0

    for item in items:
        template = item["text"]
        filled_en = fill_sample_vars(template, item["sample_vars"])
        res_filled = provider.translate(filled_en)
        ta_ok = has_tamil(res_filled.translated_text)
        tamil_present += int(ta_ok)

        results.append(
            {
                "id": item["id"],
                "category": item["category"],
                "template_en": template,
                "english": filled_en,
                "tamil_output": res_filled.translated_text,
                "latency_ms": round(res_filled.latency_ms, 2),
                "has_tamil": ta_ok,
            }
        )

    # Batch latency across all 20 filled notifications
    batch_start = time.perf_counter()
    _ = provider.translate_batch([r["english"] for r in results])
    batch_total_ms = (time.perf_counter() - batch_start) * 1000.0

    # Separate 10-sentence sentinel survival experiment
    sentinel_exp = run_sentinel_experiment(provider, items, out_dir)

    avg_latency_ms = sum(r["latency_ms"] for r in results) / len(results)
    peak_vram_mb = (
        torch.cuda.max_memory_allocated() / (1024 * 1024)
        if provider.device == "cuda"
        else 0.0
    )

    summary = {
        "model_name": provider.model_name,
        "device": provider.device,
        "gpu_name": torch.cuda.get_device_name(0) if provider.device == "cuda" else "CPU",
        "load_time_ms": round(provider.load_time_ms or 0.0, 2),
        "peak_vram_mb": round(peak_vram_mb, 2),
        "total_samples": len(results),
        "tamil_output_rate": f"{tamil_present}/{len(results)}",
        "avg_single_latency_ms": round(avg_latency_ms, 2),
        "batch_20_total_ms": round(batch_total_ms, 2),
        "batch_per_item_ms": round(batch_total_ms / len(results), 2),
        "sentinel_survival_10": sentinel_exp["survival_counts"],
    }

    # Save human review CSV with requested empty columns
    review_csv_path = out_dir / "module1_review.csv"
    with review_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id",
                "category",
                "english",
                "tamil_output",
                "latency_ms",
                "meaning correct",
                "sounds natural",
                "my correction",
            ],
        )
        writer.writeheader()
        for r in results:
            writer.writerow(
                {
                    "id": r["id"],
                    "category": r["category"],
                    "english": r["english"],
                    "tamil_output": r["tamil_output"],
                    "latency_ms": r["latency_ms"],
                    "meaning correct": "",
                    "sounds natural": "",
                    "my correction": "",
                }
            )

    json_path = out_dir / "module1_baseline_results.json"
    json_path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_lines = [
        "# Module 1 Baseline Report — IndicTrans2 (EN -> TA)",
        "",
        "## Environment & Performance Summary",
        f"- **Model:** `{summary['model_name']}`",
        f"- **Device:** `{summary['device']}` ({summary['gpu_name']})",
        f"- **Load Time:** {summary['load_time_ms']} ms",
        f"- **Peak VRAM:** {summary['peak_vram_mb']} MB",
        f"- **Samples Tested:** {summary['total_samples']}",
        f"- **Tamil Unicode Present:** {summary['tamil_output_rate']}",
        f"- **Avg Single-Notification Latency:** {summary['avg_single_latency_ms']} ms",
        f"- **Batch (20 items) Total / Per-item:** {summary['batch_20_total_ms']} ms / {summary['batch_per_item_ms']} ms",
        "",
        "## 20-Notification Review Table",
        "",
        "| ID | English | Tamil output | Latency (ms) | meaning correct | sounds natural | my correction |",
        "|---|---|---|---:|---|---|---|",
    ]
    for r in results:
        md_lines.append(
            f"| `{r['id']}` | {r['english']} | {r['tamil_output']} | {r['latency_ms']} |  |  |  |"
        )

    md_path = out_dir / "module1_baseline_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("\n=== BENCHMARK SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print(f"\nReview CSV: {review_csv_path}")
    print(f"Baseline Report: {md_path}")
    print(f"Sentinel Experiment: {out_dir / 'module1_sentinel_experiment.md'}")


if __name__ == "__main__":
    main()
