# TamilNotify — REST API Reference

- **API Version:** `0.2.0` (`title="TamilNotify API"`)
- **Swagger / OpenAPI UI:** `http://localhost:8000/docs`
- **Source of Truth:** [main.py](../backend/app/main.py), [routes.py](../backend/app/api/routes.py), [api.py](../backend/app/schemas/api.py)

---

## Table of Contents

- [1. Authentication & Error Format](#1-authentication--error-format)
- [2. Health & System Endpoints](#2-health--system-endpoints)
- [3. Template & Version Management](#3-template--version-management)
- [4. Translation & Async Jobs](#4-translation--async-jobs)
- [5. Validation & Human Review Endpoints](#5-validation--human-review-endpoints)
- [6. Preview & Runtime Rendering](#6-preview--runtime-rendering)
- [7. Glossary & Translation Memory](#7-glossary--translation-memory)
- [8. Users, Projects & API Keys](#8-users-projects--api-keys)

---

## 1. Authentication & Error Format

Every `/health` and `/api/v1/*` endpoint requires an `X-API-Key` HTTP header:

```http
X-API-Key: tn_live_example_key_placeholder
Content-Type: application/json
```

- **Auth Scopes:**
  - **Project-scoped keys (`tn_live_...`):** Access strictly the owning `project_id`. Cross-project IDs return `404 Not Found`.
  - **Bootstrap key (`TAMIL_NOTIFY_API_KEY`):** Scoped to the `default` project for content, and required (`403` otherwise) to create tenant projects or manage users.
- **Standard Error Payload:** `{"detail": "<reason string or structured error object>"}`
- **Common Error Codes:** `401` (missing/invalid/revoked key), `403` (non-admin key on admin endpoint), `404` (template/translation/job/project missing in project scope), `409` (duplicate key or job state conflict), `422` (validation failure, placeholder corruption, missing render vars, blocked approval), `429` (per-project translation rate limit exceeded, includes `Retry-After`), `502` (provider error), `503` (auth unconfigured or model not loaded).

---

## 2. Health & System Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health/live` | None | Liveness probe → `{"status": "alive"}` |
| `GET` | `/health/ready` | None | Readiness probe → `200` / `503` with `{"status", "database", "model_loaded", "model_name"}` |
| `GET` | `/health` | `X-API-Key` | Authenticated status → `{"status": "ok", "model_name": "ai4bharat/indictrans2-en-indic-1B"}` |
| `GET` | `/api/v1/dashboard/stats` | `X-API-Key` | Project KPI counts (`DashboardStatsResponse`) |

---

## 3. Template & Version Management

### Create Template — `POST /api/v1/templates` (`201 Created`)

**Request (`TemplateCreateRequest`):**
```json
{
  "template_key": "payment_success",
  "name": "Payment Success Alert",
  "subject": "Payment Confirmation",
  "content": "Your payment of ₹{amount} was successful.",
  "category": "transactional",
  "notification_type": "general",
  "tone": "neutral",
  "context_description": "Customer payment confirmation alert.",
  "channel": "sms",
  "brand_names": ["PayFlow"],
  "sample_vars": { "amount": "500" }
}
```
- `tone`: `"formal" | "friendly" | "neutral"`
- `channel`: `"sms" | "push" | "email"`

**Response (`TemplateResponse`, `201`):**
```json
{
  "id": 1,
  "project_id": 1,
  "template_key": "payment_success",
  "name": "Payment Success Alert",
  "category": "transactional",
  "notification_type": "general",
  "tone": "neutral",
  "context_description": "Customer payment confirmation alert.",
  "channel": "sms",
  "source_language": "en",
  "current_version": 1,
  "subject": "Payment Confirmation",
  "content": "Your payment of ₹{amount} was successful.",
  "content_hash": "...",
  "brand_names": ["PayFlow"],
  "sample_vars": { "amount": "500" },
  "created_at": "2026-12-26T18:40:00Z",
  "updated_at": "2026-12-26T18:40:00Z"
}
```
- Errors: `409` on duplicate `template_key` in project; `422` on malformed placeholder syntax.

### Retrieve, Update, Delete & Version History

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/v1/templates` | Query params: `query`, `category`, `channel`, `stale_only` (`bool`) → `list[TemplateResponse]` |
| `GET` | `/api/v1/templates/{identifier}` | Accepts `template_key` or numeric `id` → `TemplateResponse` (`404` if missing) |
| `PUT` | `/api/v1/templates/{identifier}` | Partial `TemplateUpdateRequest`; changing `content`/`subject` increments `current_version`, records a new `TemplateVersion`, and marks prior translations `is_stale=true`; changing `brand_names` revalidates and returns active translations to `pending_review`. |
| `DELETE` | `/api/v1/templates/{identifier}` | Deletes template & cascade versions/translations (`204 No Content`) |
| `GET` | `/api/v1/templates/{identifier}/versions` | Returns immutable English snapshot list (`list[TemplateVersionResponse]`) |

---

## 4. Translation & Async Jobs

### Translate Template — `POST /api/v1/templates/{identifier}/translate` (`201 Created`)
Protected by per-project sliding-window rate limiter (`rate_limit_translation`).

**Request (`TranslateRequest`, optional body):**
```json
{
  "target_language": "ta",
  "channel": "sms",
  "strategy": "opaque",
  "use_tm": true,
  "tm_threshold": 0.85,
  "context": {
    "category": "transactional",
    "tone": "formal",
    "description": "Payment confirmation alert",
    "glossary": { "payment": ["கட்டண"] }
  }
}
```

**Response (`TranslationResponse`, `201`):**
```json
{
  "id": 1,
  "template_id": 1,
  "source_version": 1,
  "target_language": "ta",
  "channel": "sms",
  "translated_subject": "கொடுப்பனவு உறுதிப்படுத்தல்",
  "translated_content": "நீங்கள் செலுத்திய ₹{amount} பணம் வெற்றிகரமாக செலுத்தப்பட்டது.",
  "model_name": "ai4bharat/indictrans2-en-indic-1B",
  "status": "pending_review",
  "is_stale": false,
  "validation_passed": true,
  "validation_errors": [],
  "validation_warnings": [],
  "context_used": { "...": "..." },
  "tm_hit": false,
  "tm_similarity": null,
  "tm_source_translation_id": null,
  "reviewed_by": null,
  "review_notes": null,
  "created_at": "2026-12-26T18:42:46Z",
  "updated_at": "2026-12-26T18:42:46Z"
}
```
- Errors: `404` missing template; `422` if model drops/alters/corrupts a placeholder (returns structured `missing`, `duplicated`, `unexpected`, `unrestored_tags`, `restored_text`); `429` rate limit exceeded; `502` provider failure.

### List Translations — `GET /api/v1/templates/{identifier}/translations` (`200 OK`)
- Query param: `include_stale` (`bool`, default `true`) → returns `list[TranslationResponse]`.

### Async Translation Jobs

| Method | Path | Status | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/templates/{identifier}/translate-async` | `202` | Enqueue `TranslateRequest` in background → `TranslationJobResponse` (`status="queued"`) |
| `GET` | `/api/v1/jobs` | `200` | List jobs in project (optional `?status=queued|running|completed|failed`) |
| `GET` | `/api/v1/jobs/{job_id}` | `200` | Inspect job status (`queued`, `running`, `completed`, `failed`, `latency_ms`) |
| `GET` | `/api/v1/jobs/{job_id}/result` | `200` | Returns `TranslationJobResultResponse` (`409` while queued/running; `422` if failed) |
| `POST` | `/api/v1/jobs/{job_id}/retry` | `202` | Retry a `failed` job (`409` if job not failed) |

---

## 5. Validation & Human Review Endpoints

### Validate Persisted Translation — `POST /api/v1/translations/{translation_id}/validate` (`200 OK`)
Re-runs deterministic validation on translation `translation_id` against current source, brands, and project glossary rules:
```json
{
  "translation_id": 1,
  "passed": true,
  "status": "pending_review",
  "errors": [],
  "warnings": [],
  "metrics": {
    "channel": "sms",
    "char_count": 56,
    "raw_char_count": 61,
    "subject_char_count": 26,
    "rendered_with_sample_vars": true,
    "sms_parts": 1,
    "linguistic_quality_verified": false,
    "requires_human_review": true
  }
}
```

### Standalone Validation — `POST /api/v1/validate` (`200 OK`)
Validates an arbitrary English + Tamil pair without writing to the database (`StandaloneValidateRequest`):
```json
{
  "source_content": "Your order #{order_id} worth ₹500 shipped.",
  "translated_content": "₹500 மதிப்புள்ள உங்கள் ஆர்டர் #{order_id} அனுப்பப்பட்டது.",
  "category": "ecommerce",
  "tone": "formal",
  "channel": "sms",
  "brand_names": [],
  "sample_vars": { "order_id": "ORD-102" },
  "glossary": {}
}
```
Returns `ValidationResultResponse` (`translation_id: null`).

### Edit, Approve & Reject Translation

- **Edit — `PUT /api/v1/translations/{translation_id}` (`200 OK`):**
  Request (`EditTranslationRequest`): `{"translated_content": "...", "translated_subject": "...", "actor": "reviewer", "notes": "Natural phrasing"}`. Reruns validation and sets status to `pending_review`.
- **Approve — `POST /api/v1/translations/{translation_id}/approve` (`200 OK`):**
  Request (`ApproveRejectRequest`): `{"actor": "reviewer", "notes": "Verified"}`. Returns `422` (`ApprovalBlockedError`) if `validation_passed` is `false` or `is_stale` is `true`. Supersedes any prior approved translation for the same `(template, version, channel)`.
- **Reject — `POST /api/v1/translations/{translation_id}/reject` (`200 OK`):**
  Marks translation `status="rejected"` with audit row in `translation_reviews`.

---

## 6. Preview & Runtime Rendering

### Preview — `POST /api/v1/templates/{identifier}/preview` (`200 OK`)
Request (`PreviewRequest`): `{"sample_vars": {"amount": "500"}, "translation_id": null, "channel": "sms"}`.
Returns `PreviewResponse` with side-by-side English and Tamil templates + rendered strings, channel limits, SMS Unicode `sms_parts`, errors, and warnings (`422` on missing `sample_vars`).

### Runtime Delivery — `POST /api/v1/templates/{identifier}/runtime` (`200 OK`)
Serves **only** `approved`, non-stale (`is_stale=false`), valid translations.
- **Request (`RuntimeFetchRequest`):**
  ```json
  { "variables": { "amount": "500" }, "target_language": "ta", "channel": "sms" }
  ```
- **Response (`RuntimeFetchResponse`):**
  ```json
  {
    "template_key": "payment_success",
    "source_version": 1,
    "target_language": "ta",
    "channel": "sms",
    "translation_id": 1,
    "translated_subject": "...",
    "rendered_subject": "...",
    "translated_content": "...",
    "rendered_content": "..."
  }
  ```
- Returns `404` when no approved non-stale translation exists; `422` with `missing_variables` if any placeholder is missing from `variables`.

---

## 7. Glossary & Translation Memory

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/glossary` | List glossary terms (`?category=`, `?active_only=true`, `?query=`) |
| `POST` | `/api/v1/glossary` (`201`) | Create term (`source_term`, `allowed_tamil_stems`, `category`, `preferred_tamil`, `note`, `is_active`); `409` on duplicate `(source_term, category)` |
| `PUT` | `/api/v1/glossary/{term_id}` | Update term & transactionally revalidate affected project templates |
| `DELETE` | `/api/v1/glossary/{term_id}` (`204`) | Delete term & revalidate affected templates |
| `POST` | `/api/v1/translation-memory/search` | Search approved project TM entries (`TranslationMemorySearchRequest` → `list[TranslationMemoryMatchResponse]`) |

---

## 8. Users, Projects & API Keys

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` / `POST` | `/api/v1/users` | Bootstrap key (`403` otherwise) | List or create developer/reviewer users |
| `GET` | `/api/v1/projects` | Any valid key | List accessible projects (all for bootstrap, owning project for scoped key) |
| `GET` | `/api/v1/projects/{project_id}` | Project member / bootstrap | Get project details (`404` cross-project) |
| `POST` | `/api/v1/projects` (`201`) | Bootstrap key (`403` otherwise) | Create new isolated project (`409` on duplicate `project_key`) |
| `GET` | `/api/v1/projects/{project_id}/keys` | Project / bootstrap | List key metadata (`key_prefix`, `is_active`, `revoked_at`, never raw hash) |
| `POST` | `/api/v1/projects/{project_id}/keys` (`201`) | Project / bootstrap | Issue new `tn_live_...` key (`plaintext_key` shown once) |
| `POST` | `/api/v1/projects/{project_id}/keys/{key_id}/rotate` | Project / bootstrap | Revoke old key and issue replacement (`409` if already revoked) |
| `POST` | `/api/v1/projects/{project_id}/keys/{key_id}/revoke` | Project / bootstrap | Revoke active key |
