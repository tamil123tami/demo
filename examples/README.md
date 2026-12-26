# TamilNotify Integration Examples

Each directory contains a runnable sample script using the standalone `tamil_notify_sdk` and a JSON template manifest compatible with `tamil-notify sync` / `tamil-notify check`.

## Quick Start

1. Install the standalone SDK (from `sdk/python`):
   ```powershell
   uv pip install -e sdk\python
   ```
2. Start the TamilNotify FastAPI server and export your API key:
   ```powershell
   $env:TAMIL_NOTIFY_API_KEY = "change-me-local-key"
   ```
3. Run any example:
   ```powershell
   .\.venv\Scripts\python.exe examples\ecommerce\order_notifications.py
   .\.venv\Scripts\python.exe examples\fintech\payment_alerts.py
   .\.venv\Scripts\python.exe examples\authentication\otp_and_login.py
   ```
