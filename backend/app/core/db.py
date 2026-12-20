import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import lru_cache
from typing import Any

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

# asyncpg prepared-statement caches break behind PgBouncer transaction pooling (Neon "-pooler" URL).
_POOLER_SAFE_CONNECT_ARGS = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}


def build_engine(url: str, **kwargs: Any) -> AsyncEngine:
    return create_async_engine(
        url, connect_args=dict(_POOLER_SAFE_CONNECT_ARGS), pool_pre_ping=True, **kwargs
    )


@lru_cache
def get_engine() -> AsyncEngine:
    # Small pool: the API runs in 0.5 GB on Railway (ADR-0001).
    return build_engine(get_settings().database_url, pool_size=5, max_overflow=5)


@lru_cache
def _sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def connect_with_retry(
    session: AsyncSession,
    *,
    tries: int = 3,
    base_delay: float = 0.5,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Open the session's connection, retrying with backoff while Neon wakes from autosuspend."""
    for attempt in range(tries):
        try:
            await session.connection()
            return
        except (OSError, DBAPIError):
            if attempt == tries - 1:
                raise
            await sleep(base_delay * 2**attempt)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with _sessionmaker()() as session:
        await connect_with_retry(session)
        yield session
