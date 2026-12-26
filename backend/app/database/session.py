"""Database engine and session management supporting SQLite default and `DATABASE_URL`."""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DEFAULT_SQLITE_URL = "sqlite:///./tamil_notify.db"


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


def get_database_url(database_url: str | None = None) -> str:
    """Resolve database URL from argument, `DATABASE_URL` env var, or SQLite default."""
    if database_url:
        return database_url
    return os.getenv("DATABASE_URL", DEFAULT_SQLITE_URL)


def create_db_engine(database_url: str | None = None, **kwargs: Any) -> Engine:
    """Create a SQLAlchemy Engine compatible with both SQLite and PostgreSQL."""
    url = get_database_url(database_url)
    connect_args = dict(kwargs.pop("connect_args", {}))

    if url.startswith("sqlite"):
        connect_args.setdefault("check_same_thread", False)

    engine = create_engine(url, connect_args=connect_args, future=True, **kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a configured SQLAlchemy Session factory."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _ensure_column(
    engine: Engine, table_name: str, column_name: str, ddl_type: str
) -> None:
    """Safely add new columns to pre-existing SQLite/PostgreSQL tables during init_db."""
    inspector = inspect(engine)
    existing = {col["name"] for col in inspector.get_columns(table_name)}
    if column_name not in existing:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl_type}"))


def init_db(engine: Engine, *, seed_defaults: bool = True) -> None:
    """Create all database tables, upgrade missing columns, and seed default glossary terms once."""
    from . import models  # noqa: F401
    from app.intelligence.glossary import DEFAULT_GLOSSARY_RULES

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    had_glossary_table = "glossary_terms" in existing_tables
    had_projects_table = "projects" in existing_tables

    Base.metadata.create_all(bind=engine)

    if "templates" in existing_tables:
        _ensure_column(engine, "templates", "notification_type", "VARCHAR(64) NOT NULL DEFAULT 'general'")
        _ensure_column(engine, "templates", "tone", "VARCHAR(32) NOT NULL DEFAULT 'neutral'")
        _ensure_column(engine, "templates", "context_description", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(engine, "templates", "subject", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(engine, "templates", "project_id", "INTEGER")
    if "glossary_terms" in existing_tables:
        _ensure_column(engine, "glossary_terms", "project_id", "INTEGER")
    if "translation_jobs" in existing_tables:
        _ensure_column(engine, "translation_jobs", "project_id", "INTEGER")
    if "template_versions" in existing_tables:
        _ensure_column(engine, "template_versions", "subject", "TEXT NOT NULL DEFAULT ''")
    if "translations" in existing_tables:
        json_default = "'{}'" if engine.dialect.name == "sqlite" else "'{}'::json"
        bool_false = "FALSE" if engine.dialect.name != "sqlite" else "0"
        _ensure_column(engine, "translations", "context_used", f"JSON NOT NULL DEFAULT {json_default}")
        _ensure_column(engine, "translations", "translated_subject", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(engine, "translations", "tm_hit", f"BOOLEAN NOT NULL DEFAULT {bool_false}")
        _ensure_column(engine, "translations", "tm_similarity", "FLOAT")
        _ensure_column(engine, "translations", "tm_source_translation_id", "INTEGER")

    session_factory = create_session_factory(engine)
    with session_factory() as session:
        default_project = session.query(models.Project).filter_by(project_key="default").first()
        if default_project is None and (seed_defaults or not had_projects_table):
            default_project = models.Project(
                project_key="default",
                name="Default Workspace",
                description="Default TamilNotify localization workspace.",
            )
            session.add(default_project)
            session.flush()

        if default_project is not None:
            # Backfill legacy NULL project_id rows into the default workspace for isolation.
            session.execute(
                text("UPDATE templates SET project_id = :pid WHERE project_id IS NULL"),
                {"pid": default_project.id},
            )
            session.execute(
                text("UPDATE glossary_terms SET project_id = :pid WHERE project_id IS NULL"),
                {"pid": default_project.id},
            )
            session.execute(
                text("UPDATE translation_jobs SET project_id = :pid WHERE project_id IS NULL"),
                {"pid": default_project.id},
            )

        if seed_defaults and not had_glossary_table:
            target_pid = default_project.id if default_project is not None else None
            for rule in DEFAULT_GLOSSARY_RULES:
                term_clean = rule.source_term.strip()
                session.add(
                    models.GlossaryTerm(
                        project_id=target_pid,
                        source_term=term_clean,
                        source_term_lower=term_clean.lower(),
                        category="global",
                        allowed_tamil_stems=list(rule.allowed_tamil_stems),
                        preferred_tamil=rule.allowed_tamil_stems[0] if rule.allowed_tamil_stems else None,
                        note=rule.note,
                        is_active=True,
                    )
                )
        session.commit()
