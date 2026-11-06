from datetime import date

import asyncpg
import httpx

from tests.factories import ROSTER_HEADERS, roster_row, sheet, xlsx_bytes

MONTH = "2026-11-01"


async def save_remarks(
    client: httpx.AsyncClient, headers: dict, remarks: dict[int, str | None]
) -> None:
    rows = [
        [*ROSTER_HEADERS, "Remarks"],
        *([*roster_row(code, f"Employee {code}"), text] for code, text in remarks.items()),
    ]
    response = await client.post(
        "/api/roster/versions",
        data={"effective_from": MONTH},
        files=sheet(xlsx_bytes(rows)),
        headers=headers,
    )
    assert response.status_code == 201, response.text


async def remarks(client: httpx.AsyncClient, headers: dict, **params: object) -> dict:
    response = await client.get(
        "/api/remarks", params={"roster_month": MONTH, **params}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


class TestListRemarks:
    async def test_every_remark_shows_how_it_was_read(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_remarks(
            client,
            auth_headers,
            {1: "Leave: 3-5 Nov", 2: "Remote: Bangalore", 3: "Leave", 4: "Asked Rahul", 5: None},
        )

        data = (await remarks(client, auth_headers))["data"]

        assert [item["employee_code"] for item in data] == ["1", "2", "3", "4"]
        assert data[0]["category"] == "leave"
        assert data[0]["keyword"] == "leave"
        assert data[0]["excused_dates"] == ["2026-11-03", "2026-11-04", "2026-11-05"]
        assert data[0]["needs_review"] is False
        assert data[1]["category"] == "remote"
        assert len(data[1]["excused_dates"]) == 30
        assert data[2]["review_reason"] == "undated_leave"
        assert data[2]["excused_dates"] == []
        assert data[3]["review_reason"] == "unrecognized"
        assert data[3]["category"] is None

    async def test_filters_and_paging(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await save_remarks(
            client, auth_headers, {1: "Leave: 3 Nov", 2: "Leave", 3: "Asked Rahul", 4: "WFH"}
        )

        review = await remarks(client, auth_headers, needs_review="true")
        remote = await remarks(client, auth_headers, category="remote")
        searched = await remarks(client, auth_headers, search="rahul")
        paged = await remarks(client, auth_headers, limit=1, offset=1)

        assert [item["employee_code"] for item in review["data"]] == ["2", "3"]
        assert [item["employee_code"] for item in remote["data"]] == ["4"]
        assert [item["employee_code"] for item in searched["data"]] == ["3"]
        assert paged["total"] == 4
        assert [item["employee_code"] for item in paged["data"]] == ["2"]

    async def test_filter_by_manager(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        rows = [
            [*ROSTER_HEADERS, "Remarks"],
            [*roster_row(1, "Employee 1", "Mita Roy"), "WFH"],
            [*roster_row(2, "Employee 2", "Sourav Sen"), "WFH"],
            [*roster_row(3, "Employee 3", None), "WFH"],
        ]
        saved = await client.post(
            "/api/roster/versions",
            data={"effective_from": MONTH},
            files=sheet(xlsx_bytes(rows)),
            headers=auth_headers,
        )
        assert saved.status_code == 201, saved.text

        mita = await remarks(client, auth_headers, manager_name=" mita roy ")
        unassigned = await remarks(client, auth_headers, manager_name="Unassigned")

        assert [item["employee_code"] for item in mita["data"]] == ["1"]
        assert [item["employee_code"] for item in unassigned["data"]] == ["3"]

    async def test_sorting(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await save_remarks(client, auth_headers, {1: "Asked Rahul", 2: "Leave: 3-4 Nov", 3: "WFH"})

        by_name = await remarks(client, auth_headers, sort_by="employee_name", sort_order="z_to_a")
        by_days = await remarks(client, auth_headers, sort_by="excused_days", sort_order="z_to_a")
        wrong = await client.get(
            "/api/remarks",
            params={"roster_month": MONTH, "sort_by": "remark"},
            headers=auth_headers,
        )

        assert [item["employee_code"] for item in by_name["data"]] == ["3", "2", "1"]
        assert [item["employee_code"] for item in by_days["data"]] == ["3", "2", "1"]
        assert wrong.status_code == 422

    async def test_month_without_a_roster_is_empty(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_remarks(client, auth_headers, {1: "Leave: 3 Nov"})

        response = await client.get(
            "/api/remarks", params={"roster_month": "2026-12-15"}, headers=auth_headers
        )

        assert response.json()["data"] == []

    async def test_requires_token_and_month(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        assert (await client.get("/api/remarks", params={"roster_month": MONTH})).status_code == 401
        assert (await client.get("/api/remarks", headers=auth_headers)).status_code == 422


class TestOverride:
    async def test_hr_can_settle_an_undated_leave(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await save_remarks(client, auth_headers, {1: "Leave"})

        response = await client.put(
            "/api/remarks/overrides",
            json={
                "roster_month": "2026-11-20",
                "employee_code": " 1 ",
                "category": "leave",
                "excused_dates": ["2026-11-03"],
            },
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["excused_dates"] == ["2026-11-03"]
        assert data["needs_review"] is False
        assert data["overridden"] is True
        listed = (await remarks(client, auth_headers))["data"][0]
        assert listed["overridden"] is True
        action = await db_conn.fetchval(
            "SELECT action FROM audit_events ORDER BY created_at DESC LIMIT 1"
        )
        assert action == "remark_override_saved"
        month = await db_conn.fetchval("SELECT roster_month FROM remark_overrides")
        assert month == date(2026, 11, 1)

    async def test_saving_again_replaces_the_decision(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await save_remarks(client, auth_headers, {1: "Remote: Bangalore"})
        body = {"roster_month": MONTH, "employee_code": "1"}

        await client.put(
            "/api/remarks/overrides", json={**body, "category": "other"}, headers=auth_headers
        )
        response = await client.put(
            "/api/remarks/overrides", json={**body, "category": "not_excused"}, headers=auth_headers
        )

        assert response.json()["data"]["category"] == "not_excused"
        assert response.json()["data"]["excused_dates"] == []
        assert await db_conn.fetchval("SELECT count(*) FROM remark_overrides") == 1

    async def test_a_new_remark_needs_a_new_decision(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_remarks(client, auth_headers, {1: "Asked Rahul"})
        await client.put(
            "/api/remarks/overrides",
            json={"roster_month": MONTH, "employee_code": "1", "category": "other"},
            headers=auth_headers,
        )

        await save_remarks(client, auth_headers, {1: "Asked Mita"})

        item = (await remarks(client, auth_headers))["data"][0]
        assert item["overridden"] is False
        assert item["review_reason"] == "unrecognized"

    async def test_employee_without_a_remark_returns_404(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_remarks(client, auth_headers, {1: None})

        response = await client.put(
            "/api/remarks/overrides",
            json={"roster_month": MONTH, "employee_code": "1", "category": "leave"},
            headers=auth_headers,
        )

        assert response.status_code == 404

    async def test_invalid_decisions_return_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        for body in (
            {"category": "flag_only"},
            {"category": "not_excused", "excused_dates": ["2026-11-03"]},
            {"category": "leave", "excused_dates": ["2026-12-03"]},
            {"category": "leave", "excused_dates": []},
        ):
            response = await client.put(
                "/api/remarks/overrides",
                json={"roster_month": MONTH, "employee_code": "1", **body},
                headers=auth_headers,
            )

            assert response.status_code == 422, body


class TestKeywords:
    async def test_the_agreed_keywords_are_seeded(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get("/api/remarks/keywords", headers=auth_headers)

        words = {item["keyword"]: item["category"] for item in response.json()["data"]}
        assert words["WFH"] == "remote"
        assert words["in office"] == "flag_only"
        assert words["long leave"] == "other"

    async def test_a_new_keyword_changes_how_remarks_are_read(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await save_remarks(client, auth_headers, {1: "HPL project"})
        assert (await remarks(client, auth_headers))["data"][0]["needs_review"] is True

        created = await client.post(
            "/api/remarks/keywords",
            json={"keyword": "  HPL ", "category": "onsite"},
            headers=auth_headers,
        )

        assert created.status_code == 201
        assert created.json()["data"]["keyword"] == "HPL"
        item = (await remarks(client, auth_headers))["data"][0]
        assert item["category"] == "onsite"
        assert item["keyword"] == "HPL"
        assert item["needs_review"] is False
        assert await db_conn.fetchval(
            "SELECT count(*) FROM audit_events WHERE action = 'remark_keyword_created'"
        )

    async def test_duplicate_ignores_case(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.post(
            "/api/remarks/keywords",
            json={"keyword": "wfh", "category": "remote"},
            headers=auth_headers,
        )

        assert response.status_code == 409

    async def test_edit_then_remove(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        created = await client.post(
            "/api/remarks/keywords",
            json={"keyword": "HPL", "category": "onsite"},
            headers=auth_headers,
        )
        keyword_id = created.json()["data"]["remark_keyword_id"]

        edited = await client.patch(
            f"/api/remarks/keywords/{keyword_id}", json={"category": "other"}, headers=auth_headers
        )
        clash = await client.patch(
            f"/api/remarks/keywords/{keyword_id}", json={"keyword": "WFH"}, headers=auth_headers
        )
        removed = await client.delete(f"/api/remarks/keywords/{keyword_id}", headers=auth_headers)
        again = await client.delete(f"/api/remarks/keywords/{keyword_id}", headers=auth_headers)

        assert edited.json()["data"]["category"] == "other"
        assert edited.json()["data"]["keyword"] == "HPL"
        assert clash.status_code == 409
        assert removed.status_code == 204
        assert again.status_code == 404

    async def test_invalid_input(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        blank = await client.post(
            "/api/remarks/keywords",
            json={"keyword": "!!!", "category": "leave"},
            headers=auth_headers,
        )
        wrong = await client.post(
            "/api/remarks/keywords",
            json={"keyword": "HPL", "category": "not_excused"},
            headers=auth_headers,
        )
        empty = await client.patch(
            "/api/remarks/keywords/5a8b9c0d-1e2f-4a3b-8c4d-5e6f7a8b9c0d",
            json={},
            headers=auth_headers,
        )
        bad_id = await client.delete("/api/remarks/keywords/nope", headers=auth_headers)

        assert blank.status_code == 422
        assert wrong.status_code == 422
        assert empty.status_code == 422
        assert bad_id.status_code == 400
