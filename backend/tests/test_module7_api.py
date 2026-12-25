"""Module 7 Verification Gate tests — FastAPI REST API, Auth, Lifespan, Runtime & Preview."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import create_app  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402


class FakeNotificationProvider(TranslationProvider):
    """Deterministic fake provider that preserves `<IDk>` tags and counts `load()` calls."""

    model_name = "fake-indictrans2-test"

    def __init__(self, mapping: dict[str, str] | None = None) -> None:
        self.load_calls = 0
        self.translate_calls = 0
        self.mapping = mapping or {}

    def load(self) -> None:
        self.load_calls += 1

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
        self.translate_calls += len(texts)
        results: list[TranslationResult] = []
        for t in texts:
            if t in self.mapping:
                out = self.mapping[t]
            else:
                out = f"வணக்கம் {t}"
            results.append(
                TranslationResult(
                    source_text=t,
                    translated_text=out,
                    source_lang=src_lang,
                    target_lang=tgt_lang,
                    model_name=self.model_name,
                    latency_ms=1.0,
                    device="cpu",
                )
            )
        return results


@pytest.fixture
def api_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "test-secret-key")
    db_url = f"sqlite:///{tmp_path / 'api_test.db'}"
    fake_provider = FakeNotificationProvider(
        mapping={
            "Hello <ID901>, your order #<ID902> has shipped.": "வணக்கம் <ID901>, உங்கள் ஆர்டர் #<ID902> அனுப்பப்பட்டது.",
            "Welcome to <ID901>, <ID902>!": "<ID901>-க்கு வரவேற்கிறோம், <ID902>!",
            "Pay ₹<ID901>": "கட்டணம் ₹ <ID901> செலுத்தவும்",
            "Missing var": "மாறி இல்லாத தமிழ்",
        }
    )
    app = create_app(database_url=db_url, provider=fake_provider)
    with TestClient(app) as client:
        yield client, fake_provider, {"X-API-Key": "test-secret-key"}


def test_all_endpoints_require_api_key_and_fail_closed_when_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_url = f"sqlite:///{tmp_path / 'auth_test.db'}"
    fake_provider = FakeNotificationProvider()
    app = create_app(database_url=db_url, provider=fake_provider)

    with TestClient(app) as client:
        # Unconfigured TAMIL_NOTIFY_API_KEY -> 503 fail closed
        monkeypatch.delenv("TAMIL_NOTIFY_API_KEY", raising=False)
        assert client.get("/health", headers={"X-API-Key": "anything"}).status_code == 503
        assert client.get("/api/v1/templates", headers={"X-API-Key": "anything"}).status_code == 503

        # Configured key -> missing or wrong header returns 401 on every endpoint
        monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "real-key")
        for method, path in [
            ("GET", "/health"),
            ("GET", "/api/v1/templates"),
            ("POST", "/api/v1/templates"),
            ("POST", "/api/v1/templates/foo/translate"),
            ("POST", "/api/v1/templates/foo/runtime"),
            ("POST", "/api/v1/templates/foo/preview"),
            ("POST", "/api/v1/translations/1/approve"),
        ]:
            res_missing = client.request(method, path)
            assert res_missing.status_code == 401, f"{method} {path} allowed missing key"
            res_wrong = client.request(method, path, headers={"X-API-Key": "wrong"})
            assert res_wrong.status_code == 401, f"{method} {path} allowed wrong key"

        # Valid key succeeds
        ok = client.get("/health", headers={"X-API-Key": "real-key"})
        assert ok.status_code == 200
        assert ok.json()["status"] == "ok"


def test_model_loaded_once_across_multiple_translate_requests(api_setup) -> None:
    client, fake_provider, headers = api_setup
    assert fake_provider.load_calls == 1

    r = client.post(
        "/api/v1/templates",
        headers=headers,
        json={
            "template_key": "order_shipped",
            "name": "Order Shipped",
            "content": "Hello {user_name}, your order #{order_id} has shipped.",
            "category": "ecommerce",
            "channel": "sms",
        },
    )
    assert r.status_code == 201

    for _ in range(3):
        tr = client.post("/api/v1/templates/order_shipped/translate", headers=headers)
        assert tr.status_code == 201

    assert fake_provider.load_calls == 1
    assert fake_provider.translate_calls == 3


def test_crud_search_edit_approve_reject_and_stale_lifecycle(api_setup) -> None:
    client, _, headers = api_setup

    # Create 2 templates
    res1 = client.post(
        "/api/v1/templates",
        headers=headers,
        json={
            "template_key": "welcome_msg",
            "name": "TamilPay Welcome",
            "content": "Welcome to TamilPay, {user_name}!",
            "category": "authentication",
            "channel": "push",
            "brand_names": ["TamilPay"],
        },
    )
    assert res1.status_code == 201

    res2 = client.post(
        "/api/v1/templates",
        headers=headers,
        json={
            "template_key": "pay_ok",
            "name": "Payment OK",
            "content": "Pay ₹{amount}",
            "category": "fintech",
            "channel": "sms",
        },
    )
    assert res2.status_code == 201

    # Search & filter
    search = client.get("/api/v1/templates?query=TamilPay&channel=push", headers=headers)
    assert search.status_code == 200
    assert [t["template_key"] for t in search.json()] == ["welcome_msg"]

    # Translate welcome_msg
    tr_res = client.post("/api/v1/templates/welcome_msg/translate", headers=headers)
    assert tr_res.status_code == 201
    tr_id = tr_res.json()["id"]
    assert tr_res.json()["status"] == "pending_review"
    assert "TamilPay" in tr_res.json()["translated_content"]

    # Edit with missing variable -> validation fails & approve is blocked (422)
    bad_edit = client.put(
        f"/api/v1/translations/{tr_id}",
        headers=headers,
        json={"translated_content": "TamilPay-க்கு வரவேற்கிறோம்!", "actor": "dev"},
    )
    assert bad_edit.status_code == 200
    assert bad_edit.json()["validation_passed"] is False
    assert client.post(f"/api/v1/translations/{tr_id}/approve", headers=headers).status_code == 422

    # Fix edit -> validation passes -> approve succeeds
    good_edit = client.put(
        f"/api/v1/translations/{tr_id}",
        headers=headers,
        json={"translated_content": "TamilPay-க்கு வரவேற்கிறோம், {user_name}!", "actor": "dev"},
    )
    assert good_edit.status_code == 200
    assert good_edit.json()["validation_passed"] is True

    app_res = client.post(
        f"/api/v1/translations/{tr_id}/approve",
        headers=headers,
        json={"actor": "qa", "notes": "LGTM"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"

    # Update English source -> v2 created, v1 translation becomes stale, runtime blocked (404)
    upd = client.put(
        "/api/v1/templates/welcome_msg",
        headers=headers,
        json={"content": "Welcome to TamilPay, {user_name}! Ready to use."},
    )
    assert upd.status_code == 200
    assert upd.json()["current_version"] == 2
    assert len(client.get("/api/v1/templates/welcome_msg/versions", headers=headers).json()) == 2
    assert client.post(
        "/api/v1/templates/welcome_msg/runtime",
        headers=headers,
        json={"variables": {"user_name": "Arun"}},
    ).status_code == 404

    # Reject + Delete template
    tr2 = client.post("/api/v1/templates/pay_ok/translate", headers=headers).json()
    rej = client.post(
        f"/api/v1/translations/{tr2['id']}/reject",
        headers=headers,
        json={"actor": "qa", "notes": "Redo"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    assert client.delete("/api/v1/templates/pay_ok", headers=headers).status_code == 204
    assert client.get("/api/v1/templates/pay_ok", headers=headers).status_code == 404


def test_runtime_and_preview_reject_missing_variables(api_setup) -> None:
    client, _, headers = api_setup
    client.post(
        "/api/v1/templates",
        headers=headers,
        json={
            "template_key": "ship_alert",
            "name": "Ship Alert",
            "content": "Hello {user_name}, your order #{order_id} has shipped.",
            "category": "ecommerce",
            "channel": "sms",
        },
    )
    tr = client.post("/api/v1/templates/ship_alert/translate", headers=headers).json()
    client.post(f"/api/v1/translations/{tr['id']}/approve", headers=headers)

    # Preview missing {order_id} -> 422
    bad_preview = client.post(
        "/api/v1/templates/ship_alert/preview",
        headers=headers,
        json={"sample_vars": {"user_name": "Divya"}},
    )
    assert bad_preview.status_code == 422
    assert bad_preview.json()["detail"]["missing_variables"] == ["order_id"]

    # Preview with all vars -> 200 side-by-side rendered EN & TA
    good_preview = client.post(
        "/api/v1/templates/ship_alert/preview",
        headers=headers,
        json={"sample_vars": {"user_name": "Divya", "order_id": "ORD-1024"}},
    )
    assert good_preview.status_code == 200
    pdata = good_preview.json()
    assert pdata["rendered_english"] == "Hello Divya, your order #ORD-1024 has shipped."
    assert pdata["rendered_tamil"] == "வணக்கம் Divya, உங்கள் ஆர்டர் #ORD-1024 அனுப்பப்பட்டது."
    assert pdata["sms_parts"] == 1

    # Runtime missing {user_name} -> 422
    bad_runtime = client.post(
        "/api/v1/templates/ship_alert/runtime",
        headers=headers,
        json={"variables": {"order_id": "ORD-1024"}},
    )
    assert bad_runtime.status_code == 422
    assert bad_runtime.json()["detail"]["missing_variables"] == ["user_name"]

    # Runtime with all vars -> 200
    good_runtime = client.post(
        "/api/v1/templates/ship_alert/runtime",
        headers=headers,
        json={"variables": {"user_name": "Divya", "order_id": "ORD-1024"}},
    )
    assert good_runtime.status_code == 200
    assert good_runtime.json()["rendered_content"] == "வணக்கம் Divya, உங்கள் ஆர்டர் #ORD-1024 அனுப்பப்பட்டது."


def test_1b_real_end_to_end_api_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real end-to-end API flow using IndicTrans2-1B loaded once in lifespan."""
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "e2e-1b-secret")
    db_url = f"sqlite:///{tmp_path / 'e2e_1b.db'}"
    real_provider = IndicTrans2Provider()
    app = create_app(database_url=db_url, provider=real_provider)
    headers = {"X-API-Key": "e2e-1b-secret"}

    with TestClient(app) as client:
        # 1. Create template
        create_res = client.post(
            "/api/v1/templates",
            headers=headers,
            json={
                "template_key": "tamilpay_order_shipped",
                "name": "TamilPay Order Shipped",
                "content": "Welcome to TamilPay, {user_name}! Your order #{order_id} worth ₹{amount} has been shipped.",
                "category": "ecommerce",
                "channel": "sms",
                "brand_names": ["TamilPay"],
                "sample_vars": {"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"},
            },
        )
        assert create_res.status_code == 201

        # 2. Translate via real 1B model
        tr_res = client.post("/api/v1/templates/tamilpay_order_shipped/translate", headers=headers)
        assert tr_res.status_code == 201
        tr_json = tr_res.json()
        assert tr_json["status"] == "pending_review"
        assert "TamilPay" in tr_json["translated_content"]
        assert "₹{amount}" in tr_json["translated_content"]

        # 3. Preview with sample values
        prev_res = client.post(
            "/api/v1/templates/tamilpay_order_shipped/preview",
            headers=headers,
            json={"sample_vars": {"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"}},
        )
        assert prev_res.status_code == 200
        prev_json = prev_res.json()
        assert "TamilPay" in prev_json["rendered_tamil"]
        assert "Arun" in prev_json["rendered_tamil"]
        assert "ORD-1024" in prev_json["rendered_tamil"]
        assert "₹1,499" in prev_json["rendered_tamil"]

        # 4. Approve and fetch at runtime
        app_res = client.post(
            f"/api/v1/translations/{tr_json['id']}/approve",
            headers=headers,
            json={"actor": "e2e_reviewer"},
        )
        assert app_res.status_code == 200

        rt_res = client.post(
            "/api/v1/templates/tamilpay_order_shipped/runtime",
            headers=headers,
            json={"variables": {"user_name": "Arun", "order_id": "ORD-1024", "amount": "1,499"}},
        )
        assert rt_res.status_code == 200
        rt_json = rt_res.json()

        # Save real 1B API response snapshot so it can be inspected & shown verbatim
        out_path = ROOT / "outputs" / "module7_e2e_1b_response.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(
                {
                    "translate_response": tr_json,
                    "preview_response": prev_json,
                    "runtime_response": rt_json,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


def test_translate_returns_422_when_model_drops_or_changes_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "test-secret-key")
    db_url = f"sqlite:///{tmp_path / 'drop_ph_test.db'}"
    bad_provider = FakeNotificationProvider(
        mapping={
            "Hello <ID901>, your order #<ID902> failed.": "வணக்கம் <ID901>, உங்கள் ஆர்டர் தோல்வியடைந்தது.",
            "Hi <ID901>, welcome.": "வணக்கம் {username}, வரவேற்கிறோம்.",
        }
    )
    app = create_app(database_url=db_url, provider=bad_provider)
    headers = {"X-API-Key": "test-secret-key"}

    with TestClient(app) as client:
        client.post(
            "/api/v1/templates",
            headers=headers,
            json={
                "template_key": "drop_case",
                "name": "Drop Case",
                "content": "Hello {user_name}, your order #{order_id} failed.",
            },
        )
        res_drop = client.post("/api/v1/templates/drop_case/translate", headers=headers)
        assert res_drop.status_code == 422
        assert res_drop.json()["detail"]["missing"] == ["order_id"]

        client.post(
            "/api/v1/templates",
            headers=headers,
            json={
                "template_key": "change_case",
                "name": "Change Case",
                "content": "Hi {user_name}, welcome.",
            },
        )
        res_change = client.post("/api/v1/templates/change_case/translate", headers=headers)
        assert res_change.status_code == 422
        assert res_change.json()["detail"]["missing"] == ["user_name"]
        assert "username" in res_change.json()["detail"]["unexpected"]


def test_1b_five_parallel_translate_requests_thread_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "parallel-1b-key")
    db_url = f"sqlite:///{tmp_path / 'parallel_1b.db'}"
    real_provider = IndicTrans2Provider()
    app = create_app(database_url=db_url, provider=real_provider)
    headers = {"X-API-Key": "parallel-1b-key"}

    templates = [
        ("par_1", "Your OTP {otp} is valid for 10 minutes."),
        ("par_2", "Hello {user_name}, order #{order_id} has shipped."),
        ("par_3", "Payment of ₹{amount} to {merchant} succeeded. Ref: TXN99812."),
        ("par_4", "Appointment with Dr. {doctor_name} confirmed for Dec 28."),
        ("par_5", "New login from {device} in {location}."),
    ]

    with TestClient(app) as client:
        for key, content in templates:
            r = client.post(
                "/api/v1/templates",
                headers=headers,
                json={"template_key": key, "name": key, "content": content},
            )
            assert r.status_code == 201

        def _call_translate(key: str):
            return key, client.post(f"/api/v1/templates/{key}/translate", headers=headers)

        with ThreadPoolExecutor(max_workers=5) as pool:
            responses = list(pool.map(_call_translate, [k for k, _ in templates]))

        assert len(responses) == 5
        for key, resp in responses:
            assert resp.status_code == 201, f"{key} failed: {resp.text}"
            body = resp.json()
            assert body["validation_passed"] is True
            if key == "par_1":
                assert "{otp}" in body["translated_content"]
                assert "10" in body["translated_content"]
            elif key == "par_2":
                assert "{user_name}" in body["translated_content"] and "{order_id}" in body["translated_content"]
            elif key == "par_3":
                assert "₹{amount}" in body["translated_content"] and "{merchant}" in body["translated_content"]
                assert "TXN99812" in body["translated_content"]
            elif key == "par_4":
                assert "{doctor_name}" in body["translated_content"] and "28" in body["translated_content"]
            elif key == "par_5":
                assert "{device}" in body["translated_content"] and "{location}" in body["translated_content"]

