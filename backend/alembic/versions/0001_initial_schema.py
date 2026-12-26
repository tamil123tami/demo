"""Initial full TamilNotify schema (users, projects, templates, versions, translations, reviews, glossary, jobs).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="developer"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_key", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_key"),
    )
    op.create_index("ix_projects_project_key", "projects", ["project_key"], unique=True)
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"], unique=False)

    op.create_table(
        "templates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("template_key", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="general"),
        sa.Column("notification_type", sa.String(length=64), nullable=False, server_default="general"),
        sa.Column("tone", sa.String(length=32), nullable=False, server_default="neutral"),
        sa.Column("context_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("channel", sa.String(length=32), nullable=False, server_default="sms"),
        sa.Column("source_language", sa.String(length=16), nullable=False, server_default="en"),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("subject", sa.Text(), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("brand_names", sa.JSON(), nullable=False),
        sa.Column("sample_vars", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_key"),
    )
    op.create_index("ix_templates_project_id", "templates", ["project_id"], unique=False)
    op.create_index("ix_templates_template_key", "templates", ["template_key"], unique=True)
    op.create_index("ix_templates_category", "templates", ["category"], unique=False)
    op.create_index("ix_templates_channel", "templates", ["channel"], unique=False)

    op.create_table(
        "template_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["template_id"], ["templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "version_number", name="uq_template_version"),
    )
    op.create_index("ix_template_versions_template_id", "template_versions", ["template_id"], unique=False)

    op.create_table(
        "translations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("target_language", sa.String(length=16), nullable=False, server_default="ta"),
        sa.Column("channel", sa.String(length=32), nullable=False, server_default="sms"),
        sa.Column("translated_subject", sa.Text(), nullable=False, server_default=""),
        sa.Column("translated_content", sa.Text(), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_review"),
        sa.Column("is_stale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("validation_passed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("validation_errors", sa.JSON(), nullable=False),
        sa.Column("validation_warnings", sa.JSON(), nullable=False),
        sa.Column("context_used", sa.JSON(), nullable=False),
        sa.Column("tm_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("tm_similarity", sa.Float(), nullable=True),
        sa.Column("tm_source_translation_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_by", sa.String(length=128), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["template_id"], ["templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_translations_template_id", "translations", ["template_id"], unique=False)
    op.create_index("ix_translations_target_language", "translations", ["target_language"], unique=False)
    op.create_index("ix_translations_status", "translations", ["status"], unique=False)
    op.create_index("ix_translations_is_stale", "translations", ["is_stale"], unique=False)

    op.create_table(
        "translation_reviews",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("translation_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("previous_content", sa.Text(), nullable=True),
        sa.Column("new_content", sa.Text(), nullable=True),
        sa.Column("actor", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["translation_id"], ["translations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_translation_reviews_translation_id", "translation_reviews", ["translation_id"], unique=False)

    op.create_table(
        "glossary_terms",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("source_term", sa.String(length=128), nullable=False),
        sa.Column("source_term_lower", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="global"),
        sa.Column("allowed_tamil_stems", sa.JSON(), nullable=False),
        sa.Column("preferred_tamil", sa.String(length=255), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_term_lower", "category", name="uq_glossary_term_category"),
    )
    op.create_index("ix_glossary_terms_project_id", "glossary_terms", ["project_id"], unique=False)
    op.create_index("ix_glossary_terms_source_term_lower", "glossary_terms", ["source_term_lower"], unique=False)
    op.create_index("ix_glossary_terms_category", "glossary_terms", ["category"], unique=False)
    op.create_index("ix_glossary_terms_is_active", "glossary_terms", ["is_active"], unique=False)

    op.create_table(
        "translation_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("translation_id", sa.Integer(), nullable=True),
        sa.Column("target_language", sa.String(length=16), nullable=False, server_default="ta"),
        sa.Column("channel", sa.String(length=32), nullable=False, server_default="sms"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("model_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["template_id"], ["templates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["translation_id"], ["translations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_translation_jobs_template_id", "translation_jobs", ["template_id"], unique=False)
    op.create_index("ix_translation_jobs_translation_id", "translation_jobs", ["translation_id"], unique=False)
    op.create_index("ix_translation_jobs_status", "translation_jobs", ["status"], unique=False)


def downgrade() -> None:
    for tbl in (
        "translation_jobs",
        "glossary_terms",
        "translation_reviews",
        "translations",
        "template_versions",
        "templates",
        "projects",
        "users",
    ):
        op.drop_table(tbl)
