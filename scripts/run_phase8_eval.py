"""Reproducible Phase 8 evaluation & model comparison runner (`IndicTrans2 1B` vs `200M`).

Runs BOTH models under identical settings on the exact same dataset:
- Placeholder masking/restoration (`ALL_PLACEHOLDER_SYNTAXES`) + brand/static code protection
- GPU warmed-up `batch_size=8` across the full dataset (quality + latency + throughput + VRAM + RSS RAM)
- GPU warmed-up `batch_size=1` on a stratified 24-item slice (single vs batch scaling)
- CPU `batch_size=1` on a stratified 8-item slice (CPU feasibility benchmark)
- Automated `sacrebleu` BLEU/chrF/chrF++, entity preservation, Tamil script checks, and error classification
- Exports blank CSV & JSON human review forms for native Tamil reviewers
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any

import psutil
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.intelligence.glossary import (  # noqa: E402
    mask_protected_literals,
    restore_protected_literals,
)
from app.placeholders import (  # noqa: E402
    ALL_PLACEHOLDER_SYNTAXES,
    PlaceholderEngine,
    PlaceholderValidationError,
)
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402
from evaluation.error_analysis import classify_prediction_errors, summarize_errors  # noqa: E402
from evaluation.human_review import export_review_csv, export_review_json  # noqa: E402
from evaluation.metrics import evaluate_predictions  # noqa: E402


def _rss_mb() -> float:
    return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)


def _hardware_metadata() -> dict[str, Any]:
    gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    vram_total_mb = (
        round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024), 2)
        if torch.cuda.is_available()
        else 0.0
    )
    vm = psutil.virtual_memory()
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "torch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": gpu_name,
        "gpu_total_vram_mb": vram_total_mb,
        "cpu_processor": platform.processor() or platform.machine(),
        "cpu_logical_cores": os.cpu_count(),
        "system_ram_gb": round(vm.total / (1024**3), 2),
    }


def _translate_items_batched(
    items: list[dict[str, Any]],
    provider: IndicTrans2Provider,
    engine: PlaceholderEngine,
    *,
    batch_size: int,
) -> tuple[list[str], list[float], float]:
    """Translate items with placeholder + brand/code protection using chunked batches."""
    prepared: list[tuple[Any, Any]] = []
    masked_inputs: list[str] = []
    for it in items:
        src = it["source_en"]
        brands = it.get("brand_names", [])
        temp_text, token_map, _ = mask_protected_literals(
            src,
            brand_names=brands,
            protect_static_codes=True,
        )
        masked_ph = engine.mask(temp_text, strategy="opaque")
        prepared.append((masked_ph, token_map))
        masked_inputs.append(masked_ph.masked_text)

    if provider.device == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()

    # Warm-up on a small slice matching batch_size
    warm = masked_inputs[: min(batch_size, len(masked_inputs))]
    _ = provider.translate_batch(warm)

    if provider.device == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()

    hypotheses: list[str] = []
    per_item_latencies: list[float] = []
    t_total_start = time.perf_counter()

    for start in range(0, len(masked_inputs), batch_size):
        chunk_inputs = masked_inputs[start : start + batch_size]
        chunk_meta = prepared[start : start + batch_size]

        t0 = time.perf_counter()
        raw_results = provider.translate_batch(chunk_inputs)
        if provider.device == "cuda":
            torch.cuda.synchronize()
        chunk_ms = (time.perf_counter() - t0) * 1000.0
        per_ms = chunk_ms / len(chunk_inputs)

        for raw_res, (masked_ph, token_map) in zip(raw_results, chunk_meta):
            try:
                ph_res = engine.restore_and_validate(
                    masked_ph, raw_res.translated_text, strict=True
                )
                restored_lit = restore_protected_literals(ph_res.restored_text, token_map)
                hypotheses.append(restored_lit)
            except PlaceholderValidationError as exc:
                hypotheses.append(restore_protected_literals(exc.result.restored_text, token_map))
            per_item_latencies.append(round(per_ms, 2))

    if provider.device == "cuda":
        torch.cuda.synchronize()
    total_ms = (time.perf_counter() - t_total_start) * 1000.0
    return hypotheses, per_item_latencies, total_ms


def _run_model_eval(
    model_name: str,
    short_key: str,
    items: list[dict[str, Any]],
    *,
    batch_size: int,
    single_slice_n: int,
    cpu_slice_n: int,
    out_dir: Path,
) -> dict[str, Any]:
    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)

    # 1. Primary GPU (or default device) full evaluation
    rss_before = _rss_mb()
    print(f"[{short_key}] loading {model_name} on default device (rss={rss_before} MB)...", flush=True)
    provider = IndicTrans2Provider(model_name=model_name)
    provider.load()
    rss_after_load = _rss_mb()
    print(f"[{short_key}] loaded in {provider.load_time_ms:.1f} ms (rss={rss_after_load} MB); translating {len(items)} items at batch_size={batch_size}...", flush=True)

    hyps, item_lats, total_ms = _translate_items_batched(
        items, provider, engine, batch_size=batch_size
    )
    print(f"[{short_key}] finished {len(items)} items in {total_ms:.1f} ms", flush=True)
    peak_vram_mb = (
        round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2)
        if provider.device == "cuda"
        else 0.0
    )
    rss_peak_after_gpu = _rss_mb()

    # Optional batch_size=1 benchmark on stratified slice
    strat_slice: list[dict[str, Any]] = []
    if single_slice_n > 0:
        step = max(1, len(items) // single_slice_n)
        strat_slice = items[::step][:single_slice_n]
        _, _, bs1_total_ms = _translate_items_batched(
            strat_slice, provider, engine, batch_size=1
        )
        bs1_per_item = round(bs1_total_ms / len(strat_slice), 2)
    else:
        bs1_per_item = None

    load_ms = round(provider.load_time_ms or 0.0, 2)
    device_used = provider.device

    del provider
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    # 2. Optional CPU benchmark on small identical slice
    cpu_bench: dict[str, Any] | None = None
    if cpu_slice_n > 0:
        print(f"[{short_key}] running CPU slice ({cpu_slice_n} items)...", flush=True)
        cpu_items = items[:: max(1, len(items) // cpu_slice_n)][:cpu_slice_n]
        cpu_provider = IndicTrans2Provider(model_name=model_name, device="cpu")
        cpu_rss_before = _rss_mb()
        cpu_provider.load()
        cpu_hyps, _, cpu_total_ms = _translate_items_batched(
            cpu_items, cpu_provider, engine, batch_size=1
        )
        cpu_rss_after = _rss_mb()
        cpu_bench = {
            "device": "cpu",
            "dtype": "float32",
            "batch_size": 1,
            "sample_count": len(cpu_items),
            "load_time_ms": round(cpu_provider.load_time_ms or 0.0, 2),
            "total_ms": round(cpu_total_ms, 2),
            "per_item_ms": round(cpu_total_ms / len(cpu_items), 2),
            "throughput_items_per_sec": round(len(cpu_items) / max(cpu_total_ms / 1000.0, 1e-6), 3),
            "rss_before_mb": cpu_rss_before,
            "rss_after_mb": cpu_rss_after,
            "sample_ids": [it["id"] for it in cpu_items],
            "sample_outputs": cpu_hyps,
        }
        del cpu_provider
        gc.collect()

    # 3. Compute metrics & error analysis
    eval_res = evaluate_predictions(items, hyps, latencies_ms=item_lats)
    annotations = []
    for row in eval_res["items"]:
        annotations.extend(classify_prediction_errors(row))
    err_summary = summarize_errors(annotations, total_items=len(items))

    perf = {
        "model_name": model_name,
        "short_key": short_key,
        "device": device_used,
        "dtype": "float16" if device_used == "cuda" else "float32",
        "num_beams": 5,
        "use_cache": False,
        "batch_size": batch_size,
        "sample_count": len(items),
        "load_time_ms": load_ms,
        "warmed_total_ms": round(total_ms, 2),
        "per_item_ms": round(total_ms / len(items), 2),
        "throughput_items_per_sec": round(len(items) / max(total_ms / 1000.0, 1e-6), 3),
        "peak_vram_mb": peak_vram_mb,
        "rss_before_mb": rss_before,
        "rss_after_load_mb": rss_after_load,
        "rss_after_run_mb": rss_peak_after_gpu,
        "batch1_slice_count": len(strat_slice),
        "batch1_slice_per_item_ms": bs1_per_item,
        "cpu_benchmark": cpu_bench,
    }

    report = {
        "dataset_version": items[0].get("dataset_version", "2.0.0") if items else "unknown",
        "model_name": model_name,
        "performance": perf,
        "metrics": eval_res,
        "error_analysis": err_summary,
    }

    out_file = out_dir / f"indictrans2_{short_key}_200.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 8 reproducible evaluation")
    parser.add_argument("--dataset", default=str(ROOT / "datasets" / "notifications_eval_200.json"))
    parser.add_argument("--out-dir", default=str(ROOT / "outputs" / "phase8"))
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--single-slice", type=int, default=24)
    parser.add_argument("--cpu-slice", type=int, default=5)
    parser.add_argument("--models", choices=["1b", "200m", "both", "summarize", "rescore"], default="both")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    if args.limit is not None:
        items = items[: args.limit]

    hw = _hardware_metadata()
    path_1b = out_dir / "indictrans2_1b_200.json"
    path_200m = out_dir / "indictrans2_200m_200.json"

    def _rescore_file(path: Path) -> dict[str, Any]:
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved_hyps = [r["hypothesis_ta"] for r in saved["metrics"]["items"]]
        saved_lats = [r["latency_ms"] for r in saved["metrics"]["items"]]
        eval_res = evaluate_predictions(items, saved_hyps, latencies_ms=saved_lats)
        annotations = []
        for row in eval_res["items"]:
            annotations.extend(classify_prediction_errors(row))
        err_summary = summarize_errors(annotations, total_items=len(items))
        saved["metrics"] = eval_res
        saved["error_analysis"] = err_summary
        path.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return saved

    if args.models == "rescore":
        res_1b = _rescore_file(path_1b)
        res_200m = _rescore_file(path_200m)
    elif args.models in ("1b", "both"):
        res_1b = _run_model_eval(
            IndicTrans2Provider.DEFAULT_MODEL,
            "1b",
            items,
            batch_size=args.batch_size,
            single_slice_n=args.single_slice,
            cpu_slice_n=args.cpu_slice,
            out_dir=out_dir,
        )
    elif path_1b.exists():
        res_1b = json.loads(path_1b.read_text(encoding="utf-8"))
    else:
        res_1b = None

    if args.models in ("200m", "both"):
        res_200m = _run_model_eval(
            IndicTrans2Provider.FAST_MODEL,
            "200m",
            items,
            batch_size=args.batch_size,
            single_slice_n=args.single_slice,
            cpu_slice_n=args.cpu_slice,
            out_dir=out_dir,
        )
    elif args.models != "rescore":
        res_200m = json.loads(path_200m.read_text(encoding="utf-8")) if path_200m.exists() else None

    if res_1b is not None:
        hyps_1b = [r["hypothesis_ta"] for r in res_1b["metrics"]["items"]]
        reviews_dir = ROOT / "outputs" / "reviews"
        export_review_csv(
            items,
            hyps_1b,
            reviews_dir / "sample_human_review_form.csv",
            model_name=IndicTrans2Provider.DEFAULT_MODEL,
        )
        export_review_json(
            items,
            hyps_1b,
            reviews_dir / "sample_human_review_form.json",
            model_name=IndicTrans2Provider.DEFAULT_MODEL,
        )

    if res_1b is not None and res_200m is not None:
        summary_payload = {
            "dataset": str(Path(args.dataset).relative_to(ROOT)),
            "dataset_version": items[0].get("dataset_version", "2.0.0") if items else "unknown",
            "sample_count": len(items),
            "command": f"python scripts/run_phase8_eval.py --batch-size {args.batch_size} --single-slice {args.single_slice} --cpu-slice {args.cpu_slice}",
            "hardware": hw,
            "1B": {
                "performance": res_1b["performance"],
                "human_reviewed_metrics": res_1b["metrics"]["human_reviewed_metrics"],
                "ai_generated_unverified_metrics": res_1b["metrics"]["ai_generated_unverified_metrics"],
                "by_category": res_1b["metrics"]["by_category"],
                "error_summary": {k: v for k, v in res_1b["error_analysis"].items() if k != "examples_by_error_type"},
            },
            "200M": {
                "performance": res_200m["performance"],
                "human_reviewed_metrics": res_200m["metrics"]["human_reviewed_metrics"],
                "ai_generated_unverified_metrics": res_200m["metrics"]["ai_generated_unverified_metrics"],
                "by_category": res_200m["metrics"]["by_category"],
                "error_summary": {k: v for k, v in res_200m["error_analysis"].items() if k != "examples_by_error_type"},
            },
        }
        (out_dir / "phase8_comparison_summary.json").write_text(
            json.dumps(summary_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(summary_payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
