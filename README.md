# TamilNotify

Open-source **Tamil Notification Template Translation Engine** for developers.

TamilNotify turns English product notifications (OTP alerts, order updates, payment confirmations, reminders) into validated, version-tracked Tamil templates while preserving `{var_name}` placeholders, brand names, static codes, URLs, emails, numbers, and dates.

---

## What Is Built

- **Translation Engine (`backend/app/translation/`):**
  - Uses **`ai4bharat/indictrans2-en-indic-1B`** as the default model (with **`ai4bharat/indictrans2-en-indic-dist-200M`** available as `FAST_MODEL`), running on CUDA or CPU.
  - Thread-safe `RLock` around model loading and `IndicProcessor` batch inference so concurrent `/translate` requests never collide.
  - Source-aware post-processing ([postprocess_fix.py](backend/app/translation/postprocess_fix.py)) restores colon punctuation (`ஃ` → `:` only up to non-numeric source colons, preserving genuine Tamil `எஃகு`/`அஃது`/`ஃபோன்`) and repairs split comma-grouped / Indian lakh amounts (`₹2,500.00`, `₹1,00,000.50`).
- **Placeholder Engine (`backend/app/placeholders/`):**
  - Parses `{var_name}` syntax and rejects malformed braces (`TemplateSyntaxError`).
  - Masks variables with non-colliding `<ID901+>` sentinel tags above `IndicProcessor`'s internal `<ID1..n>` entity tags, handles Tamil SOV reordering and adjacent Tamil suffixes (`{var}க்கு`, `{var}-க்கு`, `{var}-ஐ`), strips accidental spaces after `₹`/`$`/`€`/`£`, and rejects missing, duplicated, or altered placeholders.
- **Small Glossary & Brand/Code Protection (`backend/app/intelligence/`):**
  - Masks brand names (e.g., `PayFlow`) and static alphanumeric codes (e.g., `TXN99812`, `ORD-5520`) alongside placeholders so they are never transliterated.
  - Checks required domain terminology (`refund`, `stock`, `assignment`) with suffix-tolerant Tamil stems and flags missing terms without auto-replacing text.
- **Deterministic Validation Engine (`backend/app/validation/`):**
  - Returns `errors` and `warnings` separately while keeping every translation in `pending_review`.
  - Validates empty/invalid Unicode output, Tamil script presence, placeholders, numbers, currency symbols, dates, times (`8:00 PM` and `10:30 AM`), URLs, emails, line breaks, brand & static-code preservation, glossary rules, and UCS-2 Unicode SMS length (`70` chars for 1 part, `67` chars/part after — checked only when `channel == "sms"` on `sample_vars`-rendered text).
- **Template Management & Storage (`backend/app/templates/`, `backend/app/database/`):**
  - SQLite default (`sqlite:///./tamil_notify.db`) with `DATABASE_URL` env support for PostgreSQL *(PostgreSQL connection support is configured, though untested against a live PostgreSQL server)*.
  - Immutable English `TemplateVersion` history (`v1, v2, ...`); changing English content automatically marks older translations `is_stale = True`.
  - Changing `brand_names` revalidates existing translations and returns them to `pending_review`.
  - Supports `edit` (reruns validation), `approve` (blocked while errors or staleness remain; supersedes any prior active `approved` translation for the same template, version, language, and channel), and `reject`.
  - Safe single-pass `{var_name}` runtime rendering (`render_template`) rejecting missing variables.
- **FastAPI REST API, Preview UI & CLI (`backend/app/`, `cli/`):**
  - All API endpoints (`/health` and `/api/v1/...`) protected by `X-API-Key` matched against `TAMIL_NOTIFY_API_KEY` (failing closed with `503` if unset).
  - Plain HTML/JS preview & review console served at `GET /` (user enters API key in browser; never embedded in code).
  - CLI (`cli/tamil_notify.py`) with `create`, `list`, `translate`, `approve`, `preview`, and `fetch`.

---

## Measured Benchmarks (RTX 4050 Laptop GPU, 6 GB VRAM)

Warmed-up batch size 8 across 20 sample notifications ([module1_200m_vs_1b.md](outputs/module1_200m_vs_1b.md) / [scripts/compare_200m_vs_1b.py](scripts/compare_200m_vs_1b.py)):

| Model | Batch-8 Per-Item Latency | Peak VRAM (Batch-8) |
|---|---:|---:|
| `ai4bharat/indictrans2-en-indic-1B` (default) | `248.14 ms` | `2534.46 MB` |
| `ai4bharat/indictrans2-en-indic-dist-200M` (`FAST_MODEL`) | `154.67 ms` | `827.01 MB` |

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI route handlers
│   │   ├── core/           # X-API-Key authentication
│   │   ├── database/       # SQLAlchemy 2.0 session & ORM models
│   │   ├── intelligence/   # Required glossary checks & brand/static-code masking
│   │   ├── placeholders/   # {var_name} parser, masker, restorer, validator
│   │   ├── schemas/        # Pydantic v2 request/response models
│   │   ├── templates/      # TemplateManager & safe variable renderer
│   │   ├── translation/    # IndicTrans2Provider & post-process normalizer
│   │   ├── ui/             # Plain HTML/JS preview & review page
│   │   ├── validation/     # Deterministic TranslationValidator
│   │   └── main.py         # FastAPI app + single-load lifespan
│   └── tests/              # Pytest suite (68 tests)
├── cli/
│   ├── tamil_notify.py
│   └── tamil_notify_cli/   # CLI client (create, list, translate, approve, preview, fetch)
├── datasets/               # 20 sample notification templates
├── docs/                   # Known model issues & findings
├── scripts/                # Benchmark & evaluation scripts
└── pyproject.toml
```

---

## Setup

1. **Create a Python 3.12 virtual environment and install dependencies** (PowerShell):
   ```powershell
   uv venv --python 3.12 .venv
   uv pip install --python .venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cu126
   uv pip install --python .venv\Scripts\python.exe "transformers>=4.45.0,<5.0.0" sentencepiece sacremoses accelerate IndicTransToolkit "sqlalchemy>=2.0.30" "fastapi>=0.115.0" "uvicorn>=0.32.0" "httpx>=0.27.0" pytest
   ```
2. **Accept Hugging Face model access & log in** (IndicTrans2 models are gated):
   - Accept access on Hugging Face for [`ai4bharat/indictrans2-en-indic-1B`](https://huggingface.co/ai4bharat/indictrans2-en-indic-1B) (and optionally [`ai4bharat/indictrans2-en-indic-dist-200M`](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M)).
   - Log in with a Read token:
     ```powershell
     .\.venv\Scripts\hf.exe auth login
     ```

---

## Running the Server & Preview UI

Start FastAPI (`IndicTrans2-1B` loads once at startup):

```powershell
$env:PYTHONPATH = "backend"
$env:TAMIL_NOTIFY_API_KEY = "change-me-local-key"
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

- **Preview & Review UI:** http://127.0.0.1:8000/ (enter `change-me-local-key` in the API Key field and click **Connect / Refresh**)
- **OpenAPI Docs:** http://127.0.0.1:8000/docs
- **Optional environment variables:**
  - `DATABASE_URL` — defaults to `sqlite:///./tamil_notify.db`
  - `TAMIL_NOTIFY_MODEL_NAME` — override model (e.g., `ai4bharat/indictrans2-en-indic-dist-200M`)

---

## CLI Usage

In a separate PowerShell terminal while the server is running:

```powershell
$env:TAMIL_NOTIFY_API_KEY = "change-me-local-key"

# 1. Create a template
.\.venv\Scripts\python.exe cli\tamil_notify.py create `
  --key order_shipped `
  --name "Order Shipped" `
  --content "Welcome to PayFlow, {user_name}! Your order #{order_id} worth ₹{amount} shipped." `
  --category ecommerce `
  --channel sms `
  --brands PayFlow

# 2. List / search templates
.\.venv\Scripts\python.exe cli\tamil_notify.py list --query PayFlow

# 3. Translate to Tamil (saved as pending_review)
.\.venv\Scripts\python.exe cli\tamil_notify.py translate order_shipped

# 4. Side-by-side preview with sample variables
.\.venv\Scripts\python.exe cli\tamil_notify.py preview order_shipped --vars '{"user_name":"Arun","order_id":"ORD-1024","amount":"1,499"}'

# 5. Approve translation (by translation ID)
.\.venv\Scripts\python.exe cli\tamil_notify.py approve 1 --actor reviewer

# 6. Fetch & render approved, non-stale translation for runtime use
.\.venv\Scripts\python.exe cli\tamil_notify.py fetch order_shipped --vars '{"user_name":"Arun","order_id":"ORD-1024","amount":"1,499"}'
```

---

## REST API Endpoints

All endpoints below require the `X-API-Key` header matching `TAMIL_NOTIFY_API_KEY` (only `GET /` for the static UI shell is unauthenticated):

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Health check & active model name |
| `POST` | `/api/v1/templates` | Create template (`v1`) |
| `GET` | `/api/v1/templates` | List & search (`query`, `category`, `channel`, `stale_only`) |
| `GET` | `/api/v1/templates/{id_or_key}` | Get template |
| `PUT` | `/api/v1/templates/{id_or_key}` | Update metadata/content (bumps version & marks stale on text change) |
| `DELETE` | `/api/v1/templates/{id_or_key}` | Delete template |
| `GET` | `/api/v1/templates/{id_or_key}/versions` | List English version history |
| `POST` | `/api/v1/templates/{id_or_key}/translate` | Translate & validate (`422` if placeholder lost/altered) |
| `GET` | `/api/v1/templates/{id_or_key}/translations` | List translations |
| `PUT` | `/api/v1/translations/{id}` | Edit Tamil translation & rerun validation |
| `POST` | `/api/v1/translations/{id}/approve` | Approve (blocked `422` if errors or stale) |
| `POST` | `/api/v1/translations/{id}/reject` | Reject translation |
| `POST` | `/api/v1/templates/{id_or_key}/preview` | Side-by-side EN/TA preview (`422` on missing vars) |
| `POST` | `/api/v1/templates/{id_or_key}/runtime` | Fetch & render approved, non-stale translation (`422` on missing vars) |

---

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe backend\tests -v
```

All tests use temporary SQLite databases under pytest's `tmp_path` (leaving `tamil_notify.db` untouched).

---

## Known Issues & Remaining Roadmap

- **Linguistic & model edge cases:** See [docs/module1_known_issues.md](docs/module1_known_issues.md) (e.g., `"Welcome to PayFlow, {user_name}"` attaching `-க்கு` to `{user_name}`, `"bill is due"` translated as `"about to be paid"`, and domain vocabulary gaps caught by glossary warnings).
- **Not built yet:** Installable Python SDK package + `/examples`, DB-backed dynamic glossary CRUD & Translation Memory reuse, React dashboard (currently plain HTML/JS), Docker/Compose packaging, and live PostgreSQL verification.
