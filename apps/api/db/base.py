"""Async SQLAlchemy engine, session factory, and database initialization."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncAttrs, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from settings import get_settings


class Base(AsyncAttrs, DeclarativeBase):
    """Shared declarative base for all ORM models."""


_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine():
    """Lazily create the async database engine using current settings."""
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
        _engine = create_async_engine(settings.database_url, echo=False, connect_args=connect_args)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return cached async sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False, class_=AsyncSession)
    return _session_factory


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


async def init_db() -> None:
    """Create all tables if they do not exist and ensure M2 columns exist on SQLite."""
    from sqlalchemy import text
    from db import models  # noqa: F401

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if engine.url.drivername.startswith("sqlite"):
            u_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(users)"))).fetchall()}
            if "notify_time" not in u_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN notify_time VARCHAR(10) DEFAULT '08:00' NOT NULL"))
            if "notify_enabled" not in u_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN notify_enabled BOOLEAN DEFAULT 1 NOT NULL"))

            t_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(topics)"))).fetchall()}
            if "exam_date" not in t_cols:
                await conn.execute(text("ALTER TABLE topics ADD COLUMN exam_date DATE"))

            c_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(concepts)"))).fetchall()}
            if "source_id" not in c_cols:
                await conn.execute(text("ALTER TABLE concepts ADD COLUMN source_id INTEGER"))
            if "level" not in c_cols:
                await conn.execute(text("ALTER TABLE concepts ADD COLUMN level INTEGER DEFAULT 0 NOT NULL"))
            if "est_minutes" not in c_cols:
                await conn.execute(text("ALTER TABLE concepts ADD COLUMN est_minutes INTEGER DEFAULT 30 NOT NULL"))
            if "misconceptions" not in c_cols:
                await conn.execute(text("ALTER TABLE concepts ADD COLUMN misconceptions JSON DEFAULT '[]' NOT NULL"))

            q_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(questions)"))).fetchall()}
            if "concept_ids" not in q_cols:
                await conn.execute(text("ALTER TABLE questions ADD COLUMN concept_ids JSON DEFAULT '[]' NOT NULL"))

            m_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(mastery)"))).fetchall()}
            if "stability_days" not in m_cols:
                await conn.execute(text("ALTER TABLE mastery ADD COLUMN stability_days FLOAT DEFAULT 2.0 NOT NULL"))
