# TamilNotify — Translation Evaluation Overview (`docs/EVALUATION.md`)

**Evaluation Documents:**
- Historical Baseline Audit: [EVALUATION_AUDIT.md](../EVALUATION_AUDIT.md)
- Dataset Spec: [DATASET.md](DATASET.md) (`datasets/notifications_eval_200.json`, v2.0.0)
- Detailed Methodology: [EVALUATION_METHODOLOGY.md](../EVALUATION_METHODOLOGY.md)
- Full Observed Results: [EVALUATION_RESULTS.md](../EVALUATION_RESULTS.md)

---

## Table of Contents

- [1. Critical Quality Limitation](#1-critical-quality-limitation)
- [2. 200-Template Benchmark Dataset](#2-200-template-benchmark-dataset)
- [3. Automated Metrics & Entity Preservation](#3-automated-metrics--entity-preservation)
- [4. IndicTrans2 1B vs. 200M Comparison](#4-indictrans2-1b-vs-200m-comparison)
- [5. Error Analysis Summary (10 Categories)](#5-error-analysis-summary-10-categories)
- [6. Reproducibility Commands & Human Review Workflow](#6-reproducibility-commands--human-review-workflow)

---

## 1. Critical Quality Limitation

> [!IMPORTANT]
> **Native Tamil Human Validation Is Pending (`0 / 200` Reviewed):**
> - All `200` reference Tamil strings in [datasets/notifications_eval_200.json](../datasets/notifications_eval_200.json) are classified strictly as **`ai_generated_unverified`** (`review_status="unverified"`, `reviewer_status="none_assigned"`).
> - Automated metrics (`BLEU`, `chrF`, `chrF++`, surface similarity) and deterministic checks **do not establish native-level Tamil fluency, grammar, register, or contextual meaning**.
> - Generated translations must remain in **`pending_review`** until reviewed by competent Tamil speakers; **`linguistic_quality_verified` must remain `false`** unless backed by human-review evidence.

---

## 2. 200-Template Benchmark Dataset

Generated deterministically via [build_eval_200_dataset.py](../scripts/build_eval_200_dataset.py):
- **200 unique templates** across **8 domains × 25**: `ecommerce`, `banking_payments`, `authentication_security`, `shipping_delivery`, `education`, `healthcare_admin`, `travel_booking`, and `general`.
- Includes `short` (145), `medium` (35), and `long` (20) messages; `formal` (139), `friendly` (32), and `neutral` (29) tones; `{var}`, `{{var}}`, `${var}`, `%(var)s` syntaxes; repeated placeholders; Indian & USD currencies (`₹1,00,000.50`, `₹2,500.00`, `$49.99`); URLs/emails/static IDs (`TXN99812`, `APT-204`, `PNR8492A`); protected brands; and polysemous English terms (`stock`, `charge`, `account`, `balance`, `assignment`, `due`, `check-in`, `order`).

---

## 3. Automated Metrics & Entity Preservation

Implemented in [evaluation/metrics.py](../evaluation/metrics.py) with `sacrebleu==2.6.0`:
- **Corpus & Sentence Metrics:** `BLEU` (`tokenize="13a"`), `chrF` (`word_order=0`), `chrF++` (`word_order=2` — suited for Tamil morphology + phrase ordering), and surface 3/4-gram cosine similarity (`lexical_similarity_proxy`, explicitly documented as non-neural because `sentence-transformers` / `COMET` are not installed).
- **Entity & Script Checks:** Placeholder multiset parity, number multiplicity & currency symbols, URL/email preservation, brand/static-code preservation, and Tamil Unicode (`\u0B80-\u0BFF`) verification.
- **Provenance Separation:** `evaluate_predictions()` partitions `human_reviewed_metrics` (`count=0`) from `ai_generated_unverified_metrics` (`count=200`).

---

## 4. IndicTrans2 1B vs. 200M Comparison

Executed identically on **NVIDIA GeForce RTX 4050 Laptop GPU** (`6140.5 MB` VRAM, ~`5080 MB` free), Windows 11, 16-core Intel CPU (`15.7 GB` RAM), isolated processes, warmed `batch_size=4`, `num_beams=5`, `use_cache=False`, saved in [phase8_comparison_summary.json](../outputs/phase8/phase8_comparison_summary.json):

| Metric (200 Templates) | IndicTrans2 `1B` | IndicTrans2 `200M` | Notes |
|---|---:|---:|---|
| Human-Reviewed / Unverified Items | `0 / 200` | `0 / 200` | No human review collected yet |
| Corpus BLEU *(unverified)* | `51.59` | `50.95` | Against `ai_generated_unverified` refs |
| Corpus chrF / chrF++ *(unverified)* | `65.23 / 60.73` | `65.25 / 60.73` | Surface overlap only |
| Placeholder Preservation | `99.0%` (198/200) | `99.0%` (198/200) | 2 dropped variable slots per model |
| Number & Currency Preservation | `99.0%` | `100.0%` | 1B collided `bank_003` & dropped `bank_012` |
| URL & Email Preservation | `95.5%` (191/200) | `95.5%` (191/200) | URL path placeholders (`/{token}`) split |
| Brand & Static Code Preservation | `99.5%` (199/200) | `100.0%` (200/200) | 1B dropped `APT-204` (`hlth_003`) |
| Tamil Unicode Script Valid | `100.0%` | `100.0%` | Non-empty Tamil script on all 200 |
| Hard Validator Pass Rate (`0 errors`) | `93.5%` (187/200) | `94.5%` (189/200) | Structural pass; does not prove meaning |
| GPU Warmed Latency / Throughput (`bs=4`) | `575.26 ms/item` (`1.738/s`) | `331.13 ms/item` (`3.020/s`) | `200M` is ~1.74× faster |
| GPU Peak VRAM (`bs=4`) | `2,529.83 MB` | `803.17 MB` | `200M` uses ~3.15× less VRAM |
| CPU Latency (`bs=1`, 5 items, `float32`) | `12,353.13 ms/item` | `3,492.15 ms/item` | Peak RSS: `4,117 MB` (`1B`) vs `1,479 MB` (`200M`) |

---

## 5. Error Analysis Summary (10 Categories)

Classified via [error_analysis.py](../evaluation/error_analysis.py) (`1B`: `35/200` flagged items / `56` annotations; `200M`: `36/200` flagged items / `57` annotations):
- **`wrong_grammatical_structure`** (`14` / `15`): Slot reordering issues (`edu_022`) and split URL paths.
- **`placeholder_placement_problem`** (`11` / `11`): Dropped `{user_name}` (`bank_009`), dropped `#{booking_id}` (`trvl_005`), URL path placeholder splitting.
- **`ambiguous_english_source`** (`10` / `11`): Unresolved polysemy without domain conditioning.
- **`incorrect_domain_terminology`** (`7` / `9`): Retail `stock` → `பங்கு` (`ecom_002`), academic `assignment` → `பணி`/`வேலை` (`edu_001`).
- **`currency_or_number_error`** (`6` / `4`): `bank_003` tag collision (`₹ <https://payflow.in/bills500>`) on `1B` and `₹ 499.00` spacing.
- **`incorrect_meaning`** (`4` / `4`): Library book due (`edu_006`) rendered as "must be paid" (`செலுத்தப்பட வேண்டும்`).
- **`incorrect_tamil_suffix`** (`1` / `0*`), **`literal_translation`** (`1` / `1`), **`brand_name_corruption`** (`1` / `0` on `APT-204`), **`wrong_formality`** (`1` / `2`, 1st-person `வரவேற்கிறேன்`).

---

## 6. Reproducibility Commands & Human Review Workflow

```powershell
# Re-run model comparison benchmark (offline cached models)
$env:HF_HUB_OFFLINE = "1"; $env:TRANSFORMERS_OFFLINE = "1"
.\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models 1b --batch-size 4 --single-slice 24 --cpu-slice 5
.\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models 200m --batch-size 4 --single-slice 24 --cpu-slice 5
.\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models summarize --batch-size 4 --single-slice 24 --cpu-slice 5

# Export review worksheets for native Tamil speakers
.\.venv\Scripts\python.exe scripts\export_review_sheet.py

# Aggregate completed human reviews (anonymized rev_<hash> IDs) and promote verified ground truth
.\.venv\Scripts\python.exe scripts\score_human_reviews.py --reviews outputs\reviews\completed_reviews.csv --out-summary outputs\reviews\human_score_summary.json
```
