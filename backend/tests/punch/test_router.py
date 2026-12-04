import asyncpg
import httpx
import pytest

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
    week_params,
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
        assert data["roster_without_swipes"] == [
            {"employee_code": "10003", "employee_name": "Employee Three"}
        ]

    async def test_date_only_import_counts_as_present_and_keeps_saved_times(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await seed_week(client, auth_headers)
        rows = [punch_row(10001, MONDAY, None, None), punch_row(10003, MONDAY, None, None)]
        files = sheet(punch_file(rows), "dates.xlsx")

        checked = (await preview(client, auth_headers, files)).json()["data"]
        saved = await import_punches(client, auth_headers, rows, "dates.xlsx")

        assert checked["to_add"] == 1
        assert checked["to_update"] == 0
        assert checked["to_skip"] == 1
        assert checked["single_punch_days"] == 0
        assert saved.status_code == 201
        kept = await db_conn.fetchval(
            "SELECT first_punch FROM punches WHERE employee_code = '10001' "
            "AND attendance_date = $1",
            MONDAY,
        )
        assert kept is not None
        assert await db_conn.fetchval(
            "SELECT first_punch IS NULL FROM punches WHERE employee_code = '10003' "
            "AND attendance_date = $1",
            MONDAY,
        )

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

    async def test_preview_shows_saved_and_incoming_times_for_updates(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        changed = [punch_row(10001, MONDAY, "08:00:00", "18:10:00")]
        files = sheet(punch_file(changed), "changed.xlsx")

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["can_import"] is True
        assert data["to_update"] == 1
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
        rows = [punch_row(1, MONDAY), [2, "x", 1, MONDAY, "soon", None]]
        files = sheet(punch_file(rows))

        data = (await preview(client, auth_headers, files)).json()["data"]

        assert data["can_import"] is False
        assert data["error_count"] == 1
        assert data["errors"][0]["row"] == 3
        assert data["errors"][0]["column"] == "FirstPunch"
        assert data["errors"][0]["sheet"] is None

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
    async def test_reimport_restores_missing_days_and_updates_attendance(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await save_roster(client, auth_headers)
        files = sheet(punch_file(default_punches()), "punches.xlsx")
        original = await client.post("/api/punches/imports", files=files, headers=auth_headers)
        assert original.status_code == 201
        await db_conn.execute(
            "DELETE FROM punches WHERE employee_code = $1 AND attendance_date = $2",
            "10001",
            MONDAY,
        )

        before = await client.get(
            "/api/reports/employees/10001/days", params=week_params(), headers=auth_headers
        )
        assert before.json()["data"]["days"][0]["status"] == "absent"
        checked = (await preview(client, auth_headers, files)).json()["data"]
        assert checked["duplicate_file"] is True
        assert checked["can_import"] is True
        assert checked["to_add"] == 1
        assert checked["to_skip"] == 8

        restored = await client.post("/api/punches/imports", files=files, headers=auth_headers)

        assert restored.status_code == 200
        data = restored.json()["data"]
        assert data["duplicate"] is True
        assert data["punch_import_id"] == original.json()["data"]["punch_import_id"]
        assert data["added"] == 1
        assert data["skipped"] == 8
        assert "1 missing records restored" in restored.json()["message"]
        assert await db_conn.fetchval("SELECT count(*) FROM punch_imports") == 1
        assert await db_conn.fetchval("SELECT count(*) FROM punches") == 9
        after = await client.get(
            "/api/reports/employees/10001/days", params=week_params(), headers=auth_headers
        )
        assert after.json()["data"]["days"][0]["status"] == "present"
        repeated = await client.post("/api/punches/imports", files=files, headers=auth_headers)
        assert repeated.json()["data"]["added"] == 0
        assert repeated.json()["data"]["skipped"] == 9
        checked_again = (await preview(client, auth_headers, files)).json()["data"]
        assert checked_again["can_import"] is False
        assert checked_again["to_add"] == 0

    @pytest.mark.parametrize("missing_day", [False, True])
    async def test_reimport_updates_changed_times_and_restores_missing_days(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
        missing_day: bool,
    ) -> None:
        await save_roster(client, auth_headers)
        files = sheet(punch_file(default_punches()), "punches.xlsx")
        original = await client.post("/api/punches/imports", files=files, headers=auth_headers)
        assert original.status_code == 201
        await db_conn.execute(
            "UPDATE punches SET first_punch = first_punch - INTERVAL '1 hour' "
            "WHERE employee_code = $1 AND attendance_date = $2",
            "10001",
            MONDAY,
        )
        if missing_day:
            await db_conn.execute("DELETE FROM punches WHERE employee_code = $1", "10005")

        checked = (await preview(client, auth_headers, files)).json()["data"]
        assert checked["duplicate_file"] is True
        assert checked["can_import"] is True
        assert checked["to_update"] == 1
        assert len(checked["conflicts"]) == 1
        response = await client.post("/api/punches/imports", files=files, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()["data"]["updated"] == 1
        assert response.json()["data"]["added"] == int(missing_day)
        assert response.json()["data"]["skipped"] == (7 if missing_day else 8)
        assert await db_conn.fetchval("SELECT count(*) FROM punches") == 9
        assert await db_conn.fetchval("SELECT count(*) FROM punch_imports") == 1
        first = await db_conn.fetchval(
            "SELECT first_punch FROM punches WHERE employee_code = $1 AND attendance_date = $2",
            "10001",
            MONDAY,
        )
        assert first.hour == 9
        activity = await client.get("/api/activity", headers=auth_headers)
        assert activity.json()["data"][0]["details"]["updated"] == 1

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

    async def test_corrected_file_updates_adds_and_preserves_other_days(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await seed_week(client, auth_headers)
        previous = await db_conn.fetchrow(
            "SELECT * FROM punches WHERE employee_code = $1 AND attendance_date = $2",
            "10001",
            MONDAY,
        )
        rows = [
            punch_row(10001, MONDAY, "07:00:00", None),
            punch_row(10003, TUESDAY),
            default_punches()[2],
        ]

        response = await import_punches(client, auth_headers, rows=rows, file_name="conflict.xlsx")

        assert response.status_code == 201
        assert response.json()["data"]["added"] == 1
        assert response.json()["data"]["updated"] == 1
        assert response.json()["data"]["skipped"] == 1
        assert await db_conn.fetchval("SELECT count(*) FROM punches") == 10
        corrected = await db_conn.fetchrow(
            "SELECT * FROM punches WHERE employee_code = $1 AND attendance_date = $2",
            "10001",
            MONDAY,
        )
        assert corrected["punch_id"] == previous["punch_id"]
        assert corrected["created_at"] == previous["created_at"]
        assert corrected["updated_at"] > previous["updated_at"]
        assert corrected["first_punch"].hour == 7
        assert corrected["last_punch"] is None
        assert str(corrected["punch_import_id"]) == response.json()["data"]["punch_import_id"]
        daily = await client.get(
            "/api/reports/employees/10001/days", params=week_params(), headers=auth_headers
        )
        assert daily.json()["data"]["days"][0]["status"] == "present"

    async def test_invalid_correction_leaves_all_saved_days_unchanged(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await seed_week(client, auth_headers)
        before = await db_conn.fetch("SELECT * FROM punches ORDER BY punch_id")
        rows = [
            punch_row(10001, MONDAY, "07:00:00", "18:00:00"),
            [10003, "x", 1, TUESDAY, "soon", None],
        ]

        response = await import_punches(client, auth_headers, rows=rows, file_name="invalid.xlsx")

        assert response.status_code == 400
        assert await db_conn.fetch("SELECT * FROM punches ORDER BY punch_id") == before
        assert await db_conn.fetchval("SELECT count(*) FROM punch_imports") == 1

    async def test_file_with_errors_is_rejected(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)

        response = await import_punches(
            client, auth_headers, rows=[[1, "x", 1, MONDAY, "soon", None]]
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
                "card_name": "Security Staff",
                "days": 3,
                "first_date": "2026-09-07",
                "last_date": "2026-09-13",
            }
        ]
        assert default_period.status_code == 200
        assert searched.json()["total"] == 0


class TestImportFile:
    async def test_new_upload_gives_back_the_exact_file(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers)
        original = csv_bytes([PUNCH_HEADERS, *default_punches()])
        saved = await client.post(
            "/api/punches/imports",
            files=sheet(original, "swipes.csv", CSV_TYPE),
            headers=auth_headers,
        )
        import_id = saved.json()["data"]["punch_import_id"]

        response = await client.get(f"/api/punches/imports/{import_id}/file", headers=auth_headers)

        assert response.status_code == 200
        assert response.content == original
        assert response.headers["content-type"].startswith(CSV_TYPE)

    async def test_older_upload_gives_saved_rows_that_preview_cleanly(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        data = await seed_week(client, auth_headers)
        import_id = data["punches"]["punch_import_id"]
        await db_conn.execute("DELETE FROM punch_files")

        response = await client.get(f"/api/punches/imports/{import_id}/file", headers=auth_headers)
        again = await client.post(
            "/api/punches/imports/preview",
            files=sheet(response.content, "again.xlsx"),
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert 'filename="punches_saved_rows.xlsx"' in response.headers["content-disposition"]
        assert again.json()["data"]["error_count"] == 0
        assert again.json()["data"]["records"] == data["punches"]["added"]
        assert again.json()["data"]["to_add"] == 0

    async def test_unknown_upload_is_not_found(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/punches/imports/2d4f6a8c-0e1f-4a2b-9c3d-4e5f6a7b8c9d/file",
            headers=auth_headers,
        )

        assert response.status_code == 404
