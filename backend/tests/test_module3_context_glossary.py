"""Module 3 Verification Gate tests — ContextAnalyzer, DB Glossary CRUD, API, UI & CLI."""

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
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "cli"))

from app.database import create_db_engine, create_session_factory, init_db  # noqa: E402
from app.intelligence import (  # noqa: E402
    ContextAnalyzer,
    DuplicateGlossaryTermError,
    GlossaryManager,
    GlossaryRule,
    NotificationContext,
    translate_with_brand_protection,
)
from app.main import create_app  # noqa: E402
from app.templates import TemplateManager  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from app.validation import TranslationValidator  # noqa: E402
from tamil_notify_cli.main import run_cli  # noqa: E402


class ContextCapturingProvider(TranslationProvider):
    """Fake provider recording every `context` argument passed from the pipeline."""

    model_name = "fake-context-provider"

    def __init__(self, mapping: dict[str, str] | None = None) -> None:
        self.mapping = mapping or {}
        self.seen_contexts: list[dict[str, Any] | None] = []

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
        self.seen_contexts.append(context)
        return [
            TranslationResult(
                source_text=t,
                translated_text=self.mapping.get(t, f"வணக்கம் {t}"),
                source_lang=src_lang,
                target_lang=tgt_lang,
                model_name=self.model_name,
                latency_ms=1.0,
                device="cpu",
                metadata={"context": context or {}},
            )
            for t in texts
        ]


def test_context_analyzer_disambiguation_and_inline_glossary_override() -> None:
    analyzer = ContextAnalyzer()
    general_res = analyzer.analyze("Your account charge of ₹500 is due.")
    assert {a["term"] for a in general_res.ambiguous_terms} >= {"account", "charge"}
    assert all(a["needs_disambiguation"] is True for a in general_res.ambiguous_terms)

    fintech_res = analyzer.analyze(
        "Your account charge of ₹500 is due.",
        NotificationContext(
            category="fintech",
            notification_type="charge_alert",
            tone="formal",
            description="Credit card service fee alert",
            glossary={"charge": ("கட்டண", "வசூல"), "stock": ("கையிருப்ப",)},
        ),
    )
    assert fintech_res.category == "fintech"
    assert fintech_res.tone == "formal"
    assert "நீங்கள்" in fintech_res.tone_guidance
    assert all(a["needs_disambiguation"] is False for a in fintech_res.ambiguous_terms)
    by_term = {r.source_term.lower(): r for r in fintech_res.glossary_rules}
    assert by_term["charge"].allowed_tamil_stems == ("கட்டண", "வசூல")

    with pytest.raises(ValueError, match="Unsupported tone"):
        analyzer.analyze("Hi", {"tone": "sarcastic"})


def test_formal_tone_validator_flags_informal_tamil_without_false_positives() -> None:
    validator = TranslationValidator()

    informal_rep = validator.validate(
        "Update your profile.",
        "உன் சுயவிவரத்தை நீ புதுப்பிக்கவும்.",
        channel="push",
        context={"tone": "formal", "category": "authentication"},
    )
    assert informal_rep.passed is True
    assert any(w.code == "tone_mismatch" for w in informal_rep.warnings)

    formal_rep = validator.validate(
        "Update your profile.",
        "உங்கள் சுயவிவரத்தை நீங்கள் புதுப்பிக்கவும். உண்மை மற்றும் நீக்கம் சரிபார்க்கப்பட்டது.",
        channel="push",
        context={"tone": "formal", "category": "authentication"},
    )
    assert formal_rep.passed is True
    assert [w for w in formal_rep.warnings if w.code == "tone_mismatch"] == []


def test_pipeline_forwards_context_to_provider() -> None:
    provider = ContextCapturingProvider(
        mapping={"Hello <ID901>, welcome to <ID902>.": "வணக்கம் <ID901>, <ID902> உங்களை வரவேற்கிறது."}
    )
    ctx_payload = {
        "category": "fintech",
        "notification_type": "welcome",
        "tone": "formal",
        "description": "User onboarding message",
    }
    res = translate_with_brand_protection(
        "Hello {user_name}, welcome to PayFlow.",
        provider,
        brand_names=["PayFlow"],
        context=ctx_payload,
    )
    assert res.translated_text == "வணக்கம் {user_name}, PayFlow உங்களை வரவேற்கிறது."
    assert provider.seen_contexts == [ctx_payload]


def test_db_glossary_seeding_category_override_and_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "module3.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    SessionFactory = create_session_factory(engine)

    with SessionFactory() as session:
        gm = GlossaryManager(session)
        seeded = gm.list_terms()
        assert {t.source_term_lower for t in seeded} == {"refund", "stock", "assignment"}

        # Duplicate in same category fails
        with pytest.raises(DuplicateGlossaryTermError):
            gm.create_term("refund", ["பணம் திரும்ப"], category="global")

        # Category-specific override for `stock` in fintech (share = பங்கு)
        fintech_stock = gm.create_term(
            "stock",
            ["பங்க"],
            category="fintech",
            note="In fintech equity alerts, stock means equity share.",
        )

        # Delete `assignment` and verify subsequent init_db does NOT resurrect it
        assign_term = next(t for t in seeded if t.source_term_lower == "assignment")
        gm.delete_term(assign_term.id)

        mgr = TemplateManager(session)
        ecom_tpl = mgr.create_template(
            "ecom_stock",
            "Ecom Stock",
            "Complete purchase before stock runs out.",
            category="ecommerce",
            tone="friendly",
        )
        fintech_tpl = mgr.create_template(
            "fintech_stock",
            "Fintech Stock",
            "Your stock dividend was credited.",
            category="fintech",
            notification_type="dividend_alert",
            tone="formal",
            context_description="Equity portfolio dividend alert",
        )

        # Ecommerce uses global rule (`கையிருப்ப`) -> `பங்கு` triggers warning
        ecom_tr = mgr.add_translation(ecom_tpl.id, "பங்கு முடிவதற்குள் வாங்கவும்.")
        assert any(w["code"] == "missing_glossary_term" for w in ecom_tr.validation_warnings)

        # Fintech uses category override (`பங்க`) -> passes cleanly
        fintech_tr = mgr.add_translation(fintech_tpl.id, "உங்கள் பங்கு ஈவுத்தொகை வரவு வைக்கப்பட்டது.")
        assert fintech_tr.validation_warnings == []
        assert fintech_tr.context_used["category"] == "fintech"
        assert fintech_tr.context_used["tone"] == "formal"
        assert "stock" in fintech_tr.context_used["glossary"]

        # Pause category override -> falls back to global rule on edit
        gm.update_term(fintech_stock.id, is_active=False)
        edited = mgr.edit_translation(fintech_tr.id, "உங்கள் பங்கு ஈவுத்தொகை வரவு வைக்கப்பட்டது.")
        assert any(w["code"] == "missing_glossary_term" for w in edited.validation_warnings)

    init_db(engine)
    with SessionFactory() as session:
        terms_after = {t.source_term_lower for t in GlossaryManager(session).list_terms()}
        assert "assignment" not in terms_after
    engine.dispose()


def test_init_db_upgrades_pre_module3_sqlite_schema(tmp_path: Path) -> None:
    import sqlite3

    db_file = tmp_path / "legacy.db"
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

    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as session:
        assert len(GlossaryManager(session).list_terms()) == 3
        tpl = TemplateManager(session).create_template(
            "legacy_upgrade",
            "Legacy Upgrade",
            "Your refund was issued.",
            category="fintech",
            tone="formal",
        )
        assert tpl.tone == "formal"
    engine.dispose()


def test_api_glossary_crud_context_translation_ui_and_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "m3-secret")
    db_file = tmp_path / "m3_api.db"
    provider = ContextCapturingProvider(
        mapping={
            "Your transaction fee is <ID901>.": "உங்கள் பரிவர்த்தனை கட்டணம் <ID901> ஆகும்.",
            "Your <ID901> charge is ₹100.": "உங்கள் <ID901> கட்டணம் ₹100 ஆகும்.",
        }
    )
    app = create_app(database_url=f"sqlite:///{db_file}", provider=provider)
    headers = {"X-API-Key": "m3-secret"}

    with TestClient(app) as client:
        # 1. Seeded glossary endpoints
        list_resp = client.get("/api/v1/glossary", headers=headers)
        assert list_resp.status_code == 200
        assert {g["source_term"] for g in list_resp.json()} == {"refund", "stock", "assignment"}

        # 2. Add custom glossary term + check duplicate 409
        add_resp = client.post(
            "/api/v1/glossary",
            headers=headers,
            json={
                "source_term": "transaction",
                "category": "fintech",
                "allowed_tamil_stems": ["பரிவர்த்தனை"],
                "note": "Always translate transaction as பரிவர்த்தனை.",
            },
        )
        assert add_resp.status_code == 201
        term_id = add_resp.json()["id"]

        dup_resp = client.post(
            "/api/v1/glossary",
            headers=headers,
            json={
                "source_term": "transaction",
                "category": "fintech",
                "allowed_tamil_stems": ["பரிவர்த்தனை"],
            },
        )
        assert dup_resp.status_code == 409

        # 3. Create template with rich context metadata and translate
        tpl_resp = client.post(
            "/api/v1/templates",
            headers=headers,
            json={
                "template_key": "txn_fee",
                "name": "Transaction Fee",
                "category": "fintech",
                "notification_type": "fee_alert",
                "tone": "formal",
                "context_description": "Bank transaction fee notice",
                "content": "Your transaction fee is {fee}.",
                "sample_vars": {"fee": "₹10"},
            },
        )
        assert tpl_resp.status_code == 201
        assert tpl_resp.json()["tone"] == "formal"
        assert tpl_resp.json()["notification_type"] == "fee_alert"

        tr_resp = client.post(
            "/api/v1/templates/txn_fee/translate",
            headers=headers,
            json={
                "context": {
                    "tone": "formal",
                    "description": "Updated bank fee note",
                    "glossary": {"fee": ["கட்டண"]},
                }
            },
        )
        assert tr_resp.status_code == 201
        tr_data = tr_resp.json()
        assert tr_data["validation_warnings"] == []
        assert tr_data["context_used"]["tone"] == "formal"
        assert tr_data["context_used"]["glossary"]["transaction"] == ["பரிவர்த்தனை"]
        assert tr_data["context_used"]["glossary"]["fee"] == ["கட்டண"]
        assert provider.seen_contexts[-1]["notification_type"] == "fee_alert"

        # 4. Update & delete glossary term via API
        upd_resp = client.put(
            f"/api/v1/glossary/{term_id}",
            headers=headers,
            json={"is_active": False, "note": "Temporarily paused"},
        )
        assert upd_resp.status_code == 200
        assert upd_resp.json()["is_active"] is False

        del_resp = client.delete(f"/api/v1/glossary/{term_id}", headers=headers)
        assert del_resp.status_code == 204

        # 5. UI HTML includes new context & glossary controls
        ui_html = client.get("/").text
        assert "glAddBtn" in ui_html
        assert "editTone" in ui_html
        assert "Glossary Terms (Module 3)" in ui_html

        # 6. CLI integration against live FastAPI TestClient transport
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
                        "m3-secret",
                        "glossary",
                        "add",
                        "--term",
                        "charge",
                        "--stems",
                        "கட்டண,வசூல",
                        "--category",
                        "fintech",
                    ],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
            added = json.loads(out.getvalue())
            assert added["source_term"] == "charge"

            out = io.StringIO()
            assert (
                run_cli(
                    ["--api-key", "m3-secret", "glossary", "list", "--category", "fintech"],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
            listed = json.loads(out.getvalue())
            assert len(listed) == 1 and listed[0]["id"] == added["id"]

            out = io.StringIO()
            assert (
                run_cli(
                    [
                        "--api-key",
                        "m3-secret",
                        "create",
                        "--key",
                        "cli_ctx_tpl",
                        "--name",
                        "CLI Context Template",
                        "--category",
                        "fintech",
                        "--notification-type",
                        "charge_notice",
                        "--tone",
                        "formal",
                        "--context-desc",
                        "Card charge alert",
                        "--brands",
                        "PayFlow",
                        "--content",
                        "Your PayFlow charge is ₹100.",
                    ],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
            assert json.loads(out.getvalue())["tone"] == "formal"

            out = io.StringIO()
            assert (
                run_cli(
                    [
                        "--api-key",
                        "m3-secret",
                        "translate",
                        "cli_ctx_tpl",
                        "--tone",
                        "formal",
                        "--context-desc",
                        "CLI override",
                    ],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
            tr_cli = json.loads(out.getvalue())
            assert tr_cli["context_used"]["description"] == "CLI override"
            assert tr_cli["validation_warnings"] == []

            out = io.StringIO()
            assert (
                run_cli(
                    ["--api-key", "m3-secret", "glossary", "delete", str(added["id"])],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
