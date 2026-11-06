import os
import re
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env.test", override=True)
# Local runs reuse the Postgres login from .env, while the database name always stays the test one.
LOCAL_ENV = dotenv_values(BACKEND_DIR / ".env")
for key in ("POSTGRES_DB_HOST", "POSTGRES_DB_PORT", "POSTGRES_DB_USER", "POSTGRES_DB_PASSWORD"):
    if LOCAL_ENV.get(key):
        os.environ[key] = str(LOCAL_ENV[key])
os.environ["ENVIRONMENT"] = "test"

from collections.abc import AsyncIterator, Iterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from typing import Any  # noqa: E402

import asyncpg  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402

from app import database as database_module  # noqa: E402
from app.auth.model import User  # noqa: E402
from app.auth.service import create_access_token, hash_password  # noqa: E402
from app.config import settings  # noqa: E402
from app.limiter import limiter  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402

SCHEMA_FILES = ("auth", "roster", "punch", "holiday", "remark", "report", "activity")
TEST_PASSWORD = "SecurePass123"
_PASSWORD_HASH: dict[str, str] = {}


def password_hash() -> str:
    if TEST_PASSWORD not in _PASSWORD_HASH:
        _PASSWORD_HASH[TEST_PASSWORD] = hash_password(TEST_PASSWORD)
    return _PASSWORD_HASH[TEST_PASSWORD]


def ensure_test_database_name() -> str:
    name = settings.POSTGRES_DB_NAME
    if "test" not in name.lower() or not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise RuntimeError(f"Refusing to run tests against database {name!r}")
    return name


async def create_test_database() -> None:
    name = ensure_test_database_name()
    connection = await asyncpg.connect(
        host=settings.POSTGRES_DB_HOST,
        port=settings.POSTGRES_DB_PORT,
        user=settings.POSTGRES_DB_USER,
        password=settings.POSTGRES_DB_PASSWORD,
        database="postgres",
    )
    try:
        exists = await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name)
        if not exists:
            await connection.execute(f'CREATE DATABASE "{name}"')
    finally:
        await connection.close()


@pytest_asyncio.fixture(scope="session")
async def db_pool() -> AsyncIterator[asyncpg.Pool]:
    await create_test_database()
    pool = await asyncpg.create_pool(
        dsn=settings.database_url, min_size=1, max_size=4, statement_cache_size=0
    )
    async with pool.acquire() as connection:
        await connection.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
        for name in SCHEMA_FILES:
            await connection.execute((BACKEND_DIR / "database" / f"{name}.sql").read_text())
    try:
        yield pool
    finally:
        await pool.close()


class TransactionPool:
    def __init__(self, connection: asyncpg.Connection) -> None:
        self.connection = connection

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        yield self.connection

    async def close(self) -> None:
        return None


@pytest_asyncio.fixture
async def db_conn(db_pool: asyncpg.Pool) -> AsyncIterator[asyncpg.Connection]:
    async with db_pool.acquire() as connection:
        transaction = connection.transaction()
        await transaction.start()
        original_pool = database_module._pool
        database_module._pool = TransactionPool(connection)  # type: ignore[assignment]
        try:
            yield connection
        finally:
            database_module._pool = original_pool
            await transaction.rollback()


@pytest_asyncio.fixture
async def app(db_conn: asyncpg.Connection) -> AsyncIterator[Any]:
    async with LifespanManager(fastapi_app, startup_timeout=10, shutdown_timeout=10):
        yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(app: Any) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def hr_user(db_conn: asyncpg.Connection) -> User:
    user = await User.create("tcg hr", "tcg.hr@example.com", password_hash())
    assert user is not None
    return user


@pytest.fixture
def auth_token(hr_user: User) -> str:
    return create_access_token(hr_user)


@pytest.fixture
def auth_headers(auth_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture(autouse=True)
def rate_limits_off() -> Iterator[None]:
    limiter.enabled = False
    limiter.reset()
    yield
    limiter.enabled = False
    limiter.reset()
