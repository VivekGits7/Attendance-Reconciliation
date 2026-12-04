import json
from datetime import date

import asyncpg
import httpx
import pytest

from app.config import settings
from tests.factories import (
    CSV_TYPE,
    ROSTER_HEADERS,
    csv_bytes,
    default_roster,
    roster_file,
    roster_row,
    save_roster,
    sheet,
    xlsx_bytes,
)

Files = dict[str, tuple[str, bytes, str]]


async def preview(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    files: Files,
    effective_from: str = "2026-09-01",
) -> httpx.Response:
    return await client.post(
        "/api/roster/preview",
        data={"effective_from": effective_from},
        files=files,
        headers=headers,
    )


class TestPreview:
    async def test_first_preview_lists_everyone_as_added(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        files = sheet(roster_file(default_roster()))

        response = await preview(client, auth_headers, files)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["can_save"] is True
        assert data["duplicate"] is False
        assert data["employee_count"] == 5
        assert data["manager_count"] == 2
        assert data["not_scheduled_count"] == 1
        assert data["changes"]["baseline_version_id"] is None
        assert len(data["changes"]["added"]) == 5
        assert data["employees"][0] == {
            "employee_code": "10001",
            "employee_name": "Employee One",
            "manager_name": "Manager One",
            "base_location": "Kolkata",
            "office_location": "Kolkata Office",
            "office_days": ["monday", "wednesday"],
            "leader": None,
            "department": None,
            "category": None,
            "business_unit": None,
            "level": None,
            "remarks": None,
            "source_sheet": "Sheet",
        }

    async def test_preview_compares_with_the_roster_effective_on_that_date(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        saved = await save_roster(client, auth_headers)
        changed = [
            roster_row(10001, "Employee One", "Manager Two", ("monday", "wednesday")),
            roster_row(10002, "Employee Two", "Manager One", ("tuesday", "thursday")),
            roster_row(10006, "Employee Six"),
        ]
        files = sheet(roster_file(changed))

        data = (await preview(client, auth_headers, files, "2026-09-10")).json()["data"]

        assert data["changes"]["baseline_version_id"] == saved.json()["data"]["roster_version_id"]
        assert [item["employee_code"] for item in data["changes"]["added"]] == ["10006"]
        assert sorted(item["employee_code"] for item in data["changes"]["removed"]) == [
            "10003",
            "10004",
            "10005",
        ]
        assert data["changes"]["changed"] == [
            {"employee_code": "10001", "employee_name": "Employee One", "fields": ["manager_name"]}
        ]

    async def test_preview_flags_duplicate_file_for_same_date(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)
        files = sheet(roster_file(default_roster()))

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["duplicate"] is True

    async def test_preview_reports_row_errors_and_warnings(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        rows = [
            roster_row(1, "A", "Ray Debabrata"),
            roster_row(2, "B", "Debabrata Ray"),
            [3, "C", "M", "K", "O", "Sometimes", None, None, None, None],
        ]
        files = sheet(roster_file(rows))

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["can_save"] is True
        assert data["employee_count"] == 2
        assert data["error_count"] == 1
        assert data["errors"] == [
            {
                "row": 4,
                "column": "Monday",
                "message": "Use Yes or No, or leave the cell blank",
                "sheet": "Sheet",
            }
        ]
        assert data["warning_count"] == 1
        assert data["warnings"][0]["column"] == "Manager Name"

    async def test_preview_cannot_save_a_file_with_no_usable_rows(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        rows = [[3, "C", "M", "K", "O", "Sometimes", None, None, None, None]]

        data = (await preview(client, auth_headers, sheet(roster_file(rows)))).json()["data"]

        assert data["can_save"] is False

    async def test_csv_roster_is_accepted(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        data = csv_bytes([ROSTER_HEADERS, roster_row("0042", "Csv Person")])
        files = sheet(data, "roster.csv", CSV_TYPE)

        response = await preview(client, auth_headers, files)

        assert response.status_code == 200
        assert response.json()["data"]["employees"][0]["employee_code"] == "0042"

    async def test_missing_columns_return_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        files = sheet(xlsx_bytes([["Code", "Name"], [1, "x"]]))

        response = await preview(client, auth_headers, files)

        assert response.status_code == 400
        assert "Missing columns: Emp Code" in response.json()["error"]["message"]

    async def test_missing_file_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.post(
            "/api/roster/preview", data={"effective_from": "2026-09-01"}, headers=auth_headers
        )

        assert response.status_code == 422
        assert response.json()["error"]["details"][0]["field"] == "body.file"

    async def test_empty_file_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await preview(client, auth_headers, sheet(b"", "roster.xlsx"))

        assert response.status_code == 400
        assert response.json()["error"]["message"] == "The file is empty"

    async def test_non_spreadsheet_upload_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        files = sheet(b"%PDF-1.4", "roster.pdf", "application/pdf")

        response = await preview(client, auth_headers, files)

        assert response.status_code == 400
        assert response.json()["error"]["message"] == "Upload an xlsx or csv file"

    async def test_file_over_the_size_limit_returns_413(
        self, client: httpx.AsyncClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        data = roster_file(default_roster())
        monkeypatch.setattr(settings, "MAX_IMPORT_BYTES", len(data) - 1)

        response = await preview(client, auth_headers, sheet(data))

        assert response.status_code == 413
        assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

    async def test_invalid_effective_date_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        files = sheet(roster_file(default_roster()))

        response = await preview(client, auth_headers, files, effective_from="not-a-date")

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    async def test_requires_token(self, client: httpx.AsyncClient) -> None:
        response = await client.post("/api/roster/preview", json={})

        assert response.status_code == 401


class TestSaveVersion:
    async def test_saves_version_employees_and_audit_event(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        response = await save_roster(client, auth_headers)

        assert response.status_code == 201
        data = response.json()["data"]
        assert data["duplicate"] is False
        assert data["employee_count"] == 5
        assert data["effective_from"] == "2026-09-01"
        employees = await db_conn.fetchval("SELECT count(*) FROM roster_employees")
        assert employees == 5
        action = await db_conn.fetchval("SELECT action FROM audit_events")
        assert action == "roster_version_created"

    async def test_same_file_and_date_returns_200_duplicate(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        first = await save_roster(client, auth_headers)

        second = await save_roster(client, auth_headers)

        assert second.status_code == 200
        assert second.json()["data"]["duplicate"] is True
        assert (
            second.json()["data"]["roster_version_id"] == first.json()["data"]["roster_version_id"]
        )
        assert await db_conn.fetchval("SELECT count(*) FROM roster_versions") == 1
        actions = await db_conn.fetch("SELECT action FROM audit_events ORDER BY created_at")
        assert [row["action"] for row in actions] == [
            "roster_version_created",
            "roster_duplicate_skipped",
        ]

    async def test_same_file_on_a_new_date_creates_a_new_version(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)

        response = await save_roster(client, auth_headers, effective_from=date(2026, 10, 1))

        assert response.status_code == 201

    async def test_issues_do_not_block_and_are_saved_with_the_version(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        response = await save_roster(
            client,
            auth_headers,
            rows=[
                roster_row(1, "A", days=("monday",)),
                roster_row(1, "A", days=("friday",)),
                roster_row(2, "B", None, ()),
            ],
        )

        assert response.status_code == 201
        assert response.json()["data"]["employee_count"] == 2
        issues = json.loads(await db_conn.fetchval("SELECT upload_issues FROM roster_versions"))
        assert [(issue["row"], issue["sheet"]) for issue in issues] == [
            (3, "Sheet"),
            (4, "Sheet"),
            (4, "Sheet"),
        ]

    async def test_new_columns_are_stored_and_returned(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        files = sheet(
            xlsx_bytes(
                [
                    [*ROSTER_HEADERS, "Department", "BU", "Remarks"],
                    [*roster_row(1, "A"), "Engineering", "Digital", "Leave: 3-5 Nov"],
                ]
            )
        )

        saved = await client.post(
            "/api/roster/versions",
            data={"effective_from": "2026-09-01"},
            files=files,
            headers=auth_headers,
        )
        listed = await client.get(
            "/api/roster/employees", params={"as_of": "2026-09-01"}, headers=auth_headers
        )

        assert saved.status_code == 201
        employee = listed.json()["data"]["employees"][0]
        assert employee["department"] == "Engineering"
        assert employee["business_unit"] == "Digital"
        assert employee["remarks"] == "Leave: 3-5 Nov"
        assert employee["source_sheet"] == "Sheet"

    async def test_blank_locations_are_stored_as_null(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        rows = [[1, "A", "M", None, None, "Yes", None, None, None, None]]

        saved = await save_roster(client, auth_headers, rows=rows)
        listed = await client.get(
            "/api/roster/employees", params={"as_of": "2026-09-01"}, headers=auth_headers
        )

        assert saved.status_code == 201
        employee = listed.json()["data"]["employees"][0]
        assert employee["base_location"] is None
        assert employee["office_location"] is None

    async def test_file_with_no_usable_rows_is_rejected(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await save_roster(
            client,
            auth_headers,
            rows=[[3, "C", "M", "K", "O", "Sometimes", None, None, None, None]],
        )

        assert response.status_code == 400
        assert "no usable rows" in response.json()["error"]["message"]


class TestListVersions:
    async def test_lists_versions_with_in_use_flag(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers, file_name="early.xlsx")
        await save_roster(
            client,
            auth_headers,
            rows=default_roster()[:2],
            effective_from=date(2026, 10, 1),
            file_name="later.xlsx",
        )

        response = await client.get("/api/roster/versions", headers=auth_headers)

        body = response.json()
        assert response.status_code == 200
        assert body["total"] == 2
        assert [item["file_name"] for item in body["data"]] == ["later.xlsx", "early.xlsx"]
        assert [item["in_use_today"] for item in body["data"]] == [True, False]
        assert body["data"][0]["created_by"] == "tcg hr"

    async def test_filters_search_sort_and_paginate(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        for month in (8, 9, 10):
            await save_roster(
                client,
                auth_headers,
                effective_from=date(2026, month, 1),
                file_name=f"roster_{month}.xlsx",
            )

        by_date = await client.get(
            "/api/roster/versions",
            params={"sort_by": "effective_from", "sort_order": "a_to_z", "limit": 2, "offset": 1},
            headers=auth_headers,
        )
        ranged = await client.get(
            "/api/roster/versions",
            params={"date_from": "2026-09-01", "date_to": "2026-09-30"},
            headers=auth_headers,
        )
        searched = await client.get(
            "/api/roster/versions", params={"search": "_10"}, headers=auth_headers
        )
        oldest = await client.get(
            "/api/roster/versions", params={"sort_order": "oldest"}, headers=auth_headers
        )

        assert [item["effective_from"] for item in by_date.json()["data"]] == [
            "2026-09-01",
            "2026-10-01",
        ]
        assert by_date.json()["total"] == 3
        assert [item["file_name"] for item in ranged.json()["data"]] == ["roster_9.xlsx"]
        assert [item["file_name"] for item in searched.json()["data"]] == ["roster_10.xlsx"]
        assert oldest.json()["data"][0]["file_name"] == "roster_8.xlsx"

    async def test_offset_past_the_end_returns_empty_page_with_total(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)

        response = await client.get(
            "/api/roster/versions", params={"offset": 5}, headers=auth_headers
        )

        assert response.json()["data"] == []
        assert response.json()["total"] == 1

    async def test_limit_above_100_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/roster/versions", params={"limit": 500}, headers=auth_headers
        )

        assert response.status_code == 422


class TestListEmployees:
    async def test_defaults_to_the_roster_in_use_today(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        saved = (await save_roster(client, auth_headers)).json()["data"]

        response = await client.get("/api/roster/employees", headers=auth_headers)

        body = response.json()
        assert response.status_code == 200
        assert body["data"]["roster_version_id"] == saved["roster_version_id"]
        assert body["total"] == 5
        assert [item["employee_code"] for item in body["data"]["employees"]] == [
            "10001",
            "10002",
            "10003",
            "10004",
            "10005",
        ]

    async def test_filters_and_sorting(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await save_roster(client, auth_headers)

        async def codes(**params: object) -> list[str]:
            response = await client.get(
                "/api/roster/employees", params=params, headers=auth_headers
            )
            assert response.status_code == 200, response.text
            return [item["employee_code"] for item in response.json()["data"]["employees"]]

        assert await codes(search="three") == ["10003"]
        assert await codes(search="1000") == ["10001", "10002", "10003", "10004", "10005"]
        assert await codes(manager_name="manager two") == ["10003", "10004"]
        assert await codes(manager_name="Unassigned") == ["10005"]
        assert await codes(office_day="friday") == ["10003", "10005"]
        assert await codes(not_scheduled="true") == ["10004"]
        assert await codes(not_scheduled="false") == ["10001", "10002", "10003", "10005"]
        assert await codes(sort_by="employee_name", sort_order="a_to_z") == [
            "10005",
            "10004",
            "10001",
            "10003",
            "10002",
        ]
        assert (await codes(sort_order="z_to_a"))[0] == "10005"
        assert (await codes(sort_by="manager_name", sort_order="a_to_z"))[-1] == "10005"

    async def test_as_of_and_version_id_pick_the_right_roster(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        first = (await save_roster(client, auth_headers)).json()["data"]
        await save_roster(
            client,
            auth_headers,
            rows=[roster_row(20001, "New Person")],
            effective_from=date(2026, 10, 1),
        )

        before = await client.get(
            "/api/roster/employees", params={"as_of": "2026-09-15"}, headers=auth_headers
        )
        by_id = await client.get(
            "/api/roster/employees",
            params={"roster_version_id": first["roster_version_id"]},
            headers=auth_headers,
        )
        after = await client.get("/api/roster/employees", headers=auth_headers)

        assert before.json()["total"] == 5
        assert by_id.json()["data"]["roster_version_id"] == first["roster_version_id"]
        assert after.json()["data"]["employees"][0]["employee_code"] == "20001"

    async def test_no_roster_returns_404(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get("/api/roster/employees", headers=auth_headers)

        assert response.status_code == 404

    async def test_unknown_version_returns_404(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/roster/employees",
            params={"roster_version_id": "00000000-0000-0000-0000-000000000000"},
            headers=auth_headers,
        )

        assert response.status_code == 404

    async def test_invalid_version_id_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/roster/employees", params={"roster_version_id": "abc"}, headers=auth_headers
        )

        assert response.status_code == 422


class TestListManagers:
    async def test_lists_managers_with_unassigned(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)

        response = await client.get("/api/roster/managers", headers=auth_headers)

        assert response.json()["data"] == [
            {"manager_name": "Manager One", "employee_count": 2},
            {"manager_name": "Manager Two", "employee_count": 2},
            {"manager_name": "Unassigned", "employee_count": 1},
        ]

    async def test_period_covers_every_version_and_supports_search_and_sort(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)
        await save_roster(
            client,
            auth_headers,
            rows=[roster_row(20001, "New Person", "Manager Three")],
            effective_from=date(2026, 9, 10),
        )

        period = await client.get(
            "/api/roster/managers",
            params={"date_from": "2026-09-07", "date_to": "2026-09-13"},
            headers=auth_headers,
        )
        searched = await client.get(
            "/api/roster/managers",
            params={"date_from": "2026-09-07", "date_to": "2026-09-13", "search": "three"},
            headers=auth_headers,
        )
        by_count = await client.get(
            "/api/roster/managers",
            params={
                "date_from": "2026-09-07",
                "date_to": "2026-09-13",
                "sort_by": "employee_count",
                "sort_order": "z_to_a",
            },
            headers=auth_headers,
        )

        assert period.json()["total"] == 4
        assert [item["manager_name"] for item in searched.json()["data"]] == ["Manager Three"]
        assert by_count.json()["data"][0]["employee_count"] == 2

    async def test_incomplete_or_reversed_period_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        missing = await client.get(
            "/api/roster/managers", params={"date_from": "2026-09-01"}, headers=auth_headers
        )
        reversed_range = await client.get(
            "/api/roster/managers",
            params={"date_from": "2026-09-10", "date_to": "2026-09-01"},
            headers=auth_headers,
        )

        assert missing.status_code == 400
        assert reversed_range.status_code == 400

    async def test_no_roster_returns_empty_list(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get("/api/roster/managers", headers=auth_headers)

        assert response.json()["data"] == []
        assert response.json()["total"] == 0


class TestVersionFile:
    async def test_new_upload_gives_back_the_exact_file(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        original = roster_file(default_roster())
        saved = await client.post(
            "/api/roster/versions",
            data={"effective_from": "2026-09-01"},
            files=sheet(original, "Roster – Sep.xlsx"),
            headers=auth_headers,
        )
        version_id = saved.json()["data"]["roster_version_id"]

        response = await client.get(f"/api/roster/versions/{version_id}/file", headers=auth_headers)

        assert response.status_code == 200
        assert response.content == original
        assert (
            "filename*=UTF-8''Roster%20%E2%80%93%20Sep.xlsx"
            in response.headers["content-disposition"]
        )

    async def test_older_upload_gives_saved_rows_that_upload_again(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        saved = await save_roster(client, auth_headers)
        version_id = saved.json()["data"]["roster_version_id"]
        await db_conn.execute("DELETE FROM roster_files")

        response = await client.get(f"/api/roster/versions/{version_id}/file", headers=auth_headers)
        again = await preview(
            client, auth_headers, sheet(response.content, "again.xlsx"), "2026-09-01"
        )

        assert response.status_code == 200
        assert 'filename="roster_saved_rows.xlsx"' in response.headers["content-disposition"]
        assert again.json()["data"]["employee_count"] == 5
        assert again.json()["data"]["changes"]["changed"] == []
        assert again.json()["data"]["changes"]["added"] == []

    async def test_unknown_version_is_not_found(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/roster/versions/2d4f6a8c-0e1f-4a2b-9c3d-4e5f6a7b8c9d/file",
            headers=auth_headers,
        )

        assert response.status_code == 404
