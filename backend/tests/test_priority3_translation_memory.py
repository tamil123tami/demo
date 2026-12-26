"""Priority 3 Verification tests — Exact & fuzzy Translation Memory reuse."""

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
from app.intelligence import TranslationMemory  # noqa: E402
from app.main import create_app  # noqa: E402
from app.templates import TemplateManager  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from tamil_notify_cli.main import run_cli  # noqa: E402


class CountingProvider(TranslationProvider):
    """Counts translate calls to prove TM hits avoid redundant model inference."""

    model_name = "counting-fake-provider"

    def __init__(self, mapping: dict[str, str] | None = None) -> None:
        self.mapping = mapping or {}
        self.calls = 0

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
        self.calls += len(texts)
        return [
            TranslationResult(
                source_text=t,
                translated_text=self.mapping.get(t, f"தமிழ் {t}"),
                source_lang=src_lang,
                target_lang=tgt_lang,
                model_name=self.model_name,
                latency_ms=1.0,
                device="cpu",
            )
            for t in texts
        ]


def test_tm_reuses_exact_and_fuzzy_approved_only_and_guards_placeholders(
    tmp_path: Path,
) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'tm_unit.db'}")
    init_db(engine)
    SessionLocal = create_session_factory(engine)
    provider = CountingProvider(
        mapping={"Your order <ID901> has been shipped.": "உங்கள் ஆர்டர் <ID901> அனுப்பப்பட்டது."}
    )

    with SessionLocal() as session:
        mgr = TemplateManager(session)
        src_tpl = mgr.create_template(
            "order_v1",
            "Order V1",
            "Your order {order_id} has been shipped.",
            category="ecommerce",
            channel="sms",
        )
        tr_pending = mgr.translate_and_save(src_tpl.id, provider)
        assert tr_pending.tm_hit is False
        assert provider.calls == 1

        # Pending translation must NOT be reused by TM yet
        dup_before_approve = mgr.create_template(
            "order_copy_early",
            "Order Copy Early",
            "Your order {order_id} has been shipped.",
            category="ecommerce",
        )
        mgr.translate_and_save(dup_before_approve.id, provider)
        assert provider.calls == 2  # still called provider

        # Approve first translation -> now eligible for TM
        mgr.approve_translation(tr_pending.id, actor="reviewer")

        # Exact match skips provider completely
        exact_tpl = mgr.create_template(
            "order_exact",
            "Order Exact",
            "  Your order {order_id}   has been shipped. ",
            category="ecommerce",
        )
        exact_tr = mgr.translate_and_save(exact_tpl.id, provider)
        assert provider.calls == 2  # unchanged!
        assert exact_tr.tm_hit is True
        assert exact_tr.tm_similarity == 1.0
        assert exact_tr.tm_source_translation_id == tr_pending.id
        assert exact_tr.status == "pending_review"
        assert exact_tr.translated_content == "உங்கள் ஆர்டர் {order_id} அனுப்பப்பட்டது."
        assert "translation_memory" in exact_tr.model_name

        # Fuzzy match (>= 0.85) with identical `{order_id}` skips provider
        fuzzy_tpl = mgr.create_template(
            "order_fuzzy",
            "Order Fuzzy",
            "Your order {order_id} has shipped.",
            category="ecommerce",
        )
        fuzzy_tr = mgr.translate_and_save(fuzzy_tpl.id, provider, tm_threshold=0.85)
        assert provider.calls == 2
        assert fuzzy_tr.tm_hit is True
        assert 0.85 <= (fuzzy_tr.tm_similarity or 0.0) < 1.0
        assert fuzzy_tr.status == "pending_review"

        # Different variable name `{tracking_id}` must NOT match TM
        diff_var_tpl = mgr.create_template(
            "order_diff_var",
            "Order Diff Var",
            "Your order {tracking_id} has been shipped.",
        )
        diff_tr = mgr.translate_and_save(diff_var_tpl.id, provider)
        assert provider.calls == 3
        assert diff_tr.tm_hit is False

        # Different delimiter `{{order_id}}` must NOT match `{order_id}` TM
        diff_syntax_tpl = mgr.create_template(
            "order_diff_syntax",
            "Order Diff Syntax",
            "Your order {{order_id}} has been shipped.",
        )
        syn_tr = mgr.translate_and_save(diff_syntax_tpl.id, provider)
        assert provider.calls == 4
        assert syn_tr.tm_hit is False

        # Bypassing TM (`use_tm=False`) forces provider call even on exact source
        forced_tr = mgr.translate_and_save(exact_tpl.id, provider, use_tm=False)
        assert provider.calls == 5
        assert forced_tr.tm_hit is False

    engine.dispose()


def test_tm_api_search_ui_and_cli_no_tm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "tm-secret")
    provider = CountingProvider(
        mapping={"Hello <ID901>, payment succeeded.": "வணக்கம் <ID901>, கட்டணம் வெற்றிகரமாக முடிந்தது."}
    )
    app = create_app(database_url=f"sqlite:///{tmp_path / 'tm_api.db'}", provider=provider)
    headers = {"X-API-Key": "tm-secret"}

    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/templates",
                headers=headers,
                json={
                    "template_key": "pay_base",
                    "name": "Pay Base",
                    "category": "fintech",
                    "content": "Hello {user_name}, payment succeeded.",
                },
            ).status_code
            == 201
        )
        tr = client.post("/api/v1/templates/pay_base/translate", headers=headers, json={}).json()
        assert provider.calls == 1
        assert client.post(f"/api/v1/translations/{tr['id']}/approve", headers=headers, json={}).status_code == 200

        # Search TM endpoint
        tm_search = client.post(
            "/api/v1/translation-memory/search",
            headers=headers,
            json={"source_content": "Hello {user_name}, payment succeeded!", "category": "fintech"},
        )
        assert tm_search.status_code == 200
        hits = tm_search.json()
        assert len(hits) == 1
        assert hits[0]["source_template_key"] == "pay_base"
        assert hits[0]["match_type"] == "fuzzy"
        assert hits[0]["similarity"] > 0.9

        # New template reuses TM via /translate
        assert (
            client.post(
                "/api/v1/templates",
                headers=headers,
                json={
                    "template_key": "pay_dup",
                    "name": "Pay Dup",
                    "category": "fintech",
                    "content": "Hello {user_name}, payment succeeded.",
                },
            ).status_code
            == 201
        )
        tr_tm = client.post("/api/v1/templates/pay_dup/translate", headers=headers, json={}).json()
        assert tr_tm["tm_hit"] is True
        assert tr_tm["tm_similarity"] == 1.0
        assert provider.calls == 1  # zero new provider calls!

        # UI includes TM toggle checkbox
        assert "useTmChk" in client.get("/").text

        # CLI `--no-tm` bypasses TM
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
                    ["--api-key", "tm-secret", "translate", "pay_dup", "--no-tm"],
                    client=cli_http,
                    stdout=out,
                    stderr=err,
                )
                == 0
            )
            assert json.loads(out.getvalue())["tm_hit"] is False
            assert provider.calls == 2


@pytest.mark.parametrize(
    ("base_en", "base_ta", "opposite_en"),
    [
        (
            "Your payment was successful.",
            "உங்கள் கட்டணம் வெற்றிகரமாக முடிந்தது.",
            "Your payment was unsuccessful.",
        ),
        (
            "₹{amount} was credited to your account.",
            "உங்கள் கணக்கில் ₹{amount} வரவு வைக்கப்பட்டது.",
            "₹{amount} was debited from your account.",
        ),
        (
            "Payment of ₹{amount} to {merchant} succeeded.",
            "{merchant}-க்கு ₹{amount} கட்டணம் செலுத்தப்பட்டது.",
            "Payment of ₹{amount} from {merchant} succeeded.",
        ),
        (
            "Two-factor authentication is enabled for {user_name}.",
            "{user_name}-க்கு இரு-படி சரிபார்ப்பு இயக்கப்பட்டது.",
            "Two-factor authentication is disabled for {user_name}.",
        ),
    ],
)
def test_tm_never_reuses_opposite_pairs_and_keeps_reused_pending_review(
    tmp_path: Path,
    base_en: str,
    base_ta: str,
    opposite_en: str,
) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'tm_opposites.db'}")
    init_db(engine)
    SessionLocal = create_session_factory(engine)
    provider = CountingProvider()

    with SessionLocal() as session:
        mgr = TemplateManager(session)
        base_tpl = mgr.create_template("base", "Base", base_en, category="fintech")
        base_tr = mgr.add_translation(base_tpl.id, base_ta)
        mgr.approve_translation(base_tr.id, actor="reviewer")

        # Opposite sentence MUST NOT match TM even at a lenient fuzzy threshold
        opp_tpl = mgr.create_template("opposite", "Opposite", opposite_en, category="fintech")
        assert (
            mgr.translation_memory.find_best_match(
                opposite_en, category="fintech", threshold=0.6
            )
            is None
        )
        opp_tr = mgr.translate_and_save(opp_tpl.id, provider, tm_threshold=0.7)
        assert opp_tr.tm_hit is False
        assert provider.calls == 1

        # Similar non-conflicting paraphrase MUST match TM and stay `pending_review`
        safe_variant = base_en.rstrip(".") + " !"
        safe_tpl = mgr.create_template("safe_variant", "Safe Variant", safe_variant, category="fintech")
        reused = mgr.translate_and_save(safe_tpl.id, provider, tm_threshold=0.85)
        assert reused.tm_hit is True
        assert reused.status == "pending_review"
        assert provider.calls == 1  # no extra provider call on valid TM reuse

    engine.dispose()
