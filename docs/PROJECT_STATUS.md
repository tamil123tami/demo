# TamilNotify — Project Status & Remaining Roadmap

**Repository:** `https://github.com/tamil123tami/demo.git` (branch `main` synced with `origin/main`)  
**Target Problem:** [TossHack26 Issue #2 — Tamil Notification Template Translation Engine for Developers](https://github.com/tossconf/TossHack26-ProblemStatements/issues/2#issue-4070214107)

---

## Current Environment & Verification Snapshot

- **Python / Runtime:** Python `3.12.13` (`.venv`), `torch==2.14.1+cu126`, `transformers==4.57.6`, `IndicTransToolkit==1.1.1`
- **Hardware:** `NVIDIA GeForce RTX 4050 Laptop GPU` (6 GB VRAM)
- **Database:** SQLite default (`sqlite:///./tamil_notify.db`), PostgreSQL supported via `DATABASE_URL` (**PostgreSQL is untested against a live server**)
- **Automated Tests:** `.venv\Scripts\pytest.exe backend\tests -v` → **`74 passed, 1 warning in 112.08s`** (the single remaining warning is `starlette.testclient` regarding `httpx` / `httpx2`, with 0 warnings from project code)
- **Brand Hygiene:** `PayFlow` / `payflow.in` is used across all code, datasets, tests, docs, scripts, and outputs (`Select-String -Pattern 'tamilpay'` → `0` hits)
- **Local Server:** Running on `http://127.0.0.1:8000` with `IndicTrans2-1B` loaded and `TAMIL_NOTIFY_API_KEY` set for local development

---

## Part 1 — What We Have Completed

### 1. Module 1 — Translation Baseline (`b9692f9`)
- **Files:**
  - `backend/app/translation/base.py` — `TranslationProvider`, `TranslationResult`
  - `backend/app/translation/indictrans2.py` — `IndicTrans2Provider` defaulting to `ai4bharat/indictrans2-en-indic-1B`, with `FAST_MODEL = "ai4bharat/indictrans2-en-indic-dist-200M"`, `use_cache=False` (required for `transformers>=4.48`), and `threading.RLock()` around `load()` and `translate_batch()`
  - `backend/app/translation/postprocess_fix.py` — source-aware colon/aytham (`:` vs `ஃ`) and Indian lakh/comma-number spacing normalizer
  - `datasets/sample_notifications.json` — 20 notification test samples across authentication, e-commerce, fintech, education, healthcare, and system alerts
  - `docs/module1_known_issues.md` — documented linguistic/model failure cases
  - `backend/tests/test_module1_postprocess_fix.py`, `backend/tests/test_module1_translation.py`
  - `scripts/benchmark_batch_latency.py`, `scripts/benchmark_module1.py`, `scripts/compare_200m_vs_1b.py`, `scripts/trace_postprocess.py`
- **Benchmarks (`outputs/module1_200m_vs_1b.md`, warmed-up batch size 8):**
  - **IndicTrans2 1B (default):** `248.14 ms/item`, `2534.46 MB` peak VRAM
  - **IndicTrans2 200M (`FAST_MODEL`):** `154.67 ms/item`, `827.01 MB` peak VRAM
- **Documented Known Issues (not hardcoded-fixed, kept for human review):**
  - `fintech_refund_processed` ("refund" missing), `fintech_bill_due` (says "about to be paid" instead of "must be paid by"), `fintech_payment_failed`, `ecom_cart_reminder` ("stock" as பங்கு), `edu_assignment_due` ("assignment" as job), `fintech_payment_success` (direction ambiguity with `<ID1>`), and `auth_welcome` (`PayFlow, {user_name}` welcoming *to* the user)

### 2. Module 2 — Placeholder Extraction & Protection Engine (`a31fe64`)
- **Files:**
  - `backend/app/placeholders/__init__.py`, `backend/app/placeholders/parser.py` — `PlaceholderEngine`, `PlaceholderValidationError`
  - `backend/tests/test_module2_placeholders.py`
  - `scripts/experiment_module2_hints.py`, `scripts/test_typed_tags_probe.py`
- **Capabilities:**
  - Parses `{var_name}` placeholders (other syntaxes intentionally deferred per scope decision)
  - Masks variables with non-colliding `<ID901+>` tokens above `IndicProcessor`'s entity range (`<ID1>`+ for numbers/URLs/emails)
  - Restores both `<IDk>` and transliterated `<ஐடிk>` forms back to `{var_name}`
  - Preserves zero space between currency symbols (`₹`, `$`, `€`, `£`) and placeholders when the English source has no space
  - Permits natural SOV reordering and Tamil grammatical suffixes attached to placeholders
  - Rejects translations with missing, duplicated, changed, or unrestored placeholders via `PlaceholderValidationError`
- **1B Experiment (`outputs/module2_opaque_vs_hinted_report.md`):**
  - Opaque tags: `10/10` token survival, `4/10` sentence correctness
  - Minimal hinted tags: `10/10` token survival, `6/10` sentence correctness

### 3. Module 3 & Module 4 — Context Intelligence, Glossary, Validation & Brand/Code Masking (`26b043c` + Module 3 completion)
- **Files:**
  - `backend/app/intelligence/__init__.py`, `backend/app/intelligence/context.py` — `NotificationContext`, `AnalyzedContext`, `ContextAnalyzer` (`category`, `notification_type`, `tone`: `formal`/`friendly`/`neutral`, `description`, inline `glossary` overrides, and `AMBIGUOUS_TERMS` disambiguation metadata)
  - `backend/app/intelligence/glossary_service.py` — `GlossaryManager` CRUD backed by DB `glossary_terms` (`global` + category-specific overrides)
  - `backend/app/intelligence/glossary.py` — suffix-tolerant required glossary checks, brand masking (`PayFlow`), and static alphanumeric code masking (`TXN99812`, `ORD-5520`) without treating ordinary words or plain numbers as codes
  - `backend/app/validation/__init__.py`, `backend/app/validation/validator.py` — `TranslationValidator` (including formal `tone_mismatch` warning check)
  - `backend/tests/test_module3_context_glossary.py`, `backend/tests/test_module4_validation.py`
  - `scripts/eval_module4_known_issues.py`, `outputs/module4_known_issues_eval.json`
- **Capabilities:**
  - Seeds the 3 baseline global glossary terms (`refund`, `stock`, `assignment`) once into `glossary_terms` (and safely upgrades legacy SQLite/DB columns in `init_db`)
  - Forwards `AnalyzedContext` through `PlaceholderEngine` into `TranslationProvider` and stores `context_used` on each `Translation`
  - Exposes `/api/v1/glossary` CRUD endpoints, `Glossary Terms (Module 3)` UI panel + tone/context controls in `backend/app/ui/index.html`, and CLI `glossary list|add|delete` + context flags on `create`/`translate`
  - Returns separated `errors` (blocking approval) and `warnings` (non-blocking review alerts) and keeps every machine translation in `status="pending_review"`
  - Checks: empty output & valid Tamil Unicode, placeholder integrity, preserved numbers, currency symbols, dates, times (`8:00 PM`, `10:30 AM`), URLs, emails, line breaks, brand & static code preservation, suffix-tolerant glossary terms (flag-only, no blind auto-replace), formal-tone informal-pronoun warning, and UCS-2 Unicode SMS length limits (`70` chars single part, `67` chars per subsequent part — checked **only** when `channel == "sms"` on `sample_vars`-rendered text)

### 4. Modules 5 & 6 — Template Management, Versioning & SQLite/DB Storage (`e6d0314`)
- **Files:**
  - `backend/app/database/__init__.py`, `backend/app/database/session.py`, `backend/app/database/models.py` — SQLAlchemy 2.0 ORM tables: `Template`, `TemplateVersion`, `Translation`, `TranslationReview`
  - `backend/app/templates/__init__.py`, `backend/app/templates/renderer.py` (`SafeTemplateRenderer`, `render_template`, `MissingVariableError`), `backend/app/templates/service.py` (`TemplateManager`)
  - `backend/tests/test_module5_6_templates_db.py`
- **Capabilities:**
  - Template CRUD and search
  - Immutable English `TemplateVersion` history; editing source English text creates a new version and sets `is_stale=True` on prior Tamil translations
  - Brand-list changes trigger re-validation on existing translations and return them to `pending_review`
  - Persists `channel`, `validation_errors`, and `validation_warnings` per translation
  - Human review actions (`approve`, `edit`, `reject`): edits re-run validation; approval is blocked while validation errors exist; approving a translation marks any prior active approved translation for the same `(template, version, language, channel)` as `superseded`
  - Safe runtime variable substitution (`render_template`) rejects missing variables with `MissingVariableError`, and runtime lookup serves only approved, non-stale translations

### 5. Module 7 — FastAPI REST API (`eb8af37`)
- **Files:**
  - `backend/app/main.py` — FastAPI app with single-load `lifespan` model initialization (no per-request reload)
  - `backend/app/api/__init__.py`, `backend/app/api/routes.py`
  - `backend/app/schemas/__init__.py`, `backend/app/schemas/api.py`
  - `backend/app/core/__init__.py`, `backend/app/core/security.py` — `API_KEY_ENV_VAR = "TAMIL_NOTIFY_API_KEY"`, `APIKeyHeader(name="X-API-Key", auto_error=False)`, fail-closed `503` when unset, `401` on `hmac.compare_digest` mismatch
  - `backend/tests/test_module7_api.py`, `outputs/module7_e2e_1b_response.json`
- **Capabilities & Verification:**
  - Endpoints for template CRUD & search, `/translate`, manual edit, approve, reject, `/preview` (with sample values), and runtime fetch
  - Returns clean HTTP `422` when `/translate` hits placeholder preservation errors or when `/preview` / runtime fetch has missing variables
  - Thread-safe concurrent GPU translation verified with 5 parallel requests on real IndicTrans2-1B
  - Tests use temporary isolated databases (never mutating `tamil_notify.db`)

### 6. Minimal Preview Console UI & Developer CLI (`bc024a2`)
- **Files:**
  - `backend/app/ui/index.html` — plain HTML/JS console served at `GET /` (user enters `X-API-Key` in UI; zero secrets hardcoded)
  - `cli/tamil_notify.py`, `cli/tamil_notify_cli/__init__.py`, `cli/tamil_notify_cli/main.py`
  - `backend/tests/test_module7_ui_cli.py`
- **UI Features:** list/create templates, translate, view English & Tamil side-by-side rendered with sample values, edit, approve, reject, and inspect validation errors, warnings, and stale status
- **CLI Commands:** `create`, `list`, `translate`, `approve`, `preview`, `fetch`

### 7. Documentation & Repo Configuration (`3b76d60`, `92abeb2`)
- `pyproject.toml`, `.gitignore` (excludes `.venv`, model caches, `tamil_notify.db`)
- `README.md` covering architecture, setup, benchmarks, endpoints, CLI, UI, and tests
- `docs/module1_known_issues.md`

---

## Part 2 — What Still Needs To Be Done

The items below cover the remaining scope from the full 12-module roadmap and TossHack26 deliverables, ordered from highest to lowest priority.

### Priority 1 — Complete Module 3 (Context Intelligence & Glossary Management)
- [x] **Database-backed `glossary_terms` table + API/UI:** Implemented `GlossaryTerm`, `GlossaryManager`, `/api/v1/glossary` CRUD endpoints, UI Glossary panel, and CLI `glossary` commands.
- [x] **Rich `NotificationContext` handling:** Implemented `NotificationContext` + `ContextAnalyzer` (`category`, `notification_type`, `tone`: `formal` / `friendly` / `neutral`, `description`, inline glossary overrides, disambiguation metadata, and formal-tone validation) wired through `TemplateManager`, API, UI, and CLI.
- [ ] **Additional `TranslationProvider` implementations (optional benchmark):** Add `IndicTrans3` (`ai4bharat/IndicTrans3-beta`) and/or an `LLMProvider` behind `TranslationProvider` to compare quality vs IndicTrans2-1B on known failure cases (e.g., `auth_welcome`, `fintech_bill_due`, `edu_assignment_due`). *(Deferred per user decision to keep IndicTrans2 1B/200M only for now.)*

### Priority 2 — Expand Module 4 & Module 8 (Channel Previews & Multi-Syntax Placeholders)
- [ ] **Channel-specific visual preview cards:** Support Push notification cards (title + body + length check) and Email cards (subject + body + length check) alongside the existing SMS UCS-2 character/segment check.
- [ ] **Optional multi-placeholder syntaxes:** Currently restricted to `{var_name}` by MVP decision; optionally support `{{var_name}}`, `${var_name}`, and `%(var_name)s` when ready.

### Priority 3 — Module 9 (Translation Memory)
- [ ] **Exact & fuzzy Translation Memory (TM):** Before running GPU inference, check approved historical Tamil translations for exact or high-similarity English source matches (or repeated segments) to enforce phrasing consistency and eliminate redundant model calls.

### Priority 4 — Module 10 (Python SDK, CI CLI Commands & Example Integrations)
- [ ] **Standalone Python SDK (`sdk/python/`):** Package an installable client library (e.g., `TamilNotifyClient`) for registering templates, fetching approved Tamil versions, and calling `render_template(...)` directly in application codebases.
- [ ] **Developer CI workflow in CLI:** Add `sync` / `check` commands to detect untranslated or stale templates in a repo's CI pipeline.
- [ ] **Integration Examples (`examples/`):** Add runnable sample apps for `ecommerce/`, `fintech/`, and `authentication/`.

### Priority 5 — Module 12 (Expanded Evaluation, PostgreSQL Verification, Deployment & GitHub Release)
- [ ] **Expanded 100–200 template evaluation dataset:** Grow `datasets/` from 20 samples to 100–200 domain templates with native-Tamil human reference translations and run automated chrF / BLEU + human evaluation scripts.
- [ ] **PostgreSQL live verification & migrations:** Test `DATABASE_URL` against a real PostgreSQL instance and add Alembic migrations (currently only tested on SQLite).
- [ ] **Multi-tenant / background job tables (if needed for hosted deployment):** `users`, `projects`, and async `translation_jobs` tables for multi-developer teams.
- [ ] **Containerization & Licensing:** Add `Dockerfile`, `docker-compose.yml` (FastAPI + PostgreSQL), and open-source `LICENSE` file.
- [x] **Push repository to GitHub:** Pushed `main` to `https://github.com/tamil123tami/demo.git`.

### Priority 6 — Module 11 (Optional React Dashboard Upgrade)
- [ ] **Full React + TypeScript + Tailwind SPA (`frontend/`):** Upgrade from the current single-page plain HTML/JS console (`backend/app/ui/index.html`) to dedicated `Dashboard`, `Template Editor`, `Notification Preview`, `Translation/Glossary Management`, and version-diff screens if a richer UI is desired.
