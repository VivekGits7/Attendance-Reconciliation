import json

import asyncpg
import pytest
from starlette.requests import Request

from app import database as database_module
from app.config import Settings
from app.database import check_database_health, close_db_pool, create_db_pool, get_db_pool
from app.error import (
    AppException,
    ForbiddenException,
    ServiceUnavailableException,
    UnauthorizedException,
    ValidationException,
    asyncpg_exception_handler,
    generic_exception_handler,
    get_user_friendly_message,
)


def make_request() -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/x",
            "headers": [],
            "query_string": b"",
            "server": ("test", 80),
            "scheme": "http",
            "root_path": "",
        }
    )


@pytest.mark.parametrize(
    "error,status,code",
    [
        (asyncpg.UniqueViolationError("duplicate"), 409, "CONFLICT"),
        (asyncpg.ForeignKeyViolationError("missing parent"), 400, "FOREIGN_KEY_ERROR"),
        (asyncpg.PostgresError("other"), 500, "DATABASE_ERROR"),
    ],
    ids=["unique", "foreign_key", "other"],
)
async def test_asyncpg_errors_map_to_status_codes(error: Exception, status: int, code: str) -> None:
    response = await asyncpg_exception_handler(make_request(), error)  # type: ignore[arg-type]

    body = json.loads(response.body)
    assert response.status_code == status
    assert body["error"]["code"] == code


async def test_generic_handler_hides_details() -> None:
    response = await generic_exception_handler(make_request(), RuntimeError("boom secret"))

    assert response.status_code == 500
    assert b"boom secret" not in response.body


def test_exception_classes_carry_status_codes() -> None:
    assert ForbiddenException().status_code == 403
    assert ValidationException().status_code == 422
    assert ServiceUnavailableException().status_code == 503
    assert UnauthorizedException().headers == {"WWW-Authenticate": "Bearer"}
    assert get_user_friendly_message(AppException(400, "Readable")) == "Readable"
    assert "Something went wrong" in get_user_friendly_message(RuntimeError("x"))


def test_settings_helpers() -> None:
    production = Settings(ENVIRONMENT="Production", POSTGRES_DB_PASSWORD="p@ss/word")
    origins = Settings(CORS_ORIGINS=["http://a.example.com"])  # type: ignore[arg-type]

    assert production.is_production is True
    assert production.is_development is False
    assert "p%40ss%2Fword" in production.database_url
    assert origins.CORS_ORIGINS == ["http://a.example.com"]


async def test_pool_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(database_module, "_pool", None)

    with pytest.raises(RuntimeError):
        get_db_pool()
    await create_db_pool()
    healthy = await check_database_health()
    await close_db_pool()

    assert healthy is True
    assert database_module._pool is None


def test_dependencies_module_reexports_auth() -> None:
    from app import dependencies

    assert dependencies.get_current_user is not None
