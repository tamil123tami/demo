# TamilNotify — Python SDK & CLI Guide (`docs/SDK_CLI.md`)

- **Package Versions:** `tamilnotify==0.2.0` (`sdk/python/`) · `tamil-notify==0.2.0` (monorepo root CLI + backend)
- **Source of Truth:** [sdk/python/tamilnotify/](../sdk/python/tamilnotify/), [sdk/python/tamil_notify_sdk/](../sdk/python/tamil_notify_sdk/), [cli/tamil_notify_cli/main.py](../cli/tamil_notify_cli/main.py)

---

## Table of Contents

- [1. Installation](#1-installation)
- [2. Client Initialization & API Key Configuration](#2-client-initialization--api-key-configuration)
- [3. SDK Quick Start & Translation](#3-sdk-quick-start--translation)
- [4. Template, Validation, Review & Runtime SDK Methods](#4-template-validation-review--runtime-sdk-methods)
- [5. Async Jobs, Glossary, Translation Memory & Keys (SDK)](#5-async-jobs-glossary-translation-memory--keys-sdk)
- [6. SDK Exception Handling & Safe Retries](#6-sdk-exception-handling--safe-retries)
- [7. CLI Installation & Global Options (`tamil-notify`)](#7-cli-installation--global-options-tamil-notify)
- [8. CLI Command Reference & Exit Codes](#8-cli-command-reference--exit-codes)
- [9. Runnable Examples](#9-runnable-examples)

---

## 1. Installation

Install the lightweight standalone Python SDK (depends only on `httpx>=0.27.0`):

```powershell
pip install ./sdk/python
```

Or install the full monorepo package (includes backend, SDK, and the `tamil-notify` console entry point):

```powershell
pip install -e .
```

*(You can also invoke the CLI directly from the repository root via `.\.venv\Scripts\python.exe cli\tamil_notify.py`.)*

---

## 2. Client Initialization & API Key Configuration

Set environment variables or pass credentials explicitly:

```powershell
$env:TAMIL_NOTIFY_URL = "http://localhost:8000"
$env:TAMIL_NOTIFY_API_KEY = "tn_live_your_project_key"
```

```python
from tamilnotify import TamilNotify

client = TamilNotify(
    api_key="YOUR_PROJECT_API_KEY",  # falls back to TAMIL_NOTIFY_API_KEY
    base_url="http://localhost:8000",  # falls back to TAMIL_NOTIFY_URL
    connect_timeout=10.0,
    read_timeout=120.0,
    max_retries=2,
    backoff_factor=0.25,
)
```

Use `with TamilNotify(...) as client:` to ensure the underlying `httpx.Client` closes cleanly. For existing callers expecting raw `dict` responses, `from tamil_notify_sdk import TamilNotifyClient` remains supported with identical method names.

---

## 3. SDK Quick Start & Translation

```python
from tamilnotify import TamilNotify

with TamilNotify(api_key="YOUR_PROJECT_API_KEY", base_url="http://localhost:8000") as client:
    # Ad-hoc translation (creates content-addressed template automatically and translates)
    res = client.translate(
        text="Hello {user_name}, your order is confirmed.",
        category="ecommerce",
        tone="formal",
        channel="sms",
    )
    print(res.translation)           # Translated Tamil body
    print(res.status)                # "pending_review"
    print(res.validation_passed)     # bool

    # Template-key translation
    saved = client.translate("payment_success", strategy="opaque", use_tm=True)
    print(saved.id, saved.translated_content)
```

---

## 4. Template, Validation, Review & Runtime SDK Methods

| Operation | SDK Call |
|---|---|
| Health check | `client.health()` → `HealthStatus(status, model_name)` |
| Create / upsert template | `client.create_template(key, name, content, category=..., tone=..., channel=..., brand_names=[...], sample_vars={...})` or `client.upsert_template(...)` |
| List / filter templates | `client.list_templates(query=..., category=..., channel=..., stale_only=False)` |
| Get / update / delete | `client.get_template(ident)`, `client.update_template(ident, content=...)`, `client.delete_template(ident)` |
| Version history | `client.list_versions(ident)` |
| List translations | `client.list_translations(ident, include_stale=True)` |
| Validate standalone EN/TA pair | `client.validate(source_content, translated_content, channel="sms", brand_names=[...], sample_vars={...})` |
| Revalidate saved translation | `client.validate_translation(translation_id)` |
| Edit translation | `client.edit_translation(translation_id, translated_content, actor="reviewer")` |
| Approve / reject | `client.approve_translation(translation_id, actor="reviewer")` / `client.reject_translation(...)` |
| Preview side-by-side | `client.preview(ident, sample_vars={...})` |
| Fetch & render runtime approved copy | `client.fetch_runtime(ident, variables={...}, fallback_content=...)` |
| Local rendering helper | `client.render_local("Hello {user_name}", {"user_name": "Arun"})` |

> [!NOTE]
> `client.fetch_runtime(..., fallback_content=...)` raises `NotFoundError` (`404`) when no approved non-stale translation exists unless `fallback_content` is supplied, in which case it returns an English fallback `RuntimeNotification(fallback=True)`.

---

## 5. Async Jobs, Glossary, Translation Memory & Keys (SDK)

- **Async Jobs:**
  ```python
  job = client.submit_job("payment_success", channel="sms")
  status = client.get_job(job.id)
  if status.status == "completed":
      result = client.get_job_result(job.id)
      print(result.translation.translation)
  elif status.status == "failed":
      client.retry_job(job.id)
  ```
- **Glossary:** `list_glossary()`, `create_glossary_term()`, `update_glossary_term()`, `delete_glossary_term()`.
- **Translation Memory:** `search_translation_memory(source_content, min_similarity=0.6, limit=5)`.
- **Projects & Keys:** `list_projects()`, `get_project(id)`, `create_project(key, name)` *(bootstrap key)*, `list_project_keys(pid)`, `create_project_key(pid, name=...)`, `rotate_project_key(pid, key_id)`, `revoke_project_key(pid, key_id)`.

---

## 6. SDK Exception Handling & Safe Retries

Exception hierarchy in [exceptions.py](../sdk/python/tamilnotify/exceptions.py):
- `TamilNotifyError` (base)
  - `NetworkError` (connect failures & read timeouts)
  - `TamilNotifyAPIError(status_code, detail)`
    - `AuthenticationError` (`401`, `503`)
    - `AuthorizationError` (`403`)
    - `NotFoundError` (`404`)
    - `RateLimitError` (`429`, exposes `.retry_after`)
    - `ValidationError` (`422` on non-`/translate` routes)
    - `TranslationError` (`422` / `502` on `/translate` routes)
    - `ServerError` (`>=500`)

All error messages run through `redact_secret()` so API keys never leak into tracebacks or logs. Automatic retries (`max_retries` on `429`/`502`/`503`/`504`/transport errors) apply **strictly** to idempotent operations (`idempotent=True`); record-creating writes (`create_template`, `translate`, `submit_job`, etc.) never auto-retry.

---

## 7. CLI Installation & Global Options (`tamil-notify`)

Global flags before subcommand:
- `--base-url` (defaults to `TAMIL_NOTIFY_URL` or `http://127.0.0.1:8000`)
- `--api-key` (defaults to `TAMIL_NOTIFY_API_KEY`)
- `--format {json,human}` (default `json`)
- `--timeout` (default `120.0` seconds)

Run `tamil-notify --help` or `tamil-notify <group> --help` for built-in usage documentation.

---

## 8. CLI Command Reference & Exit Codes

### Command Groups
- **Templates:**
  - `tamil-notify templates create --key K --name N --content "..." [--content-file path] [--category C] [--tone formal|friendly|neutral] [--channel sms|push|email] [--brands PayFlow] [--vars '{"k":"v"}']`
  - `tamil-notify templates list [--query Q] [--category C] [--channel C] [--stale]`
  - `tamil-notify templates get <id_or_key>`
  - `tamil-notify templates update <id_or_key> [--content "..."] [--tone ...]`
  - `tamil-notify templates delete <id_or_key>`
  - *(Backward-compatible flat aliases: `tamil-notify create`, `tamil-notify list`, `tamil-notify fetch`)*
- **Translation & Validation:**
  - `tamil-notify translate <id_or_key>` / `tamil-notify translate --text "..." --category ecommerce` / `tamil-notify translate --batch-file templates.csv` (supports `.json` and `.csv`)
  - `tamil-notify validate --translation-id 1` or `--source "..." --translated "..."`
  - `tamil-notify approve <translation_id> [--actor name] [--notes text]`
  - `tamil-notify reject <translation_id> [--actor name] [--notes text]`
  - `tamil-notify preview <id_or_key> --vars '{"k":"v"}'`
  - `tamil-notify runtime <id_or_key> --vars '{"k":"v"}'`
- **Async Jobs:** `tamil-notify jobs {submit,list,status,result,retry}`
- **Projects & Keys:** `tamil-notify projects {list,create,get}`, `tamil-notify keys {list,create,rotate,revoke}`
- **Glossary & TM:** `tamil-notify glossary {list,add,update,delete}`, `tamil-notify memory search --text "..."`
- **CI Workflows:** `tamil-notify sync --file manifest.json [--translate]`, `tamil-notify check [--file manifest.json] [--channel sms]`

### Exit Codes
- `0` (`EXIT_OK`): Success (`validate` passed / `check` passed / API 2xx)
- `1` (`EXIT_API_OR_VALIDATION_ERROR`): API `4xx`/`5xx`, validation failure, or `check` issues found
- `2` (`EXIT_USAGE_OR_CONFIG`): Missing `TAMIL_NOTIFY_API_KEY`, bad JSON/CSV, or invalid arguments
- `3` (`EXIT_AUTH_ERROR`): HTTP `401` / `403` / `503` authentication or permission failure
- `4` (`EXIT_RATE_LIMIT`): HTTP `429` rate limit exceeded
- `5` (`EXIT_NETWORK_ERROR`): Connection error or timeout

---

## 9. Runnable Examples

See [examples/README.md](../examples/README.md) and:
- [examples/sdk_quickstart/app_integration.py](../examples/sdk_quickstart/app_integration.py)
- [examples/ecommerce/order_notifications.py](../examples/ecommerce/order_notifications.py)
- [examples/fintech/payment_alerts.py](../examples/fintech/payment_alerts.py)
- [examples/authentication/otp_and_login.py](../examples/authentication/otp_and_login.py)
