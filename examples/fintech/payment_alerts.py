"""Fintech payment and refund alert example using `tamil_notify_sdk`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from tamil_notify_sdk import TamilNotifyClient  # noqa: E402


def run_fintech_demo(client: TamilNotifyClient | None = None) -> dict[str, str]:
    owns_client = client is None
    sdk = client or TamilNotifyClient(
        base_url=os.getenv("TAMIL_NOTIFY_URL", "http://127.0.0.1:8000"),
        api_key=os.environ["TAMIL_NOTIFY_API_KEY"],
    )
    try:
        tpl = sdk.upsert_template(
            "fintech_payment_success",
            "Payment Receipt",
            "PayFlow: Payment of ₹{amount} to {merchant} succeeded. Ref: TXN99812.",
            category="fintech",
            notification_type="transaction_success",
            tone="formal",
            context_description="Outgoing bank transfer to merchant",
            channel="sms",
            brand_names=["PayFlow"],
            sample_vars={"amount": "2,500.00", "merchant": "FreshMart"},
        )
        res = sdk.fetch_runtime(
            tpl["template_key"],
            variables={"amount": "2,500.00", "merchant": "FreshMart"},
            fallback_content=tpl["content"],
        )
        return {"rendered_content": res["rendered_content"], "language": res["target_language"]}
    finally:
        if owns_client:
            sdk.close()


if __name__ == "__main__":
    print(run_fintech_demo())
