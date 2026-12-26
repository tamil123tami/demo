# Changelog

All notable changes to **TamilNotify** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and all pre-release development milestones from Phases 1–11 are grouped under `[Unreleased]` until the first tagged public release.

---

## [Unreleased]

### Phase 1 — Repository Audit & Architecture Baseline
- Audited existing codebase, provider loading, post-processing bugs, and evaluation gaps ([PROJECT_AUDIT.md](PROJECT_AUDIT.md)).
- Established `ai4bharat/indictrans2-en-indic-1B` (default) and `ai4bharat/indictrans2-en-indic-dist-200M` (`FAST_MODEL`) with CUDA/CPU support and colon/split-number post-processing fixes ([postprocess_fix.py](backend/app/translation/postprocess_fix.py)).

### Phase 2 — Structured Translation Pipeline & Post-Processing
- Implemented explicit 9-stage `TranslationPipeline` ([pipeline.py](backend/app/translation/pipeline.py)) separating input checks, context analysis, brand/code masking, placeholder masking, inference, restoration, post-processing, deterministic validation, and `pending_review` gating.
- Fixed number multiplicity validation, Indian comma-grouped currency checks, protected brand/code parity, and transactional glossary invalidation/demotion.

### Phase 3 — Multi-Syntax Placeholder Protection
- Expanded `PlaceholderEngine` ([parser.py](backend/app/placeholders/parser.py)) to support `{var}`, `{{var}}`, `${var}`, and `%(var)s` with strict brace syntax errors, collision-safe `<ID901+>` masking, Tamil SOV reordering tolerance, adjacent Tamil suffix handling, and strict duplicate/missing/altered rejection.

### Phase 4 — Multi-Tenant FastAPI Backend & Security
- Implemented SHA-256 hashed project API keys (`tn_live_...`), creation, atomic rotation, revocation, and bootstrap admin scoping (`Project`, `ProjectApiKey`, `User`) in [security.py](backend/app/core/security.py).
- Added per-project sliding-window rate limiting ([rate_limit.py](backend/app/core/rate_limit.py)), strict non-wildcard CORS configuration, sanitized error handling (`_sanitize_error_message`), standalone `POST /api/v1/validate`, async job queue/status/result/retry endpoints, and `/health/live` + `/health/ready` probes.

### Phase 5 — Database & Version Management
- Fixed PostgreSQL DDL compatibility in [session.py](backend/app/database/session.py) and added `psycopg[binary]` (`psycopg>=3.2.0`) alongside Alembic migrations (`0001_initial_schema.py`, `0002_multi_tenant_api_keys.py`).
- Enforced strict project scoping across templates, immutable `TemplateVersion` history, stale marking on source updates, glossary CRUD, project-isolated Translation Memory with opposite-polarity guards, and transactional approval/review audit records.

### Phase 6 — React + TypeScript + Tailwind Developer Dashboard
- Built full React 19 SPA (`frontend/`, served at `/app/`) with typed API client and pages for Dashboard overview, Projects & API Keys, Templates, side-by-side Translation Editor with placeholder/entity highlighting, Async Jobs, Translation Memory search, Glossary management, and SMS/Push/Email Preview & Runtime testing.

### Phase 7 — Python SDK (`tamilnotify`) & CLI (`tamil-notify`)
- Delivered typed Python SDK package ([sdk/python/tamilnotify/](sdk/python/tamilnotify/)) with `TamilNotify(api_key=..., base_url=...)`, ad-hoc and template `translate()`, typed dataclasses, full exception hierarchy with secret redaction, idempotent-only retries, and full backward compatibility for `tamil_notify_sdk.TamilNotifyClient`.
- Expanded `tamil-notify` CLI ([main.py](cli/tamil_notify_cli/main.py)) with resource subcommand groups (`templates`, `translate`, `validate`, `approve`, `reject`, `preview`, `runtime`, `jobs`, `projects`, `keys`, `glossary`, `memory`, `sync`, `check`), JSON/CSV batch support, `--format {json,human}`, secret masking, and documented exit codes.

### Phase 8 — Reproducible Tamil NLP Evaluation Framework
- Audited starter datasets/scripts ([EVALUATION_AUDIT.md](EVALUATION_AUDIT.md)) and created the 200-template 8-domain benchmark ([notifications_eval_200.json](datasets/notifications_eval_200.json)).
- Built [evaluation/](evaluation/) using `sacrebleu` (`BLEU`, `chrF`, `chrF++`), entity preservation breakdowns, 10-class error taxonomy diagnostics, and anonymized 1–5 multi-reviewer scoring sheets ([EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md), [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md)).
- Completed apples-to-apples `IndicTrans2 1B` vs `200M` GPU/CPU benchmark on the 200-template set (`outputs/phase8/phase8_comparison_summary.json`).
- **Pending Limitation:** Native Tamil human validation remains pending (`0/200` reviewed); all starter reference scores remain classified strictly as `ai_generated_unverified`, and `linguistic_quality_verified` stays `false`.

### Phase 9 — Docker Deployment & PostgreSQL Runtime Verification
- Updated [Dockerfile](Dockerfile) (`python:3.12-slim`, CPU PyTorch, `frontend/dist`, `/health/live`), [docker-compose.yml](docker-compose.yml) (`postgres:16-alpine` + persistent `pg_data` & `hf_cache`), and [.dockerignore](.dockerignore).
- Verified containerized PostgreSQL 16 + `IndicTrans2 1B` translation, persistence retrieval, and validation endpoints end-to-end.

### Phase 10 — Documentation & Verification
- Added/updated comprehensive documentation in [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md), [docs/INSTALLATION.md](docs/INSTALLATION.md), [docs/API.md](docs/API.md), [docs/SDK_CLI.md](docs/SDK_CLI.md), [docs/CONFIGURATION.md](docs/CONFIGURATION.md), [docs/EVALUATION.md](docs/EVALUATION.md), and [docs/SECURITY.md](docs/SECURITY.md).
- Validated internal links (`88` verified), Mermaid diagrams (`5` valid), secret hygiene, and full backend (`118 passed`, `RUN_MODEL_TESTS=1`) + frontend (`7 passed`) test suites.

### Phase 11 — Open-Source Release Preparation
- Performed Git history and working-tree secret audit; added sanitized [.env.example](.env.example).
- Audited third-party Python, npm, PostgreSQL, and IndicTrans2 model/code licenses ([docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md)).
- Added [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md), `.github/` issue & PR templates, and repository `.gitignore` hygiene updates.
