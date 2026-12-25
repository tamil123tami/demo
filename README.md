# TamilNotify

Open-source **Tamil Notification Template Translation Engine** for developers.

## Project Goal
Translate product notification templates (auth, fintech, e-commerce, system alerts) from English to Tamil while:
- **Preserving dynamic placeholders** (`{user_name}`, `{order_id}`, `{amount}`, etc.)
- **Respecting domain context & terminology**
- **Validating structural & Unicode integrity**
- **Tracking template versions & stale translations**
- **Providing fast runtime rendering** via REST API, Python SDK, CLI, and Preview UI

## Current Status: Module 1 — Translation Model Research & Baseline
- [x] Project initialized
- [ ] Baseline benchmark with `ai4bharat/indictrans2-en-indic-dist-200M` on 20+ notifications

## Quickstart (Module 1)
```powershell
uv venv .venv
.\.venv\Scripts\Activate.ps1
python scripts\benchmark_module1.py
```
