"""Module 4 Verification Gate tests — Validation Engine, Small Glossary, Brand & Code Masking."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.intelligence import (  # noqa: E402
    DEFAULT_BRAND_NAMES,
    check_glossary,
    extract_static_codes,
    translate_with_brand_protection,
)
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402
from app.validation import (  # noqa: E402
    TranslationValidator,
    calculate_unicode_sms_parts,
)


@pytest.fixture
def validator() -> TranslationValidator:
    return TranslationValidator()


@pytest.fixture(scope="module")
def provider_1b() -> IndicTrans2Provider:
    p = IndicTrans2Provider()
    p.load()
    return p


def test_empty_and_missing_tamil_return_errors_and_pending_review(
    validator: TranslationValidator,
) -> None:
    empty_rep = validator.validate("Hello {user_name}", "   ")
    assert empty_rep.passed is False
    assert empty_rep.status == "pending_review"
    assert [e.code for e in empty_rep.errors] == ["empty_output"]
    assert empty_rep.warnings == []

    no_ta_rep = validator.validate("Hello Arun", "Hello Arun")
    assert no_ta_rep.passed is False
    assert no_ta_rep.status == "pending_review"
    assert any(e.code == "missing_tamil_unicode" for e in no_ta_rep.errors)


def test_unicode_sms_length_only_checked_for_sms_channel(
    validator: TranslationValidator,
) -> None:
    assert calculate_unicode_sms_parts("") == 0
    assert calculate_unicode_sms_parts("அ" * 70) == 1
    assert calculate_unicode_sms_parts("அ" * 71) == 2
    assert calculate_unicode_sms_parts("அ" * 134) == 2
    assert calculate_unicode_sms_parts("அ" * 135) == 3

    short_ta = "வணக்கம், உங்கள் ஆர்டர் அனுப்பப்பட்டது."
    short_rep = validator.validate("Hello, your order shipped.", short_ta, channel="sms")
    assert short_rep.passed is True
    assert short_rep.warnings == []
    assert short_rep.metrics["sms_parts"] == 1

    long_ta = "வணக்கம் அருண், " + ("தகவல் " * 15)
    assert len(long_ta) > 70

    # SMS channel -> triggers warning
    sms_rep = validator.validate("Hi Arun, info.", long_ta, channel="sms")
    assert sms_rep.passed is True
    assert any(w.code == "sms_length_exceeded" for w in sms_rep.warnings)
    assert sms_rep.metrics["sms_parts"] == calculate_unicode_sms_parts(long_ta)

    # Push and Email channels -> NO SMS warning
    push_rep = validator.validate("Hi Arun, info.", long_ta, channel="push")
    assert push_rep.warnings == []
    assert push_rep.metrics["sms_parts"] is None

    email_rep = validator.validate("Hi Arun, info.", long_ta, channel="email")
    assert email_rep.warnings == []
    assert email_rep.metrics["sms_parts"] is None


def test_unicode_sms_length_uses_rendered_sample_values(
    validator: TranslationValidator,
) -> None:
    src = "Hi {user_name}, your OTP is {otp}."
    ta = "வணக்கம் {user_name}, உங்கள் OTP {otp}."
    assert len(ta) <= 70  # raw template is short (35 chars)

    # Short sample value -> stays <= 70 chars -> no warning
    rep_short = validator.validate(
        src, ta, channel="sms", sample_vars={"user_name": "Arun", "otp": "482910"}
    )
    assert rep_short.warnings == []
    assert rep_short.metrics["rendered_with_sample_vars"] is True
    assert rep_short.metrics["sms_parts"] == 1

    # Long sample value -> crosses 70 chars when rendered -> triggers SMS warning
    rep_long = validator.validate(
        src,
        ta,
        channel="sms",
        sample_vars={
            "user_name": "Karthikeyan Balasubramanian Thirumalai Subramanian",
            "otp": "482910",
        },
    )
    assert any(w.code == "sms_length_exceeded" for w in rep_long.warnings)
    assert rep_long.metrics["char_count"] > 70
    assert rep_long.metrics["sms_parts"] == 2


def test_urls_emails_numbers_currency_dates_and_line_breaks(
    validator: TranslationValidator,
) -> None:
    src = (
        "Pay ₹2,500.00 by Dec 28.\n"
        "Visit https://pay.tamilpay.in/inv?id=42 or email help@tamilpay.in."
    )
    good_ta = (
        "டிசம்பர் 28க்குள் ₹2,500.00 செலுத்தவும்.\n"
        "https://pay.tamilpay.in/inv?id=42 ஐப் பார்க்கவும் அல்லது help@tamilpay.in க்கு மின்னஞ்சல் செய்யவும்."
    )
    good_rep = validator.validate(src, good_ta, channel="email")
    assert good_rep.passed is True
    assert good_rep.errors == []
    assert good_rep.warnings == []
    assert good_rep.status == "pending_review"

    bad_ta = "ஜனவரி 10க்குள் 2,000 செலுத்தவும். https://broken.in அல்லது wrong@mail.com"
    bad_rep = validator.validate(src, bad_ta, channel="email")
    assert bad_rep.passed is False
    error_codes = {e.code for e in bad_rep.errors}
    warning_codes = {w.code for w in bad_rep.warnings}
    assert "missing_url" in error_codes
    assert "missing_email" in error_codes
    assert "missing_or_corrupted_date" in error_codes
    assert "missing_or_altered_number" in error_codes
    assert "missing_currency" in error_codes
    assert "line_break_mismatch" in warning_codes


def test_time_expressions_allow_on_the_hour_tamil_and_catch_dropped_minutes(
    validator: TranslationValidator,
) -> None:
    rep_on_hour = validator.validate(
        "Submit before 8:00 PM today.",
        "இன்று இரவு 8 மணிக்கு முன் சமர்ப்பிக்கவும்.",
        channel="push",
    )
    assert rep_on_hour.passed is True
    assert rep_on_hour.errors == []

    rep_half_hour_ok = validator.validate(
        "Appointment at 10:30 AM.",
        "காலை 10:30 மணிக்கு சந்திப்பு.",
        channel="push",
    )
    assert rep_half_hour_ok.passed is True

    rep_half_hour_bad = validator.validate(
        "Appointment at 10:30 AM.",
        "காலை 10 மணிக்கு சந்திப்பு.",
        channel="push",
    )
    assert rep_half_hour_bad.passed is False
    assert any(e.code == "missing_or_corrupted_time" for e in rep_half_hour_bad.errors)


def test_currency_symbol_converted_to_tamil_word_is_warning(
    validator: TranslationValidator,
) -> None:
    src = "A refund of ₹1,200 has been credited."
    ta = "1,200 ரூபாய் உங்கள் கணக்கில் வரவு வைக்கப்பட்டுள்ளது (ரீஃபண்ட்)."
    rep = validator.validate(src, ta, channel="push")
    assert rep.passed is True
    assert rep.errors == []
    assert [w.code for w in rep.warnings] == ["currency_symbol_converted"]


def test_glossary_flags_missing_terms_and_allows_tamil_suffixes(
    validator: TranslationValidator,
) -> None:
    bad_stock = validator.validate(
        "Complete your purchase before stock runs out.",
        "பங்கு முடிவதற்குள் வாங்கவும்.",
        channel="push",
    )
    assert bad_stock.passed is True
    assert bad_stock.status == "pending_review"
    assert [w.code for w in bad_stock.warnings] == ["missing_glossary_term"]
    assert bad_stock.warnings[0].details["source_term"] == "stock"

    assert (
        check_glossary(
            "Complete before stock runs out.",
            "கையிருப்பைச் சரிபார்த்து கையிருப்பில் இருக்கும்போதே வாங்கவும்.",
        )
        == []
    )
    assert (
        check_glossary(
            "Submit your assignment before deadline.",
            "உங்கள் ஒப்படைப்பை அல்லது அசைன்மென்ட்டை சரியான நேரத்தில் சமர்ப்பிக்கவும்.",
        )
        == []
    )
    assert (
        check_glossary(
            "A refund of ₹1,200 was credited.",
            "₹1,200 ரீஃபண்டை வங்கிக் கணக்கில் வரவு வைத்தோம்.",
        )
        == []
    )


def test_static_code_extraction_ignores_words_and_plain_numbers() -> None:
    sample = (
        "Hello Arun from Chennai on Windows Pro. OTP 482910 expires in 10 minutes. "
        "Order #ORD-5520, Transaction TXN99812, Ref REF_2026. "
        "See https://pay.example.com/TXN111 or help@tamilpay.in and {order_id}."
    )
    codes = extract_static_codes(sample)
    assert codes == ["ORD-5520", "TXN99812", "REF_2026"]


def test_static_code_altered_reports_error(validator: TranslationValidator) -> None:
    src = "Your payment of ₹2,500.00 to Chennai Metro was successful. Transaction ID: TXN99812."
    altered_ta = "சென்னை மெட்ரோவுக்கு நீங்கள் செலுத்திய ₹2,500.00 பணம் வெற்றிகரமாக செலுத்தப்பட்டது. பரிவர்த்தனை ஐடி: டிஎக்ஸ்என்99812."
    rep = validator.validate(src, altered_ta, channel="push")
    assert rep.passed is False
    assert any(e.code == "static_code_altered" for e in rep.errors)


def test_brand_name_altered_is_flagged_when_unmasked(
    validator: TranslationValidator,
) -> None:
    src = "Welcome to TamilPay, {user_name}!"
    unmasked_ta = "தமிழ் பே-க்கு வரவேற்கிறோம், {user_name}!"
    rep = validator.validate(src, unmasked_ta, brand_names=DEFAULT_BRAND_NAMES, channel="push")
    assert rep.passed is False
    assert any(e.code == "brand_name_altered" for e in rep.errors)


def test_1b_brand_and_static_code_masking_keeps_both_unchanged(
    provider_1b: IndicTrans2Provider, validator: TranslationValidator
) -> None:
    src_brand = "Welcome to TamilPay, {user_name}! Your account is now verified and ready to use."
    protected_brand = translate_with_brand_protection(
        src_brand, provider_1b, brand_names=DEFAULT_BRAND_NAMES
    )
    assert "TamilPay" in protected_brand.translated_text
    assert "{user_name}" in protected_brand.translated_text
    assert "தமிழ் பே" not in protected_brand.translated_text
    rep_brand = validator.validate(
        src_brand, protected_brand.translated_text, brand_names=DEFAULT_BRAND_NAMES, channel="push"
    )
    assert rep_brand.passed is True
    assert rep_brand.errors == []
    assert rep_brand.status == "pending_review"

    src_code = "Your payment of ₹2,500.00 to {merchant} was successful. Transaction ID: TXN99812."
    protected_code = translate_with_brand_protection(
        src_code, provider_1b, brand_names=DEFAULT_BRAND_NAMES
    )
    assert "TXN99812" in protected_code.translated_text
    assert "{merchant}" in protected_code.translated_text
    assert "டிஎக்ஸ்என்" not in protected_code.translated_text
    rep_code = validator.validate(
        src_code, protected_code.translated_text, brand_names=DEFAULT_BRAND_NAMES, channel="push"
    )
    assert rep_code.passed is True
    assert rep_code.errors == []
