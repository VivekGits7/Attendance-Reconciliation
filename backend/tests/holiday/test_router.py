import asyncpg
import httpx


async def add(client: httpx.AsyncClient, headers: dict, day: str, name: str) -> httpx.Response:
    return await client.post(
        "/api/holidays", json={"holiday_date": day, "description": name}, headers=headers
    )


class TestCreateHoliday:
    async def test_returns_201_and_records_audit(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        response = await add(client, auth_headers, "2026-10-20", "  Office   holiday ")

        assert response.status_code == 201
        data = response.json()["data"]
        assert data["holiday_date"] == "2026-10-20"
        assert data["description"] == "Office holiday"
        action = await db_conn.fetchval("SELECT action FROM audit_events")
        assert action == "holiday_created"

    async def test_duplicate_date_returns_409(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await add(client, auth_headers, "2026-10-20", "First")

        response = await add(client, auth_headers, "2026-10-20", "Second")

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "CONFLICT"

    async def test_blank_description_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await add(client, auth_headers, "2026-10-20", "   ")

        assert response.status_code == 422

    async def test_requires_token(self, client: httpx.AsyncClient) -> None:
        response = await client.post("/api/holidays", json={})

        assert response.status_code == 401


class TestListHolidays:
    async def test_filters_and_sorting(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await add(client, auth_headers, "2026-10-20", "Durga Puja")
        await add(client, auth_headers, "2026-01-26", "Republic Day")
        await add(client, auth_headers, "2027-01-26", "Republic Day next year")

        async def dates(**params: object) -> list[str]:
            response = await client.get("/api/holidays", params=params, headers=auth_headers)
            assert response.status_code == 200, response.text
            return [item["holiday_date"] for item in response.json()["data"]]

        assert await dates() == ["2026-01-26", "2026-10-20", "2027-01-26"]
        assert await dates(year=2026) == ["2026-01-26", "2026-10-20"]
        assert await dates(date_from="2026-06-01", date_to="2026-12-31") == ["2026-10-20"]
        assert await dates(search="republic") == ["2026-01-26", "2027-01-26"]
        assert await dates(sort_order="z_to_a") == ["2027-01-26", "2026-10-20", "2026-01-26"]
        assert await dates(sort_by="created_at", sort_order="latest") == [
            "2027-01-26",
            "2026-01-26",
            "2026-10-20",
        ]

    async def test_reversed_range_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/holidays",
            params={"date_from": "2026-12-01", "date_to": "2026-01-01"},
            headers=auth_headers,
        )

        assert response.status_code == 400


class TestDeleteHoliday:
    async def test_deletes_and_records_audit(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        holiday_id = (await add(client, auth_headers, "2026-10-20", "Gone")).json()["data"][
            "holiday_id"
        ]

        response = await client.delete(f"/api/holidays/{holiday_id}", headers=auth_headers)

        assert response.status_code == 204
        assert await db_conn.fetchval("SELECT count(*) FROM holidays") == 0
        actions = await db_conn.fetch("SELECT action FROM audit_events ORDER BY created_at")
        assert [row["action"] for row in actions] == ["holiday_created", "holiday_deleted"]

    async def test_unknown_id_returns_404(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.delete(
            "/api/holidays/00000000-0000-0000-0000-000000000000", headers=auth_headers
        )

        assert response.status_code == 404

    async def test_invalid_id_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.delete("/api/holidays/not-a-uuid", headers=auth_headers)

        assert response.status_code == 400
        assert "holiday_id" in response.json()["error"]["message"]
