# TamilNotify — System Architecture

## Table of Contents

- [1. High-Level System Architecture](#1-high-level-system-architecture)
- [2. Frontend Architecture](#2-frontend-architecture)
- [3. FastAPI Backend Architecture](#3-fastapi-backend-architecture)
- [4. English-to-Tamil Translation Pipeline](#4-english-to-tamil-translation-pipeline)
- [5. IndicTrans2 Model Integration](#5-indictrans2-model-integration)
- [6. Placeholder Protection and Restoration](#6-placeholder-protection-and-restoration)
- [7. Glossary Integration & Entity Protection](#7-glossary-integration--entity-protection)
- [8. Translation Memory](#8-translation-memory)
- [9. Database and Version Management](#9-database-and-version-management)
- [10. API Authentication & Multi-Tenant Isolation](#10-api-authentication--multi-tenant-isolation)
- [11. Deterministic Validation Workflow](#11-deterministic-validation-workflow)
- [12. Human Review & Promotion Workflow](#12-human-review--promotion-workflow)
- [13. Docker Deployment Architecture](#13-docker-deployment-architecture)

---

## 1. High-Level System Architecture

TamilNotify is structured as an API-first notification localization platform rather than a stateless text translator. Every request passes through project-scoped authentication, immutable English source versioning, multi-stage placeholder and brand protection, AI translation or Translation Memory lookup, deterministic validation, and a mandatory `pending_review` human verification gate before runtime delivery.

```mermaid
flowchart LR
    Dev["Developer / Application"] -->|"HTTP X-API-Key"| API["FastAPI Backend"]
    UI["React Dashboard (/app) & Static Console (/)"] -->|"X-API-Key"| API
    SDK["Python SDK (tamilnotify) & CLI (tamil-notify)"] -->|"X-API-Key"| API

    API --> Auth["Auth & Tenant Isolation"]
    API --> Rate["Per-Project Sliding Rate Limiter"]
    API --> TM["Translation Memory"]
    API --> Pipeline["9-Stage Translation Pipeline"]

    Pipeline --> IT2["IndicTrans2 Provider (1B / 200M)"]
    Pipeline --> Val["Deterministic Validator"]
    API --> DB["SQLAlchemy ORM (SQLite / PostgreSQL)"]
    DB --> PG["pg_data / .db Persistence"]
```

---

## 2. Frontend Architecture

Two browser interfaces are served directly by the backend:

1. **React + TypeScript + Tailwind Developer Dashboard (`frontend/`, served at `/app/`):**
   - Built with React 19, Vite 6, TypeScript, Tailwind CSS v4, and Vitest.
   - Centralized typed client in [api.ts](frontend/src/services/api.ts) and interfaces in [api.ts](frontend/src/types/api.ts).
   - Views orchestrated in [App.tsx](frontend/src/App.tsx):
     - **Dashboard** (`DashboardPage.tsx`): live project KPIs, validation failure count, recent activity, and async job summary.
     - **Projects & Keys** (`ProjectsPage.tsx`): project creation, switching, hashed API key generation (one-time plaintext display), key rotation, and revocation.
     - **Templates** (`TemplatesPage.tsx`): template list, search, category/channel/stale filters, creation, deletion, and detail selection.
     - **Translation Editor** (`TemplateEditorPage.tsx`): English/Tamil side-by-side comparison, category/tone/context metadata, placeholder & protected-entity highlighting, edit/validate/approve/reject controls, and version history.
     - **Async Jobs** (`JobsPage.tsx`): enqueue async translation jobs, inspect queued/running/completed/failed states, view results, and retry failures.
     - **Translation Memory** (`MemoryPage.tsx`): similarity search over approved project translations.
     - **Glossary** (`GlossaryPage.tsx`): CRUD over project/global Tamil stems with revalidation feedback.
     - **Preview & Runtime** (`PreviewPage.tsx`): SMS/Push/Email rendered preview cards and runtime endpoint testing.
   - API keys are held in component memory only and never hardcoded or persisted in `localStorage`.

2. **Minimal HTML/JS Review Console ([index.html](backend/app/ui/index.html), served at `/`):**
   - Dependency-free single HTML page for quick local smoke review when no Node build is running.

---

## 3. FastAPI Backend Architecture

Implemented in [main.py](backend/app/main.py) and [routes.py](backend/app/api/routes.py):

- **Application Lifespan:** Creates the SQLAlchemy engine, runs `init_db(engine)` (table creation + backward-compatible column checks + default project & baseline glossary seeding), attaches `SlidingWindowRateLimiter`, and loads the `IndicTrans2Provider` model once into `app.state.provider`.
- **Exception Handling:** Unhandled exceptions return `HTTP 500 {"detail": "Internal server error."}` without exposing tracebacks or connection URLs. Endpoint-level errors scrub PostgreSQL/SQLite DSNs, `tn_live_`, and `hf_` tokens via `_sanitize_error_message()`.
- **CORS:** Strict origin whitelist configured via `TAMIL_NOTIFY_CORS_ORIGINS` (`allow_credentials=False`, wildcard `*` stripped).
- **Probes:**
  - `GET /health/live` (unauthenticated liveness check)
  - `GET /health/ready` (unauthenticated readiness check validating `SELECT 1` DB connectivity and loaded model state, returning `200` or `503`)
  - `GET /health` (authenticated health check reporting active model name)

---

## 4. English-to-Tamil Translation Pipeline

Implemented explicitly in [pipeline.py](backend/app/translation/pipeline.py) (`TranslationPipeline.run`):

```mermaid
flowchart TD
    S1["1. Input Validation & Brace Syntax Check"] --> S2["2. ContextAnalyzer (Category, Tone, Glossary, Ambiguity)"]
    S2 --> S3["3. Brand & Static Code Masking ({__lit_k__})"]
    S3 --> S4["4. Placeholder Masking (<ID901+>)"]
    S4 --> S5["5. TranslationProvider Inference (IndicTrans2 + Comma Protection)"]
    S5 --> S6["6. Placeholder & Brand/Code Restoration"]
    S6 --> S7["7. Tamil Post-Processing (Colon Aytham & Split Number Fix)"]
    S7 --> S8["8. Deterministic Validation (Errors vs Warnings)"]
    S8 --> S9["9. Persisted with status = pending_review"]
```

Both notification `content` and optional `subject` (for `push` / `email` channels) execute Stages 3–7 consistently before Stage 8 validates both together.

---

## 5. IndicTrans2 Model Integration

Implemented in [indictrans2.py](backend/app/translation/indictrans2.py):

- **Default Model:** `ai4bharat/indictrans2-en-indic-1B` (`IndicTrans2Provider.DEFAULT_MODEL`)
- **Fast Option:** `ai4bharat/indictrans2-en-indic-dist-200M` (`IndicTrans2Provider.FAST_MODEL`)
- **Device & Precision:** Auto-selects `cuda` (`float16`) when available, falling back to `cpu` (`float32`).
- **Concurrency Safety:** `translate()` and `translate_batch()` serialize access via `threading.RLock()` because `IndicProcessor` uses an internal multiprocessing/threading queue and PyTorch CUDA generation shares device memory.
- **Compatibility & Comma-Number Protection:**
  - Uses `use_cache=False`, `num_beams=5`, `max_length=256` (`transformers` >= 4.45 `<5.0.0` `EncoderDecoderCache` compatibility with IndicTrans2's custom `modeling_indictrans.py`).
  - `_protect_comma_numbers()` masks comma-grouped numbers (`2,500.00`, `1,00,000.50`) as high-range `<ID1500+>` tags before `IndicProcessor.preprocess_batch()` so `IndicProcessor._URL_PATTERN` does not split decimals across tokens.
  - [postprocess_fix.py](backend/app/translation/postprocess_fix.py) repairs IndicTrans2's `ः` -> Tamil `ஃ` colon artifact strictly up to the count of non-time source colons, preserving genuine Tamil `ஃ` words (`எஃகு`, `அஃது`, `ஃபோன்`).

---

## 6. Placeholder Protection and Restoration

Implemented in [parser.py](backend/app/placeholders/parser.py) (`PlaceholderEngine`):

- Supports `{var_name}` (default) and `ALL_PLACEHOLDER_SYNTAXES`: `{var}`, `{{var}}`, `${var}`, `%(var)s`.
- Rejects malformed braces, empty names, whitespace inside braces, and unbalanced delimiters with `TemplateSyntaxError`.
- Assigns sentinel tags starting at `<ID901>` (or `max(existing_id_tags) + 100`) so user variables cannot collide with `IndicProcessor` entity tags (`<ID1..n>`) or `_protect_comma_numbers()` tags (`<ID1500+>`).
- Tolerates IndicTrans2 bracket spacing variations (`[ID 901]`, `<ஐடி 901>`), restores original delimiters, removes spurious whitespace between `₹`/`$`/`€`/`£` and adjacent variables when the source had none, and validates exact multiset parity and unexpected/unrestored tags while permitting valid Tamil SOV reordering and Tamil case suffixes adjacent to variables.

---

## 7. Glossary Integration & Entity Protection

Implemented in [glossary.py](backend/app/intelligence/glossary.py), [glossary_service.py](backend/app/intelligence/glossary_service.py), and [context.py](backend/app/intelligence/context.py):

- **Protected Literals:** `mask_protected_literals()` replaces explicit `brand_names` (e.g. `PayFlow`) and detected `STATIC_CODE_RE` tokens (e.g. `TXN99812`, `ORD-5520`) outside URLs/emails/placeholders with `{__lit_k__}` before `PlaceholderEngine` masks them, preventing Tamil transliteration.
- **Database & Inline Glossaries:** `glossary_terms` stores project-scoped and category-scoped rules (`source_term`, `allowed_tamil_stems`, `preferred_tamil`, `is_active`). `ContextAnalyzer` merges DB rules (with category precedence over `global`) and per-request overrides.
- **Flag-Only Matching:** Glossary checking tolerates Tamil word-boundary prefixes and inflectional suffixes (`missing_glossary_term` warning) without silently rewriting neural model output. Changing or deleting a glossary term triggers transactional revalidation of affected templates and demotes newly failing `approved` translations back to `pending_review`.

---

## 8. Translation Memory

Implemented in [translation_memory.py](backend/app/intelligence/translation_memory.py):

- Strictly project-scoped (`Template.project_id == project_id`) and queries **only** `approved`, non-stale (`is_stale=False`) historical translations.
- **Two-Stage Lookup:**
  1. **Exact Match:** Normalized English source + subject hash + channel/placeholder signature match.
  2. **Fuzzy Match:** Jaccard token similarity >= `tm_threshold` (default `0.85`) guarded against opposite-polarity pairs (`successful`/`unsuccessful`, `credited`/`debited`, `enabled`/`disabled`, `to`/`from`, `failed`/`succeeded`), brand mismatches, and placeholder signature mismatches.
- **Review Safety:** Even on a `100%` TM hit (`tm_hit=True`), the newly created translation record still starts in `pending_review`.

---

## 9. Database and Version Management

Models defined in [models.py](backend/app/database/models.py), session/dialect logic in [session.py](backend/app/database/session.py), and migrations in [backend/alembic/versions/](backend/alembic/versions/):

- **Tables:** `users`, `projects`, `project_api_keys`, `templates`, `template_versions`, `translations`, `translation_reviews`, `glossary_terms`, `translation_jobs`.
- **Versioning & Staleness:**
  - `Template` tracks `current_version`, `content_hash`, and current metadata.
  - Modifying `content` or `subject` creates a new immutable `TemplateVersion` row (`v2`, `v3`, ...) and marks all prior translations for that template as `is_stale = True`.
  - Modifying `brand_names` revalidates active translations transactionally and returns them to `pending_review`.
- **Migrations:** Alembic migrations (`0001_initial_schema.py`, `0002_multi_tenant_api_keys.py`) plus dialect-aware `_ensure_column()` support SQLite (`sqlite:///./tamil_notify.db` default) and PostgreSQL (`postgresql+psycopg://...`).

```mermaid
stateDiagram-v2
    [*] --> pending_review: Translate / TM Hit / Edit
    pending_review --> approved: Approve (only if validation_passed and not is_stale)
    pending_review --> rejected: Reject
    approved --> pending_review: Brand change or Glossary invalidation failing checks
    approved --> stale: Source English content/subject updated (new TemplateVersion)
    pending_review --> stale: Source English content/subject updated
    approved --> superseded: Another translation approved for same (template, version, channel)
```

---

## 10. API Authentication & Multi-Tenant Isolation

Implemented in [security.py](backend/app/core/security.py):

- **Project-Scoped Keys (`tn_live_...`):** Stored exclusively as lowercase SHA-256 hex digests (`key_hash`) alongside display `key_prefix`. Supports creation (plaintext returned once), atomic rotation (`POST .../rotate`), and revocation (`POST .../revoke`).
- **Bootstrap Admin Key (`TAMIL_NOTIFY_API_KEY`):** Scopes operations strictly to the `"default"` project and is required to create new tenants (`POST /api/v1/projects`) or list/create users (`/api/v1/users`).
- **Tenant Boundary:** Every template, glossary query, TM lookup, job query, preview, validation, and runtime fetch filters strictly by `auth.project_id`. Cross-project IDs return `404` rather than leaking existence.
- **Fail Closed:** If both `TAMIL_NOTIFY_API_KEY` is unset and zero rows exist in `project_api_keys`, requests fail with `503`.

---

## 11. Deterministic Validation Workflow

Implemented in [validator.py](backend/app/validation/validator.py):

- Separates **hard errors** (`errors`, blocking approval via `ApprovalBlockedError`) from **soft warnings** (`warnings`, surfaced to human reviewers):
  - **Hard Errors:** `empty_output`, `unicode_replacement_char`, `missing_tamil_unicode`, `placeholder_integrity`, `subject_placeholder_integrity`, `missing_or_altered_number`, `duplicated_or_extra_number`, `missing_currency`, `missing_url`, `missing_email`, `missing_numeric_date`, `missing_or_corrupted_time`, `missing_or_corrupted_date`, `brand_name_altered`, `duplicated_or_extra_brand`, `static_code_altered`, `duplicated_or_extra_static_code`, `line_break_mismatch`, `empty_subject`, `missing_tamil_unicode_subject`.
  - **Soft Warnings:** `currency_symbol_converted`, `missing_glossary_term`, `tone_mismatch`, `ambiguous_context`, `sms_length_exceeded` (checked only when `channel == "sms"` on `sample_vars`-rendered UCS-2 text: `70` chars / `67` concat parts), `push_title_length_exceeded` (`50`), `push_body_length_exceeded` (`150`), `email_subject_length_exceeded` (`78`), `email_body_length_exceeded` (`2000`).
- **Explicit Honesty Metadata:** Validation responses always set `linguistic_quality_verified: False` and `requires_human_review: True`.
- **Runtime Gate:** `POST /api/v1/templates/{identifier}/runtime` retrieves **only** translations with `status == "approved"`, `is_stale == False`, and `validation_passed == True`.

---

## 12. Human Review & Promotion Workflow

1. **In-App Template Review:** Translators/developers edit via `PUT /api/v1/translations/{id}`, verify validation clears errors, and call `POST /api/v1/translations/{id}/approve` or `/reject` (recorded in `translation_reviews`).
2. **Offline Phase 8 Benchmark Review (`evaluation/human_review.py`):** Native Tamil reviewers receive side-by-side CSV/JSON sheets (`outputs/reviews/sample_human_review_form.csv`), rate 8 dimensions on a 1–5 scale, flag ambiguities or supply `corrected_ta`, and run `scripts/score_human_reviews.py` with anonymized `rev_<8hex>` reviewer IDs to compute disagreement metrics and promote `human_reviewed` ground-truth entries cleanly. *(Currently `0/200` Phase 8 benchmark items have been reviewed by native Tamil speakers.)*

---

## 13. Docker Deployment Architecture

Defined in [Dockerfile](Dockerfile) and [docker-compose.yml](docker-compose.yml):

```mermaid
flowchart LR
    Client["Developer / Browser / Swagger UI"] -->|":8000 (HTTP + X-API-Key)"| ApiContainer

    subgraph DockerHost["Docker Compose Network"]
        ApiContainer["api (Python 3.12-slim + CPU PyTorch + Uvicorn + frontend/dist)"]
        DbContainer["db (postgres:16-alpine)"]
        PgVol[("pg_data volume")]
        HfVol[("hf_cache volume")]

        ApiContainer -->|"postgresql+psycopg://...:5432"| DbContainer
        DbContainer --> PgVol
        ApiContainer -->|"/root/.cache/huggingface"| HfVol
    end
```

- `db` runs `pg_isready` every 5s; `api` waits on `db: service_healthy`.
- `api` exposes port `8000`, serves the REST API, Swagger UI (`/docs`), static UI (`/`), and React dashboard (`/app/`), and runs Docker `HEALTHCHECK` against `/health/live`.
- PostgreSQL state persists across restarts via `pg_data`, and Hugging Face model weights persist via `hf_cache`.
