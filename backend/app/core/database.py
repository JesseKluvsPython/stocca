"""Async SQLAlchemy engine and session factory.

FastAPI routes receive an `AsyncSession` through the `get_session` dependency.
Write paths open an explicit transaction with `async with session.begin():`
so that every change inside the block is committed together or not at all.
"""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for every ORM model."""


def make_engine(url: str | None = None) -> AsyncEngine:
    """Create an async engine. `pool_pre_ping` drops dead connections quietly."""
    return create_async_engine(url or settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)


engine: AsyncEngine = make_engine()
SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that yields one session per request."""
    async with SessionLocal() as session:
        yield session
