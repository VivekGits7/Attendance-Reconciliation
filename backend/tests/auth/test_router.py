from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import pytest
from jose import jwt

from app.auth.model import User
from app.config import settings
from app.limiter import limiter
from tests.conftest import TEST_PASSWORD

PROTECTED_PATH = "/api/holidays"


async def login(client: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    return await client.post("/api/auth/login", data={"username": email, "password": password})


class TestLogin:
    async def test_valid_credentials_return_token(
        self, client: httpx.AsyncClient, hr_user: User
    ) -> None:
        response = await login(client, "TCG.HR@example.com", TEST_PASSWORD)

        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert set(body["user"]) == {
            "user_id",
            "full_name",
            "email",
            "is_active",
            "created_at",
            "updated_at",
        }
        assert body["user"]["email"] == "tcg.hr@example.com"
        assert "password" not in response.text

    async def test_token_lifetime_comes_from_settings(
        self, client: httpx.AsyncClient, hr_user: User
    ) -> None:
        token = (await login(client, "tcg.hr@example.com", TEST_PASSWORD)).json()["access_token"]

        claims = jwt.get_unverified_claims(token)
        lifetime = claims["exp"] - datetime.now(UTC).timestamp()
        assert abs(lifetime - settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60) < 30

    @pytest.mark.parametrize(
        "email,password",
        [("tcg.hr@example.com", "WrongPass123"), ("nobody@example.com", TEST_PASSWORD)],
        ids=["wrong_password", "unknown_email"],
    )
    async def test_bad_credentials_return_401(
        self, client: httpx.AsyncClient, hr_user: User, email: str, password: str
    ) -> None:
        response = await login(client, email, password)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHORIZED"

    async def test_inactive_user_cannot_log_in(
        self, client: httpx.AsyncClient, hr_user: User, db_conn: asyncpg.Connection
    ) -> None:
        await db_conn.execute("UPDATE users SET is_active = false")

        response = await login(client, "tcg.hr@example.com", TEST_PASSWORD)

        assert response.status_code == 401

    async def test_signup_route_is_switched_off(self, client: httpx.AsyncClient) -> None:
        response = await client.post(
            "/api/auth/signup",
            json={"full_name": "Someone", "email": "someone@example.com", "password": "Pass1234"},
        )

        assert response.status_code == 404
        assert response.json()["success"] is False


class TestTokens:
    async def test_protected_route_needs_a_valid_token(self, client: httpx.AsyncClient) -> None:
        missing = await client.get(PROTECTED_PATH)
        garbage = await client.get(PROTECTED_PATH, headers={"Authorization": "Bearer not-a-jwt"})

        assert missing.status_code == 401
        assert garbage.status_code == 401

    async def test_valid_token_is_accepted(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(PROTECTED_PATH, headers=auth_headers)

        assert response.status_code == 200

    async def test_expired_token_returns_401(
        self, client: httpx.AsyncClient, hr_user: User
    ) -> None:
        expired = jwt.encode(
            {
                "sub": hr_user.email,
                "user_id": str(hr_user.user_id),
                "jti": "4f6b2c55-0c3e-4f50-9c8f-6d0b1d2c3a4b",
                "exp": datetime.now(UTC) - timedelta(minutes=1),
            },
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )

        response = await client.get(PROTECTED_PATH, headers={"Authorization": f"Bearer {expired}"})

        assert response.status_code == 401

    async def test_token_missing_claims_returns_401(self, client: httpx.AsyncClient) -> None:
        token = jwt.encode({"sub": "x"}, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

        response = await client.get(PROTECTED_PATH, headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 401

    async def test_logout_revokes_the_token(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        logout = await client.post("/api/auth/logout", headers=auth_headers)
        after = await client.get(PROTECTED_PATH, headers=auth_headers)

        assert logout.status_code == 200
        assert after.status_code == 401

    async def test_deactivated_user_token_stops_working(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await db_conn.execute("UPDATE users SET is_active = false")

        response = await client.get(PROTECTED_PATH, headers=auth_headers)

        assert response.status_code == 401


async def test_rate_limit_returns_429_with_standard_error(
    client: httpx.AsyncClient, hr_user: User
) -> None:
    limiter.enabled = True

    responses = [await login(client, "tcg.hr@example.com", "WrongPass123") for _ in range(11)]

    assert [response.status_code for response in responses[:10]] == [401] * 10
    assert responses[10].status_code == 429
    assert responses[10].json()["error"]["code"] == "RATE_LIMITED"
