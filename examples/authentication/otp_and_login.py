"""Authentication OTP & security alert example using `tamil_notify_sdk`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from tamil_notify_sdk import TamilNotifyClient  # noqa: E402


def run_auth_demo(client: TamilNotifyClient | None = None) -> dict[str, str]:
    owns_client = client is None
    sdk = client or TamilNotifyClient(
        base_url=os.getenv("TAMIL_NOTIFY_URL", "http://127.0.0.1:8000"),
        api_key=os.environ["TAMIL_NOTIFY_API_KEY"],
    )
    try:
        tpl = sdk.upsert_template(
            "auth_otp_sms",
            "OTP Verification",
            "Your PayFlow OTP is {otp}. Valid for 10 minutes. Do not share with anyone.",
            category="authentication",
            notification_type="otp_alert",
            tone="formal",
            channel="sms",
            brand_names=["PayFlow"],
            sample_vars={"otp": "482910"},
        )
        res = sdk.fetch_runtime(
            tpl["template_key"],
            variables={"otp": "482910"},
            fallback_content=tpl["content"],
        )
        return {"rendered_content": res["rendered_content"], "language": res["target_language"]}
    finally:
        if owns_client:
            sdk.close()


if __name__ == "__main__":
    print(run_auth_demo())
