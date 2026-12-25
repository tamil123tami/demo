"""Modules 5 & 6 Verification Gate tests — Template Management & SQLite/DATABASE_URL Storage."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import (  # noqa: E402
    DEFAULT_SQLITE_URL,
    TemplateVersion,
    Translation,
    TranslationReview,
    create_db_engine,
    create_session_factory,
    get_database_url,
    init_db,
)
from app.placeholders import TemplateSyntaxError  # noqa: E402
from app.templates import (  # noqa: E402
    ApprovalBlockedError,
    DuplicateTemplateError,
    TemplateManager,
    TemplateNotFoundError,
)
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402


@pytest.fixture
def db_session(tmp_path: Path):
    db_file = tmp_path / "test_tamil_notify.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    SessionLocal = create_session_factory(engine)
    with SessionLocal() as session:
        yield session
    engine.dispose()


@pytest.fixture(scope="module")
def provider_1b() -> IndicTrans2Provider:
    p = IndicTrans2Provider()
    p.load()
    return p


def test_database_url_resolution_and_engine_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert get_database_url() == DEFAULT_SQLITE_URL

    custom_sqlite = f"sqlite:///{tmp_path / 'custom.db'}"
    monkeypatch.setenv("DATABASE_URL", custom_sqlite)
    assert get_database_url() == custom_sqlite
    engine = create_db_engine()
    init_db(engine)
    assert (tmp_path / "custom.db").exists()
    engine.dispose()


def test_template_crud_list_and_search(db_session) -> None:
    mgr = TemplateManager(db_session)

    # Rejects malformed placeholder syntax at creation
    with pytest.raises(TemplateSyntaxError):
        mgr.create_template("bad_tpl", "Bad", "Hello {user_name")

    t1 = mgr.create_template(
        template_key="order_shipped",
        name="Order Shipped",
        content="Hello {user_name}, your order #{order_id} has shipped.",
        category="ecommerce",
        channel="sms",
    )
    t2 = mgr.create_template(
        template_key="payment_alert",
        name="Payment Alert",
        content="Your payment of ₹{amount} to {merchant} succeeded.",
        category="fintech",
        channel="push",
    )
    assert t1.current_version == 1

    # Duplicate key rejected
    with pytest.raises(DuplicateTemplateError):
        mgr.create_template("order_shipped", "Dup", "Hello {user_name}")

    # Lookup by key & ID
    assert mgr.get_template("order_shipped").id == t1.id
    assert mgr.get_template(t2.id).template_key == "payment_alert"

    # Search and filter
    assert [t.template_key for t in mgr.list_templates(query="merchant")] == ["payment_alert"]
    assert [t.template_key for t in mgr.list_templates(category="ecommerce")] == ["order_shipped"]
    assert [t.template_key for t in mgr.list_templates(channel="push")] == ["payment_alert"]

    # Delete cascades versions
    mgr.delete_template("order_shipped")
    with pytest.raises(TemplateNotFoundError):
        mgr.get_template("order_shipped")
    assert db_session.scalar(select(TemplateVersion).where(TemplateVersion.template_id == t1.id)) is None


def test_version_history_and_stale_marking(db_session) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        "otp_alert",
        "OTP Alert",
        "Your OTP is {otp}.",
        category="authentication",
        channel="sms",
    )
    tr_v1 = mgr.add_translation(tpl.id, "உங்கள் OTP {otp}.")
    assert tr_v1.source_version == 1
    assert tr_v1.is_stale is False
    mgr.approve_translation(tr_v1.id, actor="reviewer_1")

    # Metadata-only or identical content update does NOT bump version or mark stale
    mgr.update_template(tpl.id, name="OTP Login Alert", content="Your OTP is {otp}.")
    db_session.refresh(tpl)
    db_session.refresh(tr_v1)
    assert tpl.current_version == 1
    assert tr_v1.is_stale is False

    # Changing English source creates v2 and marks v1 translation stale
    mgr.update_template(tpl.id, content="Your OTP is {otp}. Valid for 5 minutes.")
    mgr.update_template(tpl.id, content="Your OTP is {otp}. Valid for 10 minutes.")
    db_session.refresh(tpl)
    db_session.refresh(tr_v1)

    assert tpl.current_version == 3
    assert tr_v1.is_stale is True

    versions = mgr.get_versions(tpl.id)
    assert [v.version_number for v in versions] == [1, 2, 3]
    assert versions[0].content == "Your OTP is {otp}."
    assert versions[1].content == "Your OTP is {otp}. Valid for 5 minutes."
    assert versions[2].content == "Your OTP is {otp}. Valid for 10 minutes."
    assert [t.template_key for t in mgr.list_templates(stale_only=True)] == ["otp_alert"]


def test_validation_stored_edit_reruns_validation_and_approval_blocking(db_session) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        "cart_stock",
        "Cart Reminder",
        "Hi {user_name}, complete before stock runs out.",
        category="ecommerce",
        channel="push",
    )

    # Save translation missing `{user_name}` and missing glossary term `stock`
    tr = mgr.add_translation(
        tpl.id,
        "பங்கு முடிவதற்குள் உங்கள் வாங்குதலை முடிக்கவும்.",
        channel="push",
    )
    assert tr.channel == "push"
    assert tr.status == "pending_review"
    assert tr.validation_passed is False
    assert any(e["code"] == "placeholder_integrity" for e in tr.validation_errors)
    assert any(w["code"] == "missing_glossary_term" for w in tr.validation_warnings)

    # Approval blocked while errors remain
    with pytest.raises(ApprovalBlockedError):
        mgr.approve_translation(tr.id, actor="reviewer")

    # Edit fixes `{user_name}` -> reruns validation, clears errors, warning still stored
    edited = mgr.edit_translation(
        tr.id,
        "வணக்கம் {user_name}, பங்கு முடிவதற்குள் வாங்கவும்.",
        actor="editor_1",
        notes="Restored placeholder",
    )
    assert edited.status == "pending_review"
    assert edited.validation_passed is True
    assert edited.validation_errors == []
    assert any(w["code"] == "missing_glossary_term" for w in edited.validation_warnings)

    # Now approval succeeds (warnings do not block approval)
    approved = mgr.approve_translation(tr.id, actor="reviewer_1", notes="Acceptable for push")
    assert approved.status == "approved"

    # Audit log recorded edit + approve
    reviews = list(
        db_session.scalars(
            select(TranslationReview)
            .where(TranslationReview.translation_id == tr.id)
            .order_by(TranslationReview.id.asc())
        ).all()
    )
    assert [r.action for r in reviews] == ["edit", "approve"]


def test_runtime_fetch_only_returns_approved_non_stale_translation(db_session) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        "refund_notice",
        "Refund Notice",
        "A refund of ₹{amount} was credited.",
        category="fintech",
        channel="sms",
    )

    # Pending review -> NOT available for runtime
    tr = mgr.add_translation(tpl.id, "₹{amount} ரீஃபண்ட் உங்கள் கணக்கில் வரவு வைக்கப்பட்டது.")
    assert mgr.get_runtime_translation("refund_notice", channel="sms") is None

    # Reject -> NOT available for runtime
    mgr.reject_translation(tr.id, actor="qa", notes="Needs formal tone")
    assert mgr.get_runtime_translation("refund_notice", channel="sms") is None

    # Approve -> NOW available for runtime
    tr2 = mgr.add_translation(tpl.id, "₹{amount} ரீஃபண்ட் உங்கள் கணக்கில் வரவு வைக்கப்பட்டுள்ளது.")
    mgr.approve_translation(tr2.id, actor="qa")
    runtime = mgr.get_runtime_translation("refund_notice", channel="sms")
    assert runtime is not None
    assert runtime.id == tr2.id

    # Wrong channel -> None
    assert mgr.get_runtime_translation("refund_notice", channel="email") is None

    # English update marks v1 stale -> runtime immediately returns None, and stale approval blocked
    mgr.update_template("refund_notice", content="A refund of ₹{amount} was credited today.")
    assert mgr.get_runtime_translation("refund_notice", channel="sms") is None
    db_session.refresh(tr2)
    assert tr2.is_stale is True
    with pytest.raises(ApprovalBlockedError):
        mgr.approve_translation(tr2.id, actor="qa")


def test_1b_end_to_end_template_lifecycle_in_sqlite(
    db_session, provider_1b: IndicTrans2Provider
) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        template_key="welcome_order",
        name="TamilPay Welcome Order",
        content="Welcome to TamilPay, {user_name}! Order #{order_id} worth ₹{amount} shipped.",
        category="ecommerce",
        channel="sms",
        brand_names=["TamilPay"],
    )

    tr = mgr.translate_and_save(tpl.id, provider_1b, channel="sms")
    assert tr.status == "pending_review"
    assert tr.channel == "sms"
    assert "TamilPay" in tr.translated_content
    assert "{user_name}" in tr.translated_content
    assert "{order_id}" in tr.translated_content
    assert "₹{amount}" in tr.translated_content
    assert tr.validation_passed is True
    assert tr.validation_errors == []

    # Before approval, runtime fetch returns None
    assert mgr.get_runtime_translation("welcome_order") is None

    # After approval, runtime fetch returns the validated Tamil template
    mgr.approve_translation(tr.id, actor="lead_dev")
    runtime = mgr.get_runtime_translation("welcome_order")
    assert runtime is not None
    assert runtime.id == tr.id


def test_brand_change_revalidates_and_returns_to_pending_review(db_session) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        "brand_notice",
        "Brand Notice",
        "Welcome to TamilPay, {user_name}!",
        category="authentication",
        channel="push",
        brand_names=[],
    )
    tr = mgr.add_translation(tpl.id, "தமிழ் பே-க்கு வரவேற்கிறோம், {user_name}!")
    assert tr.validation_passed is True
    mgr.approve_translation(tr.id, actor="qa")
    assert tr.status == "approved"

    # Adding TamilPay to brand_names reruns validation and forces pending_review
    mgr.update_template(tpl.id, brand_names=["TamilPay"])
    db_session.refresh(tr)
    assert tr.status == "pending_review"
    assert tr.validation_passed is False
    assert any(e["code"] == "brand_name_altered" for e in tr.validation_errors)
    assert mgr.get_runtime_translation("brand_notice") is None


def test_only_one_active_approved_translation_per_template_version_channel(db_session) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        "otp_single_active",
        "OTP",
        "Your OTP is {otp}.",
        category="authentication",
        channel="sms",
    )
    tr1 = mgr.add_translation(tpl.id, "உங்கள் OTP {otp}.")
    tr2 = mgr.add_translation(tpl.id, "உங்கள் சரிபார்ப்பு OTP {otp} ஆகும்.")

    mgr.approve_translation(tr1.id, actor="qa_1")
    assert tr1.status == "approved"

    # Approving a second translation for the same template/version/channel supersedes the first
    mgr.approve_translation(tr2.id, actor="qa_2")
    db_session.refresh(tr1)
    db_session.refresh(tr2)

    assert tr2.status == "approved"
    assert tr1.status == "superseded"
    active = list(
        db_session.scalars(
            select(Translation).where(
                Translation.template_id == tpl.id,
                Translation.source_version == 1,
                Translation.channel == "sms",
                Translation.status == "approved",
            )
        ).all()
    )
    assert len(active) == 1
    assert active[0].id == tr2.id
    runtime = mgr.get_runtime_translation("otp_single_active", channel="sms")
    assert runtime is not None and runtime.id == tr2.id


def test_sms_length_validated_on_rendered_sample_vars(db_session) -> None:
    mgr = TemplateManager(db_session)
    tpl = mgr.create_template(
        "sms_rendered_len",
        "Short Template Long Value",
        "Hi {user_name}, OTP {otp}.",
        category="authentication",
        channel="sms",
        sample_vars={
            "user_name": "Karthikeyan Balasubramanian Thirumalai Subramanian",
            "otp": "482910",
        },
    )
    tr = mgr.add_translation(tpl.id, "வணக்கம் {user_name}, OTP {otp}.")
    assert tr.validation_passed is True
    assert any(w["code"] == "sms_length_exceeded" for w in tr.validation_warnings)

