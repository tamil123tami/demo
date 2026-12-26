# TamilNotify — Evaluation Methodology (`EVALUATION_METHODOLOGY.md`)

- **Framework Version:** Phase 8 (`dataset_version=2.0.0`)
- **Updated:** 2026-12-26

This document defines the standardized, reproducible evaluation methodology for TamilNotify. It separates **structural invariant checks**, **reference-based surface MT metrics**, **human native-Tamil quality evaluation**, and **hardware performance benchmarking**, and enforces strict separation between AI-generated unverified references and human-reviewed ground truth.

---

## 1. Core Evaluation Principles

1. **Deterministic Validation != Linguistic Quality:**
   Passing `PlaceholderEngine` or `TranslationValidator` proves only that structural tokens, numbers, URLs, emails, and protected strings survived. A translation can score **100%** on deterministic validation while inverting meaning or suffix case roles (e.g., `"PayFlow, {user_name} க்கு வரவேற்கிறோம்!"`).
2. **chrF++ / BLEU Limitations for Tamil:**
   Tamil is an agglutinative, SOV (Subject–Object–Verb) language with productive case suffixes (`-க்கு`, `-இல்`, `-இலிருந்து`, `-உடன்`). Whitespace BLEU under-credits valid morphological variants, while chrF/chrF++ remain strictly surface-similarity metrics against a single reference string. Neither establishes semantic adequacy, politeness register, or disambiguation.
3. **Strict Provenance Partitioning:**
   `evaluation/metrics.py` partitions all metric aggregations into two isolated buckets:
   - `human_reviewed_metrics` (`reference_provenance == "human_reviewed"`)
   - `ai_generated_unverified_metrics` (`reference_provenance == "ai_generated_unverified"`)

   AI-generated starter reference scores are always tagged **UNVERIFIED** and never presented as human ground truth.

---

## 2. Dataset Design (`datasets/notifications_eval_200.json`)

Generated deterministically via `scripts/build_eval_200_dataset.py` (`dataset_version="2.0.0"`, `200` unique templates):
- **Balanced 8-Domain Stratification (25 items/category):** `ecommerce`, `banking_payments`, `authentication_security`, `shipping_delivery`, `education`, `healthcare_admin`, `travel_booking`, `general`.
- **Structural Diversity:** `short` (`<=70` chars: 145), `medium` (`71–130` chars: 35), `long` (`>130` chars: 20); channels `sms` (84), `push` (60), `email` (56); tones `formal` (139), `friendly` (32), `neutral` (29).
- **Entity & Context Stress Coverage:** `{var}`, `{{var}}`, `${var}`, `%(var)s`, repeated placeholders, URLs containing placeholders, static alphanumeric codes (`TXN99812`, `APT-204`, `PNR8492A`), Indian lakh decimals (`₹1,00,000.50`), `$49.99`, dates/times, brand names (`PayFlow`, `EduPulse`, `MediCarePlus`, `TamilRail`), and polysemous English terms (`stock`, `charge`, `account`, `balance`, `assignment`, `due`, `check-in`, `order`).

---

## 3. Automated Metrics Suite (`evaluation/metrics.py`)

Implemented using `sacrebleu==2.6.0` and backend validators:

| Metric / Check | Implementation | Purpose & Interpretation |
|---|---|---|
| Corpus & Sentence **BLEU** | `sacrebleu.metrics.BLEU(tokenize="13a", effective_order=True)` | Standard word n-gram precision baseline (weak for agglutinative Tamil; must read alongside chrF++). |
| Corpus & Sentence **chrF** | `sacrebleu.metrics.CHRF(word_order=0)` | Character n-gram F-score (`beta=2`); captures root+suffix overlap across Tamil inflections. |
| Corpus & Sentence **chrF++** | `sacrebleu.metrics.CHRF(word_order=2)` | Combines character n-grams with word bigrams (`word_order=2`), balancing Tamil inflection tolerance and phrase order. |
| **Lexical Similarity Proxy** | Cosine over character 3/4-grams (`lexical_similarity_proxy`) | Surface similarity proxy (`0.0–1.0`) documented explicitly as non-neural because `sentence-transformers` (`LaBSE` / `COMET`) is not installed in this offline environment. |
| **Placeholder Preservation** | `PlaceholderEngine` + `placeholder_integrity` check | Verifies exact multiset counts and delimiter syntax across all 4 placeholder syntaxes. |
| **Number & Currency Preservation** | `TranslationValidator` number multiplicity + `₹/$` checks | Detects dropped, extra, altered, or split Indian comma numbers and missing currency symbols. |
| **URL & Email Preservation** | `missing_url`, `missing_email` checks | Detects dropped links, altered addresses, or broken URL path placeholders. |
| **Brand & Static Code Preservation** | `brand_name_altered`, `static_code_altered` checks | Verifies protected brand names and uppercase alphanumeric IDs were not omitted or transliterated. |
| **Tamil Script Validation** | `_TAMIL_CHAR_RE` + untranslated Latin word scanner | Verifies non-empty Tamil Unicode (`\u0B80-\u0BFF`) and flags leaked English words. |

---

## 4. Human Native-Tamil Review Workflow (`evaluation/human_review.py`)

Blank worksheets generated via `scripts/export_review_sheet.py` (saved to [sample_human_review_form.csv](file:///c:/Users/tamil/Desktop/New%20folder/outputs/reviews/sample_human_review_form.csv) and [sample_human_review_form.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/reviews/sample_human_review_form.json)) and scored via `scripts/score_human_reviews.py`.

### 4.1 Evaluation Rubric (1–5 Scale per Dimension)
Reviewers evaluate **8 required dimensions** on every notification:
1. `meaning_preservation` (**Adequacy**): All information transferred without loss or semantic reversal.
2. `grammatical_correctness` (**Grammar**): Valid Tamil morphology, agreement, and SOV structure.
3. `natural_tamil_phrasing` (**Fluency**): Reads like native customer-facing Tamil copy, not translated English.
4. `terminology_consistency` (**Terminology**): Correct domain vocabulary (e.g., `கையிருப்பு` vs `பங்கு`, `ஒப்படைப்பு` vs `வேலை`).
5. `contextual_correctness` (**Context**): Disambiguates polysemous terms (`charge`, `balance`, `due`, `order`) accurately.
6. `tone_appropriateness` (**Tone**): Matches intended register (`formal`, `friendly`, `neutral`) without 1st-person or blaming errors.
7. `placeholder_placement` (**Placeholder Placement**): Slot position and adjacent Tamil case suffix make sense at runtime.
8. `number_currency_preservation` (**Numbers & Currency**): Amounts, currency symbols, dates, and times remain intact.

Scale: `1` Unusable/Wrong → `2` Major error → `3` Understandable/Literal → `4` Accurate, minor polish → `5` Production-ready natural Tamil.

### 4.2 Reviewer Actions & Privacy
- Decisions: `approve`, `correct` (requires `corrected_ta`), `flag_ambiguity`.
- Optional structured notes: `alternative_wording`, `ambiguity_flag`, `terminology_notes`, `error_tags`.
- **Anonymization:** `anonymize_reviewer_id()` hashes any raw reviewer name/email into a stable pseudonym (`rev_<8hex>`) via salted SHA-256 so personal information is never stored in datasets or published reports.
- **Aggregation Outputs (`summarize_human_reviews`):** Computes overall & dimension means, category-level breakdowns, lowest-performing categories sorted ascending, multi-reviewer disagreement (`decision_disagreement_rate`, `score_spread_ge_2_rate`, `mean_pairwise_abs_diff`), and counts of `reviewed_examples` vs `unverified_examples`.

---

## 5. Fair Model Comparison Protocol (`scripts/run_phase8_eval.py`)

To prevent apples-to-oranges benchmarks:
- Both `ai4bharat/indictrans2-en-indic-1B` and `ai4bharat/indictrans2-en-indic-dist-200M` run in **isolated subprocesses** under **identical settings**:
  - Same dataset: `datasets/notifications_eval_200.json` (`200` items)
  - Same protection pipeline: `mask_protected_literals` → `PlaceholderEngine.mask("opaque")` → `IndicTrans2Provider.translate_batch` → `PlaceholderEngine.restore_and_validate` → `restore_protected_literals`
  - Same generation config: `num_beams=5`, `max_length=256`, `use_cache=False`, CUDA `float16`
  - Identical warmed-up GPU batching: `batch_size=4` across all 200 items + stratified `batch_size=1` (`24` items) + CPU `float32` `batch_size=1` (`5` items)
- Captured metrics: load time, warmed total/per-item latency, throughput (`items/sec`), peak GPU VRAM (`torch.cuda.max_memory_allocated`), and process RSS RAM (`psutil`).

---

## 6. Reproducible Commands

```bash
# 1. Regenerate & verify 200-template dataset
.\.venv\Scripts\python.exe scripts\build_eval_200_dataset.py

# 2. Run isolated apples-to-apples Phase 8 benchmark (CUDA + CPU slice)
$env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
.\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models 1b --batch-size 4 --single-slice 24 --cpu-slice 5
.\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models 200m --batch-size 4 --single-slice 24 --cpu-slice 5
.\.venv\Scripts\python.exe scripts\run_phase8_eval.py --models summarize --batch-size 4 --single-slice 24 --cpu-slice 5

# 3. Export blank review sheets & score completed native Tamil reviews
.\.venv\Scripts\python.exe scripts\export_review_sheet.py
.\.venv\Scripts\python.exe scripts\score_human_reviews.py --reviews path\to\completed_reviews.csv --out-summary outputs\reviews\human_score_summary.json
```
