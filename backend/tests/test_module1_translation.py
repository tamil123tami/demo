"""Module 1 Verification Gate tests for IndicTrans2 English -> Tamil translation."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.base import TranslationResult  # noqa: E402
from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402

TAMIL_UNICODE_RE = re.compile(r"[\u0B80-\u0BFF]")


@pytest.fixture(scope="module")
def provider(provider_1b: IndicTrans2Provider) -> IndicTrans2Provider:
    return provider_1b


def test_model_loads_and_reports_device(provider: IndicTrans2Provider) -> None:
    assert provider.load_time_ms is not None
    assert provider.load_time_ms > 0
    assert provider.device in {"cuda", "cpu"}


def test_single_translation_produces_tamil(provider: IndicTrans2Provider) -> None:
    result = provider.translate("Your order has been shipped.")
    assert isinstance(result, TranslationResult)
    assert result.source_text == "Your order has been shipped."
    assert result.source_lang == "eng_Latn"
    assert result.target_lang == "tam_Taml"
    assert result.latency_ms > 0
    assert result.translated_text.strip() != ""
    assert TAMIL_UNICODE_RE.search(result.translated_text), (
        f"Expected Tamil Unicode characters in output: {result.translated_text!r}"
    )


def test_batch_translation_preserves_order_and_length(provider: IndicTrans2Provider) -> None:
    inputs = [
        "Your verification code is 482910.",
        "Your payment of ₹1,500 was successful.",
        "Scheduled maintenance will take place on Sunday.",
    ]
    results = provider.translate_batch(inputs)
    assert len(results) == len(inputs)
    for src, res in zip(inputs, results):
        assert res.source_text == src
        assert res.translated_text.strip() != ""
        assert TAMIL_UNICODE_RE.search(res.translated_text)


def test_empty_batch_returns_empty_list(provider: IndicTrans2Provider) -> None:
    assert provider.translate_batch([]) == []


def test_lakh_currency_and_multiple_colons_through_provider(
    provider: IndicTrans2Provider,
) -> None:
    src = "Summary: Amount: ₹1,00,000.50. Status: Credited."
    res = provider.translate(src)
    assert "1,00,000.50" in res.translated_text
    assert "ஃ" not in res.translated_text
    assert ":" in res.translated_text


def test_fin05_comma_number_with_static_code_and_placeholder_stays_intact(
    provider: IndicTrans2Provider,
) -> None:
    from app.intelligence import translate_with_brand_protection
    from app.placeholders import ALL_PLACEHOLDER_SYNTAXES, PlaceholderEngine
    from app.validation import TranslationValidator

    src = "Transaction TXN99812 of ₹2,500.00 debited from account {acct_last4}."
    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    prot = translate_with_brand_protection(src, provider, engine=engine)
    assert "TXN99812" in prot.translated_text
    assert "₹2,500.00" in prot.translated_text
    assert "{acct_last4}" in prot.translated_text

    rep = TranslationValidator(placeholder_engine=engine).validate(src, prot.translated_text)
    assert rep.passed is True

