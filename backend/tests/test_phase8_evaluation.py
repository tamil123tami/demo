"""Phase 8 Verification tests — 200-template dataset, sacrebleu metrics, human review & error taxonomy."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.placeholders import ALL_PLACEHOLDER_SYNTAXES, PlaceholderEngine  # noqa: E402
from app.validation import TranslationValidator  # noqa: E402
from evaluation import (  # noqa: E402
    ERROR_TAXONOMY,
    REVIEW_DIMENSIONS,
    HumanReviewRecord,
    anonymize_reviewer_id,
    check_tamil_script,
    classify_prediction_errors,
    evaluate_predictions,
    export_review_csv,
    export_review_json,
    lexical_similarity_proxy,
    load_reviews_csv,
    load_reviews_json,
    promote_verified_references,
    score_corpus_sacrebleu,
    score_sentence_sacrebleu,
    summarize_errors,
    summarize_human_reviews,
)


def test_eval_200_dataset_integrity_coverage_and_unverified_provenance() -> None:
    ds_path = ROOT / "datasets" / "notifications_eval_200.json"
    items = json.loads(ds_path.read_text(encoding="utf-8"))
    assert len(items) == 200

    cat_counts = Counter(it["category"] for it in items)
    assert dict(cat_counts) == {
        "ecommerce": 25,
        "banking_payments": 25,
        "authentication_security": 25,
        "shipping_delivery": 25,
        "education": 25,
        "healthcare_admin": 25,
        "travel_booking": 25,
        "general": 25,
    }

    assert len({it["id"] for it in items}) == 200
    assert len({it["source_en"] for it in items}) == 200

    tones = Counter(it["tone"] for it in items)
    assert tones["formal"] > 0 and tones["friendly"] > 0 and tones["neutral"] > 0
    lengths = Counter(it["length_bucket"] for it in items)
    assert lengths["short"] > 0 and lengths["long"] >= 20

    all_tags = {tag for it in items for tag in it["difficulty_tags"]}
    assert {
        "repeated_placeholder",
        "multiple_placeholders",
        "currency",
        "date_time",
        "url",
        "email",
        "brand_name",
        "static_code",
        "ambiguous_term",
    } <= all_tags

    combined_src = "\n".join(it["source_en"] for it in items)
    assert "{{" in combined_src and "${" in combined_src and "%(" in combined_src

    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    validator = TranslationValidator(placeholder_engine=engine)
    for it in items:
        assert it["review_status"] == "unverified"
        assert it["reviewer_status"] == "none_assigned"
        assert it["reference_provenance"] == "ai_generated_unverified"
        assert it["context"].strip()
        parsed_names = [p.name for p in engine.parse(it["source_en"])]
        assert it["placeholders"] == parsed_names
        assert set(parsed_names) <= set(it["sample_vars"].keys())
        rep = validator.validate(
            it["source_en"],
            it["reference_ta"],
            brand_names=it["brand_names"],
            channel=it["channel"],
            sample_vars=it["sample_vars"],
        )
        assert rep.passed, f"Invalid reference on {it['id']}: {[e.code for e in rep.errors]}"


def test_sacrebleu_metrics_entity_breakdown_and_provenance_separation() -> None:
    perfect = score_sentence_sacrebleu("வணக்கம் {user_name}, ஆர்டர் உறுதி.", "வணக்கம் {user_name}, ஆர்டர் உறுதி.")
    assert perfect["chrf"] == 100.0
    assert perfect["chrfpp"] == 100.0
    assert lexical_similarity_proxy("வணக்கம் உலகம்", "வணக்கம் உலகம்") == pytest.approx(1.0)

    corpus = score_corpus_sacrebleu(
        ["வணக்கம் {user_name}", "உங்கள் ஆர்டர் அனுப்பப்பட்டது"],
        ["வணக்கம் {user_name}", "உங்கள் ஆர்டர் அனுப்பப்பட்டது"],
    )
    assert corpus["chrfpp"] == 100.0

    script_ok = check_tamil_script("Your PayFlow OTP is {otp}.", "உங்கள் PayFlow ஓடிபி {otp}.", brand_names=["PayFlow"])
    assert script_ok["has_tamil_unicode"] is True
    assert script_ok["untranslated_latin_words"] == []

    items = [
        {
            "id": "hr_1",
            "category": "ecommerce",
            "tone": "formal",
            "channel": "sms",
            "brand_names": ["PayFlow"],
            "source_en": "PayFlow order #{order_id} worth ₹500 shipped. Track https://payflow.in/o",
            "reference_ta": "₹500 மதிப்புள்ள PayFlow ஆர்டர் #{order_id} அனுப்பப்பட்டது. https://payflow.in/o",
            "sample_vars": {"order_id": "ORD-1"},
            "review_status": "human_reviewed",
            "reference_provenance": "human_reviewed",
        },
        {
            "id": "ai_1",
            "category": "banking_payments",
            "tone": "formal",
            "channel": "sms",
            "brand_names": ["PayFlow"],
            "source_en": "PayFlow debit ₹{amount} on TXN991. Visit https://payflow.in/b",
            "reference_ta": "PayFlow கணக்கில் TXN991 மூலம் ₹{amount} கழிக்கப்பட்டது. https://payflow.in/b",
            "sample_vars": {"amount": "100"},
            "review_status": "unverified",
            "reference_provenance": "ai_generated_unverified",
        },
    ]
    hyps = [
        "₹500 மதிப்புள்ள PayFlow ஆர்டர் #{order_id} அனுப்பப்பட்டது. https://payflow.in/o",  # clean
        "பேஃப்ளோ கணக்கில் கழிக்கப்பட்டது.",  # corrupted brand, static code, placeholder, currency, url
    ]

    report = evaluate_predictions(items, hyps)
    hr = report["human_reviewed_metrics"]
    unv = report["ai_generated_unverified_metrics"]
    assert hr["count"] == 1 and hr["verified"] is True
    assert hr["deterministic_validation_pass_rate"] == 100.0
    assert unv["count"] == 1 and unv["verified"] is False
    assert unv["placeholder_preservation_rate"] == 0.0
    assert unv["number_currency_preservation_rate"] == 0.0
    assert unv["url_email_preservation_rate"] == 0.0
    assert unv["brand_code_preservation_rate"] == 0.0
    assert unv["deterministic_validation_pass_rate"] == 0.0


def test_human_review_workflow_scoring_disagreement_and_promotion(tmp_path: Path) -> None:
    anon1 = anonymize_reviewer_id("priya.reviewer@example.com")
    anon2 = anonymize_reviewer_id("karthik@example.com")
    assert anon1.startswith("rev_") and "@" not in anon1 and "priya" not in anon1
    assert anon1 == anonymize_reviewer_id("PRIYA.REVIEWER@example.com")
    assert anon1 != anon2

    items = [
        {
            "id": "ecom_001",
            "category": "ecommerce",
            "tone": "formal",
            "context": "Order confirmation",
            "source_en": "Hello {user_name}, order #{order_id} confirmed.",
            "reference_ta": "ai draft",
            "review_status": "unverified",
            "reviewer_status": "none_assigned",
            "reference_provenance": "ai_generated_unverified",
        },
        {
            "id": "bank_001",
            "category": "banking_payments",
            "tone": "formal",
            "context": "Payment debit",
            "source_en": "Paid ₹{amount} to {merchant}.",
            "reference_ta": "ai draft 2",
            "review_status": "unverified",
            "reviewer_status": "none_assigned",
            "reference_provenance": "ai_generated_unverified",
        },
        {
            "id": "gen_001",
            "category": "general",
            "tone": "formal",
            "context": "Unreviewed item",
            "source_en": "Maintenance at {time}.",
            "reference_ta": "ai draft 3",
            "review_status": "unverified",
            "reviewer_status": "none_assigned",
            "reference_provenance": "ai_generated_unverified",
        },
    ]
    hyps = [
        "வணக்கம் {user_name}, ஆர்டர் #{order_id} உறுதி செய்யப்பட்டது.",
        "{merchant} க்கு ₹{amount} செலுத்தப்பட்டது.",
        "பராமரிப்பு {time} மணிக்கு.",
    ]

    csv_path = export_review_csv(items, hyps, tmp_path / "blank.csv", model_name="test-model")
    json_path = export_review_json(items, hyps, tmp_path / "blank.json", model_name="test-model")
    assert csv_path.exists() and json_path.exists()
    assert load_reviews_csv(csv_path) == []
    assert load_reviews_json(json_path) == []

    # Invalid score rejected & missing corrected_ta rejected
    with pytest.raises(ValueError):
        HumanReviewRecord(
            item_id="ecom_001",
            category="ecommerce",
            model_name="m",
            source_en="s",
            hypothesis_ta="t",
            reviewer_id=anon1,
            review_decision="approve",
            scores={d: (6 if d == "meaning_preservation" else 5) for d in REVIEW_DIMENSIONS},
        )
    with pytest.raises(ValueError):
        HumanReviewRecord(
            item_id="ecom_001",
            category="ecommerce",
            model_name="m",
            source_en="s",
            hypothesis_ta="t",
            reviewer_id=anon1,
            review_decision="correct",
            scores={d: 4 for d in REVIEW_DIMENSIONS},
            corrected_ta="",
        )

    # Multi-reviewer JSON roundtrip with disagreement on bank_001 and unanimous approve on ecom_001
    completed_json = tmp_path / "completed_reviews.json"
    completed_json.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "item_id": "ecom_001",
                        "category": "ecommerce",
                        "model_name": "m",
                        "source_en": items[0]["source_en"],
                        "hypothesis_ta": hyps[0],
                        "reviewer_id": "alice@tamil.org",
                        "review_decision": "approve",
                        "scores": {d: 5 for d in REVIEW_DIMENSIONS},
                    },
                    {
                        "item_id": "bank_001",
                        "category": "banking_payments",
                        "model_name": "m",
                        "source_en": items[1]["source_en"],
                        "hypothesis_ta": hyps[1],
                        "reviewer_id": "alice@tamil.org",
                        "review_decision": "correct",
                        "corrected_ta": "{merchant}-க்கு ₹{amount} செலுத்தப்பட்டது.",
                        "scores": {d: 3 for d in REVIEW_DIMENSIONS},
                        "terminology_notes": "Tighten suffix spacing",
                    },
                    {
                        "item_id": "bank_001",
                        "category": "banking_payments",
                        "model_name": "m",
                        "source_en": items[1]["source_en"],
                        "hypothesis_ta": hyps[1],
                        "reviewer_id": "bob@tamil.org",
                        "review_decision": "flag_ambiguity",
                        "ambiguity_flag": True,
                        "scores": {d: 2 for d in REVIEW_DIMENSIONS},
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    loaded = load_reviews_json(completed_json)
    assert len(loaded) == 3
    assert all(r.reviewer_id.startswith("rev_") for r in loaded)

    summary = summarize_human_reviews(loaded, dataset_items=items)
    assert summary["reviewed_examples"] == 3
    assert summary["unique_items_reviewed"] == 2
    assert summary["unverified_examples"] == 1
    assert summary["total_dataset_examples"] == 3
    assert summary["lowest_performing_categories"][0]["category"] == "banking_payments"
    assert summary["reviewer_disagreement"]["multi_reviewed_items"] == 1
    assert summary["reviewer_disagreement"]["decision_disagreement_rate"] == 1.0
    assert summary["reviewer_disagreement"]["mean_pairwise_abs_diff"] == 1.0

    promoted = promote_verified_references(items, loaded)
    assert promoted[0]["reference_provenance"] == "human_reviewed"
    assert promoted[1]["review_status"] == "disputed"
    assert promoted[2]["reference_provenance"] == "ai_generated_unverified"


def test_error_analysis_covers_all_10_taxonomy_classes() -> None:
    assert len(ERROR_TAXONOMY) == 10
    synthetic_rows = [
        {
            "id": "e1",
            "category": "shipping_delivery",
            "source_en": "Out for delivery!",
            "hypothesis_ta": "டெலிவரிக்கு வெளியே!",
            "errors": [],
            "warnings": [],
            "tone": "friendly",
            "difficulty_tags": [],
            "tamil_script_info": {"untranslated_latin_words": []},
        },
        {
            "id": "e2",
            "category": "education",
            "source_en": "Library book {book_title} is due on {due_date}.",
            "hypothesis_ta": "நூலகப் புத்தகம் {book_title} {due_date} இல் செலுத்தப்பட வேண்டும்.",
            "errors": [],
            "warnings": [],
            "tone": "formal",
            "difficulty_tags": ["ambiguous_term"],
            "tamil_script_info": {"untranslated_latin_words": []},
        },
        {
            "id": "e3",
            "category": "authentication_security",
            "source_en": "Welcome to PayFlow, {user_name}!",
            "hypothesis_ta": "PayFlow, {user_name} க்கு வரவேற்கிறோம்!",
            "errors": ["placeholder_integrity", "brand_name_altered"],
            "warnings": ["missing_glossary_term"],
            "tone": "formal",
            "difficulty_tags": [],
            "tamil_script_info": {"untranslated_latin_words": ["hello"]},
        },
        {
            "id": "e4",
            "category": "banking_payments",
            "source_en": "Pay ₹500 on {date}.",
            "hypothesis_ta": "நினைவூட்டுங்கள்: 500 ரூபாய் {date}.",
            "errors": ["missing_currency"],
            "warnings": ["currency_symbol_converted"],
            "tone": "formal",
            "difficulty_tags": [],
            "tamil_script_info": {"untranslated_latin_words": []},
        },
    ]

    all_anns = [ann for row in synthetic_rows for ann in classify_prediction_errors(row)]
    summary = summarize_errors(all_anns, total_items=len(synthetic_rows))
    assert set(summary["counts_by_error_type"].keys()) == set(ERROR_TAXONOMY.keys())


def test_phase8_artifacts_and_reports_exist() -> None:
    expected_paths = [
        ROOT / "EVALUATION_AUDIT.md",
        ROOT / "EVALUATION_METHODOLOGY.md",
        ROOT / "EVALUATION_RESULTS.md",
        ROOT / "docs" / "DATASET.md",
        ROOT / "datasets" / "notifications_eval_200.json",
        ROOT / "outputs" / "reviews" / "sample_human_review_form.csv",
        ROOT / "outputs" / "reviews" / "sample_human_review_form.json",
        ROOT / "outputs" / "phase8" / "phase8_comparison_summary.json",
    ]
    for p in expected_paths:
        assert p.exists(), f"Missing expected Phase 8 deliverable: {p}"

    comp = json.loads((ROOT / "outputs" / "phase8" / "phase8_comparison_summary.json").read_text(encoding="utf-8"))
    assert comp["sample_count"] == 200
    assert comp["1B"]["human_reviewed_metrics"]["count"] == 0
    assert comp["1B"]["ai_generated_unverified_metrics"]["count"] == 200
    assert comp["200M"]["ai_generated_unverified_metrics"]["count"] == 200
