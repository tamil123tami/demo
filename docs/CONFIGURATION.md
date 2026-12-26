# TamilNotify — Environment Variables & Configuration

> [!NOTE]
> Copy [.env.example](../.env.example) to `.env` before starting Docker Compose or local configuration. Every variable below was verified directly from [backend/app/](../backend/app/), [backend/alembic/env.py](../backend/alembic/env.py), [cli/tamil_notify_cli/main.py](../cli/tamil_notify_cli/main.py), [sdk/python/tamilnotify/client.py](../sdk/python/tamilnotify/client.py), [Dockerfile](../Dockerfile), and [docker-compose.yml](../docker-compose.yml).

## Table of Contents

- [1. Application & Security Variables](#1-application--security-variables)
- [2. Database & Migration Variables](#2-database--migration-variables)
- [3. Translation Model & Hugging Face Variables](#3-translation-model--hugging-face-variables)
- [4. Rate Limiting & HTTP CORS Variables](#4-rate-limiting--http-cors-variables)
- [5. Client (SDK & CLI) Variables](#5-client-sdk--cli-variables)
- [6. Docker Compose & PostgreSQL Variables](#6-docker-compose--postgresql-variables)
- [7. Test & Runtime Variables](#7-test--runtime-variables)

---

## 1. Application & Security Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `TAMIL_NOTIFY_API_KEY` | Required for bootstrap auth & Docker Compose | None (fails `503` if unset and no DB project keys exist) | `a1b2c3...` (32+ hex/random chars) | Scopes requests to the `default` project and grants admin rights for `POST /api/v1/projects` and `/api/v1/users`. Never commit, log, or paste in chat; rotate immediately if exposed. |

---

## 2. Database & Migration Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `DATABASE_URL` | No | `sqlite:///./tamil_notify.db` | `postgresql+psycopg://tamilnotify:<pw>@db:5432/tamilnotify` | Used by SQLAlchemy (`session.py`) and Alembic (`backend/alembic/env.py`). Use URL-safe passwords (e.g., hex UUID) so special characters do not break DSN parsing; never commit URLs with live credentials. |

---

## 3. Translation Model & Hugging Face Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `TAMIL_NOTIFY_MODEL_NAME` | No | `ai4bharat/indictrans2-en-indic-1B` | `ai4bharat/indictrans2-en-indic-dist-200M` | Selects which Hugging Face model `IndicTrans2Provider` loads on startup. |
| `HF_TOKEN` | Required in Docker Compose or unauthenticated download | None | `hf_xxxxxxxxxxxxxxxxxxxx` | Read token for gated AI4Bharat repositories. Keep strictly inside `.env` or secret store; never bake into `Dockerfile`. |
| `HF_HUB_OFFLINE` | No | Unset | `1` | Forces `huggingface_hub` to read strictly from local cache without network requests. |
| `TRANSFORMERS_OFFLINE` | No | Unset | `1` | Forces `transformers` to load models/tokenizers from local cache only. |

---

## 4. Rate Limiting & HTTP CORS Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `TAMIL_NOTIFY_CORS_ORIGINS` | No | `http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000` | `https://dashboard.example.com,http://localhost:8000` | Comma-separated origins parsed in `app/main.py`. Wildcard `*` entries are automatically ignored/stripped (`allow_credentials=False`). |
| `TAMIL_NOTIFY_RATE_LIMIT_REQUESTS` | No | `60` | `60` | Maximum translation/async-job requests allowed per `(project_id, "translation")` sliding window (`<= 0` disables limit). |
| `TAMIL_NOTIFY_RATE_LIMIT_WINDOW_SECONDS` | No | `60` | `60` | Sliding window duration in seconds for translation endpoint rate limiting. |

---

## 5. Client (SDK & CLI) Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `TAMIL_NOTIFY_URL` | No | `http://127.0.0.1:8000` | `http://localhost:8000` | Base URL read by `TamilNotify`, `TamilNotifyClient`, and `tamil-notify` CLI when `--base-url` / `base_url` is omitted. |
| `TAMIL_NOTIFY_API_KEY` | Yes (if CLI `--api-key` / SDK `api_key` omitted) | Empty (raises `ValueError` in SDK / exit `2` in CLI) | `tn_live_<token>` or bootstrap key | Project-scoped `X-API-Key` credential. Redacted automatically by SDK exceptions and CLI `_redact()`. |

---

## 6. Docker Compose & PostgreSQL Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `POSTGRES_USER` | No | `tamilnotify` | `tamilnotify` | Passed to `postgres:16-alpine` and interpolated into `DATABASE_URL` in [docker-compose.yml](../docker-compose.yml). |
| `POSTGRES_PASSWORD` | Required in Compose | None (`:?` error if missing) | 32-char hexadecimal string | Required by `db` and `api`; store only in `.env`. |
| `POSTGRES_DB` | No | `tamilnotify` | `tamilnotify` | Target PostgreSQL database name created at initial `pg_data` boot. |

---

## 7. Test & Runtime Variables

| Variable | Required | Default | Example Format | Security Notes |
|---|---|---|---|---|
| `PYTHONPATH` | Required when running `uvicorn` / `pytest` directly from repo root without editable install | Set to `/app/backend` in `Dockerfile` | `backend` | Lets Python resolve `import app`. |
| `PYTHONUNBUFFERED` | No | `1` in `Dockerfile` | `1` | Ensures Uvicorn logs flush immediately in Docker logs. |
| `RUN_MODEL_TESTS` | No | Unset (model tests skipped) | `1` | Enables real `IndicTrans2 1B`/`200M` tests inside `backend/tests/` (`conftest.py`). |
