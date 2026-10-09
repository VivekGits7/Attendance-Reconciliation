from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg

from app.config import settings

_pool: asyncpg.Pool | None = None


async def create_db_pool() -> None:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=settings.database_url,
            min_size=settings.POSTGRES_POOL_MIN_SIZE,
            max_size=settings.POSTGRES_POOL_MAX_SIZE,
            statement_cache_size=0,
        )


async def close_db_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_db_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialized")
    return _pool


@asynccontextmanager
async def transaction() -> AsyncIterator[asyncpg.Connection]:
    async with get_db_pool().acquire() as connection, connection.transaction():
        yield connection


async def execute_query(query: str, *args: Any) -> list[asyncpg.Record]:
    async with get_db_pool().acquire() as connection:
        return await connection.fetch(query, *args)


async def execute_query_one(query: str, *args: Any) -> asyncpg.Record | None:
    async with get_db_pool().acquire() as connection:
        return await connection.fetchrow(query, *args)


async def execute_command(query: str, *args: Any) -> str:
    async with get_db_pool().acquire() as connection:
        return await connection.execute(query, *args)


async def execute_command_with_return(query: str, *args: Any) -> asyncpg.Record | None:
    async with get_db_pool().acquire() as connection:
        return await connection.fetchrow(query, *args)


async def check_database_health() -> bool:
    result = await execute_query_one("SELECT 1 AS healthy")
    return bool(result and result["healthy"] == 1)
