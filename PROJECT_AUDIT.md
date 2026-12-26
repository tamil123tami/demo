# TamilNotify — Repository Audit (`PROJECT_AUDIT.md`)

- **Audit Date:** 2026-12-26
- **Scope:** Phase 1 full inspection of tracked repository files, architecture, test suite, README claims vs. actual implementation, bugs, security gaps, and phased roadmap alignment.
- **Observed Baseline Test Run (this audit, `RUN_MODEL_TESTS` unset):** `76 passed, 17 skipped, 1 warning in 80.28s` (`PYTHONPATH=backend .\.venv\Scripts\pytest.exe backend\tests -v`). Real IndicTrans2-1B model tests (`17` items gated in `backend/tests/conftest.py`) were skipped in this fast run and must be run explicitly with `$env:RUN_MODEL_TESTS = "1"`.

---

## 1. Existing Architecture

The repository is organized as a multi-package localization platform targeting Tamil product notifications:

```text
├── backend/
│   ├── alembic/                    # Alembic config + 0001_initial_schema.py (8 tables)
│   └── app/
│       ├── api/routes.py           # FastAPI REST endpoints (/health, /api/v1/*)
│       ├── core/security.py        # Single static X-API-Key dependency
│       ├── database/
│       │   ├── models.py           # ORM: User, Project, Template, TemplateVersion,
│       │   │                       #   Translation, TranslationReview, GlossaryTerm, TranslationJob
│       │   └── session.py          # Engine/session setup + init_db() schema upgrades/seeding
│       ├── intelligence/
│       │   ├── context.py          # ContextAnalyzer, NotificationContext, tone & disambiguation
│       │   ├── glossary.py         # Suffix-tolerant glossary matching + brand/static-code masking
│       │   ├── glossary_service.py # DB-backed GlossaryManager CRUD
│       │   └── translation_memory.py # Exact/fuzzy TM with antonym/negation & placeholder guards
│       ├── placeholders/parser.py  # PlaceholderEngine ({var}, {{var}}, ${var}, %(var)s)
│       ├── schemas/api.py          # Pydantic v2 request/response schemas
│       ├── templates/service.py    # TemplateManager + versioning, stale tracking, approve/reject, render
│       ├── translation/
│       │   ├── base.py             # Abstract TranslationProvider + TranslationResult
│       │   ├── indictrans2.py      # IndicTrans2Provider (1B default / 200M FAST_MODEL, RLock, comma-number guard)
│       │   └── postprocess_fix.py  # Colon-aytham restoration & Indian comma-number repair
│       ├── ui/index.html           # Legacy standalone HTML/JS review console (served at GET /)
│       ├── validation/validator.py # TranslationValidator (errors vs warnings, UCS-2 SMS/Push/Email rules)
│       └── main.py                 # FastAPI lifespan (single model load) + mounts /app/ if built
├── cli/                            # HTTP CLI client (`tamil-notify`) wrapping REST endpoints
├── sdk/python/                     # Standalone `tamil-notify-sdk` (`TamilNotifyClient`, `render_template`)
├── frontend/                       # React 19 + TypeScript + Vite + Tailwind v4 SPA (built to frontend/dist/)
├── datasets/                       # sample_notifications.json (20) & notifications_eval_120.json (120)
├── scripts/ & outputs/             # IndicTrans2 benchmarks & eval scripts/reports
├── docs/                           # INTEGRATION.md, PROJECT_STATUS.md, module1_known_issues.md
├── Dockerfile & docker-compose.yml # CPU container & FastAPI + PostgreSQL Compose definitions
└── .github/workflows/tests.yml     # GitHub Actions workflow running backend/tests
```

**Current Translation Request Flow:**
1. FastAPI authenticates `X-API-Key` against `TAMIL_NOTIFY_API_KEY`.
2. `TemplateManager.translate_and_save` resolves context + active DB/inline glossary rules (`ContextAnalyzer` + `GlossaryManager`).
3. If `use_tm=True`, `TranslationMemory.find_best_match` searches existing non-stale `approved` translations (checking antonym/opposite pairs, negation mismatches, and placeholder multiset equality).
4. On TM miss, `translate_with_brand_protection` masks brands & static alphanumeric codes (e.g., `TXN99812`), then `PlaceholderEngine` masks placeholders as non-colliding `<ID901+>` tags.
5. `IndicTrans2Provider.translate_batch` acquires a `threading.RLock`, atomically masks comma-grouped numbers (`<ID1500+>`), runs `IndicProcessor` + model inference (`use_cache=False`), restores comma numbers, and applies Tamil post-processing (`normalize_tamil_postprocess`).
6. `PlaceholderEngine.validate` restores and verifies placeholder integrity (`422` on HTTP `/translate` if corrupted).
7. `TranslationValidator.validate` separates hard `errors` from soft `warnings`, saving the record as `pending_review`.

---

## 2. Working Functionality (Verified in Code & Tests)

The following capabilities are implemented and covered by passing tests in the `76 passed` non-model suite (and model tests gated under `RUN_MODEL_TESTS=1`):

- **IndicTrans2 Provider & Post-Processing (`backend/app/translation/`):**
  - `ai4bharat/indictrans2-en-indic-1B` default (`FAST_MODEL = 200M`), CUDA/CPU selection, thread-safe `RLock` around load/inference, single startup load via FastAPI `lifespan`.
  - Source-aware colon restoration (`ஃ` -> `:`) and comma-number protection/merging (`₹2,500.00`, `₹1,00,000.50`) verified in `test_module1_postprocess_fix.py`.
- **Placeholder Engine (`backend/app/placeholders/parser.py`):**
  - Strict scanner parsing `{var}`, `{{var}}`, `${var}`, `%(var)s`; rejects malformed braces (`TemplateSyntaxError`); masks above existing `<IDk>` spans (`min_start_id=901`); allows SOV reordering and adjacent Tamil suffixes; strips accidental spaces after currency symbols; rejects missing, duplicated, or altered placeholders (`test_module2_placeholders.py`, `test_priority2_channels_multisyntax.py`).
- **Context Analyzer, Brand/Code Masking & DB Glossary (`backend/app/intelligence/`):**
  - Structured `NotificationContext` normalization (`category`, `notification_type`, `tone`, `description`, `glossary`) and ambiguous term annotations (`account`, `charge`, `balance`, `stock`, `assignment`).
  - Brand and static alphanumeric code (`TXN99812`, `ORD-5520`) masking during translation and validation (`test_module3_context_glossary.py`, `test_module4_validation.py`).
  - SQLite-backed `GlossaryManager` CRUD via `/api/v1/glossary` (`GET`, `POST`, `PUT`, `DELETE`).
- **Translation Memory (`backend/app/intelligence/translation_memory.py`):**
  - Exact and fuzzy similarity matching across `approved` translations, always saving reused hits as `pending_review`, with guards rejecting negation mismatches, `to`/`from` swaps, opposite pairs (`successful`/`unsuccessful`, `credited`/`debited`, `enabled`/`disabled`), and mismatched placeholder multisets (`test_priority3_translation_memory.py`).
- **Deterministic Validation (`backend/app/validation/validator.py`):**
  - Separates `errors` vs `warnings` while forcing initial `status="pending_review"`: empty output, `U+FFFD`, Tamil script presence, placeholders, URLs, emails, text & numeric dates, times (`8:00 PM`, `10:30 AM`), static numbers, currencies, brands, static codes, line breaks, glossary stem matches, formal pronoun checks (`நீ`/`உன்` warning), and channel limits (UCS-2 SMS parts on rendered `sample_vars`, Push title/body, Email subject/body).
- **Versioning, Review Lifecycle & Runtime Rendering (`backend/app/templates/service.py`):**
  - SQLite storage with immutable `TemplateVersion` records, auto-marking old translations `is_stale=True` when English text/subject changes, brand-change revalidation back to `pending_review`, superseding prior `approved` translations on new approval per `(template, version, target_language, channel)`, blocking approval when stale or failing validation, and strict single-pass `render_template` blocking missing variables (`test_module5_6_templates_db.py`).
- **REST API, React SPA, Legacy HTML UI, CLI & SDK:**
  - FastAPI REST routes (`test_module7_api.py`), legacy HTML UI (`GET /`) and compiled React+TS+Tailwind SPA (`GET /app/` — `DashboardPage`, `TemplateEditorPage`, `PreviewPage`, `ManagementPage`), CLI commands (`create`, `list`, `translate`, `approve`, `preview`, `fetch`, `glossary`, `sync`, `check`), standalone `tamil-notify-sdk` (`TamilNotifyClient` + `render_template`), and `scripts/eval_dataset_chrf.py` (`test_priority4_sdk_cli_examples.py`, `test_priority5_enterprise_eval_migrations.py`, `test_priority6_frontend_mount.py`).

---

## 3. Incomplete Functionality (Code & README vs. Target Requirements)

### A. Multi-Tenancy, Users & Project Isolation (Partially Stubbed)
- `User`, `Project`, `Template.project_id`, and `GlossaryTerm.project_id` exist in ORM models (`models.py`) and Alembic (`0001_initial_schema.py`), and `GET/POST /api/v1/projects` exist, **but**:
  - `User` has no endpoints, authentication linkage, or management.
  - `TemplateManager`, `GlossaryManager`, `TranslationMemory`, and all template/translation/glossary/job/dashboard API routes neither accept nor filter by `project_id`; all templates and glossary terms default to `project_id=NULL`.
  - `GlossaryTerm` uniqueness constraint `uq_glossary_term_category` only covers `(source_term_lower, category)` without `project_id`, preventing two projects from owning separate overrides for the same term/category.

### B. Translation Pipeline & Context Usage
- `IndicTrans2Provider.translate_batch` does **not** use `context` (`tone`, `category`, `description`, `glossary`) during translation — it only records `context` in `TranslationResult.metadata`. Linguistic issues documented in `docs/module1_known_issues.md` (e.g., `"Welcome to PayFlow, {user_name}"` address direction, `"bill is due"` -> `"about to be paid"`) remain unmitigated at inference time and depend on human review (`IndicTrans3` / `LLMProvider` alternatives remain unimplemented).
- Creating, editing, toggling, or deleting glossary rules via `/api/v1/glossary` does **not** trigger revalidation of existing translations (unlike `brand_names` updates in `TemplateManager.update_template`).
- `TranslationMemory.find_best_match` does not verify that `brand_names` match between the source template and candidate template before reusing an approved translation.

### C. API & Validation Endpoints
- Missing standalone validation endpoints (`POST /api/v1/validate` or `POST /api/v1/translations/{id}/validate`).
- Missing `PUT/DELETE /api/v1/projects/{id}` and template `project_id` filtering.
- No rate limiting on expensive synchronous/asynchronous GPU endpoints (`/translate`, `/translate-async`).
- No `CORSMiddleware` configuration for decoupled browser origins.

### D. Python SDK & CLI Gaps vs. Phase 7
- SDK package is `tamil_notify_sdk` exposing `TamilNotifyClient`, not `from tamilnotify import TamilNotify`.
- `TamilNotifyClient.translate(identifier, ...)` only translates existing server templates by ID/key; there is no `client.translate(text=..., category=...)` method/response object matching Phase 7's developer ergonomics, nor a `validate` method or project/job wrappers.
- CLI (`cli/tamil_notify_cli/main.py`) lacks a `validate` subcommand and `edit`/`reject`/`jobs`/`projects` subcommands.

### E. React Dashboard (`frontend/src/`) Gaps vs. Phase 6
- Currently has 4 tabs (`Dashboard`, `Template Editor`, `Preview`, `Translations & Glossary`).
- **Missing UI features:** Project management & active project switcher, Async translation jobs queue/status viewer (`/translate-async`, `/jobs`), Translation Memory search inspector, inline highlighted placeholder tokens inside source/Tamil text (currently shows only a badge summary above the textarea), template deletion button, and dedicated API key / settings screen.

### F. Database Migrations & PostgreSQL Verification
- `init_db()` runs `Base.metadata.create_all()` + ad-hoc `ALTER TABLE` helpers (`_ensure_column`) instead of Alembic upgrades.
- Live PostgreSQL execution and `alembic upgrade head` against PostgreSQL have **not** been tested (`psql` not installed locally).

### G. Evaluation Ground Truth & Documentation Drift (`README.md`)
- `datasets/notifications_eval_120.json` `reference_ta` strings are AI-generated (explicitly noted in `outputs/eval_120_report.md`), so reported `chrF=69.29` and `BLEU=15.41` are **UNVERIFIED** without native Tamil speaker review.
- Missing `.env.example` in repo root.
- `README.md` omits `frontend/`, `sdk/python/`, `examples/`, `backend/alembic/` from **Project Structure**; omits `/api/v1/projects`, `/translate-async`, `/api/v1/jobs`, `/api/v1/translation-memory/search`, `/api/v1/dashboard/stats`, and `/app/` from API docs; omits CLI `sync`/`check`; documents Windows PowerShell setup only (no Linux/macOS, hardware/VRAM sizing, SDK examples, or Contribution Guidelines).

---

## 4. Critical Bugs

1. **CI Pipeline Fails on Clean Checkout (`frontend/dist` Missing):**
   - `.github/workflows/tests.yml` installs Python dependencies and immediately runs `python -m pytest backend/tests -v` without running `npm install && npm run build` in `frontend/`.
   - `.gitignore` excludes `frontend/dist/`, while `backend/tests/test_priority6_frontend_mount.py` unconditionally asserts `assert dist_index.exists()`. Clean CI runs will fail unless `frontend/` is built in the workflow (or the test skips/handles missing build artifacts cleanly).
2. **Broken Docker + PostgreSQL Dependency Packaging (`Dockerfile` & `pyproject.toml`):**
   - `docker-compose.yml` configures `DATABASE_URL: postgresql+psycopg://...`, and `Dockerfile` installs dependencies parsed from `pyproject.toml`.
   - `pyproject.toml` does **not** include `psycopg` (or `psycopg[binary]`) or `alembic`, so the Compose `api` container will crash on startup (`ModuleNotFoundError: No module named 'psycopg'`).
   - `Dockerfile` also fails to build or copy `frontend/dist` (leaving `/app/` unmounted inside Docker) and lacks a container `HEALTHCHECK`.
3. **PostgreSQL SQL Error in `_ensure_column` (`backend/app/database/session.py:86`):**
   - `_ensure_column(engine, "translations", "tm_hit", "BOOLEAN NOT NULL DEFAULT 0")` emits `DEFAULT 0` on an integer-incompatible `BOOLEAN` column if upgrading an older PostgreSQL table. PostgreSQL requires `DEFAULT FALSE`.
4. **Glossary Edits Leave Invalidated Translations `approved` (`backend/app/api/routes.py`):**
   - `PUT /api/v1/glossary/{term_id}` and `DELETE /api/v1/glossary/{term_id}` mutate glossary rules without revalidating existing translations, allowing previously approved runtime translations to silently violate updated glossary policy.
5. **Static Number Validation Checks Membership Instead of Multiplicity (`backend/app/validation/validator.py:293`):**
   - `for num in _NUMBER_RE.findall(src_static): if num not in tgt_static:` misses dropped repeated numbers (e.g., `"2 items in 2 boxes"` -> Tamil with only one `2`).

---

## 5. Security Concerns

1. **No Per-Project Authorization or Tenant Isolation (`backend/app/core/security.py`, `routes.py`):**
   - A single global `TAMIL_NOTIFY_API_KEY` grants full read/write/delete/approve/runtime access across all templates, projects, glossaries, and jobs.
2. **No Rate Limiting (`routes.py`):**
   - `/api/v1/templates/{id}/translate` and `/translate-async` trigger heavy GPU/CPU model inference (`IndicTrans2-1B`) with no request throttling or concurrency queue bounds beyond the blocking `RLock`.
3. **Missing `.env.example` & CORS Policy:**
   - No `.env.example` guides safe local secret setup; no configurable `CORS` origin allowlist exists for hosted decoupled frontends.
4. **Database Error Leakage Risk in Unhandled Exceptions / Background Jobs:**
   - `_run_translation_job` stores raw `str(exc)` in `TranslationJob.error_message`, which is returned verbatim via `GET /api/v1/jobs/{job_id}`; ensure tracebacks/DB connection strings are sanitized if DB/provider errors occur.

---

## 6. Missing Tests

- **CI Clean-Checkout Test:** Frontend build integration before pytest in `.github/workflows/tests.yml`.
- **PostgreSQL Live DB & Alembic Execution:** `alembic upgrade head`, `_ensure_column` PostgreSQL DDL syntax, and end-to-end API tests against PostgreSQL.
- **Multi-Tenant Project Isolation & Auth Scoping:** Tests verifying API key scoping per project, template/glossary isolation across projects, and `403`/`404` on cross-project access.
- **Glossary Update Revalidation:** Test confirming that updating/deactivating/creating a glossary term revalidates existing translations and demotes violated `approved` translations to `pending_review`.
- **Validation Edge Cases:** Repeated static numbers count mismatch, standalone `/validate` endpoint tests, and malformed multi-syntax edge cases (`{123}`, nested braces across `{{var}}` and `${var}`).
- **Rate Limiting & Async Job Failure Paths:** Concurrent job failures, `429 Too Many Requests` checks, and sanitized error messages.
- **SDK Standalone Package & Error Tests:** Testing `pip install -e sdk/python` without `backend` on `sys.path`, `TamilNotifyAPIError` handling across 401/404/422/429/503, and Phase 7 high-level `translate()` signature if added.
- **Docker Container Build & Healthcheck Verification:** Automated build and `docker compose` smoke test in a Docker-enabled environment.

---

## 7. Recommended Implementation Order (Phases 2–11)

1. **Phase 2 & 3 (Translation Quality, Post-Processing & Placeholder Hardening):**
   - Preserve `{var_name}` + multi-syntax parsing rigor, add repeated-number count checks and brand-parity check in `TranslationMemory`, deduplicate placeholder regexes into shared constants, and cleanly document/handle tone & context guidance limits.
2. **Phase 4 & 5 (API Hardening, DB Migrations & Revalidation):**
   - Fix `_ensure_column` PostgreSQL `BOOLEAN` default (`FALSE`), add `psycopg[binary]` & `alembic` to `pyproject.toml`, wire glossary CRUD updates to revalidate affected translations, add `POST /api/v1/validate` & `/api/v1/translations/{id}/validate`, add per-project API key/tenant scoping, CORS config, and in-memory rate limiting on translation routes.
3. **Phase 6 (React Dashboard Completion):**
   - Add Project selector/management, Async Jobs monitor, inline placeholder highlighting, Template deletion, and API Settings/TM Inspector cleanly on top of the existing 4-page React+TS+Tailwind app.
4. **Phase 7 (SDK & CLI Completion):**
   - Expose clean `tamilnotify` / `TamilNotify` ergonomics alongside backward-compatible `TamilNotifyClient`, add ad-hoc `translate(text=..., category=...)`, add CLI `validate`, `edit`, `reject`, `projects`, and `jobs` commands with explicit exit codes.
5. **Phase 8 & 9 (Comprehensive Tests & Evaluation Transparency):**
   - Fix `.github/workflows/tests.yml` (add `frontend` build + new unit/isolation/rate-limit/glossary-revalidation tests), maintain strict `RUN_MODEL_TESTS=1` separation, and ensure human-review workflow / unverified labeling is preserved on all AI-seeded datasets.
6. **Phase 10 & 11 (Docker, `.env.example` & Full README Rewrite):**
   - Update `Dockerfile` (multi-stage build including `frontend/dist`, `psycopg[binary]`, `HEALTHCHECK`), add `.env.example`, test what the environment supports (marking PostgreSQL/Docker honestly if unavailable locally), and rewrite `README.md` with Linux/macOS/Windows setup, architecture diagram, hardware specs, SDK/CLI/API guides, evaluation methodology, and honest status matrix.
