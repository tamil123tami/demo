"""Phase 7 SDK Quickstart & Production Notification Rendering Workflow (`tamilnotify`)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from tamilnotify import TamilNotify, TamilNotifyAPIError  # noqa: E402


def run_quickstart(client: TamilNotify | None = None) -> dict[str, str]:
    owns_client = client is None
    sdk = client or TamilNotify(
        api_key=os.environ["TAMIL_NOTIFY_API_KEY"],
        base_url=os.getenv("TAMIL_NOTIFY_URL", "http://127.0.0.1:8000"),
    )
    try:
        # 1. Direct ad-hoc translation
        adhoc = sdk.translate(
            text="Hello {user_name}, your order is confirmed.",
            category="ecommerce",
        )

        # 2. Managed notification lifecycle: upsert -> translate -> validate -> approve -> render
        tpl = sdk.upsert_template(
            "quickstart_order",
            "Quickstart Order",
            "Hello {user_name}, your order #{order_id} is shipped.",
            category="ecommerce",
            tone="formal",
            channel="sms",
            sample_vars={"user_name": "Arun", "order_id": "ORD-77"},
        )
        tr = sdk.translate(tpl.template_key)
        val = sdk.validate(tpl.content, tr.translation, category="ecommerce", channel="sms")
        if val.passed:
            sdk.approve_translation(tr.id, actor="app_maintainer")

        runtime = sdk.fetch_runtime(
            tpl.template_key,
            variables={"user_name": "Arun", "order_id": "ORD-77"},
            fallback_content=tpl.content,
        )
        return {
            "adhoc_translation": adhoc.translation,
            "runtime_rendered": runtime.rendered_content,
            "runtime_language": runtime.target_language,
        }
    except TamilNotifyAPIError as exc:
        raise RuntimeError(f"TamilNotify workflow failed ({exc.status_code}): {exc.detail}") from exc
    finally:
        if owns_client:
            sdk.close()


if __name__ == "__main__":
    print(run_quickstart())
