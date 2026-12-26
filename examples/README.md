# TamilNotify Integration Examples

Each directory contains a runnable sample script using the standalone `tamilnotify` / `tamil_notify_sdk` package and JSON template manifests compatible with `tamil-notify sync` / `tamil-notify check`.

## Quick Start

1. Install the standalone SDK (`sdk/python`):
   ```bash
   pip install -e sdk/python
   ```
2. Start the TamilNotify FastAPI server and export your API key:
   ```powershell
   $env:TAMIL_NOTIFY_API_KEY = "change-me-local-key"
   ```
3. Run any example:
   ```powershell
   .\.venv\Scripts\python.exe examples\sdk_quickstart\app_integration.py
   .\.venv\Scripts\python.exe examples\ecommerce\order_notifications.py
   .\.venv\Scripts\python.exe examples\fintech\payment_alerts.py
   .\.venv\Scripts\python.exe examples\authentication\otp_and_login.py
   ```
4. Full guide: see [docs/SDK_AND_CLI.md](../docs/SDK_AND_CLI.md).
