# TamilNotify — Security & Production Guide

## Table of Contents

- [1. API Key Authentication & Multi-Tenant Isolation](#1-api-key-authentication--multi-tenant-isolation)
- [2. Secret Management & Key Rotation](#2-secret-management--key-rotation)
- [3. Environment Files & Git Hygiene](#3-environment-files--git-hygiene)
- [4. Database Credentials & Migration Safety](#4-database-credentials--migration-safety)
- [5. CORS Configuration](#5-cors-configuration)
- [6. Model-Loading Security (`trust_remote_code`)](#6-model-loading-security-trust_remote_code)
- [7. Logging & Sensitive Information Redaction](#7-logging--sensitive-information-redaction)
- [8. Dependency Management](#8-dependency-management)
- [9. Docker Security Considerations](#9-docker-security-considerations)
- [10. Production Deployment Recommendations](#10-production-deployment-recommendations)

---

## 1. API Key Authentication & Multi-Tenant Isolation

Implemented in [security.py](../backend/app/core/security.py):
- Every `/api/v1/*` and `/health` route requires the `X-API-Key` header via router-level `Depends(require_api_key)`. Only `/health/live`, `/health/ready`, `/`, and `/app` static UI assets are unauthenticated.
- **Fail-Closed Startup:** If `TAMIL_NOTIFY_API_KEY` is unset and no rows exist in `project_api_keys`, requests fail with `HTTP 503`.
- **Project-Scoped Keys (`tn_live_...`):**
  - Stored strictly as lowercase SHA-256 hex digests (`ProjectApiKey.key_hash`) alongside a 14-character display prefix (`key_prefix`). Plaintext keys are returned **only once** upon creation (`POST /api/v1/projects/{id}/keys`) or rotation.
  - Every template, version, translation, glossary, TM, job, validation, and runtime query filters strictly by `auth.project_id`. Cross-project ID lookups return `404` to avoid resource enumeration.
- **Bootstrap Admin Boundary (`TAMIL_NOTIFY_API_KEY`):**
  - Scoped to the `default` project for templates/translations, and uniquely permitted to create new tenant projects (`POST /api/v1/projects`) and manage users (`/api/v1/users`). Project keys receive `403 Forbidden` on those admin routes.

---

## 2. Secret Management & Key Rotation

- **Create project-scoped keys** via `POST /api/v1/projects/{project_id}/keys` or the React **Projects & Keys** UI tab instead of sharing the bootstrap admin key across applications.
- **Rotate compromised keys immediately:**
  - For database keys: call `POST /api/v1/projects/{project_id}/keys/{key_id}/rotate` (atomically marks old key `is_active=False`, sets `revoked_at`, and issues a new hashed key) or `.../revoke`.
  - For `TAMIL_NOTIFY_API_KEY`: generate a new key in `.env`, then run `docker compose up -d --force-recreate api`.
- **Frontend Secret Rule:** The React dashboard ([App.tsx](../frontend/src/App.tsx)) holds the typed `X-API-Key` strictly in React component state (`useState`), never writing API secrets to `localStorage`, `sessionStorage`, or bundled JS files.

---

## 3. Environment Files & Git Hygiene

- `.env` is excluded in both [.gitignore](../.gitignore) and [.dockerignore](../.dockerignore).
- Confirm `.env` is ignored before committing:
  ```powershell
  git check-ignore -v .env
  ```
- Never embed API keys, `HF_TOKEN`, or `DATABASE_URL` passwords in `Dockerfile`, `docker-compose.yml`, README snippets, or CI workflow files.

---

## 4. Database Credentials & Migration Safety

- In [docker-compose.yml](../docker-compose.yml), `db` requires `POSTGRES_PASSWORD` via `.env` and binds PostgreSQL **only** inside the Docker Compose network (port `5432` is not exposed to `0.0.0.0` by default).
- When generating database passwords programmatically, hexadecimal UUID strings avoid URL-encoding hazards in `postgresql+psycopg://user:pass@host:5432/db`.
- State-changing writes (version creation, approval superseding, glossary invalidation, key rotation) execute inside explicit SQLAlchemy transactions with rollback on error.

---

## 5. CORS Configuration

- Controlled via `TAMIL_NOTIFY_CORS_ORIGINS` in [main.py](../backend/app/main.py).
- Wildcard `*` is explicitly stripped (`item != "*"`) and `allow_credentials=False` is enforced so arbitrary origins cannot perform credentialed browser calls.
- In production, set `TAMIL_NOTIFY_CORS_ORIGINS` to your exact HTTPS dashboard origin(s).

---

## 6. Model-Loading Security (`trust_remote_code`)

- `IndicTrans2Provider.load()` calls `AutoTokenizer.from_pretrained(..., trust_remote_code=True)` and `AutoModelForSeq2SeqLM.from_pretrained(..., trust_remote_code=True)` because AI4Bharat's IndicTrans2 architecture uses custom model/tokenizer code on Hugging Face.
- **Security Implication:** `trust_remote_code=True` executes repository Python files from the specified Hugging Face model ID. Restrict `TAMIL_NOTIFY_MODEL_NAME` to trusted, reviewed model IDs (`ai4bharat/indictrans2-en-indic-1B` or `ai4bharat/indictrans2-en-indic-dist-200M`), verify local cache integrity in `hf_cache`, and set `HF_HUB_OFFLINE=1` in air-gapped or locked-down production containers once weights are cached.

---

## 7. Logging & Sensitive Information Redaction

- Backend unhandled errors return `{"detail": "Internal server error."}` (`HTTP 500`) without stack traces.
- Route error sanitization (`_sanitize_error_message` in [routes.py](../backend/app/api/routes.py)) strips `postgresql://`/`sqlite://` DSNs, `tn_live_...`, and `hf_...` tokens before persisting `TranslationJob.error_message` or returning HTTP `502`.
- Python SDK exceptions (`redact_secret`) and CLI (`_redact`) mask the active API key in error output.

---

## 8. Dependency Management

- Core versions are bounded in [pyproject.toml](../pyproject.toml) (e.g., `transformers>=4.45.0,<5.0.0`, `fastapi>=0.115.0`, `sqlalchemy>=2.0.30`).
- Review package updates before bumping `transformers` or `IndicTransToolkit` due to `EncoderDecoderCache` / custom modeling compatibility.

---

## 9. Docker Security Considerations

- [Dockerfile](../Dockerfile) builds on `python:3.12-slim` and omits `.env`, `.git`, `.venv`, and local `.db` files via [.dockerignore](../.dockerignore).
- Consider running the container under a non-root OS user (`USER`) and placing a TLS-terminating reverse proxy (Nginx / Caddy / Traefik) in front of port `8000` before public network exposure.

---

## 10. Production Deployment Recommendations

1. Terminate HTTPS/TLS at a reverse proxy; never send `X-API-Key` headers over plaintext HTTP on untrusted networks.
2. Disable or leave `TAMIL_NOTIFY_API_KEY` solely for initial provisioning; use revocable project-scoped `tn_live_...` keys for day-to-day application traffic.
3. Run Alembic migrations (`alembic upgrade head`) during release automation before routing traffic to PostgreSQL.
4. Keep `TAMIL_NOTIFY_RATE_LIMIT_REQUESTS` active on translation endpoints, or move rate limiting and async background translation jobs to shared Redis/worker infrastructure when scaling horizontally across multiple Uvicorn replicas.
5. Enforce human approval workflows (`status == "approved"` and non-stale) for every runtime notification; never expose unapproved `pending_review` drafts to end users.
