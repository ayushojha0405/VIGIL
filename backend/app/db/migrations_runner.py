"""Programmatic Alembic migration helpers for tests and application bootstrapping."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"


def _build_alembic_config(
    database_url: str | None = None,
    *,
    connection: Connection | None = None,
) -> Config:
    cfg = Config(str(DEFAULT_ALEMBIC_INI))
    cfg.attributes["skip_file_config"] = True
    if database_url is not None:
        cfg.set_main_option("sqlalchemy.url", database_url)
        cfg.attributes["database_url"] = database_url
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def run_migrations(
    database_url: str | None = None,
    *,
    revision: str = "head",
    engine: Engine | None = None,
) -> None:
    """Apply Alembic migrations up to the requested revision."""
    if engine is not None:
        with engine.connect() as conn:
            cfg = _build_alembic_config(database_url, connection=conn)
            command.upgrade(cfg, revision)
        return

    cfg = _build_alembic_config(database_url)
    command.upgrade(cfg, revision)


def downgrade_migrations(
    database_url: str | None = None,
    *,
    revision: str = "base",
    engine: Engine | None = None,
) -> None:
    """Revert Alembic migrations down to the requested revision."""
    if engine is not None:
        with engine.connect() as conn:
            cfg = _build_alembic_config(database_url, connection=conn)
            command.downgrade(cfg, revision)
        return

    cfg = _build_alembic_config(database_url)
    command.downgrade(cfg, revision)
