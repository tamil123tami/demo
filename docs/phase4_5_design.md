# Phase 4 & Phase 5 Design — Multi-Tenant API, Auth, Database & Migrations

**Source of Truth:** `PROJECT_AUDIT.md`, Phase 2–3 implementation (`88 passed, 17 skipped`), and current environment findings (`psql` / Docker Desktop unavailable; `alembic` and `psycopg` not yet in `pyproject.toml`).

---

## 1. Existing Gap Summary (Audited)

- **Auth (`backend/app/core/security.py`):** Uses a single static global `TAMIL_NOTIFY_API_KEY` env var. No user/project association, no hashed key storage, and no rotation/revocation.
- **Tenant Isolation:** `User`, `Project`, `Template.project_id`, and `GlossaryTerm.project_id` exist in ORM/migrations, but `TemplateManager`, `GlossaryManager`, `TranslationMemory`, and API routes never scope queries by `project_id`; `Template.template_key` and `GlossaryTerm.(source_term_lower, category)` have global uniqueness constraints.
- **Database Compatibility (`backend/app/database/session.py`):** `_ensure_column(engine, "translations", "tm_hit", "BOOLEAN NOT NULL DEFAULT 0")` uses integer default `0`, which fails on PostgreSQL (`DEFAULT FALSE` required). `psycopg[binary]` and `alembic` are absent from `pyproject.toml`.
- **Missing API Controls:** No standalone `/validate` endpoints, no job `/result` or `/retry` endpoints, no rate limiting, no CORS configuration, and no readiness probe (`/health/ready`).

---

## 2. Proposed Changes

### Phase 5 — Database, Migrations & Tenant Isolation
1. **ORM & Migration (`0002_multi_tenant_api_keys.py`):**
   - Add `ProjectApiKey` (`project_api_keys`: `project_id`, `user_id`, `name`, `key_prefix`, `key_hash`, `is_active`, `revoked_at`, `last_used_at`, `created_at`).
   - Add `TranslationJob.project_id` (FK -> `projects.id`, indexed) and backfill existing jobs cleanly in migration.
   - Change `Template` uniqueness from global `template_key` to composite `(project_id, template_key)` and `GlossaryTerm` uniqueness to `(project_id, source_term_lower, category)` using Alembic batch mode for SQLite + native DDL for PostgreSQL.
2. **PostgreSQL DDL Fix (`session.py` & `pyproject.toml`):**
   - Add `"psycopg[binary]>=3.2.0"` and `"alembic>=1.14.0"` to `pyproject.toml`.
   - Fix `_ensure_column` boolean defaults (`FALSE` for PostgreSQL / portable SQL) and upgrade helper for `project_api_keys` and `translation_jobs.project_id`.
3. **Strict Project Scoping Across Services:**
   - Scope `TemplateManager(session, project_id=...)`, `GlossaryManager(session, project_id=...)`, and `TranslationMemory(session, project_id=...)` to `project_id` on every read/write/revalidate/runtime query, using transactional rollback on failures.

### Phase 4 — Multi-Tenant Auth, Security & API Improvements
1. **Authentication & Key Lifecycle (`security.py` + endpoints):**
   - Validate `X-API-Key` against SHA-256 `key_hash` in `project_api_keys` using constant-time `hmac.compare_digest`. Reject revoked/inactive keys (`401`).
   - Preserve `TAMIL_NOTIFY_API_KEY` solely as a bootstrap/admin credential for the `"default"` workspace (never granting implicit access to other tenants' templates/translations/glossaries/TM). Fail closed (`503`) if neither env key nor any DB key is configured.
   - Project & Key endpoints (`POST /api/v1/users`, `GET /api/v1/projects/{id}`, `GET/POST /api/v1/projects/{id}/keys`, `.../rotate`, `.../revoke`): never expose hashes or secrets on GET/list; return freshly generated `plaintext_key` once on create/rotate.
2. **New API Capabilities:**
   - `POST /api/v1/validate` & `POST /api/v1/translations/{id}/validate`
   - `GET /api/v1/jobs/{job_id}/result` & `POST /api/v1/jobs/{job_id}/retry`
   - `GET /health/live` & `GET /health/ready` (preserving authenticated `GET /health`)
   - In-memory sliding-window per-project `RateLimiter` (`429 Too Many Requests`) on expensive translation/job routes (`TAMIL_NOTIFY_RATE_LIMIT_REQUESTS` / `TAMIL_NOTIFY_RATE_LIMIT_WINDOW_SECONDS`).
   - `CORSMiddleware` configured via `TAMIL_NOTIFY_CORS_ORIGINS`, plus global exception handler preventing stack-trace or credential leaks.
