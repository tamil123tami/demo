# TamilNotify — Installation & Deployment Guide

## Table of Contents

- [1. Windows Development Environment](#1-windows-development-environment)
- [2. Python Dependencies](#2-python-dependencies)
- [3. Node.js & Frontend Dependencies](#3-nodejs--frontend-dependencies)
- [4. Environment Variable Setup](#4-environment-variable-setup)
- [5. Database Configuration (SQLite & PostgreSQL)](#5-database-configuration-sqlite--postgresql)
- [6. Model Downloading and Caching](#6-model-downloading-and-caching)
- [7. Local Backend & Frontend Startup](#7-local-backend--frontend-startup)
- [8. Docker Compose Deployment](#8-docker-compose-deployment)
- [9. Container Health Checks & Persistence](#9-container-health-checks--persistence)
- [10. Shutdown and Restart Procedures](#10-shutdown-and-restart-procedures)

---

## 1. Windows Development Environment

- **Operating System:** Windows 10/11 (PowerShell 5.1+ or Windows Terminal)
- **Python:** `>=3.11,<3.13` (developed and verified on Python `3.12.13`)
- **Node.js & npm:** Required for the React developer dashboard (`frontend/`)
- **Optional GPU:** NVIDIA CUDA-capable GPU (e.g., RTX 4050 6 GB VRAM) speeds up `IndicTrans2 1B` inference from ~12.4 s/item on CPU to ~0.58 s/item on CUDA (`batch_size=4`).
- **Docker:** Docker Desktop for Windows with Docker Compose v2 for containerized PostgreSQL + FastAPI deployment.

---

## 2. Python Dependencies

Create a virtual environment using `uv` (or `python -m venv .venv`):

```powershell
uv venv --python 3.12 .venv
```

Install PyTorch first for your hardware:

- **CUDA 12.6 GPU (Windows):**
  ```powershell
  uv pip install --python .\.venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cu126
  ```
- **CPU-only:**
  ```powershell
  uv pip install --python .\.venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cpu
  ```

Install TamilNotify, FastAPI backend, SDK, `tamil-notify` CLI, test dependencies, and Phase 8 evaluation tools from [pyproject.toml](../pyproject.toml):

```powershell
uv pip install --python .\.venv\Scripts\python.exe -e ".[dev,eval]"
```

If installing only the standalone Python SDK into another project:

```powershell
pip install ./sdk/python
```

---

## 3. Node.js & Frontend Dependencies

Install React, Vite, TypeScript, Tailwind CSS v4, and Vitest dependencies and generate `frontend/dist/` (which FastAPI serves automatically at `/app/`):

```powershell
npm --prefix frontend install
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

---

## 4. Environment Variable Setup

Copy [.env.example](../.env.example) to `.env` (ignored by `.gitignore` and `.dockerignore`) when running Docker Compose or managing local configuration. Generate fresh secrets locally without echoing them to shared logs:

```powershell
$dbPassword = [guid]::NewGuid().ToString("N")
$apiKey = [guid]::NewGuid().ToString("N")

@(
  "POSTGRES_USER=tamilnotify"
  "POSTGRES_PASSWORD=$dbPassword"
  "POSTGRES_DB=tamilnotify"
  "TAMIL_NOTIFY_API_KEY=$apiKey"
  "HF_TOKEN=PASTE_YOUR_HUGGINGFACE_TOKEN_HERE"
  "TAMIL_NOTIFY_MODEL_NAME=ai4bharat/indictrans2-en-indic-1B"
  "TAMIL_NOTIFY_CORS_ORIGINS=http://localhost:8000"
) | Set-Content .env
```

Replace `PASTE_YOUR_HUGGINGFACE_TOKEN_HERE` with a Hugging Face **Read** token in your editor (`notepad .env`). See [CONFIGURATION.md](CONFIGURATION.md) for every supported variable.

---

## 5. Database Configuration (SQLite & PostgreSQL)

- **Local SQLite (default):** No setup needed. Leaving `DATABASE_URL` unset creates `./tamil_notify.db` automatically via `init_db()`.
- **Local or External PostgreSQL:**
  1. Set `DATABASE_URL`:
     ```powershell
     $env:DATABASE_URL = "postgresql+psycopg://tamilnotify:<password>@localhost:5432/tamilnotify"
     ```
  2. Apply Alembic migrations ([alembic.ini](../alembic.ini)):
     ```powershell
     .\.venv\Scripts\alembic.exe upgrade head
     ```
  *(Note: `init_db(engine)` also ensures missing columns on existing databases during FastAPI startup.)*

---

## 6. Model Downloading and Caching

Both AI4Bharat models are gated on Hugging Face:
1. Visit [`ai4bharat/indictrans2-en-indic-1B`](https://huggingface.co/ai4bharat/indictrans2-en-indic-1B) (and optionally [`ai4bharat/indictrans2-en-indic-dist-200M`](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M)) and accept access terms.
2. For local execution, authenticate once:
   ```powershell
   .\.venv\Scripts\hf.exe auth login
   ```
   Hugging Face caches models locally under `%USERPROFILE%\.cache\huggingface\hub`.
3. If models are already cached locally and you want strictly offline inference:
   ```powershell
   $env:HF_HUB_OFFLINE = "1"
   $env:TRANSFORMERS_OFFLINE = "1"
   ```
4. In Docker Compose, `HF_TOKEN` is passed to the `api` container, and weights persist in the named volume `hf_cache` (`/root/.cache/huggingface`) so subsequent container restarts do not re-download ~4 GB of weights.

---

## 7. Local Backend & Frontend Startup

Start FastAPI (`IndicTrans2` loads once during startup lifespan):

```powershell
$env:PYTHONPATH = "backend"
$env:TAMIL_NOTIFY_API_KEY = "replace-with-local-key"
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Optionally start the Vite hot-reload frontend server in another terminal:

```powershell
npm --prefix frontend run dev
```

Verify local endpoints:
- Swagger UI: `http://127.0.0.1:8000/docs`
- React Dashboard (built `frontend/dist`): `http://127.0.0.1:8000/app/`
- Minimal HTML Console: `http://127.0.0.1:8000/`

---

## 8. Docker Compose Deployment

[docker-compose.yml](../docker-compose.yml) runs PostgreSQL 16 (`db`) and the CPU FastAPI image ([Dockerfile](../Dockerfile)) built with `backend/` and `frontend/dist/`:

```powershell
# 1. Confirm frontend bundle exists
Test-Path frontend/dist/index.html

# 2. Validate compose file + .env
docker compose config --quiet

# 3. Build image and start services in detached mode
docker compose build
docker compose up -d

# 4. Inspect running containers and startup logs
docker compose ps
docker compose logs -f api
```

---

## 9. Container Health Checks & Persistence

- **`db` Health Check:** Runs `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` every 5s (timeout 5s, retries 10). `api` waits until `db` reports `healthy`.
- **`api` Health Check:** Probes `http://127.0.0.1:8000/health/live` every 30s (`--start-period=120s` allows time for model load into memory).
- **Readiness Probe:** Check `http://localhost:8000/health/ready` (`200` when both PostgreSQL `SELECT 1` succeeds and the IndicTrans2 model is loaded; `503` while starting).
- **Persistent Volumes:**
  - `pg_data` → `/var/lib/postgresql/data` (templates, versions, translations, hashed API keys, glossaries, jobs)
  - `hf_cache` → `/root/.cache/huggingface` (downloaded Hugging Face model weights)

---

## 10. Shutdown and Restart Procedures

```powershell
# Restart only API after editing .env (e.g., key rotation or model change)
docker compose up -d --force-recreate api

# Graceful stop preserving database & model cache volumes
docker compose down

# Start existing built containers again
docker compose up -d
```

*(Avoid running `docker compose down -v` unless you intentionally want to wipe both `pg_data` and `hf_cache`.)*
