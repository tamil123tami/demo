# TamilNotify — Evaluation Audit (`EVALUATION_AUDIT.md`)

- **Audit Date:** 2026-12-26
- **Scope:** Existing evaluation datasets, scripts, reports, baseline logs, and model configurations in the TamilNotify repository (`datasets/`, `scripts/`, `outputs/`, `docs/`, `backend/app/translation/`).

---

## 1. Existing Evaluation Assets Inspected

| Artifact | Path | Purpose & Scope |
|---|---|---|
| 20-Sample Starter Dataset | [sample_notifications.json](file:///c:/Users/tamil/Desktop/New%20folder/datasets/sample_notifications.json) | 20 English templates + `sample_vars` across 6 domain tags (`authentication`, `ecommerce`, `fintech`, `healthcare`, `education`, `system`) |
| 120-Template Eval Dataset | [notifications_eval_120.json](file:///c:/Users/tamil/Desktop/New%20folder/datasets/notifications_eval_120.json) | 120 templates (20 × 6 categories) with starter Tamil reference strings |
| Module 1 Baseline & 200M/1B Scripts | [benchmark_module1.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/benchmark_module1.py), [compare_200m_vs_1b.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/compare_200m_vs_1b.py), [benchmark_batch_latency.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/benchmark_batch_latency.py) | GPU latency, batch-size 8 comparison, and sentinel survival benchmarks on the 20-sample set |
| Module 2 & 4 Eval Scripts | [experiment_module2_hints.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/experiment_module2_hints.py), [eval_module4_known_issues.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/eval_module4_known_issues.py) | Opaque vs type-hinted placeholder comparison (10 items) and validator recall check on known bad 200M/1B outputs |
| 120-Template Metric Runner | [eval_dataset_chrf.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/eval_dataset_chrf.py) | Runs `IndicTrans2Provider` (`1B`), deterministic validation, custom chrF, and custom sentence BLEU |
| Existing Reports | [module1_baseline_report.md](file:///c:/Users/tamil/Desktop/New%20folder/outputs/module1_baseline_report.md), [module1_review.csv](file:///c:/Users/tamil/Desktop/New%20folder/outputs/module1_review.csv), [module1_200m_vs_1b.md](file:///c:/Users/tamil/Desktop/New%20folder/outputs/module1_200m_vs_1b.md), [eval_120_report.md](file:///c:/Users/tamil/Desktop/New%20folder/outputs/eval_120_report.md), [module1_known_issues.md](file:///c:/Users/tamil/Desktop/New%20folder/docs/module1_known_issues.md) | Baseline outputs, performance comparisons, and known linguistic bug logs |

---

## 2. Reference Provenance Findings

### 2.1 AI-Generated vs. Human-Reviewed References
- **`datasets/sample_notifications.json` (20 templates):** Contains **no** `reference_ta` strings and **no** provenance or review status fields.
- **`outputs/module1_review.csv` (20 templates, 200M):** Generated as a human review sheet with `meaning correct`, `sounds natural`, and `my correction` columns, all of which remain **blank / unreviewed**. No external Tamil annotator has completed them.
- **`datasets/notifications_eval_120.json` (120 templates):** Every `reference_ta` string is **AI-generated (`unverified`)**. Per-item metadata does **not** record `review_status`, `reviewer_status`, or `reference_provenance`. Only the report summary in [eval_120_report.md](file:///c:/Users/tamil/Desktop/New%20folder/outputs/eval_120_report.md) notes:
  > *"AI-generated (assistant-authored starter references; not reviewed by a human native Tamil annotator)"*
- **Zero Human-Reviewed References:** Currently, **0 / 120** templates in `datasets/notifications_eval_120.json` and **0 / 20** templates in `outputs/module1_review.csv` have native Tamil speaker verification. Existing chrF (`69.29`) and BLEU (`15.41`) figures in `outputs/eval_120_report.md` must therefore remain labeled **UNVERIFIED**.

---

## 3. Dataset Coverage, Quality, and Schema Gaps

Auditing `datasets/sample_notifications.json` and `datasets/notifications_eval_120.json` surfaced the following concrete issues:

1. **Missing Domain Categories:**
   - Required by production scope: **Shipping & Delivery** and **Travel & Booking** are missing as dedicated categories in `notifications_eval_120.json` (`authentication`: 20, `ecommerce`: 20, `education`: 20, `fintech`: 20, `general`: 20, `healthcare`: 20). Shipping notices are mixed inside `ecommerce`, and travel/booking notices are absent.
2. **Missing Notification Length Diversity:**
   - In `notifications_eval_120.json`, **0 / 120** English templates exceed 100 characters (`len(source_en) > 100 == 0`). All items are short single-line notifications; there are **no multi-sentence or long-form email/push notifications**.
3. **Missing `neutral` Tone Coverage:**
   - `notifications_eval_120.json` contains **102 `formal`**, **18 `friendly`**, and **0 `neutral`** templates.
4. **Cross-Dataset Overlap / Duplication:**
   - While internal normalized deduplication inside `notifications_eval_120.json` finds 0 exact collisions, two sources overlap verbatim with `sample_notifications.json`:
     - `auth_password_reset` (`sample_notifications.json`) ↔ `auth_03` (`notifications_eval_120.json`)
     - `health_appointment_confirmed` (`sample_notifications.json`) ↔ `health_01` (`notifications_eval_120.json`)
   - Several other `120` items are shortened rewrites of the 20-item baseline (`auth_01`/`auth_otp`, `ecom_01`/`ecom_order_shipped`, `ecom_05`/`ecom_cart_reminder`, `fin_01`/`fintech_payment_success`, `fin_02`/`fintech_refund_processed`, `fin_03`/`fintech_payment_failed`, `fin_04`/`fintech_bill_due`, `edu_01`/`edu_assignment_due`).
5. **Missing Evaluation Metadata:**
   - Items in `notifications_eval_120.json` lack explicit `context`, `placeholders` list, `sample_vars`, `review_status`, `reviewer_status`, `reference_provenance`, `difficulty_tags`, and `length_bucket`.
   - Items test mixed placeholder syntaxes (`{var}`, `{{var}}`, `${var}`, `%(var)s`), but repeated identical placeholders in the same template and brand+URL combinations are sparsely represented.
6. **Ambiguous or Drifting Starter References:**
   - `gen_08`: `"{member_name} joined team {team_name}."` → reference `"{member_name} உங்கள் {team_name} குழுவில் இணைந்தார்."` inserts possessive `"உங்கள்"` ("your") not present in the source.
   - `ecom_04`: `"Order #{order_id} delivered at {time}."` → `"ஆர்டர் #{order_id} {time} மணிக்கு வழங்கப்பட்டது."` assumes `{time}` lacks `"மணிக்கு"` / `"o'clock"` phrasing.
   - `auth_04` / `gen_03` / others: AI-generated references occasionally inject words like `சாதனத்திலிருந்து`, `கணக்கிற்கு`, or `பொருளுக்கு` without noting them as contextual disambiguations, masking true linguistic divergence when compared to IndicTrans2 outputs.

---

## 4. Evaluation Methodology Problems

Inspecting [eval_dataset_chrf.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/eval_dataset_chrf.py), [compare_200m_vs_1b.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/compare_200m_vs_1b.py), and [eval_120_report.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/eval_120_report.json) identified six methodological gaps:

1. **Non-Standard BLEU / chrF Implementations:**
   - `eval_dataset_chrf.py` implements bespoke whitespace-split `compute_sentence_bleu` and zero-whitespace `compute_chrf`, rather than standard corpus-level `sacrebleu` (`BLEU`, `CHRF(word_order=2)` / `chrF++`). Scores are not directly reproducible against external benchmarks.
2. **Incompatible Comparison Conditions (200M vs. 1B):**
   - `module1_200m_vs_1b.md` tested **only 20 sample-substituted strings** at `batch_size=8` calling `IndicTrans2Provider.translate_batch()` directly (no `PlaceholderEngine` or brand protection).
   - `eval_120_report.md` ran **120 placeholder-bearing templates** only on `1B` sequentially (`batch_size=1`, `894.81 ms/item`) via `translate_with_brand_protection()`.
   - Therefore, there was **no apples-to-apples 200M vs. 1B quality + latency + memory comparison** on the full notification template pipeline.
3. **Validation Pass Rate Conflated With Quality:**
   - `eval_120_report.json` reports `validation_pass_rate: 100.0%` on `1B`, yet `auth_04` inside that very output reads `"PayFlow, {user_name} க்கு வரவேற்கிறோம்!"` (incorrectly attaching Tamil dative suffix `-க்கு` to `{user_name}` instead of `PayFlow`, reversing the welcome target). Deterministic validation checks structural invariants only — **it does not measure grammatical or semantic adequacy**.
4. **No Automated Entity Breakdown in Summary Metrics:**
   - `eval_120_report.json` collapses number/currency, URL/email, brand/static-code, and Tamil script validation into a single `validation_pass_rate` boolean instead of reporting per-dimension preservation rates.
5. **No Systematic Error Taxonomy or Human Scoring Pipeline:**
   - Known linguistic errors were recorded manually in [module1_known_issues.md](file:///c:/Users/tamil/Desktop/New%20folder/docs/module1_known_issues.md) for 7 templates, without structured error categorization across all items or a reproducible human scoring aggregation workflow (mean scores, category breakdown, lowest-performing categories, reviewer disagreement).
6. **Provider Context Limitation:**
   - `IndicTrans2Provider` receives `context` in `translate()`/`translate_batch()` solely for logging/audit; IndicTrans2 cannot condition beam search directly on `tone` or `glossary` without external post-editing, Translation Memory, or future LLM/constrained decoding. Measuring where raw IndicTrans2 fails on `tone` and `glossary` is essential.

---

## 5. Preserved Historical Results (Accurately Labeled)

Existing historical outputs in `outputs/` are preserved unmodified for traceability, with their constraints documented explicitly:

- [outputs/module1_200m_vs_1b.md](file:///c:/Users/tamil/Desktop/New%20folder/outputs/module1_200m_vs_1b.md): 20 instantiated sentences (`sample_vars` substituted before translation, no placeholder tags), warmed-up CUDA `batch_size=8` on RTX 4050 Laptop GPU (`200M`: `154.67 ms/item`, `827.01 MB` VRAM; `1B`: `248.14 ms/item`, `2534.46 MB` VRAM).
- [outputs/eval_120_report.md](file:///c:/Users/tamil/Desktop/New%20folder/outputs/eval_120_report.md): 120 templates on `indictrans2-en-indic-1B`, sequential (`batch_size=1`), `894.81 ms/item`, `2181.91 MB` VRAM, `100.0%` placeholder & validator pass rate, **UNVERIFIED** AI-reference `chrF=69.29`, `BLEU=15.41` (non-sacrebleu custom implementation).
- [outputs/module4_known_issues_eval.json](file:///c:/Users/tamil/Desktop/New%20folder/outputs/module4_known_issues_eval.json): Verified `TranslationValidator` catches dropped `refund`, wrong `stock`→`பங்கு`, wrong `assignment`→`வேலையை`, altered brand `PayFlow`, altered code `TXN99812`, and `₹`→`ரூபாய்` currency warnings, while confirming semantic inversions (`auth_welcome`, `fintech_bill_due`, `fintech_payment_failed`) require human review (`pending_review`).
