# Contributing to TamilNotify

Welcome! **TamilNotify** is an open-source, multi-tenant English-to-Tamil notification localization engine built for software developers. We welcome contributions across Python backend pipelines, placeholder parsing, deterministic validation, React UI, SDK/CLI ergonomics, evaluation datasets, native Tamil linguistic reviews, and documentation.

---

## Table of Contents

- [1. Development Environment Setup](#1-development-environment-setup)
- [2. Repository Structure](#2-repository-structure)
- [3. Coding Standards](#3-coding-standards)
- [4. Branch & Commit Conventions](#4-branch--commit-conventions)
- [5. Testing Instructions](#5-testing-instructions)
- [6. Pull Request Process](#6-pull-request-process)
- [7. Bug Reports & Feature Requests](#7-bug-reports--feature-requests)
- [8. Security Vulnerability Reporting](#8-security-vulnerability-reporting)
- [9. Documentation Contributions](#9-documentation-contributions)

---

## 1. Development Environment Setup

### Prerequisites
- Python `>=3.11,<3.13` (tested on `3.12.13`)
- Node.js & npm (for `frontend/`)
- Git (`uv` recommended for Python virtual environments)
- Optional: NVIDIA CUDA GPU or Docker Desktop with Compose v2

### Python Environment (Windows PowerShell)

```powershell
# Create virtual environment
uv venv --python 3.12 .venv

# Install PyTorch (CUDA 12.6, or replace index URL with .../whl/cpu for CPU-only)
uv pip install --python .\.venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cu126

# Install editable monorepo package + dev & eval extras
uv pip install --python .\.venv\Scripts\python.exe -e ".[dev,eval]"
```

*(On Linux/macOS, substitute `.venv/bin/python` for `.\.venv\Scripts\python.exe`.)*

### Frontend Setup (`frontend/`)

```powershell
npm --prefix frontend install
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

Run FastAPI locally (`uvicorn`) alongside Vite hot reload (`npm --prefix frontend run dev`):

```powershell
$env:PYTHONPATH = "backend"
$env:TAMIL_NOTIFY_API_KEY = "replace-with-local-dev-key"
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### Docker Development Setup

Copy [.env.example](.env.example) to `.env`, populate generated local secrets and your Hugging Face Read token (`HF_TOKEN`), and run:

```powershell
docker compose config --quiet
docker compose build
docker compose up -d
```

See [docs/INSTALLATION.md](docs/INSTALLATION.md) for full details.

---

## 2. Repository Structure

- `backend/app/` — FastAPI routes (`api/`), security & rate limiting (`core/`), SQLAlchemy ORM & Alembic (`database/`), context/glossary/TM (`intelligence/`), placeholder engine (`placeholders/`), schemas (`schemas/`), versioning (`templates/`), IndicTrans2 & 9-stage pipeline (`translation/`), validator (`validation/`).
- `backend/tests/` — Automated unit, DB, API, security, SDK/CLI, and Phase 8 evaluation tests.
- `frontend/` — React 19 + TypeScript + Tailwind v4 developer dashboard.
- `sdk/python/` — Standalone `tamilnotify` Python SDK (+ legacy `tamil_notify_sdk`).
- `cli/` — `tamil-notify` CLI (`cli/tamil_notify_cli/`).
- `datasets/`, `evaluation/`, `scripts/` — Phase 8 benchmarks (`notifications_eval_200.json`), `sacrebleu` scoring, and native-Tamil human review tools.
- `docs/` — Developer guides, configuration reference, security rules, and license inventory.

---

## 3. Coding Standards

- **Python:** Use Python 3.12 type hints cleanly (`from __future__ import annotations`), preserve module boundaries (business logic in service/domain layers rather than FastAPI route handlers), never swallow exceptions silently, and never hardcode secrets or raw connection credentials.
- **Validation Integrity:** Never auto-approve translations with validation errors or present deterministic checks / AI-generated references as proof of human-level Tamil fluency.
- **TypeScript / React:** Pass strict `tsc -b` (`npm --prefix frontend run typecheck`) cleanly; keep API keys in component state only (never `localStorage` or bundled code).
- **Additive Changes:** Preserve backward compatibility on `tamil_notify_sdk.TamilNotifyClient`, flat CLI aliases, and documented REST schemas.

---

## 4. Branch & Commit Conventions

- **Branches:** Use descriptive prefixes:
  - `feat/<short-topic>` (new capability)
  - `fix/<short-topic>` (bug fix)
  - `docs/<short-topic>` (documentation update)
  - `test/<short-topic>` (tests or evaluation)
- **Commits:** Follow **Conventional Commits** (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`):
  ```text
  fix(placeholders): handle URL path slots without whitespace split
  ```

---

## 5. Testing Instructions

All unit, DB, API, security, SDK/CLI, and Phase 8 evaluation tests run cleanly without GPU downloads using mocked/fake providers:

```powershell
# Fast offline backend suite (101 passed; skips real IndicTrans2 model tests)
$env:PYTHONPATH = "backend"
.\.venv\Scripts\pytest.exe backend\tests -v

# Full backend suite including real IndicTrans2 model tests (118 tests; requires HF model access)
$env:PYTHONPATH = "backend"
$env:RUN_MODEL_TESTS = "1"
.\.venv\Scripts\pytest.exe backend\tests -v

# Frontend typecheck, Vitest & Vite build
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

Always add targeted regression tests whenever fixing a bug or changing validator/placeholder logic.

---

## 6. Pull Request Process

1. Rebase/sync your feature branch cleanly against `main`.
2. Ensure backend `pytest`, frontend `typecheck` + `test` + `build`, and `git diff --check` pass without errors.
3. Verify `.env`, `*.db`, `.venv/`, `node_modules/`, and private tokens are **not** included (`git status --short`).
4. Fill out the PR checklist in [.github/PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md) accurately without inflating test claims.

---

## 7. Bug Reports & Feature Requests

- For bugs, open an issue using [.github/ISSUE_TEMPLATE/bug_report.md](.github/ISSUE_TEMPLATE/bug_report.md) with reproduction steps, environment details, and sanitized logs.
- For Tamil translation quality issues, include the English template, category, channel, tone, and suggested natural Tamil phrasing alongside context notes.
- For enhancements, open [.github/ISSUE_TEMPLATE/feature_request.md](.github/ISSUE_TEMPLATE/feature_request.md).

---

## 8. Security Vulnerability Reporting

- **Do not** open a public GitHub issue for security vulnerabilities, exposed credentials, or authentication bypasses.
- Never paste live API keys (`TAMIL_NOTIFY_API_KEY`, `tn_live_...`), Hugging Face tokens (`hf_...`), or `POSTGRES_PASSWORD` values into issues, discussions, or pull requests.
- Follow the private disclosure and key-rotation procedures outlined in [docs/SECURITY.md](docs/SECURITY.md), and rotate any suspected exposed key immediately.

---

## 9. Documentation Contributions

- Keep claims strictly aligned with verified code behavior in `backend/`, `frontend/`, `sdk/`, and `cli/`.
- Verify every internal Markdown relative link resolves and run secret hygiene checks before opening a PR.
- Respect project provenance rules: never mark `ai_generated_unverified` translations as human-reviewed ground truth.
