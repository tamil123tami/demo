# TamilNotify Python SDK (`tamilnotify`)

Lightweight typed Python client for integrating **TamilNotify** localization workflows into backend applications.

## Installation

```bash
pip install ./sdk/python
```

## Quick Start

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

Also exports `tamil_notify_sdk.TamilNotifyClient` for backward compatibility.
