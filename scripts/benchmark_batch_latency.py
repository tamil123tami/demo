"""Measure warmed-up single vs batch latency across batch sizes and beam settings."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402


def measure_batches(provider: IndicTrans2Provider, texts: list[str], batch_size: int) -> dict:
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()

    # Measure token count & padding ratio
    t0 = time.perf_counter()
    for i in range(0, len(texts), batch_size):
        chunk = texts[i : i + batch_size]
        _ = provider.translate_batch(chunk)
    torch.cuda.synchronize()
    total_ms = (time.perf_counter() - t0) * 1000.0
    peak_mb = torch.cuda.max_memory_allocated() / (1024 * 1024)
    return {
        "batch_size": batch_size,
        "total_ms": round(total_ms, 2),
        "per_item_ms": round(total_ms / len(texts), 2),
        "peak_vram_mb": round(peak_mb, 2),
    }


def main() -> None:
    baseline = json.loads((ROOT / "outputs" / "module1_baseline_results.json").read_text(encoding="utf-8"))
    texts = [r["english"] for r in baseline["results"]]

    provider = IndicTrans2Provider()
    provider.load()

    # Warm-up BOTH single and batch paths before timing
    _ = provider.translate(texts[0])
    _ = provider.translate_batch(texts[:4])

    print("=== WARMED-UP LATENCY COMPARISON (num_beams=5, use_cache=False) ===")
    results = []
    for bs in [1, 4, 8, 20]:
        res = measure_batches(provider, texts, bs)
        results.append(res)
        print(res)

    # Also test length-sorted batch_size=20 vs unsorted, and num_beams=1 (greedy)
    sorted_texts = sorted(texts, key=len)
    res_sorted_20 = measure_batches(provider, sorted_texts, 20)
    print("sorted_bs20:", res_sorted_20)

    provider_greedy = IndicTrans2Provider(num_beams=1)
    provider_greedy._tokenizer = provider._tokenizer
    provider_greedy._model = provider._model
    provider_greedy._processor = provider._processor
    _ = provider_greedy.translate_batch(texts[:4])
    res_greedy_1 = measure_batches(provider_greedy, texts, 1)
    res_greedy_20 = measure_batches(provider_greedy, texts, 20)
    print("greedy_bs1:", res_greedy_1)
    print("greedy_bs20:", res_greedy_20)


if __name__ == "__main__":
    main()
