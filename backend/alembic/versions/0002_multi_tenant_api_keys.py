"""Add project_api_keys table, job project_id scoping, and composite project uniqueness constraints.

Revision ID: 0002_multi_tenant_api_keys
Revises: 0001_initial_schema
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import context, op
import sqlalchemy as sa

revision = "0002_multi_tenant_api_keys"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_api_keys",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False, server_default="default"),
        sa.Column("key_prefix", sa.String(length=24), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_hash", name="uq_project_api_keys_hash"),
    )
    op.create_index("ix_project_api_keys_project_id", "project_api_keys", ["project_id"], unique=False)
    op.create_index("ix_project_api_keys_user_id", "project_api_keys", ["user_id"], unique=False)
    op.create_index("ix_project_api_keys_key_prefix", "project_api_keys", ["key_prefix"], unique=False)
    op.create_index("ix_project_api_keys_key_hash", "project_api_keys", ["key_hash"], unique=True)
    op.create_index("ix_project_api_keys_is_active", "project_api_keys", ["is_active"], unique=False)

    with op.batch_alter_table("translation_jobs") as batch_op:
        batch_op.add_column(sa.Column("project_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_translation_jobs_project_id", ["project_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_translation_jobs_project_id",
            "projects",
            ["project_id"],
            ["id"],
            ondelete="CASCADE",
        )

    # Support composite uniqueness (project_id, template_key) on templates cleanly across SQLite & PostgreSQL
    if context.is_offline_mode():
        tpl_ucs = ["templates_template_key_key"]
        gl_ucs = ["uq_glossary_term_category"]
    else:
        bind = op.get_bind()
        insp = sa.inspect(bind)
        if bind.dialect.name == "sqlite":
            # SQLite reflects unnamed inline UNIQUE columns without droppable constraint names;
            # batch recreate="always" below drops/replaces unnamed constraints from metadata safely.
            tpl_ucs = [
                uc["name"]
                for uc in insp.get_unique_constraints("templates")
                if uc.get("name") and not uc["name"].startswith("sqlite_autoindex_")
            ]
            gl_ucs = [
                uc["name"]
                for uc in insp.get_unique_constraints("glossary_terms")
                if uc.get("name") and not uc["name"].startswith("sqlite_autoindex_")
            ]
        else:
            tpl_ucs = [uc["name"] for uc in insp.get_unique_constraints("templates") if uc.get("name")]
            gl_ucs = [uc["name"] for uc in insp.get_unique_constraints("glossary_terms") if uc.get("name")]

    with op.batch_alter_table("templates") as batch_op:
        for uc_name in tpl_ucs:
            batch_op.drop_constraint(uc_name, type_="unique")
        batch_op.create_unique_constraint("uq_template_project_key", ["project_id", "template_key"])

    with op.batch_alter_table("glossary_terms") as batch_op:
        for uc_name in gl_ucs:
            batch_op.drop_constraint(uc_name, type_="unique")
        batch_op.create_unique_constraint(
            "uq_glossary_project_term_category",
            ["project_id", "source_term_lower", "category"],
        )


def downgrade() -> None:
    if context.is_offline_mode():
        gl_ucs = ["uq_glossary_project_term_category"]
        tpl_ucs = ["uq_template_project_key"]
    else:
        bind = op.get_bind()
        insp = sa.inspect(bind)
        gl_ucs = [uc["name"] for uc in insp.get_unique_constraints("glossary_terms") if uc.get("name")]
        tpl_ucs = [uc["name"] for uc in insp.get_unique_constraints("templates") if uc.get("name")]

    with op.batch_alter_table("glossary_terms") as batch_op:
        for uc_name in gl_ucs:
            batch_op.drop_constraint(uc_name, type_="unique")
        batch_op.create_unique_constraint("uq_glossary_term_category", ["source_term_lower", "category"])

    with op.batch_alter_table("templates") as batch_op:
        for uc_name in tpl_ucs:
            batch_op.drop_constraint(uc_name, type_="unique")
        batch_op.create_unique_constraint("uq_templates_template_key", ["template_key"])

    with op.batch_alter_table("translation_jobs") as batch_op:
        batch_op.drop_constraint("fk_translation_jobs_project_id", type_="foreignkey")
        batch_op.drop_index("ix_translation_jobs_project_id")
        batch_op.drop_column("project_id")

    op.drop_index("ix_project_api_keys_is_active", table_name="project_api_keys")
    op.drop_index("ix_project_api_keys_key_hash", table_name="project_api_keys")
    op.drop_index("ix_project_api_keys_key_prefix", table_name="project_api_keys")
    op.drop_index("ix_project_api_keys_user_id", table_name="project_api_keys")
    op.drop_index("ix_project_api_keys_project_id", table_name="project_api_keys")
    op.drop_table("project_api_keys")
