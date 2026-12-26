"""SQLAlchemy ORM models for templates, English version history, translations, and reviews."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Developer or reviewer account for multi-project ownership."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="developer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Project(Base):
    """Application/product workspace grouping notification templates and glossary rules."""

    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    owner_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ProjectApiKey(Base):
    """Hashed per-project API credential supporting creation, rotation, and revocation."""

    __tablename__ = "project_api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False, default="default")
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Template(Base):
    """Notification template storing current metadata and pointer to latest English version."""

    __tablename__ = "templates"
    __table_args__ = (
        UniqueConstraint("project_id", "template_key", name="uq_template_project_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    template_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general", index=True)
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    tone: Mapped[str] = mapped_column(String(32), nullable=False, default="neutral")
    context_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="sms", index=True)
    source_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    brand_names: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    sample_vars: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    versions: Mapped[list[TemplateVersion]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="TemplateVersion.version_number",
    )
    translations: Mapped[list[Translation]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="Translation.id",
    )


class TemplateVersion(Base):
    """Immutable snapshot of every English version of a template."""

    __tablename__ = "template_versions"
    __table_args__ = (
        UniqueConstraint("template_id", "version_number", name="uq_template_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    template_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    template: Mapped[Template] = relationship(back_populates="versions")


class Translation(Base):
    """Translated notification tied to a specific source version and channel."""

    __tablename__ = "translations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    template_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    target_language: Mapped[str] = mapped_column(String(16), nullable=False, default="ta", index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="sms")
    translated_subject: Mapped[str] = mapped_column(Text, nullable=False, default="")
    translated_content: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_review", index=True
    )
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    validation_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    validation_errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    validation_warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    context_used: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    tm_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tm_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    tm_source_translation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    template: Mapped[Template] = relationship(back_populates="translations")
    reviews: Mapped[list[TranslationReview]] = relationship(
        back_populates="translation",
        cascade="all, delete-orphan",
        order_by="TranslationReview.id",
    )


class TranslationReview(Base):
    """Audit log for human approve, edit, and reject actions on translations."""

    __tablename__ = "translation_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    translation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("translations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    translation: Mapped[Translation] = relationship(back_populates="reviews")


class GlossaryTerm(Base):
    """Database-backed domain glossary term mapping English terms to approved Tamil stems."""

    __tablename__ = "glossary_terms"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "source_term_lower",
            "category",
            name="uq_glossary_project_term_category",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_term: Mapped[str] = mapped_column(String(128), nullable=False)
    source_term_lower: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="global", index=True)
    allowed_tamil_stems: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_tamil: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class TranslationJob(Base):
    """Tracked async or batch translation job."""

    __tablename__ = "translation_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    template_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    translation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("translations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_language: Mapped[str] = mapped_column(String(16), nullable=False, default="ta")
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="sms")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
