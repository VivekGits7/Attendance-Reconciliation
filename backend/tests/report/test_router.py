import io
from datetime import date

import asyncpg
import httpx
import pytest
from openpyxl import load_workbook

from app.common.dates import last_complete_month, local_today
from app.report.utils import EMPLOYEE_HEADERS
from tests.factories import (
    PUNCH_HEADERS,
    ROSTER_HEADERS,
    TUESDAY,
    XLSX_TYPE,
    csv_sections,
    import_punches,
    punch_row,
    save_roster,
    seed_week,
    sheet,
    week_params,
)


async def get(
    client: httpx.AsyncClient, path: str, headers: dict, **params: object
) -> httpx.Response:
    return await client.get(path, params=params, headers=headers)


async def save_report(client: httpx.AsyncClient, headers: dict, **body: object) -> httpx.Response:
    payload = {"date_from": "2026-09-07", "date_to": "2026-09-13", **body}
    return await client.post("/api/reports", json=payload, headers=headers)


class TestDashboard:
    async def test_live_week_numbers(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed_week(client, auth_headers)

        response = await get(client, "/api/reports/dashboard", auth_headers, **week_params())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["period"] == {
            "date_from": "2026-09-07",
            "date_to": "2026-09-13",
            "report_id": None,
            "label": None,
        }
        assert data["summary"] == {
            "compliance": 40.0,
            "expected_days": 10,
            "present_days": 4,
            "absent_days": 6,
            "excused_days": 0,
            "extra_days": 1,
            "employees": 5,
            "ranked_employees": 4,
            "needs_attention": 2,
            "absent_all_days": 1,
            "not_scheduled": 1,
            "reviewed": 0,
            "exceptions": 6,
            "open_items": 2,
            "exception_counts": {
                "rostered_absent": 2,
                "unrostered_presence": 1,
                "low_compliance": 2,
                "repeat": 0,
                "roster_gap": 2,
                "remark_review": 0,
            },
        }
        assert [(item["rank"], item["employee_code"]) for item in data["top"]] == [
            (1, "10002"),
            (1, "10005"),
            (3, "10001"),
            (4, "10003"),
        ]
        assert [item["employee_code"] for item in data["bottom"]] == [
            "10003",
            "10001",
            "10002",
            "10005",
        ]
        assert data["top"][1]["manager_name"] == "Unassigned"
        assert data["weekly_trend"] == [
            {
                "week_start": "2026-09-07",
                "week_end": "2026-09-13",
                "expected_days": 10,
                "present_days": 4,
                "compliance": 40.0,
            }
        ]
        assert data["notes"] == {"holidays": [], "unmatched_codes": 1, "roster_without_punches": 1}

    async def test_manager_filter_and_holidays(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        await client.post(
            "/api/holidays",
            json={"holiday_date": "2026-09-09", "description": "Festival"},
            headers=auth_headers,
        )

        manager = await get(
            client,
            "/api/reports/dashboard",
            auth_headers,
            **week_params(manager_name="Manager One"),
        )
        everyone = await get(client, "/api/reports/dashboard", auth_headers, **week_params())

        assert manager.json()["data"]["summary"]["compliance"] == 100.0
        assert manager.json()["data"]["summary"]["employees"] == 2
        summary = everyone.json()["data"]["summary"]
        assert (summary["expected_days"], summary["present_days"]) == (8, 4)
        assert everyone.json()["data"]["notes"]["holidays"] == [
            {"holiday_date": "2026-09-09", "description": "Festival"}
        ]

    async def test_defaults_to_last_full_month(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await save_roster(client, auth_headers, effective_from=date(2026, 1, 1))
        start, end = last_complete_month(local_today())

        response = await get(client, "/api/reports/dashboard", auth_headers)

        assert response.status_code == 200
        assert response.json()["data"]["period"]["date_from"] == start.isoformat()
        assert response.json()["data"]["period"]["date_to"] == end.isoformat()

    async def test_bad_periods_return_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        no_roster = await get(client, "/api/reports/dashboard", auth_headers, **week_params())
        await save_roster(client, auth_headers)
        half = await get(client, "/api/reports/dashboard", auth_headers, date_from="2026-09-07")
        reversed_range = await get(
            client,
            "/api/reports/dashboard",
            auth_headers,
            date_from="2026-09-13",
            date_to="2026-09-07",
        )
        too_long = await get(
            client,
            "/api/reports/dashboard",
            auth_headers,
            date_from="2026-09-01",
            date_to="2027-09-30",
        )

        assert no_roster.status_code == 200
        assert no_roster.json()["data"]["summary"]["employees"] == 0
        assert no_roster.json()["data"]["summary"]["compliance"] is None
        assert half.status_code == 400
        assert reversed_range.status_code == 400
        assert too_long.status_code == 400

    async def test_unknown_saved_report_returns_404(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await get(
            client,
            "/api/reports/dashboard",
            auth_headers,
            report_id="00000000-0000-0000-0000-000000000000",
        )

        assert response.status_code == 404

    async def test_requires_token(self, client: httpx.AsyncClient) -> None:
        response = await client.get("/api/reports/dashboard")

        assert response.status_code == 401


class TestEmployeeRows:
    async def test_rows_filters_sorting_and_paging(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        async def codes(**params: object) -> list[str]:
            response = await get(
                client, "/api/reports/employees", auth_headers, **week_params(**params)
            )
            assert response.status_code == 200, response.text
            return [item["employee_code"] for item in response.json()["data"]]

        first = (await get(client, "/api/reports/employees", auth_headers, **week_params())).json()
        assert first["total"] == 5
        assert first["data"][0] == {
            "employee_code": "10001",
            "employee_name": "Employee One",
            "manager_name": "Manager One",
            "scheduled_days": 2,
            "recorded_days": 1,
            "missed_days": 1,
            "compliance": 50.0,
            "finding": "some_missed",
            "missed_dates": ["2026-09-09"],
            "review": None,
            "exceptions": ["rostered_absent", "low_compliance"],
            "on_roster": True,
            "swipe_days": 2,
            "excused_days": 0,
            "unrostered_dates": [],
            "leader": None,
            "department": None,
            "category": None,
            "business_unit": None,
            "level": None,
            "office_location": "Kolkata Office",
            "remark": None,
            "remark_category": None,
            "remark_keyword": None,
            "review_reason": None,
            "action_taken": None,
            "action_remarks": None,
            "needs_action": True,
        }
        assert await codes(finding="absent_all_days") == ["10003"]
        assert await codes(finding="not_scheduled") == ["10004"]
        assert await codes(needs_attention="true") == ["10001", "10003"]
        assert await codes(needs_attention="false") == ["10002", "10004", "10005"]
        assert await codes(search="five") == ["10005"]
        assert await codes(search="10002") == ["10002"]
        assert await codes(manager_name="Unassigned") == ["10005"]
        assert await codes(sort_by="compliance", sort_order="z_to_a") == [
            "10002",
            "10005",
            "10001",
            "10003",
            "10004",
        ]
        assert await codes(sort_by="compliance", sort_order="a_to_z") == [
            "10003",
            "10001",
            "10002",
            "10005",
            "10004",
        ]
        assert (await codes(sort_by="missed_days", sort_order="latest"))[:2] == ["10003", "10001"]
        assert (await codes(sort_by="employee_name"))[0] == "10005"
        assert (await codes(sort_by="manager_name"))[-1] == "10005"
        assert await codes(limit=2, offset=2) == ["10003", "10004"]

    async def test_reviewed_filter_needs_saved_report(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await get(
            client, "/api/reports/employees", auth_headers, **week_params(reviewed="true")
        )

        assert response.status_code == 400


class TestEmployeeDays:
    async def test_live_day_by_day(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed_week(client, auth_headers)

        response = await get(
            client, "/api/reports/employees/ 10001 /days", auth_headers, **week_params()
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert (data["scheduled_days"], data["recorded_days"], data["compliance"]) == (2, 1, 50.0)
        assert [day["status"] for day in data["days"]] == [
            "present",
            "not_scheduled",
            "absent",
            "not_scheduled",
            "not_scheduled",
            "weekend",
            "weekend",
        ]
        assert data["days"][0]["first_punch"] == "2026-09-07T09:05:00"
        assert data["days"][0]["weekday"] == "monday"
        assert data["days"][5]["first_punch"] == "2026-09-12T10:00:00"

    async def test_code_with_no_roster_row_or_swipes_returns_404(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await get(
            client, "/api/reports/employees/99999/days", auth_headers, **week_params()
        )

        assert response.status_code == 404


class TestManagers:
    async def test_manager_compliance_ranks(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await get(client, "/api/reports/managers", auth_headers, **week_params())
        by_compliance = await get(
            client,
            "/api/reports/managers",
            auth_headers,
            **week_params(sort_by="compliance", sort_order="z_to_a"),
        )
        searched = await get(
            client, "/api/reports/managers", auth_headers, **week_params(search="two")
        )

        assert response.json()["data"] == [
            {
                "rank": 2,
                "manager_name": "Manager One",
                "employees": 2,
                "expected_days": 4,
                "present_days": 3,
                "absent_days": 1,
                "compliance": 75.0,
                "needs_attention": 1,
            },
            {
                "rank": 3,
                "manager_name": "Manager Two",
                "employees": 2,
                "expected_days": 5,
                "present_days": 0,
                "absent_days": 5,
                "compliance": 0.0,
                "needs_attention": 1,
            },
            {
                "rank": 1,
                "manager_name": "Unassigned",
                "employees": 1,
                "expected_days": 1,
                "present_days": 1,
                "absent_days": 0,
                "compliance": 100.0,
                "needs_attention": 0,
            },
        ]
        assert [item["manager_name"] for item in by_compliance.json()["data"]] == [
            "Unassigned",
            "Manager One",
            "Manager Two",
        ]
        assert [item["manager_name"] for item in searched.json()["data"]] == ["Manager Two"]


class TestSavedReports:
    async def test_saved_report_is_a_frozen_snapshot(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await seed_week(client, auth_headers)
        saved = await save_report(client, auth_headers)
        report_id = saved.json()["data"]["report_id"]
        await import_punches(
            client,
            auth_headers,
            rows=[punch_row(10003, TUESDAY)],
            file_name="late.xlsx",
        )

        live = await get(client, "/api/reports/dashboard", auth_headers, **week_params())
        frozen = await get(client, "/api/reports/dashboard", auth_headers, report_id=report_id)
        frozen_days = await get(
            client, "/api/reports/employees/10003/days", auth_headers, report_id=report_id
        )

        assert saved.status_code == 201
        assert saved.json()["data"]["label"] == "2026-09-07 to 2026-09-13"
        assert saved.json()["data"]["compliance"] == 40.0
        assert live.json()["data"]["summary"]["compliance"] == 50.0
        assert frozen.json()["data"]["summary"]["compliance"] == 40.0
        assert frozen.json()["data"]["period"]["label"] == "2026-09-07 to 2026-09-13"
        tuesday = frozen_days.json()["data"]["days"][1]
        assert tuesday["status"] == "absent"
        assert tuesday["first_punch"] is None
        assert tuesday["last_punch"] is None
        assert await db_conn.fetchval("SELECT count(*) FROM report_employees") == 5

    async def test_saved_report_freezes_unmatched_card_codes(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        report_id = (await save_report(client, auth_headers)).json()["data"]["report_id"]
        await import_punches(
            client,
            auth_headers,
            rows=[punch_row(80000, TUESDAY, name="Visitor")],
            file_name="visitor.xlsx",
        )

        live = await get(client, "/api/reports/dashboard", auth_headers, **week_params())
        frozen = await get(client, "/api/reports/dashboard", auth_headers, report_id=report_id)

        assert live.json()["data"]["notes"]["unmatched_codes"] == 2
        assert frozen.json()["data"]["notes"]["unmatched_codes"] == 1

    async def test_older_saved_reports_fall_back_to_live_punch_times(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict,
        db_conn: asyncpg.Connection,
    ) -> None:
        await seed_week(client, auth_headers)
        report_id = (await save_report(client, auth_headers)).json()["data"]["report_id"]
        await db_conn.execute("UPDATE report_employees SET punch_times = NULL")
        await db_conn.execute("UPDATE reports SET unmatched_codes = NULL")
        await import_punches(
            client, auth_headers, rows=[punch_row(10003, TUESDAY)], file_name="late.xlsx"
        )

        days = await get(
            client, "/api/reports/employees/10003/days", auth_headers, report_id=report_id
        )
        dashboard = await get(client, "/api/reports/dashboard", auth_headers, report_id=report_id)

        tuesday = days.json()["data"]["days"][1]
        assert tuesday["status"] == "absent"
        assert tuesday["first_punch"] == "2026-09-08T09:00:00"
        assert dashboard.json()["data"]["notes"]["unmatched_codes"] == 1

    async def test_custom_label_and_list(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        await save_report(client, auth_headers, label="  Week   37 ")

        response = await get(client, "/api/reports", auth_headers)
        filtered = await get(
            client, "/api/reports", auth_headers, search="37", date_from="2026-09-10"
        )
        outside = await get(client, "/api/reports", auth_headers, date_to="2026-09-01")
        by_period = await get(
            client, "/api/reports", auth_headers, sort_by="date_from", sort_order="a_to_z"
        )

        item = response.json()["data"][0]
        assert item["label"] == "Week 37"
        assert (item["employees"], item["expected_days"], item["present_days"]) == (5, 10, 4)
        assert (item["reviewed"], item["needs_attention"], item["created_by"]) == (0, 2, "tcg hr")
        assert item["compliance"] == 40.0
        assert filtered.json()["total"] == 1
        assert outside.json()["total"] == 0
        assert by_period.json()["total"] == 1

    async def test_saving_without_roster_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await save_report(client, auth_headers)

        assert response.status_code == 400

    async def test_list_rejects_reversed_range(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await get(
            client, "/api/reports", auth_headers, date_from="2026-09-10", date_to="2026-09-01"
        )

        assert response.status_code == 400

    async def test_saved_report_keeps_the_screen_view(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await seed_week(client, auth_headers)
        view = {
            "period.leader": "Leader D",
            "employees.finding": "rostered_absent",
            "employees.action_status": "open",
            "employees.search": "Employee",
            "employees.sort_by": "missed_days",
            "employees.sort_order": "z_to_a",
            "trend": "monthly",
        }

        saved = await save_report(client, auth_headers, view=view)
        await db_conn.execute(
            "INSERT INTO reports (label, date_from, date_to, created_by) "
            "SELECT 'Older', date_from, date_to, created_by FROM reports"
        )
        listed = await get(client, "/api/reports", auth_headers, sort_order="a_to_z")

        assert saved.json()["data"]["view"] == view
        by_label = {item["label"]: item["view"] for item in listed.json()["data"]}
        assert by_label["2026-09-07 to 2026-09-13"] == view
        assert by_label["Older"] == {}

    @pytest.mark.parametrize(
        "view",
        [{"period.report_id; DROP": "x"}, {"other": "x"}, {"trend": "x" * 501}],
    )
    async def test_saved_report_rejects_unknown_view_settings(
        self, client: httpx.AsyncClient, auth_headers: dict, view: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await save_report(client, auth_headers, view=view)

        assert response.status_code == 422


class TestReviews:
    async def test_review_flow(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed_week(client, auth_headers)
        report_id = (await save_report(client, auth_headers)).json()["data"]["report_id"]
        path = f"/api/reports/{report_id}/employees/10003/review"

        marked = await client.patch(
            path, json={"reviewed": True, "note": " Client visit "}, headers=auth_headers
        )
        undone = await client.patch(path, json={"reviewed": False}, headers=auth_headers)
        again = await client.patch(path, json={"reviewed": True}, headers=auth_headers)
        dashboard = await get(client, "/api/reports/dashboard", auth_headers, report_id=report_id)
        reviewed_rows = await get(
            client, "/api/reports/employees", auth_headers, report_id=report_id, reviewed="true"
        )
        all_rows = await get(client, "/api/reports/employees", auth_headers, report_id=report_id)

        assert marked.status_code == 200
        assert marked.json()["data"]["note"] == "Client visit"
        assert marked.json()["data"]["reviewed_by"] == "tcg hr"
        assert undone.json()["data"]["reviewed"] is False
        assert undone.json()["data"]["note"] == "Client visit"
        assert again.json()["data"]["reviewed"] is True
        assert dashboard.json()["data"]["summary"]["reviewed"] == 1
        assert [row["employee_code"] for row in reviewed_rows.json()["data"]] == ["10003"]
        review = next(row for row in all_rows.json()["data"] if row["employee_code"] == "10003")[
            "review"
        ]
        assert review["reviewed"] is True
        assert review["note"] == "Client visit"
        assert review["reviewed_at"] is not None

    async def test_review_errors(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed_week(client, auth_headers)
        report_id = (await save_report(client, auth_headers)).json()["data"]["report_id"]

        bad_id = await client.patch(
            "/api/reports/nope/employees/10003/review",
            json={"reviewed": True},
            headers=auth_headers,
        )
        missing_report = await client.patch(
            "/api/reports/00000000-0000-0000-0000-000000000000/employees/10003/review",
            json={"reviewed": True},
            headers=auth_headers,
        )
        missing_employee = await client.patch(
            f"/api/reports/{report_id}/employees/99999/review",
            json={"reviewed": True},
            headers=auth_headers,
        )
        long_note = await client.patch(
            f"/api/reports/{report_id}/employees/10003/review",
            json={"reviewed": True, "note": "x" * 2001},
            headers=auth_headers,
        )

        assert bad_id.status_code == 400
        assert missing_report.status_code == 404
        assert missing_employee.status_code == 404
        assert long_note.status_code == 422


class TestExport:
    async def test_xlsx_export_downloads_the_workbook(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await seed_week(client, auth_headers)

        response = await client.post(
            "/api/reports/export", json=week_params(format="xlsx"), headers=auth_headers
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == XLSX_TYPE
        assert response.headers["content-disposition"] == (
            'attachment; filename="attendance_2026-09-07_2026-09-13.xlsx"'
        )
        assert response.headers["cache-control"] == "no-store"
        workbook = load_workbook(io.BytesIO(response.content))
        assert workbook.sheetnames == [
            "Summary",
            "Exceptions",
            "Employees",
            "Compliance by manager",
            "Compliance trend",
            "Remarks",
            "Holidays",
            "Missed dates",
            "Daily attendance",
            "Roster gaps",
            "Data errors",
        ]
        daily = list(workbook["Daily attendance"].iter_rows(values_only=True))
        assert len(daily) == 1 + 5 * 7
        assert (
            await db_conn.fetchval(
                "SELECT count(*) FROM audit_events WHERE action = 'report_exported'"
            )
            == 1
        )

    async def test_csv_export_stacks_every_section(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await client.post(
            "/api/reports/export", json=week_params(format="csv"), headers=auth_headers
        )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert response.headers["content-disposition"] == (
            'attachment; filename="attendance_2026-09-07_2026-09-13.csv"'
        )
        sections = csv_sections(response.content)
        assert sections["Employees"][0] == EMPLOYEE_HEADERS
        assert len(sections["Employees"]) == 6
        assert len(sections["Daily attendance"]) == 1 + 5 * 7
        assert sections["Exceptions"][0] == ["Exception", "People"]

    async def test_manager_csv_export_for_attention_only(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await client.post(
            "/api/reports/export",
            json=week_params(manager_name="Manager One", needs_attention_only=True, format="csv"),
            headers=auth_headers,
        )

        name = "attendance_2026-09-07_2026-09-13_manager-one_needs-attention.csv"
        assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
        sections = csv_sections(response.content)
        assert [row[0] for row in sections["Employees"][1:]] == ["10001"]
        summary = {row[0]: row[1] for row in sections["Summary"][1:]}
        assert summary["Employees rostered"] == "2"
        assert summary["Employees listed"] == "1"

    async def test_export_lists_every_screen_selection(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        response = await client.post(
            "/api/reports/export",
            json=week_params(
                format="csv",
                search="one",
                has_exceptions=True,
                exception_type="rostered_absent",
                action_status="open",
                sort_by="compliance",
                trend_view="monthly",
            ),
            headers=auth_headers,
        )

        sections = csv_sections(response.content)
        summary = {row[0]: row[1] for row in sections["Summary"][1:]}
        assert summary["Search"] == "one"
        assert summary["Showing"] == "Non-compliance"
        assert summary["Exception"] == "Rostered but absent"
        assert summary["Action state"] == "Open items"
        assert summary["Leader"] == "All leaders"
        assert summary["Sorted by"] == "Compliance, ascending"
        assert summary["Trend"] == "Month"
        assert sections["Compliance trend"][0][0] == "Month"

    async def test_export_follows_the_table_filters(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)

        searched = await client.post(
            "/api/reports/export",
            json=week_params(format="csv", search="two"),
            headers=auth_headers,
        )
        ordered = await client.post(
            "/api/reports/export",
            json=week_params(format="csv", sort_by="employee_code", sort_order="z_to_a"),
            headers=auth_headers,
        )
        by_finding = await client.post(
            "/api/reports/export",
            json=week_params(format="csv", finding="not_scheduled"),
            headers=auth_headers,
        )

        searched_rows = csv_sections(searched.content)["Employees"][1:]
        assert [row[0] for row in searched_rows] == ["10002"]
        assert {row[0] for row in csv_sections(searched.content)["Daily attendance"][1:]} == {
            "10002"
        }
        assert [row[0] for row in csv_sections(ordered.content)["Employees"][1:]] == [
            "10005",
            "10004",
            "10003",
            "10002",
            "10001",
        ]
        assert [row[0] for row in csv_sections(by_finding.content)["Employees"][1:]] == ["10004"]

    async def test_pdf_is_the_default_format(
        self, client: httpx.AsyncClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        await seed_week(client, auth_headers)
        printed: list[str] = []

        async def fake_render(html: str, timeout_seconds: int) -> bytes:
            printed.append(html)
            return b"%PDF-1.7 fake"

        monkeypatch.setattr("app.report.service.render_pdf", fake_render)

        response = await client.post(
            "/api/reports/export",
            json=week_params(search="one"),
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"] == (
            'attachment; filename="attendance_2026-09-07_2026-09-13.pdf"'
        )
        assert response.content == b"%PDF-1.7 fake"
        assert '<td class="person"><strong>Employee One</strong>' in printed[0]
        assert '<td class="person"><strong>Employee Two</strong>' not in printed[0]
        assert "<dt>Search</dt><dd>one</dd>" in printed[0]
        assert "<dt>Leader</dt><dd>All leaders</dd>" in printed[0]
        assert "<dt>Trend</dt><dd>Week</dd>" in printed[0]

    async def test_pdf_printer_failure_returns_503(
        self, client: httpx.AsyncClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        await seed_week(client, auth_headers)

        async def broken_render(html: str, timeout_seconds: int) -> bytes:
            raise RuntimeError("chromium missing")

        monkeypatch.setattr("app.report.service.render_pdf", broken_render)

        response = await client.post(
            "/api/reports/export", json=week_params(format="pdf"), headers=auth_headers
        )

        assert response.status_code == 503
        assert "chromium" not in response.text

    async def test_saved_report_export_includes_reviews(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_week(client, auth_headers)
        report_id = (await save_report(client, auth_headers)).json()["data"]["report_id"]
        await client.patch(
            f"/api/reports/{report_id}/employees/10003/review",
            json={"reviewed": True, "note": "Checked"},
            headers=auth_headers,
        )

        response = await client.post(
            "/api/reports/export",
            json={"report_id": report_id, "format": "csv"},
            headers=auth_headers,
        )
        reviewed_only = await client.post(
            "/api/reports/export",
            json={"report_id": report_id, "format": "csv", "reviewed": True},
            headers=auth_headers,
        )

        rows = {row[0]: row for row in csv_sections(response.content)["Employees"][1:]}
        assert rows["10003"][13:15] == ["Yes", "Checked"]
        assert rows["10001"][13] == "No"
        assert [row[0] for row in csv_sections(reviewed_only.content)["Employees"][1:]] == ["10003"]

    async def test_export_without_roster_is_an_empty_report(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.post(
            "/api/reports/export", json=week_params(format="csv"), headers=auth_headers
        )

        assert response.status_code == 200
        assert csv_sections(response.content)["Employees"] == [EMPLOYEE_HEADERS]

    async def test_saving_without_a_roster_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await save_report(client, auth_headers)

        assert response.status_code == 400
        assert "No roster covers" in response.json()["error"]["message"]


def filled_template(content: bytes) -> bytes:
    workbook = load_workbook(io.BytesIO(content))
    upload = workbook.worksheets[0]
    examples = list(upload.iter_rows(min_row=2, values_only=True))
    for code, *rest in examples:
        upload.append([code.removeprefix("e.g. "), *rest])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def download_template(
    client: httpx.AsyncClient, headers: dict, source: str
) -> httpx.Response:
    return await client.get("/api/reports/templates", params={"source": source}, headers=headers)


class TestImportTemplate:
    async def test_roster_template_shows_example_rows_under_the_header(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await download_template(client, auth_headers, "roster")

        assert response.status_code == 200
        assert response.headers["content-type"] == XLSX_TYPE
        assert response.headers["content-disposition"] == (
            'attachment; filename="roster_template.xlsx"'
        )
        workbook = load_workbook(io.BytesIO(response.content))
        assert workbook.sheetnames == ["Roster", "How to fill"]
        upload = workbook["Roster"]
        headers = [cell.value for cell in upload[1]]
        assert headers[: len(ROSTER_HEADERS)] == ROSTER_HEADERS
        assert headers[len(ROSTER_HEADERS) :] == [
            "Leader",
            "Department",
            "Category",
            "BU",
            "Level",
            "Remarks",
        ]
        assert upload.max_row == 4
        assert all(str(row[0].value).startswith("e.g. ") for row in upload.iter_rows(min_row=2))

    async def test_punch_template_headers_match_the_import(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await download_template(client, auth_headers, "punches")

        assert response.status_code == 200
        assert response.headers["content-disposition"] == (
            'attachment; filename="access_card_records_template.xlsx"'
        )
        workbook = load_workbook(io.BytesIO(response.content))
        assert workbook.sheetnames == ["Card records", "How to fill"]
        assert [cell.value for cell in workbook["Card records"][1]] == PUNCH_HEADERS
        assert workbook["Card records"]["A2"].value == "e.g. 10001"

    async def test_filled_templates_pass_the_real_imports(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        roster = filled_template((await download_template(client, auth_headers, "roster")).content)
        punches = filled_template(
            (await download_template(client, auth_headers, "punches")).content
        )

        saved = await client.post(
            "/api/roster/versions",
            data={"effective_from": "2026-09-01"},
            files=sheet(roster, "roster_template.xlsx"),
            headers=auth_headers,
        )
        preview = await client.post(
            "/api/punches/imports/preview",
            files=sheet(punches, "access_card_records_template.xlsx"),
            headers=auth_headers,
        )

        assert saved.status_code == 201
        assert saved.json()["data"]["employee_count"] == 3
        assert preview.status_code == 200
        data = preview.json()["data"]
        assert data["can_import"] is True
        assert data["error_count"] == 0
        assert data["source_rows"] == 3

    async def test_untouched_template_imports_nothing(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        roster = (await download_template(client, auth_headers, "roster")).content

        response = await client.post(
            "/api/roster/versions",
            data={"effective_from": "2026-09-01"},
            files=sheet(roster, "roster_template.xlsx"),
            headers=auth_headers,
        )

        assert response.status_code == 400
        assert response.json()["error"]["message"] == "The roster has no employee records"

    async def test_unknown_source_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await download_template(client, auth_headers, "payroll")

        assert response.status_code == 422

    async def test_requires_sign_in(self, client: httpx.AsyncClient) -> None:
        response = await download_template(client, {}, "roster")

        assert response.status_code == 401
