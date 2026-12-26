"""Priority 2 tests — Multi-syntax placeholders and Push/Email channel previews."""

from __future__ import annotations

import io
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "cli"))

from app.database import create_db_engine, create_session_factory, init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.placeholders import (  # noqa: E402
    ALL_PLACEHOLDER_SYNTAXES,
    PlaceholderEngine,
    TemplateSyntaxError,
)
from app.templates import MissingVariableError, TemplateManager, render_template  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402
from app.validation import (  # noqa: E402
    EMAIL_SUBJECT_LIMIT,
    PUSH_BODY_LIMIT,
    PUSH_TITLE_LIMIT,
    TranslationValidator,
)
from tamil_notify_cli.main import run_cli  # noqa: E402


class FakeChannelProvider(TranslationProvider):
    """Fake provider returning custom or default Tamil translations preserving `<IDk>` tags."""

    model_name = "fake-priority2-provider"

    def __init__(self, mapping: dict[str, str] | None = None) -> None:
        self.mapping = mapping or {}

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
                translated_text=self.mapping.get(t, f"வணக்கம் {t}"),
                source_lang=src_lang,
                target_lang=tgt_lang,
                model_name=self.model_name,
                latency_ms=1.0,
                device="cpu",
            )
            for t in texts
        ]


def test_multi_syntax_mask_restore_validate_and_literals() -> None:
    eng = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    src = (
        "Save 20% for $50 min! Hi {{user_name}}, pay ₹${amount} for "
        "order %(order_id)s on {app_name}."
    )
    specs = eng.parse(src)
    assert [(s.name, s.syntax, s.token) for s in specs] == [
        ("user_name", "double_curly", "{{user_name}}"),
        ("amount", "dollar_curly", "${amount}"),
        ("order_id", "python_percent", "%(order_id)s"),
        ("app_name", "curly", "{app_name}"),
    ]

    masked = eng.mask(src)
    s = masked.start_id
    simulated_ta = (
        f"20% சேமிப்பு $50! வணக்கம் <ID{s}>, <ID{s + 3}> இல் %(x)s இல்லாமல் "
        f"ஆர்டர் <ID{s + 2}> க்கு ₹ <ID{s + 1}> செலுத்தவும்."
    ).replace("%(x)s இல்லாமல் ", "")
    res = eng.restore_and_validate(masked, simulated_ta, strict=True)
    assert res.valid is True
    assert "{{user_name}}" in res.restored_text
    assert "₹${amount}" in res.restored_text
    assert "%(order_id)s" in res.restored_text
    assert "{app_name}" in res.restored_text

    # Corrupting `{{user_name}}` -> `{user_name}` must fail validation
    broken = res.restored_text.replace("{{user_name}}", "{user_name}")
    corrupted = eng.validate(masked, broken)
    assert corrupted.valid is False
    assert "{user_name}" in corrupted.unexpected

    # Malformed syntax across all delimiters still raises TemplateSyntaxError
    for bad in ("Hello {{bad name}}", "Pay ${123}", "Code %(order_id)d", "Hi {{{var}}}"):
        with pytest.raises(TemplateSyntaxError):
            eng.parse(bad)


def test_render_template_supports_all_syntaxes() -> None:
    tpl = "Hi {{user_name}}, paid ₹${amount} on %(order_id)s via {channel}. 50% off!"
    rendered = render_template(
        tpl,
        {"user_name": "Priya", "amount": "999", "order_id": "ORD-1", "channel": "UPI"},
    )
    assert rendered == "Hi Priya, paid ₹999 on ORD-1 via UPI. 50% off!"

    with pytest.raises(MissingVariableError) as exc:
        render_template(tpl, {"user_name": "Priya", "amount": "999"})
    assert exc.value.missing == ["order_id", "channel"]


def test_push_and_email_subject_and_body_validation() -> None:
    validator = TranslationValidator()

    # Valid Push title + body within limits
    ok_push = validator.validate(
        "Order #{order_id} delivered.",
        "ஆர்டர் #{order_id} வழங்கப்பட்டது.",
        channel="push",
        source_subject="Order Delivered",
        translated_subject="ஆர்டர் வழங்கப்பட்டது",
    )
    assert ok_push.passed is True
    assert ok_push.warnings == []

    # Push title > 50 and body > 150 (with sample_vars) trigger warnings
    long_push = validator.validate(
        "Hello {user_name}, your order is ready.",
        "வணக்கம் {user_name}, உங்கள் ஆர்டர் டெலிவரிக்கு தயாராக உள்ளது மற்றும் விரைவில் வரும்.",
        channel="push",
        source_subject="Update for {user_name}",
        translated_subject="பயனர் {user_name} அவர்களுக்கான மிக முக்கியமான ஆர்டர் நிலை அறிவிப்பு செய்தி",
        sample_vars={"user_name": "அருண் குமார் " + ("வணக்கம் " * 12)},
    )
    assert long_push.passed is True
    warn_codes = {w.code for w in long_push.warnings}
    assert "push_title_length_exceeded" in warn_codes
    assert "push_body_length_exceeded" in warn_codes
    assert PUSH_TITLE_LIMIT == 50
    assert PUSH_BODY_LIMIT == 150

    # Email subject > 78 triggers warning; missing subject placeholder triggers error
    long_email_subj = "அ" * (EMAIL_SUBJECT_LIMIT + 5)
    long_email = validator.validate(
        "Invoice for ₹${amount}.",
        "₹${amount} க்கான ரசீது.",
        channel="email",
        source_subject="Invoice",
        translated_subject=long_email_subj,
    )
    assert long_email.passed is True
    assert any(w.code == "email_subject_length_exceeded" for w in long_email.warnings)

    bad_subj = validator.validate(
        "Invoice for {order_id}.",
        "{order_id} க்கான ரசீது.",
        channel="email",
        source_subject="PayFlow Invoice #{order_id}",
        translated_subject="ரசீது தயார்",
        brand_names=["PayFlow"],
    )
    assert bad_subj.passed is False
    err_codes = {e.code for e in bad_subj.errors}
    assert "subject_placeholder_integrity" in err_codes
    assert "subject_brand_name_altered" in err_codes


def test_api_ui_cli_and_db_upgrade_with_push_email_cards_and_multisyntax(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Verify legacy DB without subject / translated_subject upgrades seamlessly
    db_file = tmp_path / "upgrade_p2.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_key VARCHAR(128) UNIQUE NOT NULL,
            name VARCHAR(255) NOT NULL,
            category VARCHAR(64) NOT NULL DEFAULT 'general',
            channel VARCHAR(32) NOT NULL DEFAULT 'sms',
            source_language VARCHAR(16) NOT NULL DEFAULT 'en',
            current_version INTEGER NOT NULL DEFAULT 1,
            content TEXT NOT NULL,
            content_hash VARCHAR(64) NOT NULL,
            brand_names JSON NOT NULL,
            sample_vars JSON NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE template_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id INTEGER NOT NULL,
            version_number INTEGER NOT NULL,
            content TEXT NOT NULL,
            content_hash VARCHAR(64) NOT NULL,
            created_at DATETIME NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE translations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id INTEGER NOT NULL,
            source_version INTEGER NOT NULL,
            target_language VARCHAR(16) NOT NULL DEFAULT 'ta',
            channel VARCHAR(32) NOT NULL DEFAULT 'sms',
            translated_content TEXT NOT NULL,
            model_name VARCHAR(255) NOT NULL,
            status VARCHAR(32) NOT NULL,
            is_stale BOOLEAN NOT NULL,
            validation_passed BOOLEAN NOT NULL,
            validation_errors JSON NOT NULL,
            validation_warnings JSON NOT NULL,
            reviewed_by VARCHAR(128),
            review_notes TEXT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "p2-secret")
    provider = FakeChannelProvider(
        mapping={
            "<ID901> Order #<ID902>": "<ID901> ஆர்டர் #<ID902>",
            "Hi <ID901>, paid ₹<ID902> for <ID903>.": "வணக்கம் <ID901>, <ID903> க்கு ₹<ID902> செலுத்தப்பட்டது.",
        }
    )
    app = create_app(database_url=f"sqlite:///{db_file}", provider=provider)
    headers = {"X-API-Key": "p2-secret"}

    with TestClient(app) as client:
        create_resp = client.post(
            "/api/v1/templates",
            headers=headers,
            json={
                "template_key": "push_payment",
                "name": "Push Payment",
                "category": "fintech",
                "channel": "push",
                "brand_names": ["PayFlow"],
                "subject": "PayFlow Order #{{order_id}}",
                "content": "Hi %(user_name)s, paid ₹${amount} for {{order_id}}.",
                "sample_vars": {"user_name": "Priya", "amount": "1,250", "order_id": "ORD-88"},
            },
        )
        assert create_resp.status_code == 201
        assert create_resp.json()["subject"] == "PayFlow Order #{{order_id}}"

        tr_resp = client.post("/api/v1/templates/push_payment/translate", headers=headers, json={})
        assert tr_resp.status_code == 201
        tr = tr_resp.json()
        assert tr["translated_subject"] == "PayFlow ஆர்டர் #{{order_id}}"
        assert "%(user_name)s" in tr["translated_content"]
        assert "₹${amount}" in tr["translated_content"]
        assert tr["validation_passed"] is True

        prev_resp = client.post(
            "/api/v1/templates/push_payment/preview",
            headers=headers,
            json={"sample_vars": {"user_name": "Priya", "amount": "1,250", "order_id": "ORD-88"}},
        )
        assert prev_resp.status_code == 200
        prev = prev_resp.json()
        assert prev["channel"] == "push"
        assert prev["rendered_english_subject"] == "PayFlow Order #ORD-88"
        assert prev["rendered_tamil_subject"] == "PayFlow ஆர்டர் #ORD-88"
        assert prev["rendered_tamil"] == "வணக்கம் Priya, ORD-88 க்கு ₹1,250 செலுத்தப்பட்டது."
        assert prev["subject_limit"] == PUSH_TITLE_LIMIT
        assert prev["body_limit"] == PUSH_BODY_LIMIT
        assert prev["sms_parts"] is None

        # Approve and verify runtime renders both subject and content
        assert client.post(f"/api/v1/translations/{tr['id']}/approve", headers=headers, json={}).status_code == 200
        rt_resp = client.post(
            "/api/v1/templates/push_payment/runtime",
            headers=headers,
            json={"variables": {"user_name": "Priya", "amount": "1,250", "order_id": "ORD-88"}},
        )
        assert rt_resp.status_code == 200
        assert rt_resp.json()["rendered_subject"] == "PayFlow ஆர்டர் #ORD-88"
        assert rt_resp.json()["rendered_content"] == "வணக்கம் Priya, ORD-88 க்கு ₹1,250 செலுத்தப்பட்டது."

        # Updating only subject bumps template version and marks prior translation stale
        upd_resp = client.put(
            "/api/v1/templates/push_payment",
            headers=headers,
            json={"subject": "PayFlow Receipt #{{order_id}}"},
        )
        assert upd_resp.status_code == 200
        assert upd_resp.json()["current_version"] == 2
        trs = client.get("/api/v1/templates/push_payment/translations", headers=headers).json()
        assert trs[0]["is_stale"] is True

        # UI contains channel preview card renderer & subject inputs
        ui_html = client.get("/").text
        assert "renderChannelPreviewCard" in ui_html
        assert "newSubject" in ui_html
        assert "editTamilSubject" in ui_html

        # CLI `create --subject` smoke check
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                status_code=r.status_code,
                content=r.content,
                headers=dict(r.headers),
            )
            if (
                r := client.request(
                    request.method,
                    str(request.url.raw_path.decode("ascii")),
                    headers=dict(request.headers),
                    content=request.content,
                )
            )
            is not None
            else httpx.Response(500)
        )
        with httpx.Client(base_url="http://testserver", transport=transport) as cli_http:
            out = io.StringIO()
            err = io.StringIO()
            assert (
                run_cli(
                    [
                        "--api-key",
                        "p2-secret",
                        "create",
                        "--key",
                        "email_welcome_cli",
                        "--name",
                        "Email Welcome",
                        "--channel",
                        "email",
                        "--subject",
                        "Welcome {{user_name}}!",
                        "--content",
                        "Your account ${account_id} is active.",
                    ],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
            assert json.loads(out.getvalue())["subject"] == "Welcome {{user_name}}!"


def test_1b_multi_syntax_and_push_subject_e2e(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider_1b: IndicTrans2Provider,
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "p2-1b-secret")
    db_file = tmp_path / "p2_1b.db"
    app = create_app(database_url=f"sqlite:///{db_file}", provider=provider_1b)
    headers = {"X-API-Key": "p2-1b-secret"}

    with TestClient(app) as client:
        res_create = client.post(
            "/api/v1/templates",
            headers=headers,
            json={
                "template_key": "ecom_push_multi",
                "name": "Ecom Push Multi",
                "category": "ecommerce",
                "channel": "push",
                "brand_names": ["PayFlow"],
                "subject": "PayFlow: Order #{{order_id}} shipped",
                "content": "Hi %(user_name)s, your order #{{order_id}} worth ₹${amount} has been shipped.",
                "sample_vars": {"user_name": "Arun", "order_id": "ORD-901", "amount": "1,499"},
            },
        )
        assert res_create.status_code == 201

        res_tr = client.post("/api/v1/templates/ecom_push_multi/translate", headers=headers, json={})
        assert res_tr.status_code == 201
        data = res_tr.json()
        assert data["validation_passed"] is True
        assert "{{order_id}}" in data["translated_subject"]
        assert "%(user_name)s" in data["translated_content"]
        assert "{{order_id}}" in data["translated_content"]
        assert "₹${amount}" in data["translated_content"]
