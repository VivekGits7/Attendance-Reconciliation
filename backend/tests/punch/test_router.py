import asyncpg
import httpx

from tests.factories import (
    CSV_TYPE,
    FRIDAY,
    MONDAY,
    PUNCH_HEADERS,
    SUNDAY,
    TUESDAY,
    csv_bytes,
    default_punches,
    import_punches,
    punch_file,
    punch_row,
    save_roster,
    seed_week,
    sheet,
)

Files = dict[str, tuple[str, bytes, str]]


async def preview(
    client: httpx.AsyncClient, headers: dict[str, str], files: Files
) -> httpx.Response:
    return await client.post("/api/punches/imports/preview", files=files, headers=headers)


class TestPreview:
    async def test_requires_a_saved_roster(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        files = sheet(punch_file(default_punches()))

        response = await preview(client, auth_headers, files)

        assert response.status_code == 400
        assert "Save a roster" in response.json()["error"]["message"]

    async def test_preview_counts_and_unmatched_codes(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)
        files = sheet(punch_file(default_punches()))

        response = await preview(client, auth_headers, files)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["can_import"] is True
        assert data["duplicate_file"] is False
        assert data["source_rows"] == 9
        assert data["records"] == 9
        assert data["merged_rows"] == 0
        assert data["date_from"] == "2026-09-07"
        assert data["date_to"] == "2026-09-13"
        assert data["to_add"] == 9
        assert data["to_skip"] == 0
        assert data["weekend_rows"] == 2
        assert data["single_punch_days"] == 2
        assert data["conflicts"] == []
        assert data["unmatched"] == [
            {"employee_code": "70002", "card_name": "Security Staff", "days": 3}
        ]

    async def test_codes_before_the_first_roster_are_unmatched(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        from datetime import date

        await save_roster(client, auth_headers, effective_from=TUESDAY)
        files = sheet(punch_file([punch_row(10001, MONDAY), punch_row(10001, TUESDAY)]))

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["unmatched"] == [
            {"employee_code": "10001", "card_name": "Card Holder", "days": 1}
        ]
        assert date.fromisoformat(data["date_from"]) == MONDAY

    async def test_preview_shows_conflicts_and_blocks_import(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        changed = [punch_row(10001, MONDAY, "08:00:00", "18:10:00")]
        files = sheet(punch_file(changed), "changed.xlsx")

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["can_import"] is False
        assert data["conflicts"] == [
            {
                "employee_code": "10001",
                "attendance_date": "2026-09-07",
                "saved_first": "2026-09-07T09:05:00",
                "saved_last": "2026-09-07T18:10:00",
                "incoming_first": "2026-09-07T08:00:00",
                "incoming_last": "2026-09-07T18:10:00",
            }
        ]

    async def test_preview_of_imported_file_flags_duplicate(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        files = sheet(punch_file(default_punches()))

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["duplicate_file"] is True
        assert data["can_import"] is False
        assert data["to_skip"] == 9

    async def test_preview_lists_row_errors(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)
        rows = [punch_row(1, MONDAY), [2, "x", 1, MONDAY, None, None]]
        files = sheet(punch_file(rows))

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["can_import"] is False
        assert data["error_count"] == 1
        assert data["errors"][0] == {
            "row": 3,
            "column": "FirstPunch",
            "message": "At least one punch is required",
        }

    async def test_csv_file_is_accepted(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)
        data = csv_bytes(
            [PUNCH_HEADERS, ["10001", "x", "1", "2026-09-07", "2026-09-07 09:00:00", ""]]
        )
        files = sheet(data, "punches.csv", CSV_TYPE)

        response = await preview(client, auth_headers, files)

        assert response.status_code == 200
        assert response.json()["data"]["to_add"] == 1

    async def test_missing_file_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.post("/api/punches/imports/preview", headers=auth_headers)

        assert response.status_code == 422
        assert response.json()["error"]["details"][0]["field"] == "body.file"

    async def test_non_spreadsheet_file_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)

        response = await preview(client, auth_headers, sheet(b"hello", "punches.txt", "text/plain"))

        assert response.status_code == 400
        assert response.json()["error"]["message"] == "Upload an xlsx or csv file"


class TestImport:
    async def test_imports_rows_and_records_audit(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await save_roster(client, auth_headers)

        response = await import_punches(client, auth_headers)

        assert response.status_code == 201
        data = response.json()["data"]
        assert data["added"] == 9
        assert data["skipped"] == 0
        assert data["duplicate"] is False
        assert response.json()["message"] == "9 new records saved, 0 identical records skipped"
        assert await db_conn.fetchval("SELECT count(*) FROM punches") == 9
        friday = await db_conn.fetchrow(
            "SELECT first_punch, last_punch FROM punches WHERE employee_code = '10005'"
        )
        assert friday["last_punch"] is None
        assert friday["first_punch"].date() == FRIDAY
        assert (
            await db_conn.fetchval(
                "SELECT count(*) FROM audit_events WHERE action = 'punch_import_completed'"
            )
            == 1
        )

    async def test_same_file_again_changes_nothing(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await seed_week(client, auth_headers)

        response = await import_punches(client, auth_headers)

        assert response.status_code == 200
        assert response.json()["data"]["duplicate"] is True
        assert response.json()["data"]["added"] == 0
        assert await db_conn.fetchval("SELECT count(*) FROM punch_imports") == 1

    async def test_overlapping_file_skips_identical_days(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        rows = [*default_punches()[:2], punch_row(10003, TUESDAY)]

        response = await import_punches(client, auth_headers, rows=rows, file_name="overlap.xlsx")

        assert response.status_code == 201
        assert response.json()["data"]["added"] == 1
        assert response.json()["data"]["skipped"] == 2

    async def test_conflicting_file_returns_409_and_keeps_audit(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await seed_week(client, auth_headers)
        rows = [punch_row(10001, MONDAY, "07:00:00", "18:10:00"), punch_row(10003, TUESDAY)]

        response = await import_punches(client, auth_headers, rows=rows, file_name="conflict.xlsx")

        assert response.status_code == 409
        assert "Run the preview again" in response.json()["error"]["message"]
        assert (
            await db_conn.fetchval("SELECT count(*) FROM punches WHERE employee_code = '10003'")
            == 0
        )
        blocked = await db_conn.fetchrow(
            "SELECT details FROM audit_events WHERE action = 'punch_import_blocked'"
        )
        assert '"conflicts": 1' in blocked["details"]

    async def test_file_with_errors_is_rejected(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)

        response = await import_punches(
            client, auth_headers, rows=[[1, "x", 1, MONDAY, None, None]]
        )

        assert response.status_code == 400

    async def test_import_without_roster_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await import_punches(client, auth_headers)

        assert response.status_code == 400


class TestLists:
    async def test_lists_imports(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed_week(client, auth_headers)

        response = await client.get(
            "/api/punches/imports",
            params={"date_from": "2020-01-01", "date_to": "2099-01-01", "search": "punch"},
            headers=auth_headers,
        )

        body = response.json()
        assert body["total"] == 1
        assert body["data"][0]["file_name"] == "punches.xlsx"
        assert body["data"][0]["source_rows"] == 9
        assert body["data"][0]["created_by"] == "tcg hr"

        sorted_response = await client.get(
            "/api/punches/imports",
            params={"sort_by": "date_from", "sort_order": "z_to_a"},
            headers=auth_headers,
        )
        assert sorted_response.json()["total"] == 1

    async def test_lists_punches_with_filters(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        seeded = await seed_week(client, auth_headers)

        async def codes(**params: object) -> list[str]:
            response = await client.get("/api/punches", params=params, headers=auth_headers)
            assert response.status_code == 200, response.text
            return [item["employee_code"] for item in response.json()["data"]]

        assert sorted(await codes(employee_code="10001")) == ["10001", "10001"]
        assert await codes(
            date_from="2026-09-11",
            date_to="2026-09-11",
            sort_by="employee_code",
            sort_order="a_to_z",
        ) == ["10005"]
        assert len(await codes(punch_import_id=seeded["punches"]["punch_import_id"])) == 9
        assert await codes(unmatched_only="true") == ["70002", "70002", "70002"]
        assert await codes(search="7000") == ["70002", "70002", "70002"]
        latest = await client.get(
            "/api/punches",
            params={"sort_by": "attendance_date", "sort_order": "z_to_a"},
            headers=auth_headers,
        )
        assert latest.json()["data"][0]["attendance_date"] == SUNDAY.isoformat()

    async def test_punch_list_rejects_reversed_range(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/punches",
            params={"date_from": "2026-09-10", "date_to": "2026-09-01"},
            headers=auth_headers,
        )

        assert response.status_code == 400

    async def test_unmatched_summary(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed_week(client, auth_headers)

        response = await client.get(
            "/api/punches/unmatched",
            params={"date_from": "2026-09-07", "date_to": "2026-09-13", "sort_by": "days"},
            headers=auth_headers,
        )
        default_period = await client.get("/api/punches/unmatched", headers=auth_headers)
        searched = await client.get(
            "/api/punches/unmatched",
            params={"date_from": "2026-09-07", "date_to": "2026-09-13", "search": "999"},
            headers=auth_headers,
        )

        assert response.json()["data"] == [
            {
                "employee_code": "70002",
                "days": 3,
                "first_date": "2026-09-07",
                "last_date": "2026-09-13",
            }
        ]
        assert default_period.status_code == 200
        assert searched.json()["total"] == 0
