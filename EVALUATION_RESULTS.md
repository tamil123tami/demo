# TamilNotify — Phase 8 Evaluation Results (`EVALUATION_RESULTS.md`)

> [!IMPORTANT]
> **Provenance & Verification Notice:**
> - **Human-Reviewed Examples:** `0 / 200` (no native-speaker human review submissions have been collected yet).
> - **Unverified Examples:** `200 / 200` (`reference_provenance="ai_generated_unverified"`).
> - **All BLEU, chrF, chrF++, and lexical similarity numbers below are UNVERIFIED** starter-reference measurements. Human scoring sheets are generated and ready in [sample_human_review_form.csv](file:///c:/Users/tamil/Desktop/New%20folder/outputs/reviews/sample_human_review_form.csv) and [sample_human_review_form.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/reviews/sample_human_review_form.json).

---

## 1. Experimental Configuration

- **Dataset:** `datasets/notifications_eval_200.json` (`dataset_version="2.0.0"`, `200` templates across 8 categories × 25)
- **Models Evaluated:**
  - `ai4bharat/indictrans2-en-indic-1B` (default)
  - `ai4bharat/indictrans2-en-indic-dist-200M` (fast/lightweight option)
- **Hardware:** NVIDIA GeForce RTX 4050 Laptop GPU (`6140.5 MB` total VRAM, ~`5080 MB` free before process), 16-core Intel CPU (`15.7 GB` system RAM), Windows 11, Python `3.12.13`, PyTorch `2.14.1+cu126`, `sacrebleu==2.6.0`
- **Generation Settings:** `num_beams=5`, `max_length=256`, `use_cache=False`, CUDA `float16` (CPU `float32`)
- **Evaluation Commands:**
  ```powershell
  $env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
  .\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models 1b --batch-size 4 --single-slice 24 --cpu-slice 5
  .\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models 200m --batch-size 4 --single-slice 24 --cpu-slice 5
  .\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models summarize --batch-size 4 --single-slice 24 --cpu-slice 5
  ```
- **Raw Output Artifact:** [phase8_comparison_summary.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/phase8/phase8_comparison_summary.json), [indictrans2_1b_200.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/phase8/indictrans2_1b_200.json), [indictrans2_200m_200.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/phase8/indictrans2_200m_200.json)

---

## 2. Human-Reviewed vs. Unverified Metric Summary

### 2.1 Human-Reviewed Split (`reference_provenance="human_reviewed"`)
- **Reviewed Examples:** `0`
- **Unverified Examples:** `200`
- **Human Quality Scores (Adequacy / Fluency / Grammar / Terminology / Context / Tone):** `N/A — awaiting native Tamil reviewer annotations` (framework implemented and tested in [human_review.py](file:///c:/Users/tamil/Desktop/New%20folder/evaluation/human_review.py)).

### 2.2 AI-Generated Reference Split (`reference_provenance="ai_generated_unverified"`, **UNVERIFIED**)

| Metric (200 Templates, `batch_size=4`) | IndicTrans2 `1B` | IndicTrans2 `200M` | Notes |
|---|---:|---:|---|
| **Sample Count (`unverified`)** | 200 | 200 | Identical templates & masking |
| **Corpus BLEU (`sacrebleu`, unverified)** | **51.59** | 50.95 | Reference-based unverified |
| **Corpus chrF (`sacrebleu`, unverified)** | 65.23 | **65.25** | Surface character F-score |
| **Corpus chrF++ (`sacrebleu`, unverified)** | **60.73** | **60.73** | Character + word bigram (`word_order=2`) |
| **Lexical Similarity Proxy (unverified)** | 0.6456 | **0.6473** | Non-neural char 3/4-gram cosine |
| **Placeholder Preservation Rate** | 99.0% (198/200) | 99.0% (198/200) | 1B: `bank_009`, `bank_012`; 200M: `trvl_005`, `gen_017` |
| **Number & Currency Preservation Rate** | 99.0% | **100.0%** | 1B corrupted `bank_003` & dropped `bank_012` `{amount}` |
| **URL & Email Preservation Rate** | 95.5% (191/200) | 95.5% (191/200) | Both split `{var}` inside URLs (6 items) + dropped 3 static URLs |
| **Brand & Static Code Preservation Rate** | 99.5% (199/200) | **100.0%** (200/200) | 1B dropped static code `APT-204` in `hlth_003` |
| **Tamil Unicode Script Valid Rate** | **100.0%** | **100.0%** | Non-empty `\u0B80-\u0BFF` present on all outputs |
| **Deterministic Validator Pass Rate (0 hard errors)** | 93.5% (187/200) | **94.5%** (189/200) | Hard structural errors only; does not imply clean Tamil |

---

## 3. Category-Level Breakdown (25 Items per Category, UNVERIFIED Refs)

| Category | 1B BLEU / chrF++ | 200M BLEU / chrF++ | 1B Pass% | 200M Pass% | Key Structural Risk Observed |
|---|---:|---:|---:|---:|---|
| `ecommerce` | **58.69 / 64.59** | 58.49 / **65.72** | 96.0% | 96.0% | `stock` → `பங்கு`; URL+placeholder `ecom_003` split |
| `authentication_security` | **51.25 / 64.48** | 49.65 / 63.46 | **96.0%** | 92.0% | `auth_008` URL `{token}` split; `auth_002` `-க்கு` on `{user_name}` |
| `education` | **53.84 / 62.61** | 52.12 / 61.83 | 96.0% | 96.0% | `assignment` → `பணி`/`வேலை`; `edu_006` book "must be paid" |
| `healthcare_admin` | **51.58 / 61.38** | 49.68 / 59.82 | 92.0% | **96.0%** | `hlth_003` `APT-204` dropped (1B); `scan order` → `வரிசை` |
| `travel_booking` | 49.91 / 60.24 | **50.80 / 61.24** | **92.0%** | 88.0% | `trvl_005` dropped `{booking_id}` (both); `Pass balance` transliterated |
| `general` | **48.69** / 59.58 | 48.55 / **59.70** | 96.0% | 96.0% | `gen_007` neuter/1st-person verb; `gen_020` battery `கட்டணம்` (1B) |
| `shipping_delivery` | 50.19 / 54.86 | **50.67 / 56.18** | 96.0% | 96.0% | Literal calque `டெலிவரிக்கு வெளியே!` on `ship_002` |
| `banking_payments` | **42.74 / 56.99** | 42.30 / 56.96 | 84.0% | **96.0%** | Lowest category: `bank_003` URL/number tag collision on 1B; dropped slots |

---

## 4. Model Performance Comparison (`1B` vs. `200M`)

### 4.1 Hardware, Memory, Latency & Throughput Summary

| Benchmark Metric | IndicTrans2 `1B` | IndicTrans2 `200M` | Notes |
|---|---:|---:|---|
| **GPU Model Load Time (ms)** | 5,097.10 ms | **2,111.61 ms** | Cached local HF safetensors (`HF_HUB_OFFLINE=1`) |
| **GPU Warmed `batch_size=4` Total (200 items)** | 115,051.46 ms | **66,225.06 ms** | CUDA `float16`, `num_beams=5`, `use_cache=False` |
| **GPU Warmed `batch_size=4` Latency / Item** | 575.26 ms | **331.13 ms** | ~1.74× faster on `200M` |
| **GPU Warmed `batch_size=4` Throughput** | 1.738 items/s | **3.020 items/s** | Identical dataset & masking pipeline |
| **GPU Peak VRAM (`batch_size=4`)** | 2,529.83 MB | **803.17 MB** | `200M` uses ~3.15× less peak VRAM |
| **GPU `batch_size=1` Latency (24-item slice)** | 606.90 ms/item | **574.51 ms/item** | Stratified 24-item slice |
| **CPU `batch_size=1` Load Time (`float32`, 5 items)** | 500.48 ms | **421.16 ms** | Post-OS page cache warm |
| **CPU `batch_size=1` Latency (`float32`, 5 items)** | 12,353.13 ms/item | **3,492.15 ms/item** | `1B` is ~3.54× slower on CPU (`0.081` vs `0.286` items/s) |
| **CPU Process Peak RSS (`float32`)** | 4,117.43 MB | **1,479.34 MB** | `1B` `float32` needs >4 GB RAM |

> [!WARNING]
> **6 GB VRAM Batch-Size Constraint Observed:**
> During initial testing at `batch_size=8` on RTX 4050 (`6140.5 MB` total, ~`5080 MB` free after Windows desktop allocation), long multi-sentence templates (e.g., `ecom_003`) combined with `use_cache=False`, `num_beams=5`, and `vocab_size≈122k` triggered `CUDACachingAllocator` retries/OOM when running `200M` after `1B` in a single process. Running each model in an isolated process at **`batch_size=4`** completed reliably (1–2 transient PyTorch allocator retries cleanly recovered without failing any item).

---

## 5. Error Analysis Across All 10 Categories

Automated diagnostics flagged **35 / 200 items** (`56` annotations) on `1B` and **36 / 200 items** (`57` annotations) on `200M`. Notice these automated patterns underestimate subtle fluency/grammar errors; human native-Tamil review is still required for full coverage.

| Error Category | 1B Count | 200M Count | Observed Verbatim Example (`ID` → `EN` / Actual Model Output) |
|---|---:|---:|---|
| `wrong_grammatical_structure` | 14 | 15 | **`edu_022` (1B):** `"Leave balance: {days} medical days remaining for term {term}."` → `"விடுப்பு இருப்பு: {days} காலத்திற்கு மீதமுள்ள மருத்துவ நாட்கள் {term}."` (scrambles `{days}` & `{term}` clauses) |
| `placeholder_placement_problem` | 11 | 11 | **`bank_009` (1B):** `"Yay {user_name}! You earned ₹{cashback}..."` → `"நீங்கள் இன்று ₹{cashback}..."` (dropped `{user_name}`); **`trvl_005` (both):** dropped `#{booking_id}` |
| `ambiguous_english_source` | 10 | 11 | **`hlth_017` / `edu_006` / `auth_025`:** Polysemous English (`order`, `due`, `charge`, `balance`, `stock`) misrouted due to lack of model-side sense control |
| `incorrect_domain_terminology` | 7 | 9 | **`ecom_002` (both):** `"before stock runs out"` → `"...பங்கு முடிவதற்கு முன்பே..."` (uses equity `பங்கு` instead of `கையிருப்பு`); **`edu_001`:** `assignment` → `பணியைச்` (1B) / `வேலையைச்` (200M) |
| `currency_or_number_error` | 6 | 4 | **`bank_003` (1B):** `"₹1,840.00 ... ₹150.00"` → `"₹ <https://payflow.in/bills500>"` (tag collision dropped both amounts); **`trvl_016`:** `"₹ 499.00"` inserted space |
| `incorrect_meaning` | 4 | 4 | **`edu_006` (1B):** `"Library book {book_title} is due on {due_date}."` → `"நூலகப் புத்தகம் {book_title} {due_date} இல் செலுத்தப்பட வேண்டும்."` ("must be PAID" instead of returned!) |
| `incorrect_tamil_suffix` | 1 | 0* | **`auth_002` (1B):** `"Welcome to PayFlow, {user_name}!"` → `"PayFlow, {user_name} க்கு வரவேற்கிறோம்!"` (welcomes *to* `{user_name}`; **200M** also did this + `வரவேற்கிறேன்`) |
| `literal_translation` | 1 | 1 | **`ship_002` (both):** `"Out for delivery!"` → `"டெலிவரிக்கு வெளியே!"` (word-for-word calque instead of `"டெலிவரிக்குப் புறப்பட்டுள்ளது"`) |
| `brand_name_corruption` | 1 | 0 | **`hlth_003` (1B):** Dropped protected static code `APT-204` (`static_code_altered`), while all brand names (`PayFlow`, `EduPulse`, `MediCarePlus`, `TamilRail`) stayed 100% intact |
| `wrong_formality` | 1 | 2 | **`gen_007` (both):** `"{member_name} joined ... Welcome {member_name}!"` → `"...இணைந்தது. வரவேற்கிறேன் {member_name}!"` (neuter `இணைந்தது` + 1st-person singular `வரவேற்கிறேன்`) |

*\*Note: `auth_002` on 200M (`"PayFlow, {user_name} க்கு வரவேற்கிறேன்!"`) attached `-க்கு` to `{user_name}` AND used `வரவேற்கிறேன்` (`wrong_formality` triggered; regex required `வரவேற்கிறோம்`).*

---

## 6. Prioritized Engineering Improvement List

1. **P0 — Fix URL + Placeholder Masking Order (`missing_url` on 1B & 200M):**
   Extract/mask complete URLs *containing* path placeholders (e.g. `https://mall.payflow.in/orders/{order_id}`) **atomically as a single entity** (or run placeholder restoration on URL+path tokens cleanly) so `IndicProcessor` cannot split `/orders` and `{order_id}` with spaces, and fix `IndicProcessor` URL-tag + comma-number tag collisions (`bank_003`: `<https://payflow.in/bills500>`). Fixing this alone eliminates ~7–9 of the 13 validation failures on `1B` and `200M`.
2. **P0 — Native Tamil Human Review Campaign (200 Templates):**
   Distribute [sample_human_review_form.csv](file:///c:/Users/tamil/Desktop/New%20folder/outputs/reviews/sample_human_review_form.csv) to ≥2 native Tamil speakers, collect 1–5 scores + `corrected_ta`, compute inter-reviewer disagreement via `scripts/score_human_reviews.py`, and promote verified ground truth before making any production translation-quality claim.
3. **P1 — Repeated Placeholder & Dropped Entity Retry Guard:**
   When `PlaceholderEngine` or `TranslationValidator` catches dropped slots (`bank_009`, `bank_012`, `trvl_005`, `gen_017`, `hlth_003`), automatically fall back to type-hinted masking (`strategy="hinted"`), smaller chunked sentences, or flag cleanly via HTTP `422` / `pending_review`.
4. **P1 — Context-Aware Disambiguation via Glossaries / Translation Memory / LLM Reranker:**
   Raw `IndicTrans2` ignores `category`/`tone` metadata, causing systematic failures on polysemous words (`due`, `stock`, `assignment`, `charge`, `balance`, `order`). Integrate verified `human_reviewed` corrections into project Translation Memory and evaluate a constrained/prompted LLM fallback behind `TranslationProvider` where `category`/`tone` can be conditioned directly.
5. **P2 — Cross-Lingual Semantic Evaluation (`LaBSE` / `COMET`):**
   Once optional dependencies (`sentence-transformers`) are permitted online, integrate `LaBSE` / `COMET` alongside human ratings and `sacrebleu` chrF++.

---

## Evaluation Limitations & Future Work

### Native Tamil Human Validation — Pending

The Phase 8 evaluation compares IndicTrans2 1B and IndicTrans2 200M across 200 notification templates using automated metrics and deterministic validation.

**Current status:**
- 200 templates evaluated for each model.
- Automated BLEU, chrF and chrF++ metrics collected.
- Placeholder, number, currency, URL, email, brand and static-code preservation evaluated.
- Automated error analysis performed across 10 diagnostic categories.
- No native Tamil human reviews have been collected yet (`0/200`).

**Important:** All generated reference translations and automated translation-quality scores are currently classified as `ai_generated_unverified`. BLEU and chrF scores must not be interpreted as proof of human-level Tamil translation quality.

### Future Work
- Collect reviews from native Tamil speakers.
- Evaluate grammatical correctness, fluency, meaning preservation and contextual accuracy.
- Compare human-rated translation quality between IndicTrans2 1B and 200M.
- Incorporate reviewer corrections into the evaluation dataset.
- Reassess model selection using human evaluation results.

Human validation is intentionally deferred to a future development phase. The existing review forms and scoring scripts are retained for later use.
