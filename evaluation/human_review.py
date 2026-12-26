"""Phase 8 Human Review Workflow & Multi-Reviewer Scoring Framework.

Supports:
- Exporting side-by-side CSV & JSON review sheets for native Tamil speakers.
- Anonymizing reviewer identifiers (SHA-256 pseudonymization) so personal details
  are never stored in datasets or reports.
- Validating 1-5 ratings across all 8 required dimensions:
  1. meaning_preservation (adequacy)
  2. grammatical_correctness (grammar)
  3. natural_tamil_phrasing (fluency)
  4. terminology_consistency (terminology)
  5. contextual_correctness (context)
  6. tone_appropriateness (tone)
  7. placeholder_placement
  8. number_currency_preservation
- Aggregating mean scores, category breakdowns, lowest-performing categories,
  inter-reviewer disagreement, and reviewed vs unverified example counts.
- Promoting human-approved translations cleanly while keeping unverified references separate.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence

REVIEW_DIMENSIONS: tuple[str, ...] = (
    "meaning_preservation",
    "grammatical_correctness",
    "natural_tamil_phrasing",
    "terminology_consistency",
    "contextual_correctness",
    "tone_appropriateness",
    "placeholder_placement",
    "number_currency_preservation",
)

DIMENSION_ALIASES: dict[str, str] = {
    "meaning_preservation": "adequacy",
    "grammatical_correctness": "grammar",
    "natural_tamil_phrasing": "fluency",
    "terminology_consistency": "terminology",
    "contextual_correctness": "contextual_correctness",
    "tone_appropriateness": "tone",
    "placeholder_placement": "placeholder_placement",
    "number_currency_preservation": "number_currency_preservation",
}

VALID_DECISIONS: tuple[str, ...] = ("approve", "correct", "flag_ambiguity")


def anonymize_reviewer_id(raw_reviewer_id: str, *, salt: str = "tamilnotify-eval-v2") -> str:
    """Convert raw reviewer name/email into a stable anonymized token (`rev_<8hex>`).

    Prevents personal information from leaking into committed datasets or reports.
    If already anonymized (`rev_...`), returns it unchanged.
    """
    cleaned = raw_reviewer_id.strip()
    if not cleaned:
        return "anonymous_reviewer"
    if cleaned.startswith("rev_") and len(cleaned) == 12:
        return cleaned
    digest = hashlib.sha256(f"{salt}:{cleaned.lower()}".encode("utf-8")).hexdigest()[:8]
    return f"rev_{digest}"


@dataclass(frozen=True)
class HumanReviewRecord:
    item_id: str
    category: str
    model_name: str
    source_en: str
    hypothesis_ta: str
    reviewer_id: str  # Always stored anonymized (rev_...)
    review_decision: str  # approve | correct | flag_ambiguity
    scores: dict[str, int]  # 1..5 per REVIEW_DIMENSIONS
    corrected_ta: str = ""
    ambiguity_flag: bool = False
    alternative_wording: str = ""
    terminology_notes: str = ""
    provenance: str = "human_native_tamil"
    tone: str = "formal"
    context: str = ""
    error_tags: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.review_decision not in VALID_DECISIONS:
            raise ValueError(
                f"Invalid review_decision {self.review_decision!r}; expected {VALID_DECISIONS}"
            )
        for dim in REVIEW_DIMENSIONS:
            val = self.scores.get(dim)
            if not isinstance(val, int) or val < 1 or val > 5:
                raise ValueError(
                    f"Score for '{dim}' must be an integer 1..5 (got {val!r} on item {self.item_id})"
                )
        if self.review_decision == "correct" and not self.corrected_ta.strip():
            raise ValueError(
                f"Item {self.item_id} marked 'correct' must provide corrected_ta."
            )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["error_tags"] = list(self.error_tags)
        return payload


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "y"}


def _parse_score(raw: Any, dim: str, item_id: str) -> int:
    try:
        v = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Missing or non-integer score for {dim} on {item_id}: {raw!r}") from exc
    if v < 1 or v > 5:
        raise ValueError(f"Score for {dim} on {item_id} out of range 1..5: {v}")
    return v


def export_review_csv(
    items: Sequence[dict[str, Any]],
    hypotheses: Sequence[str],
    out_path: Path,
    *,
    model_name: str = "ai4bharat/indictrans2-en-indic-1B",
) -> Path:
    """Export a blank CSV review worksheet ready for native Tamil reviewers."""
    if len(items) != len(hypotheses):
        raise ValueError("items and hypotheses length mismatch")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "item_id",
        "category",
        "tone",
        "context",
        "model_name",
        "source_en",
        "hypothesis_ta",
        "reviewer_id",
        "review_decision",
        *REVIEW_DIMENSIONS,
        "corrected_ta",
        "ambiguity_flag",
        "alternative_wording",
        "terminology_notes",
        "error_tags",
    ]
    with out_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for item, hyp in zip(items, hypotheses):
            row = {
                "item_id": item["id"],
                "category": item.get("category", "general"),
                "tone": item.get("tone", "neutral"),
                "context": item.get("context", ""),
                "model_name": model_name,
                "source_en": item.get("source_en") or item.get("text", ""),
                "hypothesis_ta": hyp,
                "reviewer_id": "",
                "review_decision": "",
                **{dim: "" for dim in REVIEW_DIMENSIONS},
                "corrected_ta": "",
                "ambiguity_flag": "",
                "alternative_wording": "",
                "terminology_notes": "",
                "error_tags": "",
            }
            writer.writerow(row)
    return out_path


def export_review_json(
    items: Sequence[dict[str, Any]],
    hypotheses: Sequence[str],
    out_path: Path,
    *,
    model_name: str = "ai4bharat/indictrans2-en-indic-1B",
) -> Path:
    """Export a structured blank JSON review template with scoring rubric metadata."""
    if len(items) != len(hypotheses):
        raise ValueError("items and hypotheses length mismatch")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "2.0.0",
        "rating_scale": {
            "1": "Completely broken / wrong meaning / unusable",
            "2": "Major semantic, grammar, or entity error",
            "3": "Understandable but unnatural, literal, or minor terminology flaw",
            "4": "Accurate and natural with negligible polish needed",
            "5": "Production-ready natural Tamil matching context and tone",
        },
        "valid_decisions": list(VALID_DECISIONS),
        "dimensions": list(REVIEW_DIMENSIONS),
        "privacy_note": "Enter an anonymous handle or allow anonymize_reviewer_id() to hash reviewer identity; never publish PII.",
        "entries": [
            {
                "item_id": item["id"],
                "category": item.get("category", "general"),
                "tone": item.get("tone", "neutral"),
                "context": item.get("context", ""),
                "model_name": model_name,
                "source_en": item.get("source_en") or item.get("text", ""),
                "hypothesis_ta": hyp,
                "reviewer_id": None,
                "review_decision": None,
                "scores": {dim: None for dim in REVIEW_DIMENSIONS},
                "corrected_ta": "",
                "ambiguity_flag": False,
                "alternative_wording": "",
                "terminology_notes": "",
                "error_tags": [],
            }
            for item, hyp in zip(items, hypotheses)
        ],
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path


def load_reviews_csv(path: Path) -> list[HumanReviewRecord]:
    """Load completed CSV review rows, skipping blank unreviewed rows."""
    records: list[HumanReviewRecord] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            decision = (row.get("review_decision") or "").strip().lower()
            if not decision:
                continue  # Still blank / unreviewed
            item_id = row["item_id"].strip()
            scores = {dim: _parse_score(row.get(dim), dim, item_id) for dim in REVIEW_DIMENSIONS}
            tags = tuple(t.strip() for t in (row.get("error_tags") or "").split(",") if t.strip())
            records.append(
                HumanReviewRecord(
                    item_id=item_id,
                    category=(row.get("category") or "general").strip(),
                    model_name=(row.get("model_name") or "").strip(),
                    source_en=row.get("source_en", ""),
                    hypothesis_ta=row.get("hypothesis_ta", ""),
                    reviewer_id=anonymize_reviewer_id(row.get("reviewer_id") or "reviewer"),
                    review_decision=decision,
                    scores=scores,
                    corrected_ta=(row.get("corrected_ta") or "").strip(),
                    ambiguity_flag=_parse_bool(row.get("ambiguity_flag", "")),
                    alternative_wording=(row.get("alternative_wording") or "").strip(),
                    terminology_notes=(row.get("terminology_notes") or "").strip(),
                    tone=(row.get("tone") or "formal").strip(),
                    context=(row.get("context") or "").strip(),
                    error_tags=tags,
                )
            )
    return records


def load_reviews_json(path: Path) -> list[HumanReviewRecord]:
    """Load completed JSON review entries, skipping entries with empty decision/scores."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    entries = raw.get("entries", raw) if isinstance(raw, dict) else raw
    records: list[HumanReviewRecord] = []
    for entry in entries:
        decision = (entry.get("review_decision") or "").strip().lower()
        if not decision:
            continue
        item_id = str(entry["item_id"]).strip()
        raw_scores = entry.get("scores") or {}
        scores = {dim: _parse_score(raw_scores.get(dim), dim, item_id) for dim in REVIEW_DIMENSIONS}
        records.append(
            HumanReviewRecord(
                item_id=item_id,
                category=str(entry.get("category", "general")).strip(),
                model_name=str(entry.get("model_name", "")).strip(),
                source_en=str(entry.get("source_en", "")),
                hypothesis_ta=str(entry.get("hypothesis_ta", "")),
                reviewer_id=anonymize_reviewer_id(str(entry.get("reviewer_id") or "reviewer")),
                review_decision=decision,
                scores=scores,
                corrected_ta=str(entry.get("corrected_ta") or "").strip(),
                ambiguity_flag=bool(entry.get("ambiguity_flag", False)),
                alternative_wording=str(entry.get("alternative_wording") or "").strip(),
                terminology_notes=str(entry.get("terminology_notes") or "").strip(),
                tone=str(entry.get("tone", "formal")).strip(),
                context=str(entry.get("context", "")).strip(),
                error_tags=tuple(entry.get("error_tags") or ()),
            )
        )
    return records


def summarize_human_reviews(
    reviews: Sequence[HumanReviewRecord],
    *,
    dataset_items: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Aggregate human scores, category breakdowns, lowest categories, and inter-reviewer disagreement.

    Strictly separates `human_reviewed` items from `ai_generated_unverified` dataset counts.
    """
    total_dataset = len(dataset_items) if dataset_items is not None else len({r.item_id for r in reviews})
    reviewed_ids = {r.item_id for r in reviews}
    unverified_count = (
        sum(1 for it in dataset_items if it["id"] not in reviewed_ids)
        if dataset_items is not None
        else 0
    )

    if not reviews:
        return {
            "reviewed_examples": 0,
            "unique_items_reviewed": 0,
            "unverified_examples": unverified_count,
            "total_dataset_examples": total_dataset,
            "mean_scores": {DIMENSION_ALIASES[d]: None for d in REVIEW_DIMENSIONS},
            "mean_scores_full": {d: None for d in REVIEW_DIMENSIONS},
            "overall_mean_1_to_5": None,
            "decision_counts": {},
            "ambiguity_flagged_count": 0,
            "by_category": {},
            "lowest_performing_categories": [],
            "reviewer_disagreement": {
                "multi_reviewed_items": 0,
                "decision_disagreement_rate": None,
                "score_spread_ge_2_rate": None,
                "mean_pairwise_abs_diff": None,
            },
        }

    def _mean_block(recs: Sequence[HumanReviewRecord]) -> dict[str, float]:
        full = {
            dim: round(sum(r.scores[dim] for r in recs) / len(recs), 3)
            for dim in REVIEW_DIMENSIONS
        }
        return full

    overall_full = _mean_block(reviews)
    overall_aliased = {DIMENSION_ALIASES[k]: v for k, v in overall_full.items()}
    overall_mean = round(sum(overall_full.values()) / len(overall_full), 3)

    by_cat_groups: dict[str, list[HumanReviewRecord]] = defaultdict(list)
    for r in reviews:
        by_cat_groups[r.category].append(r)

    by_category: dict[str, Any] = {}
    ranking: list[tuple[float, str]] = []
    for cat, recs in sorted(by_cat_groups.items()):
        c_full = _mean_block(recs)
        cat_avg = round(sum(c_full.values()) / len(c_full), 3)
        by_category[cat] = {
            "review_count": len(recs),
            "unique_items": len({r.item_id for r in recs}),
            "overall_mean": cat_avg,
            "dimensions": {DIMENSION_ALIASES[k]: v for k, v in c_full.items()},
        }
        ranking.append((cat_avg, cat))

    ranking.sort(key=lambda pair: (pair[0], pair[1]))
    lowest_categories = [{"category": cat, "overall_mean": avg} for avg, cat in ranking]

    # Inter-reviewer disagreement across items reviewed by >= 2 distinct reviewers
    by_item: dict[str, list[HumanReviewRecord]] = defaultdict(list)
    for r in reviews:
        by_item[r.item_id].append(r)

    multi_items = {k: v for k, v in by_item.items() if len(v) >= 2}
    decision_disagreements = 0
    spread_ge_2_pairs = 0
    pairwise_diffs: list[float] = []
    total_pairs = 0

    for _iid, recs in multi_items.items():
        if len({r.review_decision for r in recs}) > 1:
            decision_disagreements += 1
        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                total_pairs += 1
                diffs = [abs(recs[i].scores[d] - recs[j].scores[d]) for d in REVIEW_DIMENSIONS]
                pairwise_diffs.extend(diffs)
                if max(diffs) >= 2:
                    spread_ge_2_pairs += 1

    decision_counts: dict[str, int] = defaultdict(int)
    for r in reviews:
        decision_counts[r.review_decision] += 1

    return {
        "reviewed_examples": len(reviews),
        "unique_items_reviewed": len(reviewed_ids),
        "unverified_examples": unverified_count,
        "total_dataset_examples": total_dataset,
        "mean_scores": overall_aliased,
        "mean_scores_full": overall_full,
        "overall_mean_1_to_5": overall_mean,
        "decision_counts": dict(decision_counts),
        "ambiguity_flagged_count": sum(1 for r in reviews if r.ambiguity_flag or r.review_decision == "flag_ambiguity"),
        "by_category": by_category,
        "lowest_performing_categories": lowest_categories,
        "reviewer_disagreement": {
            "multi_reviewed_items": len(multi_items),
            "decision_disagreement_rate": (
                round(decision_disagreements / len(multi_items), 3) if multi_items else None
            ),
            "score_spread_ge_2_rate": (
                round(spread_ge_2_pairs / total_pairs, 3) if total_pairs else None
            ),
            "mean_pairwise_abs_diff": (
                round(sum(pairwise_diffs) / len(pairwise_diffs), 3) if pairwise_diffs else None
            ),
        },
    }


def promote_verified_references(
    dataset_items: Sequence[dict[str, Any]],
    reviews: Sequence[HumanReviewRecord],
) -> list[dict[str, Any]]:
    """Return a copy of dataset_items promoting human-approved/corrected items safely.

    - Leaves unreviewed items marked `reference_provenance="ai_generated_unverified"` and `review_status="unverified"`.
    - Only promotes items with unanimous non-disputed `approve` or `correct` decisions.
    """
    by_item: dict[str, list[HumanReviewRecord]] = defaultdict(list)
    for r in reviews:
        by_item[r.item_id].append(r)

    updated: list[dict[str, Any]] = []
    for item in dataset_items:
        copy = dict(item)
        recs = by_item.get(item["id"])
        if not recs:
            updated.append(copy)
            continue

        decisions = {r.review_decision for r in recs}
        if "flag_ambiguity" in decisions or len(decisions) > 1:
            copy["review_status"] = "disputed"
            copy["reviewer_status"] = "disputed_requires_adjudication"
            copy["reviewer_ids"] = sorted({r.reviewer_id for r in recs})
            updated.append(copy)
            continue

        chosen = recs[-1]
        if chosen.review_decision == "correct":
            copy["reference_ta"] = chosen.corrected_ta
        else:
            copy["reference_ta"] = chosen.hypothesis_ta or copy["reference_ta"]
        copy["review_status"] = "human_reviewed"
        copy["reviewer_status"] = "native_tamil_speaker_verified"
        copy["reference_provenance"] = "human_reviewed"
        copy["reviewer_ids"] = sorted({r.reviewer_id for r in recs})
        updated.append(copy)
    return updated
