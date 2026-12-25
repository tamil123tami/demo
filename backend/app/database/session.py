"""Database engine and session management supporting SQLite default and `DATABASE_URL`."""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy import Engine, create_engine, event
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


def init_db(engine: Engine) -> None:
    """Create all database tables if they do not exist."""
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
