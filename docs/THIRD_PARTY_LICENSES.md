# Third-Party License Inventory (`docs/THIRD_PARTY_LICENSES.md`)

- **Audit Date:** 2026-12-27
- **Project License:** [MIT License](../LICENSE) *(Copyright (c) 2026 — placeholder copyright holder line preserved per user instruction)*

This inventory documents the verified versions, licenses, commercial/redistribution status, and notice obligations for TamilNotify's Python, frontend, database, and ML model dependencies. Direct package versions and license identifiers were inspected from installed metadata (`importlib.metadata`), [frontend/package-lock.json](../frontend/package-lock.json), cached AI4Bharat modeling headers, and official Hugging Face / PostgreSQL sources.

---

## 1. Machine Learning Models & Custom Model Code

| Component | Identifier / Revision | License | Commercial Use | Redistribution | Key Obligations & Notes |
|---|---|---|---|---|---|
| IndicTrans2 1B Model Weights | `ai4bharat/indictrans2-en-indic-1B` | **MIT License** *(per Hugging Face model card)* | Permitted | Permitted with MIT notice | Gated repository on Hugging Face; requires accepting repository access terms and `HF_TOKEN`. Custom Python modeling code is licensed separately below. |
| IndicTrans2 200M Model Weights | `ai4bharat/indictrans2-en-indic-dist-200M` | **MIT License** *(per Hugging Face model card)* | Permitted | Permitted with MIT notice | Same gated Hugging Face access & attribution notice rules as 1B. |
| IndicTrans2 Custom Model Code | `modeling_indictrans.py`, `configuration_indictrans.py`, `tokenization_indictrans.py` (loaded via `trust_remote_code=True`) | **Apache-2.0** *(Copyright 2023 The IndicTrans2 Authors and AI4Bharat team)* | Permitted | Permitted | Verified directly in Hugging Face module headers. Requires Apache-2.0 license notice preservation and patent grant terms when redistributed. |

> [!NOTE]
> TamilNotify does **not** vendor or redistribute IndicTrans2 weights inside the repository or container image; weights are downloaded by operators at runtime into local/volume cache (`hf_cache`).

---

## 2. Direct Python Dependencies (`.venv` / `pyproject.toml`)

| Package | Inspected Version | License (`importlib.metadata`) | Commercial Use | Attribution / Notice | Notes |
|---|---|---|---|---|---|
| `torch` | `2.14.1+cu126` | **Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT** | Permitted | Retain license/copyright notices | Container [Dockerfile](../Dockerfile) installs CPU-only wheel from PyTorch wheel index. |
| `transformers` | `4.57.6` | **Apache-2.0** | Permitted | Retain Apache-2.0 NOTICE/license | Hugging Face Transformers. |
| `sentencepiece` | `0.2.3` | **Apache-2.0** | Permitted | Retain Apache-2.0 notice | Tokenizer backend. |
| `sacremoses` | `0.2.0` | **MIT** | Permitted | Retain MIT notice | Moses tokenizer/normalizer utilities. |
| `accelerate` | `1.16.0` | **Apache-2.0** | Permitted | Retain Apache-2.0 notice | Model loading utilities. |
| `indictranstoolkit` | `1.1.1` | **MIT** | Permitted | Retain MIT notice | IndicProcessor pre/post-processing. |
| `SQLAlchemy` | `2.1.10` | **MIT** | Permitted | Retain MIT notice | ORM & SQL engine abstraction. |
| `alembic` | `1.20.1` | **MIT** | Permitted | Retain MIT notice | Database schema migrations. |
| `psycopg` | `3.3.11` | **LGPL-3.0-only** *(Weak Copyleft)* | Permitted | LGPL-3.0 license text, source availability & relinkability | **Important:** When redistributing Docker images or binary bundles that include `psycopg` / `psycopg-binary`, recipients must receive the LGPL-3.0 notice and corresponding source/replaceability rights for `psycopg`. Compatible with MIT application source code when imported normally without statically merging modified LGPL code into proprietary binaries. |
| `psycopg-binary` | `3.3.11` | **LGPL-3.0-only** *(Weak Copyleft)* | Permitted | Same LGPL-3.0 notice & upstream source offer | Bundled binary wheel installed via `psycopg[binary]`. |
| `fastapi` | `0.168.5` | **MIT** | Permitted | Retain MIT notice | REST API framework. |
| `uvicorn` | `0.58.0` | **BSD-3-Clause** | Permitted | Retain BSD-3-Clause notice; no endorsement | ASGI web server. |
| `httpx` | `0.29.0` | **BSD-3-Clause** | Permitted | Retain BSD-3-Clause notice; no endorsement | SDK & CLI HTTP client. |
| `pydantic` | `2.14.4` | **MIT** | Permitted | Retain MIT notice | Data validation schemas (`fastapi` transitive). |
| `starlette` | `1.11.2` | **BSD-3-Clause** | Permitted | Retain BSD-3-Clause notice | ASGI toolkit (`fastapi` transitive). |
| `sacrebleu` | `2.6.0` | **Apache-2.0** | Permitted | Retain Apache-2.0 notice | `[eval]` optional dependency for Phase 8 metrics. |
| `psutil` | `7.2.2` | **BSD-3-Clause** | Permitted | Retain BSD-3-Clause notice | `[eval]` optional dependency for RAM benchmarking. |
| `pytest` | `9.2.0` | **MIT** | Permitted | Retain MIT notice | `[dev]` test runner. |

---

## 3. Direct Frontend Dependencies (`frontend/package-lock.json`)

| Package | Inspected Version | License | Commercial Use | Attribution / Notice |
|---|---|---|---|---|
| `react` | `19.3.1` | **MIT** | Permitted | Retain MIT notice |
| `react-dom` | `19.3.1` | **MIT** | Permitted | Retain MIT notice |
| `tailwindcss` | `4.3.5` | **MIT** | Permitted | Retain MIT notice |
| `@tailwindcss/vite` | `4.3.5` | **MIT** | Permitted | Retain MIT notice |
| `@vitejs/plugin-react` | `4.7.0` | **MIT** | Permitted | Retain MIT notice |
| `vite` | `6.4.6` | **MIT** | Permitted | Retain MIT notice |
| `typescript` | `5.7.3` | **Apache-2.0** | Permitted | Retain Apache-2.0 notice |
| `vitest` | `5.1.2` | **MIT** | Permitted | Retain MIT notice |
| `jsdom` | `31.3.0` | **MIT** | Permitted | Retain MIT notice |
| `@testing-library/react` | `16.3.3` | **MIT** | Permitted | Retain MIT notice |
| `@testing-library/jest-dom` | `8.0.0` | **MIT** | Permitted | Retain MIT notice |
| `@testing-library/user-event` | `14.6.15` | **MIT** | Permitted | Retain MIT notice |
| `@types/react` | `19.3.4` | **MIT** | Permitted | Retain MIT notice |
| `@types/react-dom` | `19.3.0` | **MIT** | Permitted | Retain MIT notice |

---

## 4. Infrastructure & Container Components

| Component | Version / Tag | License | Commercial Use | Redistribution Notes |
|---|---|---|---|---|
| PostgreSQL | `postgres:16-alpine` (Docker Compose `db`) | **PostgreSQL License** | Permitted | Liberal BSD/MIT-like open-source license requiring copyright & permission notice retention. |
| Python Base Image | `python:3.12-slim` | **PSF License Agreement** (plus Debian Slim base packages under Debian Free Software Guidelines) | Permitted | Container runtime image; downstream redistributors of built Docker images remain responsible for OS base-layer notices (`apt`). |
| SQLite (stdlib `sqlite3`) | Bundled with Python 3.12 | **Public Domain** | Permitted | No copyright restrictions on SQLite core engine. |

---

## 5. Summary & Actionable Licensing Notes

1. **MIT Compatibility:** TamilNotify's own source code under the [MIT License](../LICENSE) is compatible with all permissive dependencies (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `PostgreSQL License`).
2. **LGPL-3.0 Notice (`psycopg` / `psycopg-binary`):** Because `psycopg` and `psycopg-binary` are `LGPL-3.0-only`, keep `psycopg` referenced cleanly via PyPI dependencies rather than vendoring its source directly, and include an `LGPL-3.0` attribution/source notice if distributing pre-built Docker images or binary bundles.
3. **Copyright Holder Line in `LICENSE`:** [LICENSE](../LICENSE) currently reads `Copyright (c) 2026` without an explicit author/organization name; update only when explicitly approved by the repository maintainer.
