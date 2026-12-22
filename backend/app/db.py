"""
Database — SQLAlchemy session + table creation.

Two-tier setup:
  - Engine + sessionmaker live module-level so handlers can grab a session
    cheaply (one connection-pool entry per concurrent request).
  - Models declare their own metadata via `Base`. We `Base.metadata.create_all`
    on app startup — sufficient for greenfield since we have no existing
    rows in Postgres. If the schema gets non-trivial we'll bring in Alembic.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .utils.logger import get_logger

logger = get_logger("mirofish.db")


class Base(DeclarativeBase):
    """Shared declarative base — all models inherit from this."""


def _build_url() -> str:
    """Resolve the DB URL from env. Defaults are the docker-compose values
    so local `python backend/run.py` works against a local Postgres on
    localhost:5432."""
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "loka")
    pwd = os.environ.get("POSTGRES_PASSWORD", "loka_dev_pw")
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    db = os.environ.get("POSTGRES_DB", "loka")
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"


_engine = None
_SessionLocal: sessionmaker | None = None


def init_db() -> None:
    """Create the SQLAlchemy engine, session factory, and all tables.

    Idempotent — safe to call multiple times (only configures engine
    once, only creates missing tables).
    """
    global _engine, _SessionLocal
    if _engine is not None:
        return

    url = _build_url()
    logger.info(f"DB connecting to {url.split('@')[-1]}")  # don't log creds

    _engine = create_engine(
        url,
        pool_pre_ping=True,    # validate conn on borrow — cheap insurance
        pool_recycle=1800,     # recycle every 30 min to avoid stale conns
        future=True,
    )
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)

    # Import models so SQLAlchemy registers them on Base.metadata before
    # create_all runs. Imports inside the function to avoid circular refs.
    from . import models_db  # noqa: F401
    from . import v2_registry  # noqa: F401

    Base.metadata.create_all(bind=_engine)

    # Lightweight forward migration for additive columns. SQLAlchemy's
    # create_all only creates missing TABLES, not missing COLUMNS — so
    # when we add a field to an existing model (here: Project.share_token,
    # Project.notified_at), we need an explicit ALTER. Postgres's
    # IF NOT EXISTS makes this idempotent without Alembic ceremony.
    try:
        with _engine.begin() as conn:
            from sqlalchemy import text
            conn.execute(text(
                "ALTER TABLE projects ADD COLUMN IF NOT EXISTS "
                "share_token VARCHAR(64) UNIQUE"
            ))
            conn.execute(text(
                "ALTER TABLE projects ADD COLUMN IF NOT EXISTS "
                "notified_at TIMESTAMP NULL"
            ))
            conn.execute(text(
                "ALTER TABLE projects ADD COLUMN IF NOT EXISTS "
                "legacy_public BOOLEAN NOT NULL DEFAULT FALSE"
            ))
    except Exception as e:
        logger.warning(f"additive-column migration skipped: {e}")

    logger.info("DB tables ensured")


@contextmanager
def session_scope() -> Iterator[Session]:
    """Context-managed session with auto-commit / rollback. Use this for
    endpoint handlers:

        with session_scope() as s:
            user = s.get(User, user_id)
            ...
    """
    if _SessionLocal is None:
        init_db()
    s: Session = _SessionLocal()  # type: ignore[misc]
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_session() -> Session:
    """Get a raw session — caller responsible for commit / close. Use
    `session_scope()` instead unless you need fine-grained control."""
    if _SessionLocal is None:
        init_db()
    return _SessionLocal()  # type: ignore[misc]
