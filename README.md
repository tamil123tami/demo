# TamilNotify — Tamil Notification Template Translation Engine

**TamilNotify** is an open-source, multi-tenant, API-first notification localization engine for developers. It translates English product notifications into Tamil using AI4Bharat IndicTrans2 while protecting dynamic placeholders, numbers, currency formats, URLs, emails, brand names, and static identifiers, backed by immutable version history, deterministic validation, and human-in-the-loop review before runtime delivery.

---

## Table of Contents

- [1. Problem Statement & Objectives](#1-problem-statement--objectives)
- [2. Key Features Implemented](#2-key-features-implemented)
- [3. Technology Stack](#3-technology-stack)
- [4. System Architecture Overview](#4-system-architecture-overview)
- [5. Project Directory Structure](#5-project-directory-structure)
- [6. Prerequisites](#6-prerequisites)
- [7. Local Installation](#7-local-installation)
- [8. Environment Variable Configuration](#8-environment-variable-configuration)
- [9. Database Setup & Persistence](#9-database-setup--persistence)
- [10. Backend & Frontend Startup](#10-backend--frontend-startup)
- [11. Docker Installation & Deployment](#11-docker-installation--deployment)
- [12. API Documentation & Swagger Access](#12-api-documentation--swagger-access)
- [13. Python SDK & CLI](#13-python-sdk--cli)
- [14. Translation, Versioning & Validation Workflow](#14-translation-versioning--validation-workflow)
- [15. Translation Evaluation & Results](#15-translation-evaluation--results)
- [16. Testing](#16-testing)
- [17. Known Limitations, Security & Troubleshooting](#17-known-limitations-security--troubleshooting)
- [18. Contributing, Changelog, Future Improvements & License](#18-contributing-changelog-future-improvements--license)

---

## 1. Problem Statement & Objectives

Modern applications emit transactional and engagement notifications (`OTP`, order updates, payment alerts, clinic reminders, travel bookings) written primarily in English. Raw machine translation on notification strings routinely breaks application integration by:
- Translating or dropping template variables like `{user_name}` or `%(amount)s`.
- Altering currency symbols, decimals, or Indian comma grouping (`₹1,00,000.50`).
- Transliterating brand names (`PayFlow`) or static reference codes (`TXN99812`).
- Silently serving unreviewed or outdated Tamil copy when English copy changes.

**Objectives:**
- Provide a developer-focused translation engine built around **template safety**, **domain context**, and **version tracking**.
- Enforce deterministic invariant checks **before** a translation can be approved for production runtime rendering.
- Expose consistent workflows across REST API, React Dashboard, Python SDK, and CLI.

---

## 2. Key Features Implemented

- **9-Stage Translation Pipeline ([pipeline.py](backend/app/translation/pipeline.py)):** Input validation → context analysis → brand/static-code masking → placeholder masking → IndicTrans2 inference → restoration → Tamil post-processing → deterministic validation → mandatory `pending_review` state.
- **IndicTrans2 Engine ([indictrans2.py](backend/app/translation/indictrans2.py)):** Supports `ai4bharat/indictrans2-en-indic-1B` (default) and `ai4bharat/indictrans2-en-indic-dist-200M` on CUDA (`float16`) or CPU (`float32`) with `RLock` thread safety and atomic comma-number protection (`_protect_comma_numbers()`).
- **Multi-Syntax Placeholder Protection ([parser.py](backend/app/placeholders/parser.py)):** Supports `{var}`, `{{var}}`, `${var}`, and `%(var)s`; detects malformed braces; prevents `<IDk>` collisions; handles Tamil SOV reordering and adjacent suffixes.
- **Context Intelligence, Brand Lock & Glossary ([context.py](backend/app/intelligence/context.py), [glossary.py](backend/app/intelligence/glossary.py)):** Category/tone/context disambiguation, DB-backed per-project `glossary_terms`, and transactional revalidation when glossary terms or `brand_names` change.
- **Deterministic Validation ([validator.py](backend/app/validation/validator.py)):** Separates blocking hard errors from soft channel warnings (SMS 70/67 UCS-2 parts, Push 50/150 chars, Email 78/2000 chars) and explicitly sets `linguistic_quality_verified: false`.
- **Template Versioning, Review & Runtime Gate ([service.py](backend/app/templates/service.py)):** Immutable `TemplateVersion` snapshots; source changes mark prior translations stale; `approve` enforces 0 hard errors and single active approved version per `(template, version, channel)`; `POST .../runtime` returns only approved, non-stale translations.
- **Translation Memory & Async Jobs ([translation_memory.py](backend/app/intelligence/translation_memory.py)):** Project-scoped exact/fuzzy TM lookup with opposite-polarity guards, plus queued/running/completed/failed async translation jobs with retry.
- **Multi-Tenant Auth & Rate Limiting ([security.py](backend/app/core/security.py), [rate_limit.py](backend/app/core/rate_limit.py)):** Project-scoped hashed API keys (`tn_live_...`), creation/rotation/revocation, bootstrap admin isolation, and sliding-window rate limits on translation endpoints.
- **React Dashboard, Minimal UI, SDK & CLI:** React + TypeScript + Tailwind SPA at `/app/`, plain HTML/JS review page at `/`, typed `tamilnotify` SDK + legacy `tamil_notify_sdk` alias, and `tamil-notify` CLI.

---

## 3. Technology Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn
- **NLP / ML:** PyTorch (`2.4+`), Hugging Face `transformers` (`4.x`), `IndicTransToolkit`, `sentencepiece`, `sacremoses`, `accelerate`
- **Database:** SQLite (local default) & PostgreSQL 16 (`psycopg[binary]`)
- **Frontend:** React 19, TypeScript, Vite 6, Tailwind CSS v4, Vitest, Testing Library
- **SDK & CLI:** `httpx`, `setuptools` (`tamilnotify` & `tamil-notify` console entry point)
- **Evaluation:** `sacrebleu==2.6.0`, `psutil`
- **Deployment:** Docker (`python:3.12-slim`), Docker Compose (`postgres:16-alpine` + FastAPI)

---

## 4. System Architecture Overview

```mermaid
flowchart LR
    Caller["App / CLI / Python SDK / React UI"] -->|"X-API-Key"| FastAPI["FastAPI App (app.main)"]
    FastAPI --> Auth["Auth & Project Scope"]
    FastAPI --> TM["Project Translation Memory"]
    FastAPI --> Pipe["9-Stage Translation Pipeline"]
    Pipe --> Provider["IndicTrans2 (1B / 200M)"]
    Pipe --> Validator["Deterministic Validator"]
    FastAPI --> DB["SQLite / PostgreSQL"]
```

Detailed diagrams and module design live in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 5. Project Directory Structure

```text
├── backend/
│   ├── alembic/                 # Alembic configuration & migrations (0001, 0002)
│   ├── app/
│   │   ├── api/                 # FastAPI router endpoints
│   │   ├── core/                # Multi-tenant API key hashing & rate limiter
│   │   ├── database/            # SQLAlchemy ORM models & SQLite/PostgreSQL engine
│   │   ├── intelligence/        # ContextAnalyzer, glossary DB, brand lock, TM
│   │   ├── placeholders/        # PlaceholderEngine ({var}, {{var}}, ${var}, %(var)s)
│   │   ├── schemas/             # Pydantic v2 schemas
│   │   ├── templates/           # Versioning, review workflow & runtime rendering
│   │   ├── translation/         # IndicTrans2Provider, 9-stage pipeline & postprocess fix
│   │   ├── ui/                  # Plain HTML/JS fallback preview console (/)
│   │   ├── validation/          # Deterministic validator
│   │   └── main.py              # FastAPI app, CORS, probes (/health/live, /health/ready)
│   └── tests/                   # Pytest unit, API, DB, SDK/CLI & Phase 8 tests
├── cli/                         # tamil-notify CLI package (cli/tamil_notify_cli/)
├── datasets/                    # 20-sample, 120-eval, and 200-template Phase 8 datasets
├── docs/                        # Installation, API, SDK/CLI, Configuration, Security & Eval docs
├── evaluation/                  # sacrebleu metrics, 1–5 human review framework & 10-class error classifier
├── examples/                    # Runnable integration demos (sdk_quickstart, ecommerce, fintech, auth)
├── frontend/                    # React + TypeScript + Tailwind developer dashboard
├── outputs/                     # Benchmark artifacts & blank human review forms
├── scripts/                     # Evaluation & dataset builder scripts
├── sdk/python/                  # Standalone Python SDK package (`tamilnotify` + `tamil_notify_sdk`)
├── ARCHITECTURE.md
├── Dockerfile
├── docker-compose.yml
├── EVALUATION_AUDIT.md
├── EVALUATION_METHODOLOGY.md
├── EVALUATION_RESULTS.md
├── LICENSE
└── pyproject.toml
```

---

## 6. Prerequisites

- **Local Development:**
  - Windows 10/11 (or Linux/macOS), Python `3.11`–`3.12` (`>=3.11,<3.13`), Node.js & npm (for frontend builds/tests).
  - Recommended for local GPU inference: NVIDIA GPU with >= 6 GB VRAM (CUDA). CPU inference works (`float32`), at higher latency (~3.5s/item on `200M`, ~12.4s/item on `1B`).
  - Hugging Face account with accepted model terms for [`ai4bharat/indictrans2-en-indic-1B`](https://huggingface.co/ai4bharat/indictrans2-en-indic-1B) (and optional [`200M`](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M)).
- **Docker Deployment:** Docker Desktop / Docker Engine with Docker Compose v2 and a Hugging Face Read token (`HF_TOKEN`).

---

## 7. Local Installation

```powershell
# 1. Create virtual environment
uv venv --python 3.12 .venv

# 2. Install PyTorch (CUDA 12.6 example; omit --index-url or use /whl/cpu for CPU-only)
uv pip install --python .\.venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cu126

# 3. Install project packages + CLI entry point in editable mode
uv pip install --python .\.venv\Scripts\python.exe -e ".[dev,eval]"

# 4. Authenticate Hugging Face CLI for gated IndicTrans2 models
.\.venv\Scripts\hf.exe auth login

# 5. Build frontend static bundle (for /app/ serving)
npm --prefix frontend install
npm --prefix frontend run build
```

See [docs/INSTALLATION.md](docs/INSTALLATION.md) for detailed Windows, PostgreSQL, and troubleshooting instructions.

---

## 8. Environment Variable Configuration

Key variables (full reference in [docs/CONFIGURATION.md](docs/CONFIGURATION.md)):

| Variable | Required | Default | Description |
|---|---|---|---|
| `TAMIL_NOTIFY_API_KEY` | Yes (runtime bootstrap) | — | Bootstrap API key scoped to `default` workspace and admin project/user ops |
| `DATABASE_URL` | No | `sqlite:///./tamil_notify.db` | SQLAlchemy DSN (use `postgresql+psycopg://...` for PostgreSQL) |
| `TAMIL_NOTIFY_MODEL_NAME` | No | `ai4bharat/indictrans2-en-indic-1B` | Override with `ai4bharat/indictrans2-en-indic-dist-200M` for lighter footprint |
| `TAMIL_NOTIFY_CORS_ORIGINS` | No | `localhost:5173,8000` | Comma-separated allowed CORS origins (never use `*`) |
| `HF_TOKEN` | Docker / first fetch | — | Hugging Face Read token for gated model download |

Never commit `.env` files or paste API keys into source control or logs. Start from the sanitized [.env.example](.env.example) template.

---

## 9. Database Setup & Persistence

- **SQLite (default):** Created automatically on startup at `./tamil_notify.db`.
- **PostgreSQL + Alembic Migrations:**
  ```powershell
  $env:DATABASE_URL = "postgresql+psycopg://user:pass@localhost:5432/tamilnotify"
  .\.venv\Scripts\alembic.exe upgrade head
  ```
- In Docker Compose, PostgreSQL 16 data persists in named volume `pg_data`, and Hugging Face model caches persist in `hf_cache`.

---

## 10. Backend & Frontend Startup

**Backend (serves API, `/` console, and built `/app/` dashboard):**
```powershell
$env:PYTHONPATH = "backend"
$env:TAMIL_NOTIFY_API_KEY = "replace-with-local-key"
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

**Frontend Dev Server (optional hot reload during UI development):**
```powershell
npm --prefix frontend run dev
```

Access:
- React Developer Dashboard: `http://127.0.0.1:8000/app/` (or `http://127.0.0.1:5173` during `vite dev`)
- Plain HTML Preview UI: `http://127.0.0.1:8000/`

---

## 11. Docker Installation & Deployment

Docker assets use CPU PyTorch (`python:3.12-slim`) bundled with the built `frontend/dist` dashboard and a `postgres:16-alpine` service:

```powershell
# 1. Create local .env (set strong POSTGRES_PASSWORD, TAMIL_NOTIFY_API_KEY, and your HF_TOKEN)
# 2. Validate compose configuration
docker compose config --quiet

# 3. Build & start db + api containers
docker compose build
docker compose up -d
docker compose ps
```

Check container liveness/readiness: `http://localhost:8000/health/live` and `http://localhost:8000/health/ready`.

---

## 12. API Documentation & Swagger Access

- **Swagger UI:** `http://localhost:8000/docs` (click **Authorize** and paste your `X-API-Key`).
- **Full Endpoint Reference:** See [docs/API.md](docs/API.md) for verified request/response schemas covering templates, versions, synchronous & async translation jobs, standalone & persisted validation, edit/approve/reject reviews, preview, runtime rendering, glossaries, translation memory, users, projects, and API keys.

---

## 13. Python SDK & CLI

Install the lightweight SDK (`pip install ./sdk/python`) or full package (`pip install -e .`):

```python
from tamilnotify import TamilNotify

with TamilNotify(api_key="YOUR_PROJECT_API_KEY", base_url="http://localhost:8000") as client:
    result = client.translate(
        text="Hello {user_name}, your order #{order_id} is confirmed.",
        category="ecommerce",
    )
    print(result.translation)
```

CLI (`tamil-notify --help` or `python cli/tamil_notify.py`):
```powershell
tamil-notify templates create --key pay_ok --name "Payment Success" --content "Paid ₹{amount} successfully." --category banking_payments
tamil-notify translate pay_ok --format human
tamil-notify approve 1 --actor reviewer_1
tamil-notify runtime pay_ok --vars '{"amount":"500"}'
```

Complete reference: [docs/SDK_CLI.md](docs/SDK_CLI.md).

---

## 14. Translation, Versioning & Validation Workflow

1. **Create Template (`v1`):** `POST /api/v1/templates` saves source text, placeholders, `brand_names`, `channel`, `tone`, and `sample_vars`.
2. **Translate (`pending_review`):** `POST /api/v1/templates/{id}/translate` checks project TM first, otherwise runs the 9-stage pipeline with IndicTrans2 and stores validation errors/warnings.
3. **Human Review & Edit:** Reviewers inspect errors/warnings, edit via `PUT /api/v1/translations/{id}` if needed (automatically revalidating), and `POST .../approve` (blocked `422` if any hard error remains or translation is stale).
4. **Source Updates & Revalidation:** Updating source English content bumps `TemplateVersion` and marks old translations `is_stale = True`. Modifying `brand_names` or glossary terms revalidates active translations and demotes broken ones to `pending_review`.
5. **Safe Runtime Delivery:** `POST /api/v1/templates/{id}/runtime` serves **only** approved, non-stale translations and fails (`422`) on missing runtime variables.

---

## 15. Translation Evaluation & Results

Phase 8 evaluated both `IndicTrans2 1B` and `IndicTrans2 200M` identically across 200 stratified templates ([notifications_eval_200.json](datasets/notifications_eval_200.json), 8 categories × 25) on RTX 4050 Laptop GPU (`batch_size=4`):

| Model | BLEU *(unverified)* | chrF++ *(unverified)* | Placeholder Rate | Hard Validation Pass | GPU Latency (`bs=4`) | Peak VRAM |
|---|---:|---:|---:|---:|---:|---:|
| `IndicTrans2 1B` | 51.59 | 60.73 | 99.0% | 93.5% | 575.26 ms/item | 2,529.83 MB |
| `IndicTrans2 200M` | 50.95 | 60.73 | 99.0% | 94.5% | 331.13 ms/item | 803.17 MB |

> [!IMPORTANT]
> **Critical Quality Limitation:** All `200` starter references are **`ai_generated_unverified`** (`0/200` reviewed by native Tamil speakers). `linguistic_quality_verified` remains `false`, and BLEU/chrF++/deterministic checks never establish native-level Tamil fluency or semantic accuracy. See [docs/EVALUATION.md](docs/EVALUATION.md), [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md), and [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md).

---

## 16. Testing

```powershell
# Backend unit, security, DB, SDK, CLI & Phase 8 evaluation tests (skips GPU/model tests)
$env:PYTHONPATH = "backend"
.\.venv\Scripts\pytest.exe backend\tests -v

# Include real IndicTrans2 model integration tests (requires model download / GPU or CPU RAM)
$env:RUN_MODEL_TESTS = "1"
.\.venv\Scripts\pytest.exe backend\tests -v

# Frontend typecheck, unit tests & production build
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

---

## 17. Known Limitations, Security & Troubleshooting

- **Known Limitations:**
  - Native Tamil human evaluation (`0/200`) is pending; `IndicTrans2` exhibits domain-terminology errors (`stock` → `பங்கு`, `assignment` → `வேலை`), URL+placeholder splitting (`https://.../v/{token}`), and suffix-attachment issues on `Welcome to {brand}, {user}` ([docs/module1_known_issues.md](docs/module1_known_issues.md)).
  - In-memory sliding-window rate limiter resets per process.
  - Background async jobs run via FastAPI `BackgroundTasks` in-process (no external Redis/Celery queue).
  - Running `batch_size=8` on long multi-sentence emails with `use_cache=False` hits 6 GB VRAM limits; `batch_size=4` runs cleanly on 6 GB GPUs.
- **Security:** API keys are stored hashed (SHA-256) in `project_api_keys`; rotate any exposed `TAMIL_NOTIFY_API_KEY` immediately. See [docs/SECURITY.md](docs/SECURITY.md).
- **Troubleshooting:**
  - `503 Server authentication is not configured`: Set `TAMIL_NOTIFY_API_KEY` in `.env` or environment.
  - `401 / gated Hugging Face 403`: Ensure you accepted IndicTrans2 access on Hugging Face and set a valid `HF_TOKEN` (or ran `hf auth login`).
  - `/app/` returns 404: Run `npm --prefix frontend run build` so `frontend/dist/index.html` exists before starting FastAPI.

---

## 18. Contributing, Changelog, Future Improvements & License

- Collect multi-reviewer native Tamil human evaluations using [sample_human_review_form.csv](outputs/reviews/sample_human_review_form.csv) and promote verified ground truth via [score_human_reviews.py](scripts/score_human_reviews.py).
- Handle URLs containing path placeholders (`https://.../orders/{order_id}`) atomically before IndicProcessor tokenization.
- Add constrained LLM post-editing / reranking providers behind `TranslationProvider` to enforce `tone` and disambiguate polysemous notification terms.
- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and pull-request / issue templates under `.github/`.
- **Changelog:** See [CHANGELOG.md](CHANGELOG.md).
- **License & Third-Party Notices:** [MIT License](LICENSE) and [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).
