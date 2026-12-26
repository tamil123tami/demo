"""Phase 2 & Phase 3 Regression Tests — Multiplicity, Brand Parity, Glossary Invalidation, Placeholders & Pipeline."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import (  # noqa: E402
    TemplateVersion,
    Translation,
    TranslationReview,
    create_db_engine,
    create_session_factory,
    init_db,
)
from app.main import create_app  # noqa: E402
from app.placeholders import (  # noqa: E402
    ALL_PLACEHOLDER_SYNTAXES,
    PlaceholderEngine,
    PlaceholderValidationError,
    TemplateSyntaxError,
)
from app.templates import ApprovalBlockedError, TemplateManager  # noqa: E402
from app.translation import (  # noqa: E402
    TranslationPipeline,
    TranslationPipelineError,
    TranslationProvider,
    TranslationResult,
)
from app.validation import TranslationValidator  # noqa: E402


class _FakeProvider(TranslationProvider):
    def __init__(
        self,
        model_name: str = "fake-primary",
        mapping: dict[str, str] | None = None,
        *,
        fail_with: Exception | None = None,
    ) -> None:
        self.model_name = model_name
        self.mapping = mapping or {}
        self.fail_with = fail_with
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
        self.seen_contexts.append(context)
        if self.fail_with is not None:
            raise self.fail_with
        return TranslationResult(
            source_text=text,
            translated_text=self.mapping.get(text, f"வணக்கம் {text}"),
            source_lang=src_lang,
            target_lang=tgt_lang,
            model_name=self.model_name,
            latency_ms=1.5,
            device="cpu",
            metadata={"context": context or {}},
        )

    def translate_batch(
        self,
        texts: list[str],
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> list[TranslationResult]:
        return [self.translate(t, context=context, src_lang=src_lang, tgt_lang=tgt_lang) for t in texts]


# ---------------------------------------------------------------------------
# Priority 1.1: Number multiplicity, Indian comma grouping & decimals
# ---------------------------------------------------------------------------


def test_number_multiplicity_and_indian_comma_formats() -> None:
    validator = TranslationValidator()

    # Exact repeated numbers pass
    src_dup = "Pay ₹500 now and ₹500 later."
    ok_ta = "இப்போது ₹500 மற்றும் பின்னர் ₹500 செலுத்தவும்."
    assert validator.validate(src_dup, ok_ta, channel="push").passed is True

    # Missing second occurrence fails multiplicity check
    dropped_second_ta = "இப்போது ₹500 மட்டும் செலுத்தவும்."
    rep_drop = validator.validate(src_dup, dropped_second_ta, channel="push")
    assert rep_drop.passed is False
    assert any(
        e.code == "missing_or_altered_number"
        and e.details["number"] == "500"
        and e.details["expected_count"] == 2
        and e.details["actual_count"] == 1
        for e in rep_drop.errors
    )

    # Extra/duplicated number in target fails
    rep_extra = validator.validate(
        "Pay ₹500 today.",
        "இன்று ₹500 ₹500 செலுத்தவும்.",
        channel="push",
    )
    assert rep_extra.passed is False
    assert any(e.code == "duplicated_or_extra_number" for e in rep_extra.errors)

    # Substring trap: `50` must not match inside `500`
    rep_sub = validator.validate(
        "Minimum ₹50, maximum ₹500.",
        "அதிகபட்சம் ₹500 செலுத்தவும்.",
        channel="push",
    )
    assert rep_sub.passed is False
    assert any(e.code == "missing_or_altered_number" and e.details["number"] == "50" for e in rep_sub.errors)

    # Indian comma grouping & decimals preserved vs altered
    src_lakh = "Balance is ₹1,00,000.50 and fee is ₹2,500.00."
    ok_lakh = "இருப்பு ₹1,00,000.50 மற்றும் கட்டணம் ₹2,500.00."
    assert validator.validate(src_lakh, ok_lakh, channel="push").passed is True

    bad_lakh = "இருப்பு ₹100,000.50 மற்றும் கட்டணம் ₹2,500."
    rep_lakh = validator.validate(src_lakh, bad_lakh, channel="push")
    assert rep_lakh.passed is False
    missing_nums = {e.details["number"] for e in rep_lakh.errors if e.code == "missing_or_altered_number"}
    assert missing_nums == {"1,00,000.50", "2,500.00"}

    # Ordinal text date Dec 1st -> டிசம்பர் 1 must not trigger false extra number
    assert (
        validator.validate("Due on Dec 1st.", "டிசம்பர் 1 அன்று செலுத்தவும்.", channel="push").passed
        is True
    )


# ---------------------------------------------------------------------------
# Priority 1.2: Brand and static-code parity + TM cross-brand isolation
# ---------------------------------------------------------------------------


def test_brand_and_static_code_parity_in_body_and_subject() -> None:
    validator = TranslationValidator()
    src = "PayFlow notice: PayFlow ref TXN99812 confirmed."

    # Valid with Tamil suffix attached to brand & code
    ok_ta = "PayFlow அறிவிப்பு: PayFlow-க்கு TXN99812-ஐ உறுதிசெய்யவும்."
    assert validator.validate(src, ok_ta, brand_names=["PayFlow"], channel="push").passed is True

    # Missing second brand occurrence
    missing_dup_brand = "PayFlow அறிவிப்பு: TXN99812 உறுதிசெய்யப்பட்டது."
    rep_mb = validator.validate(src, missing_dup_brand, brand_names=["PayFlow"], channel="push")
    assert rep_mb.passed is False
    assert any(
        e.code == "brand_name_altered" and e.details["expected_count"] == 2 and e.details["actual_count"] == 1
        for e in rep_mb.errors
    )

    # Modified brand name (PayFlowX) must NOT pass substring check
    mod_brand = "PayFlow அறிவிப்பு: PayFlowX TXN99812 உறுதிசெய்யப்பட்டது."
    rep_mod_b = validator.validate(src, mod_brand, brand_names=["PayFlow"], channel="push")
    assert rep_mod_b.passed is False
    assert any(e.code == "brand_name_altered" for e in rep_mod_b.errors)

    # Duplicated or altered static codes in body & subject
    bad_code_ta = "PayFlow அறிவிப்பு: PayFlow TXN99813 TXN99812 உறுதி."
    rep_code = validator.validate(
        src,
        bad_code_ta,
        brand_names=["PayFlow"],
        channel="email",
        source_subject="PayFlow alert ORD-5520",
        translated_subject="PayFlow எச்சரிக்கை ORD-5520 ORD-5520",
    )
    assert rep_code.passed is False
    codes = {e.code for e in rep_code.errors}
    assert "duplicated_or_extra_static_code" in codes
    assert "subject_duplicated_or_extra_static_code" in codes


def test_translation_memory_rejects_cross_brand_fuzzy_reuse(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'tm_brand.db'}")
    init_db(engine)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as session:
        mgr = TemplateManager(session)
        t1 = mgr.create_template(
            "welcome_payflow",
            "Welcome PayFlow",
            "Welcome to PayFlow, {user_name}! Your payment account is active.",
            category="fintech",
            brand_names=["PayFlow"],
        )
        tr1 = mgr.add_translation(
            t1.id,
            "PayFlow-க்கு வரவேற்கிறோம், {user_name}! உங்கள் கட்டணக் கணக்கு செயலில் உள்ளது.",
        )
        mgr.approve_translation(tr1.id, actor="reviewer")

        # Similar sentence with a DIFFERENT brand should not fuzzy-reuse PayFlow Tamil
        t2 = mgr.create_template(
            "welcome_razorpay",
            "Welcome RazorPay",
            "Welcome to RazorPay, {user_name}! Your payment account is active.",
            category="fintech",
            brand_names=["RazorPay"],
        )
        provider = _FakeProvider(
            mapping={
                "Welcome to <ID901>, <ID902>! Your payment account is active.": "<ID901> உங்களை வரவேற்கிறது, <ID902>! உங்கள் கணக்கு தயாராக உள்ளது."
            }
        )
        tr2 = mgr.translate_and_save(t2.id, provider, use_tm=True, tm_threshold=0.8)
        assert tr2.tm_hit is False
        assert "RazorPay" in tr2.translated_content
        assert "PayFlow" not in tr2.translated_content
    engine.dispose()


# ---------------------------------------------------------------------------
# Priority 1.3: Glossary invalidation demotes violated approvals + keeps audit/versions
# ---------------------------------------------------------------------------


def test_glossary_update_and_delete_revalidate_and_demote_approved_translations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "g-invalid-key")
    db_file = tmp_path / "glossary_invalidation.db"
    app = create_app(database_url=f"sqlite:///{db_file}", provider=_FakeProvider())
    headers = {"X-API-Key": "g-invalid-key"}

    with TestClient(app) as client:
        # 1. Create a permissive ecommerce override allowing "பங்க" temporarily, plus an unrelated OTP template
        g_create = client.post(
            "/api/v1/glossary",
            headers=headers,
            json={"source_term": "stock", "category": "ecommerce", "allowed_tamil_stems": ["பங்க", "கையிருப்ப"]},
        )
        assert g_create.status_code == 201
        override_id = g_create.json()["id"]

        assert (
            client.post(
                "/api/v1/templates",
                headers=headers,
                json={
                    "template_key": "ecom_stock_alert",
                    "name": "Stock Alert",
                    "category": "ecommerce",
                    "channel": "push",
                    "content": "Finish buying before stock runs out.",
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/v1/templates",
                headers=headers,
                json={
                    "template_key": "auth_otp",
                    "name": "OTP Alert",
                    "category": "authentication",
                    "channel": "sms",
                    "content": "Your OTP is {otp}.",
                },
            ).status_code
            == 201
        )

    # Insert approved translations cleanly through TemplateManager
    SessionFactory = app.state.session_factory
    with SessionFactory() as db:
        mgr = TemplateManager(db)
        tr_stock = mgr.add_translation("ecom_stock_alert", "பங்கு முடிவதற்குள் வாங்கவும்.", channel="push")
        mgr.approve_translation(tr_stock.id, actor="lead")
        tr_otp = mgr.add_translation("auth_otp", "உங்கள் OTP {otp}.", channel="sms")
        mgr.approve_translation(tr_otp.id, actor="lead")
        stock_tr_id = tr_stock.id
        otp_tr_id = tr_otp.id

    with TestClient(app) as client:
        # Runtime works initially for both
        assert client.post("/api/v1/templates/ecom_stock_alert/runtime", headers=headers, json={}).status_code == 200
        assert (
            client.post(
                "/api/v1/templates/auth_otp/runtime",
                headers=headers,
                json={"variables": {"otp": "123456"}},
            ).status_code
            == 200
        )

        # 2. Restrict ecommerce "stock" override to ["கையிருப்ப"] only -> "பங்கு" violates!
        upd = client.put(
            f"/api/v1/glossary/{override_id}",
            headers=headers,
            json={"allowed_tamil_stems": ["கையிருப்ப"]},
        )
        assert upd.status_code == 200

        trs_after_upd = client.get("/api/v1/templates/ecom_stock_alert/translations", headers=headers).json()
        assert trs_after_upd[0]["status"] == "pending_review"
        assert any(w["code"] == "missing_glossary_term" for w in trs_after_upd[0]["validation_warnings"])

        # Runtime fetch must immediately reject demoted translation, while OTP stays approved
        assert client.post("/api/v1/templates/ecom_stock_alert/runtime", headers=headers, json={}).status_code == 404
        assert (
            client.post(
                "/api/v1/templates/auth_otp/runtime",
                headers=headers,
                json={"variables": {"otp": "123456"}},
            ).status_code
            == 200
        )

        # 3. Restore permissive override, re-approve, then DELETE override -> falls back to global rule -> demotes again
        assert (
            client.put(
                f"/api/v1/glossary/{override_id}",
                headers=headers,
                json={"allowed_tamil_stems": ["பங்க", "கையிருப்ப"]},
            ).status_code
            == 200
        )
        trs_cleared = client.get("/api/v1/templates/ecom_stock_alert/translations", headers=headers).json()
        assert trs_cleared[0]["validation_warnings"] == []
        assert client.post(f"/api/v1/translations/{stock_tr_id}/approve", headers=headers, json={}).status_code == 200

        assert client.delete(f"/api/v1/glossary/{override_id}", headers=headers).status_code == 204
        trs_after_del = client.get("/api/v1/templates/ecom_stock_alert/translations", headers=headers).json()
        assert trs_after_del[0]["status"] == "pending_review"
        assert any(w["code"] == "missing_glossary_term" for w in trs_after_del[0]["validation_warnings"])

    # Verify audit trail (`revalidate` entries) and preserved TemplateVersion history
    with SessionFactory() as db:
        reviews = list(
            db.scalars(
                select(TranslationReview)
                .where(TranslationReview.translation_id == stock_tr_id)
                .order_by(TranslationReview.id.asc())
            ).all()
        )
        assert [r.action for r in reviews] == ["approve", "revalidate", "revalidate", "approve", "revalidate"]
        versions = TemplateManager(db).get_versions("ecom_stock_alert")
        assert len(versions) == 1 and isinstance(versions[0], TemplateVersion)
        otp_row = db.scalar(select(Translation).where(Translation.id == otp_tr_id))
        assert otp_row is not None and otp_row.status == "approved"


# ---------------------------------------------------------------------------
# Priority 2: Hardened multi-syntax placeholders & anti-collision tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "வணக்கம் {user_name}-க்கு OTP {user_name}",
        "வணக்கம் {{user_name}}க்கு OTP {{user_name}}",
        "ரூபாய் ${amount}-ஐ ${amount} சரிபார்க்கவும்",
        "ஆர்டர் %(order_id)s-க்கு %(order_id)s அனுப்பப்பட்டது",
    ],
)
def test_all_placeholder_syntaxes_repeated_tamil_and_suffixes(source: str) -> None:
    eng = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    masked = eng.mask(source)
    # Swap tags or keep repeated tokens intact in simulated Tamil output
    res = eng.restore_and_validate(masked, masked.masked_text, strict=True)
    assert res.valid is True
    assert res.restored_text == source


def test_adjacent_nested_malformed_and_hallucinated_id_collisions() -> None:
    eng = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)

    # Adjacent mixed placeholders work cleanly
    adjacent = "${a}{{b}}%(c)s{d}"
    masked_adj = eng.mask(adjacent)
    assert len(masked_adj.placeholders) == 4
    res_adj = eng.restore_and_validate(masked_adj, masked_adj.masked_text, strict=True)
    assert res_adj.restored_text == adjacent

    # Nested & malformed syntaxes fail strictly
    for bad in ("{{{x}}}", "{${x}}", "${a{b}}", "%(x)d", "%(a)d and %(b)s", "{{unclosed", "${123}", "{bad name}"):
        with pytest.raises(TemplateSyntaxError):
            eng.parse(bad)

    # Pre-existing <ID1> and <ID905> do not collide; hallucinated <ID1> below start_id IS caught
    src_with_tag = "Ref <ID1> <ID905> for {user_name}."
    masked = eng.mask(src_with_tag)
    assert masked.start_id > 905
    s = masked.start_id

    ok_raw = f"குறிப்பு <ID1> <ID905> பயனர் <ID{s}>."
    assert eng.restore_and_validate(masked, ok_raw, strict=True).valid is True

    hallucinated_raw = f"குறிப்பு <ID1> <ID1> <ID905> பயனர் <ID{s}>."
    bad_res = eng.restore_and_validate(masked, hallucinated_raw, strict=False)
    assert bad_res.valid is False
    assert "<ID1>" in bad_res.unrestored_tags

    # Corrupting %(user)s -> %(user)d in output fails
    masked_pct = eng.mask("Hi %(user)s")
    bad_pct = eng.restore_and_validate(masked_pct, "வணக்கம் %(user)d", strict=False)
    assert bad_pct.valid is False


def test_never_approve_translation_when_placeholder_fails(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'no_approve.db'}")
    init_db(engine)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as session:
        mgr = TemplateManager(session)
        tpl = mgr.create_template("otp_test", "OTP", "Code {otp} for {user_name}.")
        broken_provider = _FakeProvider(mapping={"Code <ID901> for <ID902>.": "குறியீடு <ID901>."})
        tr = mgr.translate_and_save(tpl.id, broken_provider, raise_on_placeholder_error=False)
        assert tr.status == "pending_review"
        assert tr.validation_passed is False
        assert any(e["code"] == "placeholder_integrity" for e in tr.validation_errors)
        with pytest.raises(ApprovalBlockedError):
            mgr.approve_translation(tr.id, actor="reviewer")
    engine.dispose()


# ---------------------------------------------------------------------------
# Priority 3 & 4: Explicit 9-stage pipeline, context, fallback & failure behavior
# ---------------------------------------------------------------------------


def test_pipeline_stages_postprocess_context_and_review_separation() -> None:
    pipeline = TranslationPipeline()
    # Provider simulates IndicProcessor glitches (colon->ஃ and split 2, 500.00) + informal tone
    provider = _FakeProvider(
        mapping={
            "Alert: pay ₹<ID901> for account. Amount 2,500.00.": "எச்சரிக்கைஃ உன் கணக்கு ₹<ID901> செலுத்து. தொகை 2, 500.00."
        }
    )
    # Use a general category to verify ambiguous_context + formal tone warning + postprocess fix
    out = pipeline.run(
        "Alert: pay ₹{amt} for account. Amount 2,500.00.",
        provider,
        context={"category": "general", "tone": "formal"},
    )
    assert out.stages_executed == (
        "input_validation",
        "context_analysis",
        "protected_entity_extraction",
        "placeholder_masking",
        "translation",
        "restoration",
        "post_processing",
        "deterministic_validation",
        "review_status",
    )
    assert out.status == "pending_review"
    assert ":" in out.translated_text and "ஃ" not in out.translated_text
    assert "₹{amt}" in out.translated_text
    assert "2,500.00" in out.translated_text
    assert out.validation_report.passed is True
    assert out.validation_report.metrics["linguistic_quality_verified"] is False
    assert out.validation_report.metrics["requires_human_review"] is True
    assert out.validation_report.metrics["questionable_for_review"] is True
    warning_codes = {w.code for w in out.validation_report.warnings}
    assert {"tone_mismatch", "ambiguous_context"} <= warning_codes


def test_pipeline_and_api_fallback_and_failure_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pipeline = TranslationPipeline()
    failing_primary = _FakeProvider("broken-1b", fail_with=RuntimeError("CUDA OOM"))
    healthy_fallback = _FakeProvider(
        "fallback-200m",
        mapping={"Hello <ID901>": "வணக்கம் <ID901>"},
    )

    # 1. Primary fails -> fallback recovers cleanly and stays pending_review
    res = pipeline.run("Hello {user_name}", failing_primary, fallback_provider=healthy_fallback)
    assert res.used_fallback is True
    assert res.primary_error == "CUDA OOM"
    assert res.model_name == "fallback-200m"
    assert res.translated_text == "வணக்கம் {user_name}"
    assert res.status == "pending_review"

    # 2. Both fail -> TranslationPipelineError raised explicitly (never swallowed)
    failing_fallback = _FakeProvider("broken-200m", fail_with=RuntimeError("CPU error"))
    with pytest.raises(TranslationPipelineError, match="CUDA OOM"):
        pipeline.run("Hello {user_name}", failing_primary, fallback_provider=failing_fallback)

    # 3. API returns 502 on provider error and async job records status="failed"
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "fail-key")
    app = create_app(database_url=f"sqlite:///{tmp_path / 'fail_api.db'}", provider=failing_primary)
    headers = {"X-API-Key": "fail-key"}
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/templates",
                headers=headers,
                json={"template_key": "t_fail", "name": "Fail", "content": "Hello {user_name}"},
            ).status_code
            == 201
        )
        r_sync = client.post("/api/v1/templates/t_fail/translate", headers=headers, json={})
        assert r_sync.status_code == 502
        assert "CUDA OOM" in r_sync.json()["detail"]

        r_async = client.post("/api/v1/templates/t_fail/translate-async", headers=headers, json={})
        assert r_async.status_code == 202
        job = client.get(f"/api/v1/jobs/{r_async.json()['id']}", headers=headers).json()
        assert job["status"] == "failed"
        assert "CUDA OOM" in job["error_message"]
