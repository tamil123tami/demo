"""E-commerce integration example using `tamil_notify_sdk`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from tamil_notify_sdk import TamilNotifyClient  # noqa: E402


def run_ecommerce_demo(client: TamilNotifyClient | None = None) -> dict[str, str]:
    owns_client = client is None
    sdk = client or TamilNotifyClient(
        base_url=os.getenv("TAMIL_NOTIFY_URL", "http://127.0.0.1:8000"),
        api_key=os.environ["TAMIL_NOTIFY_API_KEY"],
    )
    try:
        tpl = sdk.upsert_template(
            "ecom_order_shipped",
            "Order Shipped",
            "Hi {user_name}, your PayFlow order #{order_id} worth ₹{amount} has been shipped.",
            category="ecommerce",
            notification_type="order_update",
            tone="formal",
            channel="sms",
            brand_names=["PayFlow"],
            sample_vars={"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"},
        )
        res = sdk.fetch_runtime(
            tpl["template_key"],
            variables={"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"},
            fallback_content=tpl["content"],
        )
        return {"rendered_content": res["rendered_content"], "language": res["target_language"]}
    finally:
        if owns_client:
            sdk.close()


if __name__ == "__main__":
    print(run_ecommerce_demo())
