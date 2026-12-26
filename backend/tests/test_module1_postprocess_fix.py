"""Unit tests for the source-aware colon/aytham and currency-number fixes."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.postprocess_fix import (  # noqa: E402
    fix_colon_aytham,
    fix_split_source_numbers,
    normalize_tamil_postprocess,
)


def test_restores_trailing_aytham_colon_when_source_has_colon() -> None:
    assert (
        fix_colon_aytham(
            "Transaction ID: TXN99812.",
            "பரிவர்த்தனை ஐடிஃ TXN99812.",
        )
        == "பரிவர்த்தனை ஐடி: TXN99812."
    )
    assert (
        fix_colon_aytham(
            "Reminder: Your bill is due.",
            "நினைவூட்டுங்கள்ஃ உங்கள் கட்டணம் நிலுவையில் உள்ளது.",
        )
        == "நினைவூட்டுங்கள்: உங்கள் கட்டணம் நிலுவையில் உள்ளது."
    )


def test_does_not_convert_aytham_when_source_has_no_colon() -> None:
    src = "Steel price updated for your order."
    tamil = "உங்கள் ஆர்டருக்கான எஃகு விலை புதுப்பிக்கப்பட்டது."
    assert fix_colon_aytham(src, tamil) == tamil

    # Even if an unusual word-final `ஃ` appeared without a source colon, leave it untouched.
    assert fix_colon_aytham("Hello world", "அஃ") == "அஃ"


def test_does_not_count_time_colon_as_punctuation_colon() -> None:
    src = "Your appointment is at 10:30 AM."
    tamil = "உங்கள் சந்திப்பு காலை 10:30 மணிக்கு அஃது."
    assert fix_colon_aytham(src, tamil) == tamil


def test_handles_sentence_with_several_colons() -> None:
    src = "Alert: Order #1024: Payment status: Pending. Note: Verify before 10:30 AM."
    broken = "எச்சரிக்கைஃ ஆர்டர் #1024ஃ கட்டண நிலைஃ நிலுவையில். குறிப்புஃ காலை 10:30 மணிக்குள் சரிபார்க்கவும்."
    expected = "எச்சரிக்கை: ஆர்டர் #1024: கட்டண நிலை: நிலுவையில். குறிப்பு: காலை 10:30 மணிக்குள் சரிபார்க்கவும்."
    assert fix_colon_aytham(src, broken) == expected


def test_preserves_genuine_tamil_aytham_words_even_with_source_colons() -> None:
    src = "Alert: Steel order updated. Phone: verified."
    tamil = "எச்சரிக்கைஃ எஃகு ஆர்டர் புதுப்பிக்கப்பட்டது. ஃபோன்ஃ சரிபார்க்கப்பட்டது."
    expected = "எச்சரிக்கை: எஃகு ஆர்டர் புதுப்பிக்கப்பட்டது. ஃபோன்: சரிபார்க்கப்பட்டது."
    assert fix_colon_aytham(src, tamil) == expected


def test_fixes_indian_lakh_comma_decimal_number_and_split_2500() -> None:
    src_lakh = "Your transfer of ₹1,00,000.50 to Priya was successful."
    broken_lakh_spaced = "பிரியாவுக்கு நீங்கள் அனுப்பிய ₹1, 00, 000.50 வெற்றிகரமாக இருந்தது."
    assert (
        fix_split_source_numbers(src_lakh, broken_lakh_spaced)
        == "பிரியாவுக்கு நீங்கள் அனுப்பிய ₹1,00,000.50 வெற்றிகரமாக இருந்தது."
    )

    # IndicTrans2 also collapses Indian lakh grouping into `100, 000.50`.
    broken_lakh_regrouped = "பிரியாவுக்கு நீங்கள் அனுப்பிய ₹100, 000.50 வெற்றிகரமாக இருந்தது."
    assert (
        fix_split_source_numbers(src_lakh, broken_lakh_regrouped)
        == "பிரியாவுக்கு நீங்கள் அனுப்பிய ₹1,00,000.50 வெற்றிகரமாக இருந்தது."
    )

    src_2500 = "Your payment of ₹2,500.00 to Chennai Metro was successful."
    broken_2500 = "சென்னை மெட்ரோவிற்கு நீங்கள் செலுத்திய ₹2, 500.00 வெற்றிகரமாக இருந்தது."
    assert (
        fix_split_source_numbers(src_2500, broken_2500)
        == "சென்னை மெட்ரோவிற்கு நீங்கள் செலுத்திய ₹2,500.00 வெற்றிகரமாக இருந்தது."
    )


def test_does_not_merge_unrelated_comma_separated_numbers() -> None:
    src = "Select items 2, 500 available."
    out = "பொருட்கள் 2, 500 உள்ளன."
    assert fix_split_source_numbers(src, out) == out


def test_combined_normalize_handles_lakh_and_several_colons() -> None:
    src = "Summary: Amount: ₹1,00,000.50. Status: Credited."
    broken = "சுருக்கம்ஃ தொகைஃ ₹1, 00, 000.50. நிலைஃ வரவு வைக்கப்பட்டது."
    assert (
        normalize_tamil_postprocess(src, broken)
        == "சுருக்கம்: தொகை: ₹1,00,000.50. நிலை: வரவு வைக்கப்பட்டது."
    )


def test_protect_and_restore_comma_numbers_avoids_fin05_split() -> None:
    from app.translation.indictrans2 import _protect_comma_numbers, _restore_comma_numbers

    src = "Transaction <ID901> of ₹2,500.00 debited from account <ID902>. Salary ₹1,00,000.50."
    masked, maps = _protect_comma_numbers([src])
    assert "2,500.00" not in masked[0]
    assert "1,00,000.50" not in masked[0]
    assert "<ID901>" in masked[0] and "<ID902>" in masked[0]
    assert "<ID1500>" in masked[0] and "<ID1501>" in masked[0]

    simulated = "<ID902> கணக்கிலிருந்து ₹ <ID1500> இன் பரிவர்த்தனை <ID901>. சம்பளம் ₹ <ID1501>."
    restored = _restore_comma_numbers([src], [simulated], maps)[0]
    assert restored == "<ID902> கணக்கிலிருந்து ₹2,500.00 இன் பரிவர்த்தனை <ID901>. சம்பளம் ₹1,00,000.50."
