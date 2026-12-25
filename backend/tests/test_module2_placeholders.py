"""Module 2 Verification Gate tests — Parser, Masking, Restoration, Suffixes, and 1B E2E."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.placeholders import (  # noqa: E402
    PlaceholderEngine,
    PlaceholderValidationError,
    TemplateSyntaxError,
)
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402


@pytest.fixture
def engine() -> PlaceholderEngine:
    return PlaceholderEngine()


@pytest.fixture(scope="module")
def provider_1b() -> IndicTrans2Provider:
    p = IndicTrans2Provider()  # default is 1B
    p.load()
    return p


# ---------------------------------------------------------------------------
# Unit tests: parsing, masking, non-collision, restoration, validation, suffixes
# ---------------------------------------------------------------------------


def test_parse_valid_and_repeated_placeholders(engine: PlaceholderEngine) -> None:
    specs = engine.parse("OTP {otp} for {user_name}. Repeat OTP: {otp}.")
    assert [s.name for s in specs] == ["otp", "user_name", "otp"]


@pytest.mark.parametrize(
    "bad_template",
    [
        "Hello {user_name",
        "Hello user_name}",
        "Hello {}",
        "Hello {user name}",
        "Hello {123var}",
        "Hello {{user_name}}",
    ],
)
def test_parse_rejects_malformed_placeholders(
    engine: PlaceholderEngine, bad_template: str
) -> None:
    with pytest.raises(TemplateSyntaxError):
        engine.parse(bad_template)


def test_mask_avoids_collision_with_existing_id_tags_and_entities(
    engine: PlaceholderEngine,
) -> None:
    text = (
        "Existing <ID1> <ID905>, URL https://pay.example.com/inv?id=42, "
        "email help@tamilpay.in, amount ₹1,499.00 for {user_name} order #{order_id}."
    )
    masked = engine.mask(text)
    assert masked.start_id > 905
    assert f"<ID{masked.start_id}>" in masked.masked_text
    assert f"<ID{masked.start_id + 1}>" in masked.masked_text
    assert "{user_name}" not in masked.masked_text
    assert "{order_id}" not in masked.masked_text


def test_restore_handles_spacing_brackets_and_tamil_transliterated_id(
    engine: PlaceholderEngine,
) -> None:
    masked = engine.mask("Code {otp} for {user_name} and {order_id}.")
    s = masked.start_id
    simulated = f"குறியீடு < ஐடி {s} > பயனர் [ID{s + 1}] ஆர்டர் <ID{s + 2}>."
    res = engine.restore_and_validate(masked, simulated, strict=True)
    assert res.valid is True
    assert res.restored_text == "குறியீடு {otp} பயனர் {user_name} ஆர்டர் {order_id}."


def test_allows_reordering_in_tamil_sov_order(engine: PlaceholderEngine) -> None:
    masked = engine.mask("Login from {device} in {location} for {user_name}.")
    s = masked.start_id
    reordered_ta = f"<ID{s + 2}> கணக்கில் <ID{s + 1}> இல் உள்ள <ID{s}> இலிருந்து உள்நுழைவு."
    res = engine.restore_and_validate(masked, reordered_ta, strict=True)
    assert res.valid is True
    assert res.reordered is True
    assert res.restored_text == "{user_name} கணக்கில் {location} இல் உள்ள {device} இலிருந்து உள்நுழைவு."


def test_rejects_missing_placeholder(engine: PlaceholderEngine) -> None:
    masked = engine.mask("Hello {user_name}, your payment of ₹{amount} succeeded.")
    s = masked.start_id
    broken = f"வணக்கம் <ID{s}>, உங்கள் கட்டணம் வெற்றிகரமாக முடிந்தது."
    with pytest.raises(PlaceholderValidationError) as exc:
        engine.restore_and_validate(masked, broken, strict=True)
    assert exc.value.result.missing == ["amount"]


def test_rejects_duplicated_placeholder(engine: PlaceholderEngine) -> None:
    masked = engine.mask("Your OTP is {otp}.")
    s = masked.start_id
    broken = f"உங்கள் ஓடிபி <ID{s}> மற்றும் <ID{s}>."
    res = engine.restore_and_validate(masked, broken, strict=False)
    assert res.valid is False
    assert res.duplicated == ["otp"]


def test_rejects_changed_or_unrestored_placeholder(engine: PlaceholderEngine) -> None:
    masked = engine.mask("Hello {user_name}, order #{order_id}.")
    s = masked.start_id

    # Case 1: Placeholder translated into Tamil script
    changed_ta = f"வணக்கம் {{பயனர்}}, ஆர்டர் #<ID{s + 1}>."
    res_ta = engine.restore_and_validate(masked, changed_ta, strict=False)
    assert res_ta.valid is False
    assert res_ta.missing == ["user_name"]
    assert "{பயனர்}" in res_ta.unexpected

    # Case 2: Placeholder renamed to a different ASCII identifier
    changed_ascii = f"வணக்கம் {{username}}, ஆர்டர் #<ID{s + 1}>."
    res_ascii = engine.restore_and_validate(masked, changed_ascii, strict=False)
    assert res_ascii.valid is False
    assert res_ascii.missing == ["user_name"]
    assert "username" in res_ascii.unexpected

    # Case 3: Leftover unmapped `<ID...>` tag
    unrestored = f"வணக்கம் <ID{s}>, ஆர்டர் #<ID{s + 99}>."
    res_unrestored = engine.restore_and_validate(masked, unrestored, strict=False)
    assert res_unrestored.valid is False
    assert f"<ID{s + 99}>" in res_unrestored.unrestored_tags


@pytest.mark.parametrize(
    "suffix_pattern",
    [
        "வணக்கம் {var}க்கு தகவல்",
        "வணக்கம் {var}-க்கு தகவல்",
        "வணக்கம் {var} க்கு தகவல்",
        "ஆர்டர் #{var}-ஐ சரிபார்க்கவும்",
        "ஆர்டர் #{var}ஐ சரிபார்க்கவும்",
        "நகரம் {var}-இல் உள்நுழைவு",
        "கணக்கு {var}-இலிருந்து ₹{amt} அனுப்பப்பட்டது",
    ],
)
def test_tamil_suffixes_adjacent_to_variables_restore_and_validate(
    engine: PlaceholderEngine, suffix_pattern: str
) -> None:
    src = "Hello {var} and {amt}." if "{amt}" in suffix_pattern else "Hello {var}."
    masked = engine.mask(src)
    s = masked.start_id
    raw_ta = suffix_pattern.replace("{var}", f"<ID{s}>").replace("{amt}", f"<ID{s + 1}>")
    res = engine.restore_and_validate(masked, raw_ta, strict=True)
    assert res.valid is True
    assert res.restored_text == suffix_pattern


# ---------------------------------------------------------------------------
# Integration tests on IndicTrans2-1B (GPU)
# ---------------------------------------------------------------------------


def test_1b_preserves_and_reorders_placeholders(
    engine: PlaceholderEngine, provider_1b: IndicTrans2Provider
) -> None:
    src = "New login detected on your account from {device} in {location}."
    res = engine.translate_template(src, provider_1b, strategy="opaque", strict=True)
    assert res.valid is True
    assert res.reordered is True
    assert "{device}" in res.restored_text
    assert "{location}" in res.restored_text


def test_1b_mixed_template_with_urls_emails_numbers_and_vars_no_collision(
    engine: PlaceholderEngine, provider_1b: IndicTrans2Provider
) -> None:
    src = (
        "Your OTP {otp} expires in 10 minutes. "
        "Visit http://auth.tamilpay.in or contact help@tamilpay.in for order #{order_id}."
    )
    res = engine.translate_template(src, provider_1b, strategy="opaque", strict=True)
    assert res.valid is True
    assert "{otp}" in res.restored_text
    assert "{order_id}" in res.restored_text
    assert "http://auth.tamilpay.in" in res.restored_text
    assert "help@tamilpay.in" in res.restored_text
    assert "10" in res.restored_text


def test_1b_mixed_template_with_currency_url_email_and_vars(
    engine: PlaceholderEngine, provider_1b: IndicTrans2Provider
) -> None:
    src = (
        "Hi {user_name}, pay ₹1,499 to {merchant} at https://pay.example.com/inv?id=42 "
        "or email support@tamilpay.in. Order #{order_id}."
    )
    res = engine.translate_template(src, provider_1b, strategy="opaque", strict=True)
    assert res.valid is True
    assert "{user_name}" in res.restored_text
    assert "{merchant}" in res.restored_text
    assert "{order_id}" in res.restored_text
    assert "https://pay.example.com/inv?id=42" in res.restored_text
    assert "support@tamilpay.in" in res.restored_text
    assert "1,499" in res.restored_text


def test_1b_tamil_suffixes_with_payment_direction_and_possessive(
    engine: PlaceholderEngine, provider_1b: IndicTrans2Provider
) -> None:
    src = "Check {user_name}'s balance and pay ₹{amount} from {source} to {merchant}."
    res = engine.translate_template(src, provider_1b, strategy="opaque", strict=True)
    assert res.valid is True
    assert "{user_name}" in res.restored_text
    assert "{amount}" in res.restored_text
    assert "{source}" in res.restored_text
    assert "{merchant}" in res.restored_text
    # Ensure payment direction attaches Tamil suffix/postposition cleanly after restoration
    assert "இலிருந்து" in res.restored_text
    assert "க்கு" in res.restored_text


def test_1b_hinted_vs_opaque_on_welcome_and_payment(
    engine: PlaceholderEngine, provider_1b: IndicTrans2Provider
) -> None:
    pay_src = "Your payment of ₹{amount} to {merchant} was successful. Transaction ID: {transaction_id}."
    pay_opaque = engine.translate_template(pay_src, provider_1b, strategy="opaque", strict=True)
    pay_hinted = engine.translate_template(pay_src, provider_1b, strategy="hinted", strict=True)
    assert pay_opaque.valid and pay_hinted.valid
    assert "{merchant} க்கு" in pay_opaque.restored_text
    assert "{merchant} க்கு" in pay_hinted.restored_text

    welcome_src = "Welcome to {app_name}, {user_name}! Your account is now verified and ready to use."
    welcome_opaque = engine.translate_template(welcome_src, provider_1b, strategy="opaque", strict=True)
    welcome_hinted = engine.translate_template(welcome_src, provider_1b, strategy="hinted", strict=True)
    assert welcome_opaque.valid and welcome_hinted.valid
    # Hinted version places the destination marker ("பயன்பாட்டிற்கு") on app_name rather than user_name.
    assert "பயன்பாட்டிற்கு" in welcome_hinted.restored_text


def test_currency_placeholder_has_no_space_when_source_has_none(
    engine: PlaceholderEngine, provider_1b: IndicTrans2Provider
) -> None:
    # Unit check: source without space removes accidental space after ₹
    masked_no_space = engine.mask("Pay ₹{amount} now.")
    s = masked_no_space.start_id
    res_no_space = engine.restore_and_validate(
        masked_no_space, f"இப்போது ₹ <ID{s}> செலுத்தவும்.", strict=True
    )
    assert "₹{amount}" in res_no_space.restored_text

    # Unit check: source WITH explicit space preserves the space
    masked_with_space = engine.mask("Pay ₹ {amount} now.")
    s2 = masked_with_space.start_id
    res_with_space = engine.restore_and_validate(
        masked_with_space, f"இப்போது ₹ <ID{s2}> செலுத்தவும்.", strict=True
    )
    assert "₹ {amount}" in res_with_space.restored_text

    # Live 1B check on real template
    src = "Hello {user_name}, your order #{order_id} worth ₹{amount} has been shipped."
    res_1b = engine.translate_template(src, provider_1b, strategy="opaque", strict=True)
    assert "₹{amount}" in res_1b.restored_text
    assert "₹ {amount}" not in res_1b.restored_text

