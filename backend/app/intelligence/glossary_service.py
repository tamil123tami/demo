"""Module 3 — Database-backed glossary CRUD and rule resolution service."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import GlossaryTerm
from app.intelligence.glossary import GlossaryRule


class DuplicateGlossaryTermError(ValueError):
    """Raised when a glossary term with the same `(source_term, category)` already exists."""


class GlossaryTermNotFoundError(LookupError):
    """Raised when a requested glossary term ID does not exist."""


def _clean_stems(stems: list[str] | tuple[str, ...]) -> list[str]:
    cleaned = [s.strip() for s in stems if s and s.strip()]
    if not cleaned:
        raise ValueError("allowed_tamil_stems must contain at least one non-empty Tamil stem.")
    # Deduplicate preserving order
    return list(dict.fromkeys(cleaned))


class GlossaryManager:
    """Manages database-backed domain glossary terms."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_term(
        self,
        source_term: str,
        allowed_tamil_stems: list[str] | tuple[str, ...],
        *,
        category: str = "global",
        preferred_tamil: str | None = None,
        note: str = "",
        is_active: bool = True,
    ) -> GlossaryTerm:
        term_clean = source_term.strip()
        if not term_clean:
            raise ValueError("source_term must not be empty.")
        cat_clean = (category or "global").strip().lower() or "global"
        stems_clean = _clean_stems(allowed_tamil_stems)
        pref_clean = preferred_tamil.strip() if preferred_tamil and preferred_tamil.strip() else stems_clean[0]

        row = GlossaryTerm(
            source_term=term_clean,
            source_term_lower=term_clean.lower(),
            category=cat_clean,
            allowed_tamil_stems=stems_clean,
            preferred_tamil=pref_clean,
            note=note.strip(),
            is_active=is_active,
        )
        self.session.add(row)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicateGlossaryTermError(
                f"Glossary term {term_clean!r} already exists for category {cat_clean!r}."
            ) from exc

        self.session.commit()
        self.session.refresh(row)
        return row

    def get_term(self, term_id: int) -> GlossaryTerm:
        row = self.session.scalar(select(GlossaryTerm).where(GlossaryTerm.id == term_id))
        if row is None:
            raise GlossaryTermNotFoundError(f"Glossary term {term_id} not found.")
        return row

    def list_terms(
        self,
        *,
        category: str | None = None,
        active_only: bool = False,
        query: str | None = None,
    ) -> list[GlossaryTerm]:
        stmt = select(GlossaryTerm)
        if category:
            stmt = stmt.where(GlossaryTerm.category == category.strip().lower())
        if active_only:
            stmt = stmt.where(GlossaryTerm.is_active.is_(True))
        if query:
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    GlossaryTerm.source_term.ilike(pattern),
                    GlossaryTerm.preferred_tamil.ilike(pattern),
                    GlossaryTerm.note.ilike(pattern),
                )
            )
        stmt = stmt.order_by(GlossaryTerm.category.asc(), GlossaryTerm.source_term_lower.asc())
        return list(self.session.scalars(stmt).all())

    def update_term(
        self,
        term_id: int,
        *,
        source_term: str | None = None,
        category: str | None = None,
        allowed_tamil_stems: list[str] | tuple[str, ...] | None = None,
        preferred_tamil: str | None = None,
        note: str | None = None,
        is_active: bool | None = None,
    ) -> GlossaryTerm:
        row = self.get_term(term_id)
        if source_term is not None:
            term_clean = source_term.strip()
            if not term_clean:
                raise ValueError("source_term must not be empty.")
            row.source_term = term_clean
            row.source_term_lower = term_clean.lower()
        if category is not None:
            row.category = category.strip().lower() or "global"
        if allowed_tamil_stems is not None:
            row.allowed_tamil_stems = _clean_stems(allowed_tamil_stems)
        if preferred_tamil is not None:
            row.preferred_tamil = preferred_tamil.strip() or None
        if note is not None:
            row.note = note.strip()
        if is_active is not None:
            row.is_active = is_active

        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicateGlossaryTermError(
                f"Glossary term {row.source_term!r} already exists for category {row.category!r}."
            ) from exc

        self.session.commit()
        self.session.refresh(row)
        return row

    def delete_term(self, term_id: int) -> None:
        row = self.get_term(term_id)
        self.session.delete(row)
        self.session.commit()

    def get_rules_for_category(self, category: str = "general") -> list[GlossaryRule]:
        """Return active rules for `'global'` plus `category` (category overrides global)."""
        cat_clean = (category or "general").strip().lower() or "general"
        target_categories = ["global"] if cat_clean == "global" else ["global", cat_clean]
        rows = list(
            self.session.scalars(
                select(GlossaryTerm)
                .where(
                    GlossaryTerm.is_active.is_(True),
                    GlossaryTerm.category.in_(target_categories),
                )
                .order_by(GlossaryTerm.id.asc())
            ).all()
        )

        # Apply global rules first, then category-specific overrides.
        ordered_rows = [r for r in rows if r.category == "global"] + [
            r for r in rows if r.category != "global"
        ]
        by_term: dict[str, GlossaryRule] = {}
        for r in ordered_rows:
            stems = tuple(s for s in r.allowed_tamil_stems if s and s.strip())
            if stems:
                by_term[r.source_term_lower] = GlossaryRule(
                    source_term=r.source_term,
                    allowed_tamil_stems=stems,
                    note=r.note,
                )
        return list(by_term.values())
