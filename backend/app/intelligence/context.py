"""Module 3 — Context analyzer for notification domain, tone, disambiguation, and glossary merging."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal, Sequence

from .glossary import DEFAULT_GLOSSARY_RULES, GlossaryRule

ToneType = Literal["formal", "friendly", "neutral"]
VALID_TONES: tuple[str, ...] = ("formal", "friendly", "neutral")

TONE_GUIDANCE: dict[str, str] = {
    "formal": "Use respectful, formal Tamil address (நீங்கள் / உங்கள் and polite -ங்கள் verb endings).",
    "friendly": "Use warm, approachable, natural Tamil phrasing suitable for consumer apps.",
    "neutral": "Use clear, concise, standard Tamil notification phrasing.",
}

# English notification words that commonly shift meaning across domains.
AMBIGUOUS_TERMS: dict[str, dict[str, str]] = {
    "account": {
        "fintech": "Financial/bank account (வங்கிக் கணக்கு)",
        "authentication": "User profile/login account (பயனர் கணக்கு)",
        "general": "Could mean bank account or user profile; specify category or description.",
    },
    "charge": {
        "fintech": "Payment fee or debit (கட்டணம் / வசூல்)",
        "system": "Device battery charging or billing fee; clarify in context description.",
        "general": "Could mean payment fee or device charging.",
    },
    "balance": {
        "fintech": "Remaining monetary balance (கணக்கு இருப்பு)",
        "general": "Could mean account balance or remaining quantity.",
    },
    "stock": {
        "ecommerce": "Product inventory availability (கையிருப்பு)",
        "fintech": "Financial equity/share (பங்கு)",
        "general": "Could mean product inventory (கையிருப்பு) or financial stock (பங்கு).",
    },
    "assignment": {
        "education": "Academic coursework/homework (ஒப்படைப்பு / பயிற்சி)",
        "general": "Could mean coursework or workplace task assignment.",
    },
}


@dataclass(frozen=True)
class NotificationContext:
    """Structured metadata describing notification domain, tone, and ad-hoc glossary."""

    category: str = "general"
    notification_type: str = "general"
    tone: ToneType = "neutral"
    description: str = ""
    glossary: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class AnalyzedContext:
    """Normalized context bundle passed to translation providers and validator."""

    category: str
    notification_type: str
    tone: ToneType
    description: str
    glossary_rules: tuple[GlossaryRule, ...]
    ambiguous_terms: tuple[dict[str, Any], ...]
    tone_guidance: str

    def to_provider_context(self) -> dict[str, Any]:
        """Serialize into a JSON-safe dict for `TranslationProvider` metadata and persistence."""
        return {
            "category": self.category,
            "notification_type": self.notification_type,
            "tone": self.tone,
            "description": self.description,
            "tone_guidance": self.tone_guidance,
            "glossary": {
                rule.source_term: list(rule.allowed_tamil_stems)
                for rule in self.glossary_rules
            },
            "ambiguous_terms": list(self.ambiguous_terms),
        }


def normalize_tone(tone: str | None) -> ToneType:
    """Validate and normalize notification tone."""
    cleaned = (tone or "neutral").strip().lower()
    if cleaned not in VALID_TONES:
        raise ValueError(f"Unsupported tone {tone!r}; expected one of {VALID_TONES}")
    return cleaned  # type: ignore[return-value]


def coerce_notification_context(
    raw: NotificationContext | dict[str, Any] | None,
    *,
    default_category: str = "general",
    default_notification_type: str = "general",
    default_tone: str = "neutral",
    default_description: str = "",
) -> NotificationContext:
    """Coerce dict/dataclass/None into a validated `NotificationContext`."""
    if raw is None:
        return NotificationContext(
            category=(default_category or "general").strip().lower() or "general",
            notification_type=(default_notification_type or "general").strip() or "general",
            tone=normalize_tone(default_tone),
            description=(default_description or "").strip(),
            glossary={},
        )
    if isinstance(raw, NotificationContext):
        return NotificationContext(
            category=(raw.category or default_category).strip().lower() or "general",
            notification_type=(raw.notification_type or default_notification_type).strip() or "general",
            tone=normalize_tone(raw.tone),
            description=(raw.description or "").strip(),
            glossary={k.strip(): tuple(v) for k, v in raw.glossary.items() if k.strip() and v},
        )
    if isinstance(raw, dict):
        raw_glossary = raw.get("glossary") or {}
        cleaned_glossary: dict[str, tuple[str, ...]] = {}
        if isinstance(raw_glossary, dict):
            for term, stems in raw_glossary.items():
                term_clean = str(term).strip()
                if not term_clean:
                    continue
                if isinstance(stems, str):
                    stems_tuple = tuple(s.strip() for s in [stems] if s.strip())
                else:
                    stems_tuple = tuple(str(s).strip() for s in stems if str(s).strip())
                if stems_tuple:
                    cleaned_glossary[term_clean] = stems_tuple

        cat_val = raw.get("category")
        ntype_val = raw.get("notification_type")
        tone_val = raw.get("tone")
        desc_val = raw.get("description")
        if desc_val is None:
            desc_val = raw.get("context")

        return NotificationContext(
            category=(str(cat_val) if cat_val is not None else default_category).strip().lower()
            or "general",
            notification_type=(
                str(ntype_val) if ntype_val is not None else default_notification_type
            ).strip()
            or "general",
            tone=normalize_tone(str(tone_val) if tone_val is not None else default_tone),
            description=(str(desc_val) if desc_val is not None else default_description).strip(),
            glossary=cleaned_glossary,
        )
    raise TypeError(f"Unsupported context type: {type(raw).__name__}")


def merge_glossary_rules(
    base_rules: Sequence[GlossaryRule],
    inline_glossary: dict[str, tuple[str, ...]] | None = None,
) -> tuple[GlossaryRule, ...]:
    """Merge DB/base glossary rules with request-level overrides (case-insensitive by term)."""
    merged: dict[str, GlossaryRule] = {}
    for rule in base_rules:
        key = rule.source_term.strip().lower()
        if key and rule.allowed_tamil_stems:
            merged[key] = rule

    if inline_glossary:
        for term, stems in inline_glossary.items():
            key = term.strip().lower()
            clean_stems = tuple(s.strip() for s in stems if s and s.strip())
            if key and clean_stems:
                merged[key] = GlossaryRule(
                    source_term=term.strip(),
                    allowed_tamil_stems=clean_stems,
                    note="Inline request glossary override.",
                )

    return tuple(merged.values())


class ContextAnalyzer:
    """Validates notification context metadata, merges glossary rules, and flags ambiguous terms."""

    def analyze(
        self,
        source_text: str,
        context: NotificationContext | dict[str, Any] | None = None,
        *,
        db_rules: Sequence[GlossaryRule] | None = None,
        default_category: str = "general",
        default_notification_type: str = "general",
        default_tone: str = "neutral",
        default_description: str = "",
    ) -> AnalyzedContext:
        ctx = coerce_notification_context(
            context,
            default_category=default_category,
            default_notification_type=default_notification_type,
            default_tone=default_tone,
            default_description=default_description,
        )
        base = DEFAULT_GLOSSARY_RULES if db_rules is None else tuple(db_rules)
        merged_rules = merge_glossary_rules(base, ctx.glossary)
        rule_terms = {r.source_term.lower() for r in merged_rules}

        ambiguous_found: list[dict[str, Any]] = []
        for term, senses in AMBIGUOUS_TERMS.items():
            if re.search(rf"\b{re.escape(term)}\b", source_text, flags=re.IGNORECASE):
                sense = senses.get(ctx.category) or senses.get("general", "")
                resolved_by_glossary = term in rule_terms
                needs_disambiguation = (
                    ctx.category == "general"
                    and not ctx.description
                    and not resolved_by_glossary
                )
                ambiguous_found.append(
                    {
                        "term": term,
                        "category": ctx.category,
                        "sense": sense,
                        "resolved_by_glossary": resolved_by_glossary,
                        "needs_disambiguation": needs_disambiguation,
                    }
                )

        return AnalyzedContext(
            category=ctx.category,
            notification_type=ctx.notification_type,
            tone=ctx.tone,
            description=ctx.description,
            glossary_rules=merged_rules,
            ambiguous_terms=tuple(ambiguous_found),
            tone_guidance=TONE_GUIDANCE[ctx.tone],
        )
