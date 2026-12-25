"""Compare ai4bharat/indictrans2-en-indic-dist-200M vs ai4bharat/indictrans2-en-indic-1B
on the same 20 notification sentences, both with `normalize_tamil_postprocess` active.

Measures:
- Warmed-up batch_size=8 total & per-item latency (ms)
- Peak VRAM at batch_size=8 (MB)
- Side-by-side Tamil outputs for all 20 sentences
"""

from __future__ import annotations

import gc
import json
import re
import sys
import time
import traceback
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def fill_sample_vars(text: str, sample_vars: dict[str, str]) -> str:
    return PLACEHOLDER_RE.sub(lambda m: str(sample_vars.get(m.group(1), m.group(0))), text)


def benchmark_model(model_name: str, texts: list[str], batch_size: int = 8) -> dict:
    provider = IndicTrans2Provider(model_name=model_name)
    if provider.device == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

    print(f"Loading {model_name} on {provider.device} ...")
    provider.load()
    print(f"Loaded {model_name} in {provider.load_time_ms:.1f} ms")

    # Warm up batch_size=8 path before measuring
    _ = provider.translate_batch(texts[:batch_size])

    if provider.device == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()

    outputs: list[str] = []
    t0 = time.perf_counter()
    for i in range(0, len(texts), batch_size):
        chunk = texts[i : i + batch_size]
        res_chunk = provider.translate_batch(chunk)
        outputs.extend(r.translated_text for r in res_chunk)
    if provider.device == "cuda":
        torch.cuda.synchronize()
    total_ms = (time.perf_counter() - t0) * 1000.0

    peak_vram_mb = (
        torch.cuda.max_memory_allocated() / (1024 * 1024)
        if provider.device == "cuda"
        else 0.0
    )
    load_ms = provider.load_time_ms or 0.0

    # Release VRAM completely before next model loads
    del provider
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    return {
        "model_name": model_name,
        "load_time_ms": round(load_ms, 2),
        "batch_size": batch_size,
        "batch8_total_ms": round(total_ms, 2),
        "batch8_per_item_ms": round(total_ms / len(texts), 2),
        "batch8_peak_vram_mb": round(peak_vram_mb, 2),
        "outputs": outputs,
    }


def main() -> None:
    dataset_path = ROOT / "datasets" / "sample_notifications.json"
    out_dir = ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    items = json.loads(dataset_path.read_text(encoding="utf-8"))
    texts = [fill_sample_vars(it["text"], it["sample_vars"]) for it in items]

    res_200m = benchmark_model("ai4bharat/indictrans2-en-indic-dist-200M", texts, batch_size=8)

    try:
        res_1b = benchmark_model("ai4bharat/indictrans2-en-indic-1B", texts, batch_size=8)
    except Exception:
        print("\n=== 1B MODEL FAILED ===")
        traceback.print_exc()
        sys.exit(1)

    rows = []
    for it, en, ta200, ta1b in zip(items, texts, res_200m["outputs"], res_1b["outputs"]):
        rows.append(
            {
                "id": it["id"],
                "category": it["category"],
                "english": en,
                "ta_200m": ta200,
                "ta_1b": ta1b,
            }
        )

    summary = {
        "batch_size": 8,
        "200M": {k: v for k, v in res_200m.items() if k != "outputs"},
        "1B": {k: v for k, v in res_1b.items() if k != "outputs"},
    }

    (out_dir / "module1_200m_vs_1b.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md = [
        "# Module 1 Comparison — IndicTrans2 200M vs 1B (with Postprocess Fix)",
        "",
        "## Warmed-Up Batch Size 8 Performance Summary",
        "",
        "| Metric | `indictrans2-en-indic-dist-200M` | `indictrans2-en-indic-1B` |",
        "|---|---:|---:|",
        f"| Load Time (ms) | {summary['200M']['load_time_ms']} | {summary['1B']['load_time_ms']} |",
        f"| Warmed-up Batch-8 Total (20 items, ms) | {summary['200M']['batch8_total_ms']} | {summary['1B']['batch8_total_ms']} |",
        f"| Warmed-up Batch-8 Per-item (ms) | {summary['200M']['batch8_per_item_ms']} | {summary['1B']['batch8_per_item_ms']} |",
        f"| Peak VRAM at Batch Size 8 (MB) | {summary['200M']['batch8_peak_vram_mb']} | {summary['1B']['batch8_peak_vram_mb']} |",
        "",
        "## Side-by-Side Outputs (20 Notifications)",
        "",
        "| ID | English | 200M (fixed) | 1B (fixed) |",
        "|---|---|---|---|",
    ]
    for r in rows:
        md.append(f"| `{r['id']}` | {r['english']} | {r['ta_200m']} | {r['ta_1b']} |")

    (out_dir / "module1_200m_vs_1b.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n=== 200M vs 1B SUMMARY ===")
    print(json.dumps(summary, indent=2))
    print(f"Saved: {out_dir / 'module1_200m_vs_1b.md'}")


if __name__ == "__main__":
    main()
