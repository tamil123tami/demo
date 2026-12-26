"""Module 6 — SQLAlchemy database configuration, models, and session utilities."""

from __future__ import annotations

from .models import (
    GlossaryTerm,
    Project,
    ProjectApiKey,
    Template,
    TemplateVersion,
    Translation,
    TranslationJob,
    TranslationReview,
    User,
)
from .session import (
    DEFAULT_SQLITE_URL,
    Base,
    create_db_engine,
    create_session_factory,
    get_database_url,
    init_db,
)

__all__ = [
    "DEFAULT_SQLITE_URL",
    "Base",
    "GlossaryTerm",
    "Project",
    "ProjectApiKey",
    "Template",
    "TemplateVersion",
    "Translation",
    "TranslationJob",
    "TranslationReview",
    "User",
    "create_db_engine",
    "create_session_factory",
    "get_database_url",
    "init_db",
]
