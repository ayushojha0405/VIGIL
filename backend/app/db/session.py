"""SQLAlchemy engine creation, session factory, and health-check helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .base import Base


def create_db_engine(
    database_url: str,
    *,
    echo: bool = False,
    pool_size: int = 10,
    max_overflow: int = 20,
) -> Engine:
    """Create a SQLAlchemy Engine configured for PostgreSQL or SQLite."""
    url = make_url(database_url)
    kwargs: dict[str, Any] = {
        "echo": echo,
        "future": True,
    }

    if url.get_backend_name() == "sqlite":
        kwargs["connect_args"] = {"check_same_thread": False}
        if url.database in (None, "", ":memory:"):
            kwargs["poolclass"] = StaticPool
        engine = create_engine(database_url, **kwargs)

        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
            del connection_record
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    kwargs["pool_pre_ping"] = True
    kwargs["pool_size"] = max(1, int(pool_size))
    kwargs["max_overflow"] = max(0, int(max_overflow))
    return create_engine(database_url, **kwargs)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a bound SQLAlchemy sessionmaker with expire_on_commit disabled."""
    return sessionmaker(bind=engine, class_=Session, expire_on_commit=False, autoflush=False)


def init_db(engine: Engine) -> None:
    """Create all ORM tables cleanly (development/testing helper)."""
    # Ensure all ORM models are registered on Base.metadata prior to create_all.
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def check_database_health(engine: Engine) -> tuple[bool, str | None]:
    """Execute SELECT 1 against the database engine and return health status."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
