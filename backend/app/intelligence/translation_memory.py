"""Module 9 — Exact & fuzzy Translation Memory (TM) over approved Tamil translations."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Project, Template, TemplateVersion, Translation
from app.intelligence.glossary import extract_static_codes
from app.placeholders import MULTI_SYNTAX_PLACEHOLDER_RE, strip_placeholders

DEFAULT_TM_THRESHOLD = 0.85

_WS_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")

_NEGATION_ONLY_WORDS: frozenset[str] = frozenset(
    {
        "not",
        "no",
        "never",
        "none",
        "without",
        "neither",
        "nor",
        "cannot",
        "can't",
        "won't",
        "don't",
        "doesn't",
        "didn't",
        "isn't",
        "wasn't",
        "aren't",
        "weren't",
        "hasn't",
        "haven't",
        "shouldn't",
        "couldn't",
    }
)

_DIRECTIONAL_PREPOSITIONS: frozenset[str] = frozenset({"to", "from"})

_OPPOSITE_WORD_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"successful", "unsuccessful", "failed", "unpaid"}),
    frozenset({"success", "failure", "error"}),
    frozenset({"succeeded", "failed"}),
    frozenset({"credited", "debited", "deducted", "charged", "withdrawn"}),
    frozenset({"credit", "debit", "charge", "refund"}),
    frozenset({"to", "from", "into"}),
    frozenset({"in", "out"}),
    frozenset({"on", "off"}),
    frozenset({"enabled", "disabled"}),
    frozenset({"enable", "disable"}),
    frozenset({"approved", "rejected", "declined", "denied"}),
    frozenset({"approve", "reject", "decline", "deny"}),
    frozenset({"accepted", "rejected", "declined"}),
    frozenset({"confirmed", "cancelled", "canceled"}),
    frozenset({"active", "inactive", "suspended", "locked", "blocked"}),
    frozenset({"locked", "unlocked"}),
    frozenset({"verified", "unverified"}),
    frozenset({"valid", "invalid", "expired"}),
    frozenset({"paid", "unpaid", "due", "pending", "failed"}),
    frozenset({"received", "sent", "paid", "debited"}),
    frozenset({"added", "removed", "deleted"}),
    frozenset({"created", "deleted", "cancelled", "canceled", "revoked"}),
    frozenset({"started", "stopped", "paused", "ended", "closed"}),
    frozenset({"opened", "closed"}),
    frozenset({"shipped", "delivered", "cancelled", "canceled", "returned"}),
    frozenset({"before", "after"}),
    frozenset({"above", "below", "under", "over"}),
    frozenset({"increased", "decreased", "reduced"}),
    frozenset({"increase", "decrease", "reduce"}),
    frozenset({"upgrade", "downgrade"}),
)


def _strip_placeholders_for_words(text: str) -> str:
    return MULTI_SYNTAX_PLACEHOLDER_RE.sub(" ", text).lower()


def _has_semantic_conflict(text_a: str, text_b: str) -> bool:
    """Return True if two normalized texts differ in polarity, negation, direction, or domain antonyms."""
    words_a = set(_WORD_RE.findall(_strip_placeholders_for_words(text_a)))
    words_b = set(_WORD_RE.findall(_strip_placeholders_for_words(text_b)))
    if words_a == words_b:
        return False

    only_a = words_a - words_b
    only_b = words_b - words_a
    diff = only_a | only_b

    # Standalone negation (e.g. `not`, `no`, `never`) or directional preposition asymmetry
    if diff & _NEGATION_ONLY_WORDS:
        return True
    if diff & _DIRECTIONAL_PREPOSITIONS:
        return True

    # Morphological negation prefixes (`un-`, `dis-`, `in-`, `non-`) across differing tokens
    for wa in only_a:
        for wb in only_b:
            for prefix in ("un", "dis", "in", "im", "non"):
                if wa == f"{prefix}{wb}" or wb == f"{prefix}{wa}":
                    return True

    # Mutually exclusive antonym / role-reversal word groups
    for group in _OPPOSITE_WORD_GROUPS:
        if (only_a & group) and (only_b & group):
            return True

    return False


@dataclass(frozen=True)
class TranslationMemoryMatch:
    """Best historical approved translation matching a source English template."""

    source_translation_id: int
    source_template_key: str
    source_version: int
    source_english: str
    source_subject: str
    translated_content: str
    translated_subject: str
    original_model_name: str
    similarity: float
    match_type: Literal["exact", "fuzzy"]
    same_category: bool
    same_channel: bool


def _normalize_text(text: str) -> str:
    return _WS_RE.sub(" ", text.strip()).lower()


def _extract_raw_tokens(text: str) -> Counter[str]:
    return Counter(m.group(0) for m in MULTI_SYNTAX_PLACEHOLDER_RE.finditer(text))


def _brand_occurrences(text: str, brand_names: list[str] | tuple[str, ...]) -> Counter[str]:
    counts: Counter[str] = Counter()
    cleaned = strip_placeholders(text, " ")
    for brand in brand_names:
        if brand:
            matches = re.findall(rf"(?<![A-Za-z0-9_]){re.escape(brand)}(?![A-Za-z0-9_])", cleaned)
            if matches:
                counts[brand] = len(matches)
    return counts


class TranslationMemory:
    """Searches project-scoped approved historical translations for exact or fuzzy English source matches."""

    def __init__(
        self,
        session: Session,
        default_threshold: float = DEFAULT_TM_THRESHOLD,
        project_id: int | None = None,
    ) -> None:
        self.session = session
        self.default_threshold = default_threshold
        self.project_id = project_id

    def _resolve_project_id(self) -> int | None:
        if self.project_id is not None:
            return self.project_id
        default_proj = self.session.scalar(
            select(Project).where(Project.project_key == "default")
        )
        return default_proj.id if default_proj is not None else None

    def _load_approved_candidates(
        self, target_language: str
    ) -> list[tuple[Translation, Template, TemplateVersion]]:
        pid = self._resolve_project_id()
        stmt = (
            select(Translation, Template, TemplateVersion)
            .join(Template, Translation.template_id == Template.id)
            .join(
                TemplateVersion,
                (TemplateVersion.template_id == Template.id)
                & (TemplateVersion.version_number == Translation.source_version),
            )
            .where(
                Translation.target_language == target_language,
                Translation.status == "approved",
                Translation.validation_passed.is_(True),
            )
        )
        if pid is not None:
            stmt = stmt.where(Template.project_id == pid)
        stmt = stmt.order_by(Translation.id.desc())
        return list(self.session.execute(stmt).all())

    def search(
        self,
        source_content: str,
        *,
        source_subject: str = "",
        target_language: str = "ta",
        category: str | None = None,
        channel: str | None = None,
        brand_names: list[str] | tuple[str, ...] | None = None,
        min_similarity: float = 0.6,
        limit: int = 5,
    ) -> list[TranslationMemoryMatch]:
        """Return candidate approved matches ordered by exactness, domain match, and similarity."""
        norm_body = _normalize_text(source_content)
        norm_subj = _normalize_text(source_subject)
        req_body_tokens = _extract_raw_tokens(source_content)
        req_subj_tokens = _extract_raw_tokens(source_subject)
        req_body_codes = Counter(extract_static_codes(source_content))
        req_subj_codes = Counter(extract_static_codes(source_subject))

        candidates = self._load_approved_candidates(target_language)
        matches: list[TranslationMemoryMatch] = []

        for tr, tpl, ver in candidates:
            # Never auto-reuse across incompatible placeholder token sets/syntaxes.
            if _extract_raw_tokens(ver.content) != req_body_tokens:
                continue
            if norm_subj or _normalize_text(ver.subject):
                if _extract_raw_tokens(ver.subject) != req_subj_tokens:
                    continue
                if bool(norm_subj) != bool(_normalize_text(ver.subject)):
                    continue

            # Never reuse across differing static codes or differing protected brand entities.
            if Counter(extract_static_codes(ver.content)) != req_body_codes:
                continue
            if Counter(extract_static_codes(ver.subject)) != req_subj_codes:
                continue
            combined_brands = tuple(dict.fromkeys([*(brand_names or ()), *(tpl.brand_names or ())]))
            if combined_brands:
                if _brand_occurrences(source_content, combined_brands) != _brand_occurrences(ver.content, combined_brands):
                    continue
                if _brand_occurrences(source_subject, combined_brands) != _brand_occurrences(ver.subject, combined_brands):
                    continue

            cand_body = _normalize_text(ver.content)
            cand_subj = _normalize_text(ver.subject)

            if cand_body != norm_body and _has_semantic_conflict(norm_body, cand_body):
                continue
            if norm_subj and cand_subj != norm_subj and _has_semantic_conflict(norm_subj, cand_subj):
                continue

            body_sim = (
                1.0
                if cand_body == norm_body
                else SequenceMatcher(None, norm_body, cand_body).ratio()
            )
            if norm_subj:
                subj_sim = (
                    1.0
                    if cand_subj == norm_subj
                    else SequenceMatcher(None, norm_subj, cand_subj).ratio()
                )
                similarity = round(0.75 * body_sim + 0.25 * subj_sim, 4)
            else:
                similarity = round(body_sim, 4)

            if similarity < min_similarity:
                continue

            is_exact = (cand_body == norm_body) and (cand_subj == norm_subj)
            matches.append(
                TranslationMemoryMatch(
                    source_translation_id=tr.id,
                    source_template_key=tpl.template_key,
                    source_version=tr.source_version,
                    source_english=ver.content,
                    source_subject=ver.subject,
                    translated_content=tr.translated_content,
                    translated_subject=tr.translated_subject,
                    original_model_name=tr.model_name,
                    similarity=1.0 if is_exact else similarity,
                    match_type="exact" if is_exact else "fuzzy",
                    same_category=(category is not None and tpl.category == category),
                    same_channel=(channel is not None and tr.channel == channel),
                )
            )

        matches.sort(
            key=lambda m: (
                1 if m.match_type == "exact" else 0,
                m.similarity,
                1 if m.same_category else 0,
                1 if m.same_channel else 0,
                m.source_translation_id,
            ),
            reverse=True,
        )
        return matches[:limit]

    def find_best_match(
        self,
        source_content: str,
        *,
        source_subject: str = "",
        target_language: str = "ta",
        category: str | None = None,
        channel: str | None = None,
        brand_names: list[str] | tuple[str, ...] | None = None,
        threshold: float | None = None,
    ) -> TranslationMemoryMatch | None:
        """Find the best exact or fuzzy (>= threshold) TM match, if any."""
        eff_threshold = self.default_threshold if threshold is None else threshold
        if not (0.0 <= eff_threshold <= 1.0):
            raise ValueError("tm_threshold must be between 0.0 and 1.0.")
        hits = self.search(
            source_content,
            source_subject=source_subject,
            target_language=target_language,
            category=category,
            channel=channel,
            brand_names=brand_names,
            min_similarity=eff_threshold,
            limit=1,
        )
        return hits[0] if hits else None
