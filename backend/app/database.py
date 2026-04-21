"""Async SQLAlchemy engine + session factory + startup create_all."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import settings
from .models.db import Base

logger = logging.getLogger(__name__)

# Minimal hand-rolled "migrations" applied on every startup. Each entry is an
# idempotent DDL statement (typically `ADD COLUMN IF NOT EXISTS`). When v2+ adds
# columns to an existing table, list them here so live DBs get upgraded without
# a destructive drop/recreate.
_STARTUP_MIGRATIONS: list[str] = [
    # v3 — block editing
    "ALTER TABLE blocks ADD COLUMN IF NOT EXISTS original_text TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE blocks ADD COLUMN IF NOT EXISTS edited_by_uid VARCHAR(64)",
    "ALTER TABLE blocks ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ",
]


def _normalize_url(url: str) -> str:
    # Ensure the asyncpg driver is used regardless of how the user wrote the URL.
    if url.startswith("postgresql+asyncpg://"):
        return url
    if url.startswith("postgresql+psycopg://"):
        return url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


_engine = create_async_engine(_normalize_url(settings.database_url), echo=False, pool_pre_ping=True)
_SessionFactory = async_sessionmaker(_engine, expire_on_commit=False, class_=AsyncSession)


async def init_db() -> None:
    """Create tables on startup + apply any additive column migrations."""
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in _STARTUP_MIGRATIONS:
            try:
                await conn.execute(sa_text(stmt))
            except Exception as exc:
                logger.warning("migration skipped (%s): %s", stmt, exc)
    logger.info("db tables ready at %s", _engine.url.render_as_string(hide_password=True))


async def get_session() -> AsyncIterator[AsyncSession]:
    async with _SessionFactory() as session:
        yield session


def session_factory() -> async_sessionmaker[AsyncSession]:
    """Direct access for contexts (WS handlers) that don't use FastAPI's Depends."""
    return _SessionFactory
