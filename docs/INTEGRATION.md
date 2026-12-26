# Integration guide

Flow: create a template, translate it, have a person review it, then fetch it at send time.

## Start the server
Set `TAMIL_NOTIFY_API_KEY`, then from the repository root:

    PYTHONPATH=backend uvicorn app.main:app --port 8000

In PowerShell, set `$env:PYTHONPATH = "backend"` first. The interactive API docs are at `/docs`.

## Use it from your app

```python
import os
import httpx

api = httpx.Client(
    base_url="http://127.0.0.1:8000",
    headers={"X-API-Key": os.environ["TAMIL_NOTIFY_API_KEY"]},
    timeout=120,
)

# 1. Register the English template (once)
api.post("/api/v1/templates", json={
    "template_key": "order_shipped",
    "name": "Order shipped",
    "content": "Hi {user_name}, your order {order_id} has shipped.",
    "channel": "sms",
    "sample_vars": {"user_name": "Priya", "order_id": "ORD-5520"},
}).raise_for_status()

# 2. Translate. The result is pending review.
res = api.post("/api/v1/templates/order_shipped/translate", json={})
res.raise_for_status()
translation = res.json()
print(translation["translated_content"], translation["validation_warnings"])

# 3. Approve, only after a Tamil reader has checked the text
api.post(f"/api/v1/translations/{translation['id']}/approve",
         json={"actor": "reviewer"}).raise_for_status()

# 4. At send time
res = api.post("/api/v1/templates/order_shipped/runtime",
               json={"variables": {"user_name": "Priya", "order_id": "ORD-5520"}})
res.raise_for_status()
print(res.json()["rendered_content"])
```

## Things to handle
- To correct a translation, send `PUT /api/v1/translations/{id}` with `translated_content`.
- Approval is blocked while validation errors remain.
- Changing the English text marks old translations stale. Translate and approve again.
- If the runtime call fails, fall back to your English message.
