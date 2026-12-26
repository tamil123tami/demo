# TamilNotify Evaluation Datasets Documentation (`docs/DATASET.md`)

This document describes the evaluation datasets in `datasets/`, their metadata schemas, provenance guarantees, and the promotion workflow from `unverified` starter references to native Tamil human-reviewed ground truth.

---

## 1. Datasets Overview

| File | Templates | Categories | Provenance | Purpose |
|---|---:|---|---|---|
| [sample_notifications.json](file:///c:/Users/tamil/Desktop/New%20folder/datasets/sample_notifications.json) | 20 | 6 (`authentication`, `ecommerce`, `fintech`, `healthcare`, `education`, `system`) | No `reference_ta` (English prompts only) | Module 1–4 quick smoke & regression benchmarks |
| [notifications_eval_120.json](file:///c:/Users/tamil/Desktop/New%20folder/datasets/notifications_eval_120.json) | 120 | 6 × 20 (`authentication`, `ecommerce`, `fintech`, `education`, `healthcare`, `general`) | `ai_generated_unverified` (not reviewed per-item) | Priority 5 regression test & legacy 120-item baseline |
| [notifications_eval_200.json](file:///c:/Users/tamil/Desktop/New%20folder/datasets/notifications_eval_200.json) | **200** | **8 × 25** (`ecommerce`, `banking_payments`, `authentication_security`, `shipping_delivery`, `education`, `healthcare_admin`, `travel_booking`, `general`) | `ai_generated_unverified` (`review_status="unverified"`) | **Phase 8 primary reproducible benchmark** generated deterministically via [build_eval_200_dataset.py](file:///c:/Users/tamil/Desktop/New%20folder/scripts/build_eval_200_dataset.py) |

---

## 2. Phase 8 Dataset (`datasets/notifications_eval_200.json`) Coverage

Generated reproducibly with `.\.venv\Scripts\python.exe scripts\build_eval_200_dataset.py`:

- **Total templates:** `200` (0 duplicate IDs, 0 duplicate `source_en`)
- **Categories (25 each):** `ecommerce`, `banking_payments`, `authentication_security`, `shipping_delivery`, `education`, `healthcare_admin`, `travel_booking`, `general`
- **Tones:** `formal` (139), `friendly` (32), `neutral` (29)
- **Lengths:** `short` (`<=70` chars: 145), `medium` (`71–130` chars: 35), `long` (`>130` chars: 20)
- **Channels:** `sms` (84), `push` (60), `email` (56)
- **Linguistic & Engineering Stress Features Covered:**
  - Single, multiple, and **repeated identical placeholders** in one template (e.g., `ecom_003`, `ecom_012`, `bank_007`, `bank_015`, `ship_003`, `trvl_003`)
  - Four placeholder syntaxes (`{var}`, `{{var}}`, `${var}`, `%(var)s`)
  - Indian & foreign currencies (`₹2,500.00`, `₹1,00,000.50`, `$49.99`, `₹{amount}`)
  - Static dates/times and dynamic `{date}`/`{time}` slots
  - Embedded URLs, email addresses, brand names (`PayFlow`, `PayFlow Mall`, `PayFlow Express`, `EduPulse`, `MediCarePlus`, `TamilRail`, `TamilRail Holidays`), and static alphanumeric IDs (`TXN99812`, `PNR8492A`, `AWB99124`, `APT-204`, `HLT-2026`, `INC-402`)
  - Context-dependent polysemous English terms (`stock` inventory vs equity, `charge` fee vs battery, `account` bank vs profile, `balance` cash vs leave days vs metro rides, `assignment` coursework vs workplace task, `due` payment vs library book vs health checkup, `check-in` flight vs clinic vs hotel, `order` ecommerce purchase vs diagnostic scan booking).

---

## 3. Record Schema

Every object in `datasets/notifications_eval_200.json` contains:

| Field | Type | Description |
|---|---|---|
| `id` | `string` | Unique identifier (`<cat_prefix>_<NNN>`) |
| `dataset_version` | `string` | Semantic version (`"2.0.0"`) |
| `category` | `string` | One of the 8 standard Phase 8 domains |
| `channel` | `string` | Target delivery channel (`sms`, `push`, `email`) |
| `tone` | `string` | Intended register (`formal`, `friendly`, `neutral`) |
| `length_bucket` | `string` | `short`, `medium`, or `long` |
| `source_en` | `string` | Original English notification template |
| `reference_ta` | `string` | Starter Tamil reference (or human-promoted Tamil reference) |
| `context` | `string` | Disambiguation note explaining domain/term/polarity intent |
| `placeholders` | `list[str]` | Ordered placeholder names extracted by `PlaceholderEngine` (includes duplicates if repeated) |
| `brand_names` | `list[str]` | Protected brand names expected unchanged in Tamil output |
| `sample_vars` | `dict[str, str]` | Concrete values for all placeholders used for rendering/SMS checks |
| `difficulty_tags` | `list[str]` | Structural & linguistic tags (`long`, `repeated_placeholder`, `currency`, `date_time`, `url`, `email`, `brand_name`, `static_code`, `ambiguous_term`, etc.) |
| `review_status` | `string` | `"unverified"` until approved/corrected by a native Tamil human reviewer (`"human_reviewed"`) |
| `reviewer_status` | `string` | `"none_assigned"` or anonymized reviewer status (`"native_tamil_speaker_verified"`, `"disputed"`) |
| `reference_provenance` | `string` | `"ai_generated_unverified"` vs `"human_reviewed"` |

---

## 4. Provenance & Anti-Contamination Rules

1. **Zero Fabricated Reviewers:** All 200 starter references carry `review_status="unverified"`, `reviewer_status="none_assigned"`, and `reference_provenance="ai_generated_unverified"`.
2. **Strict Separation:** `evaluation/metrics.py` always partitions metric aggregation into **`human_reviewed`** and **`ai_generated_unverified`** subsets. AI-generated reference scores are explicitly marked as **UNVERIFIED**.
3. **Human Promotion:** Only reviews recorded via the Phase 8 human review CSV/JSON workflow (`scripts/export_review_sheet.py` → `scripts/score_human_reviews.py`) with anonymized reviewer IDs (`rev_01`, `rev_02`, ...) can promote an item's `reference_provenance` to `"human_reviewed"`. Personal reviewer names/emails are never stored or published in the dataset.
