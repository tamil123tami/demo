"""Reproducible Phase 8 Tamil NLP evaluation framework for TamilNotify."""

from .error_analysis import (
    ERROR_TAXONOMY,
    ErrorAnnotation,
    classify_prediction_errors,
    summarize_errors,
)
from .human_review import (
    REVIEW_DIMENSIONS,
    VALID_DECISIONS,
    HumanReviewRecord,
    anonymize_reviewer_id,
    export_review_csv,
    export_review_json,
    load_reviews_csv,
    load_reviews_json,
    promote_verified_references,
    summarize_human_reviews,
)
from .metrics import (
    check_tamil_script,
    evaluate_predictions,
    lexical_similarity_proxy,
    score_corpus_sacrebleu,
    score_sentence_sacrebleu,
)

__all__ = [
    "ERROR_TAXONOMY",
    "REVIEW_DIMENSIONS",
    "VALID_DECISIONS",
    "ErrorAnnotation",
    "HumanReviewRecord",
    "anonymize_reviewer_id",
    "check_tamil_script",
    "classify_prediction_errors",
    "evaluate_predictions",
    "export_review_csv",
    "export_review_json",
    "lexical_similarity_proxy",
    "load_reviews_csv",
    "load_reviews_json",
    "promote_verified_references",
    "score_corpus_sacrebleu",
    "score_sentence_sacrebleu",
    "summarize_errors",
    "summarize_human_reviews",
]
