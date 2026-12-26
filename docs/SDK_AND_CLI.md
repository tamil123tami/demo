# TamilNotify Python SDK & CLI Guide

## 1. Installation

Install the lightweight standalone Python SDK (depends only on `httpx`):

```bash
pip install ./sdk/python
```

Or install the full monorepo package (includes FastAPI server and the `tamil-notify` CLI entry point):

```bash
pip install -e .
```

---

## 2. Authentication

TamilNotify uses project-scoped `X-API-Key` credentials (`tn_live_...`) managed in the dashboard or via CLI/API:

```bash
export TAMIL_NOTIFY_URL="http://localhost:8000"
export TAMIL_NOTIFY_API_KEY="tn_live_your_project_key"
```

---

## 3. SDK Quick Start (`tamilnotify`)

```python
from tamilnotify import TamilNotify

with TamilNotify(
    api_key="YOUR_PROJECT_API_KEY",
    base_url="http://localhost:8000",
) as client:
    result = client.translate(
        text="Hello {user_name}, your order is confirmed.",
        category="ecommerce",
    )
    print(result.translation)
```

> Backward compatibility: existing code importing `from tamil_notify_sdk import TamilNotifyClient` continues to work identically.

---

## 4. Complete SDK Workflows

### Templates, Validation & Runtime Rendering

```python
from tamilnotify import TamilNotify, MissingVariableError

with TamilNotify(api_key="YOUR_PROJECT_API_KEY", base_url="http://localhost:8000") as client:
    tpl = client.upsert_template(
        "order_confirmed",
        "Order Confirmed",
        "Hello {user_name}, order #{order_id} worth ₹{amount} is confirmed.",
        category="ecommerce",
        tone="formal",
        channel="sms",
        brand_names=["PayFlow"],
        sample_vars={"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"},
    )

    tr = client.translate(tpl.template_key)
    report = client.validate(tpl.content, tr.translation, category="ecommerce")
    if report.passed:
        client.approve_translation(tr.id, actor="localization_lead")

    runtime = client.fetch_runtime(
        tpl.template_key,
        variables={"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"},
        fallback_content=tpl.content,
    )
    print(runtime.rendered_content)
```

### Async Jobs & Error Handling

```python
from tamilnotify import (
    TamilNotify,
    AuthenticationError,
    RateLimitError,
    ValidationError,
    TranslationError,
    NetworkError,
)

with TamilNotify(api_key="YOUR_PROJECT_API_KEY") as client:
    try:
        job = client.submit_job("order_confirmed", channel="sms")
        status = client.get_job(job.id)
        if status.status == "completed":
            res = client.get_job_result(job.id)
            print(res.translation.translation if res.translation else "")
        elif status.status == "failed":
            client.retry_job(job.id)
    except AuthenticationError:
        print("Invalid or revoked project API key.")
    except RateLimitError as exc:
        print(f"Rate limited; retry after {exc.retry_after}s")
    except (ValidationError, TranslationError) as exc:
        print(f"Validation/translation error ({exc.status_code}): {exc.detail}")
    except NetworkError as exc:
        print(f"Network or timeout failure: {exc}")
```

### Glossary, Translation Memory & API Key Lifecycle

```python
# Glossary & TM
term = client.create_glossary_term("refund", ["பணம் திரும்ப", "ரீஃபண்ட"], category="fintech")
client.update_glossary_term(term.id, note="Standard fintech refund stems")
matches = client.search_translation_memory("Your refund was processed.", category="fintech")

# Project & API Key Management
projects = client.list_projects()
keys = client.list_project_keys(projects[0].id)
created = client.create_project_key(projects[0].id, name="worker-key")
rotated = client.rotate_project_key(projects[0].id, created.key.id)
client.revoke_project_key(projects[0].id, rotated.key.id)
```

---

## 5. CLI Command Reference (`tamil-notify`)

Global options: `--base-url`, `--api-key`, `--format {json,human}`, `--timeout`.

- **Templates:**
  - `tamil-notify templates create --key ... --name ... --content ...` (alias: `create`)
  - `tamil-notify templates list [--query ...] [--category ...] [--channel ...] [--stale-only]` (alias: `list`)
  - `tamil-notify templates get <identifier>`
  - `tamil-notify templates update <identifier> [--content ...]`
  - `tamil-notify templates delete <identifier>`
- **Translation, Validation, Preview & Runtime:**
  - `tamil-notify translate <identifier>` OR `tamil-notify translate --text "..." --category ecommerce` OR `tamil-notify translate --batch-file batch.csv`
  - `tamil-notify validate --translation-id 12` OR `tamil-notify validate --source "..." --translated "..."`
  - `tamil-notify preview <identifier> --vars '{"user_name":"Arun"}'`
  - `tamil-notify runtime <identifier> --vars '{"user_name":"Arun"}'` (alias: `fetch`)
  - `tamil-notify approve <translation_id>` / `tamil-notify reject <translation_id>`
- **Async Jobs:** `tamil-notify jobs submit|list|status|result|retry`
- **Projects & Keys:** `tamil-notify projects list|create|get`, `tamil-notify keys list|create|rotate|revoke`
- **Glossary:** `tamil-notify glossary list|add|update|delete`
- **Translation Memory:** `tamil-notify memory search --text "..."`
- **CI Gates:** `tamil-notify sync --file templates.json --translate`, `tamil-notify check --file templates.json`

### Exit Codes

| Code | Meaning |
|---:|---|
| `0` | Success |
| `1` | API error, failed validation (`validate`), or unapproved templates (`check`) |
| `2` | Invalid arguments, invalid file input, or missing API key |
| `3` | Authentication or authorization failure (`401`, `403`, `503`) |
| `4` | Rate limit exceeded (`429`) |
| `5` | Network or timeout error |
