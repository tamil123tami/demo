"""Priority 4 Verification tests — Standalone Python SDK, CLI sync/check CI commands, and examples."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from app.main import create_app  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from examples.authentication.otp_and_login import run_auth_demo  # noqa: E402
from examples.ecommerce.order_notifications import run_ecommerce_demo  # noqa: E402
from examples.fintech.payment_alerts import run_fintech_demo  # noqa: E402
from tamil_notify_cli.main import run_cli  # noqa: E402
from tamil_notify_sdk import (  # noqa: E402
    MissingVariableError,
    TamilNotifyAPIError,
    TamilNotifyClient,
    extract_variables,
    render_template,
)


class SDKFakeProvider(TranslationProvider):
    model_name = "sdk-fake-provider"

    def load(self) -> None:
        return None

    def translate(
        self,
        text: str,
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> TranslationResult:
        return self.translate_batch([text], context=context, src_lang=src_lang, tgt_lang=tgt_lang)[0]

    def translate_batch(
        self,
        texts: list[str],
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> list[TranslationResult]:
        return [
            TranslationResult(
                source_text=t,
                translated_text=f"தமிழ் {t}",
                source_lang=src_lang,
                target_lang=tgt_lang,
                model_name=self.model_name,
                latency_ms=1.0,
                device="cpu",
            )
            for t in texts
        ]


def _make_httpx_client(test_client: TestClient) -> httpx.Client:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            status_code=r.status_code,
            content=r.content,
            headers=dict(r.headers),
        )
        if (
            r := test_client.request(
                request.method,
                str(request.url.raw_path.decode("ascii")),
                headers=dict(request.headers),
                content=request.content,
            )
        )
        is not None
        else httpx.Response(500)
    )
    return httpx.Client(base_url="http://testserver", transport=transport)


def test_sdk_standalone_renderer() -> None:
    tpl = "Hi {{user}}, pay ₹${amt} on %(ord)s ({site})."
    assert extract_variables(tpl) == ["user", "amt", "ord", "site"]
    assert (
        render_template(tpl, {"user": "Arun", "amt": "500", "ord": "ORD-1", "site": "PayFlow"})
        == "Hi Arun, pay ₹500 on ORD-1 (PayFlow)."
    )
    with pytest.raises(MissingVariableError) as exc:
        render_template(tpl, {"user": "Arun"})
    assert exc.value.missing == ["amt", "ord", "site"]


def test_sdk_client_cli_sync_check_and_examples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "sdk-secret")
    app = create_app(database_url=f"sqlite:///{tmp_path / 'sdk.db'}", provider=SDKFakeProvider())

    with TestClient(app) as tc:
        http_client = _make_httpx_client(tc)
        sdk = TamilNotifyClient(
            base_url="http://testserver",
            api_key="sdk-secret",
            http_client=http_client,
        )

        # 1. Examples run cleanly and fall back to English before approval
        ecom_fb = run_ecommerce_demo(sdk)
        assert ecom_fb["language"] == "en"
        assert "ORD-1024" in ecom_fb["rendered_content"]

        fin_fb = run_fintech_demo(sdk)
        assert fin_fb["language"] == "en"
        assert "FreshMart" in fin_fb["rendered_content"]

        auth_fb = run_auth_demo(sdk)
        assert auth_fb["language"] == "en"
        assert "482910" in auth_fb["rendered_content"]

        # 2. SDK translate -> approve -> fetch_runtime returns Tamil
        tr = sdk.translate("ecom_order_shipped")
        sdk.approve_translation(tr["id"], actor="sdk_reviewer")
        ecom_ta = run_ecommerce_demo(sdk)
        assert ecom_ta["language"] == "ta"
        assert ecom_ta["rendered_content"].startswith("தமிழ்")

        # Upsert unchanged vs changed
        sdk.upsert_template(
            "ecom_order_shipped",
            "Order Shipped",
            "Hi {user_name}, your PayFlow order #{order_id} worth ₹{amount} has been updated.",
            category="ecommerce",
            brand_names=["PayFlow"],
        )
        with pytest.raises(TamilNotifyAPIError) as api_exc:
            sdk.fetch_runtime("ecom_order_shipped", variables={"user_name": "Arun", "order_id": "1", "amount": "2"})
        assert api_exc.value.status_code == 404  # stale translation blocked until re-approved

        # 3. CLI `sync` & `check` on example manifest
        manifest = ROOT / "examples" / "authentication" / "templates.json"
        out = io.StringIO()
        err = io.StringIO()
        assert (
            run_cli(
                ["--api-key", "sdk-secret", "sync", "--file", str(manifest), "--translate"],
                client=http_client,
                stdout=out,
                stderr=err,
            )
            == 0
        )
        sync_summary = json.loads(out.getvalue())
        assert "auth_new_login" in sync_summary["created"]
        assert "auth_otp_sms" in sync_summary["unchanged"]
        assert "auth_new_login" in sync_summary["translated"]

        # CI `check` fails (exit 1) while translations are pending_review
        out = io.StringIO()
        rc_fail = run_cli(
            ["--api-key", "sdk-secret", "check", "--file", str(manifest)],
            client=http_client,
            stdout=out,
            stderr=err,
        )
        assert rc_fail == 1
        fail_rep = json.loads(out.getvalue())
        assert fail_rep["ok"] is False
        assert len(fail_rep["issues"]) == 2

        # Approve both auth templates, then CI `check` exits 0
        for key in ("auth_otp_sms", "auth_new_login"):
            trs = sdk.list_translations(key, include_stale=False)
            if not trs:
                trs = [sdk.translate(key)]
            sdk.approve_translation(trs[0]["id"], actor="ci_approver")

        out = io.StringIO()
        rc_pass = run_cli(
            ["--api-key", "sdk-secret", "check", "--file", str(manifest)],
            client=http_client,
            stdout=out,
            stderr=err,
        )
        assert rc_pass == 0
        assert json.loads(out.getvalue())["ok"] is True
        http_client.close()
