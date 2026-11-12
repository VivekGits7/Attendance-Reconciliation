import io
import zipfile

import asyncpg
import httpx
from openpyxl import Workbook, load_workbook

from tests.factories import (
    FRIDAY,
    MONDAY,
    ROSTER_HEADERS,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    XLSX_TYPE,
    import_punches,
    punch_row,
    roster_row,
    sheet,
    week_params,
    xlsx_bytes,
)

HEADERS = [*ROSTER_HEADERS, "Department", "Category", "Leader", "Remarks"]


async def seed(client: httpx.AsyncClient, headers: dict) -> None:
    rows = [
        HEADERS,
        [*roster_row(1, "Alice", "Manager One"), "Eng", "Delivery", "Lead", "Leave: 8 Sep"],
        [*roster_row(2, "Bob", "Manager One"), "Eng", "Delivery", "Lead", None],
        [*roster_row(3, "Cara", "Manager Two", ("monday",)), None, None, None, "Asked Rahul"],
        [*roster_row(4, "Dan", "Manager Two", ("tuesday",)), None, None, None, "Remote: Pune"],
        [*roster_row(5, "Eve", None, ()), None, None, None, None],
    ]
    roster = await client.post(
        "/api/roster/versions",
        data={"effective_from": "2026-09-01"},
        files=sheet(xlsx_bytes(rows)),
        headers=headers,
    )
    assert roster.status_code == 201, roster.text
    punches = await import_punches(
        client,
        headers,
        [
            *(punch_row(1, day) for day in (MONDAY, WEDNESDAY, THURSDAY, FRIDAY)),
            punch_row(2, MONDAY),
            punch_row(3, MONDAY),
            punch_row(3, TUESDAY),
            punch_row(70002, MONDAY, name="Security Staff"),
        ],
    )
    assert punches.status_code == 201, punches.text


async def rows(client: httpx.AsyncClient, headers: dict, **params: object) -> dict[str, dict]:
    response = await client.get(
        "/api/reports/employees", params=week_params(**params), headers=headers
    )
    assert response.status_code == 200, response.text
    return {item["employee_code"]: item for item in response.json()["data"]}


async def summary(client: httpx.AsyncClient, headers: dict, **params: object) -> dict:
    response = await client.get(
        "/api/reports/dashboard", params=week_params(**params), headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["summary"]


async def save(client: httpx.AsyncClient, headers: dict) -> str:
    response = await client.post(
        "/api/reports", json={"date_from": "2026-09-07", "date_to": "2026-09-13"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["report_id"]


class TestReconciliation:
    async def test_excused_days_leave_the_denominator(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        data = await rows(client, auth_headers)
        totals = await summary(client, auth_headers)

        assert data["1"]["scheduled_days"] == 4
        assert data["1"]["compliance"] == 100.0
        assert data["1"]["excused_days"] == 1
        assert data["4"]["scheduled_days"] == 0
        assert data["4"]["compliance"] is None
        assert (totals["expected_days"], totals["present_days"]) == (10, 6)
        assert totals["compliance"] == 60.0

    async def test_day_view_shows_the_keyword_and_the_remark(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        response = await client.get(
            "/api/reports/employees/1/days", params=week_params(), headers=auth_headers
        )

        tuesday = response.json()["data"]["days"][1]
        assert tuesday["status"] == "excused"
        assert tuesday["excuse"] == {
            "category": "leave",
            "keyword": "leave",
            "remark": "Leave: 8 Sep",
            "overridden": False,
        }

    async def test_exceptions_are_tagged(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        data = await rows(client, auth_headers)
        totals = await summary(client, auth_headers)

        assert data["1"]["exceptions"] == []
        assert data["2"]["exceptions"] == ["rostered_absent", "low_compliance"]
        assert data["3"]["exceptions"] == ["unrostered_presence", "remark_review"]
        assert data["3"]["unrostered_dates"] == ["2026-09-08"]
        assert data["3"]["review_reason"] == "unrecognized"
        assert data["4"]["exceptions"] == []
        assert data["5"]["exceptions"] == []
        assert (totals["exceptions"], totals["open_items"]) == (4, 1)

    async def test_an_override_changes_the_live_report(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        response = await client.put(
            "/api/remarks/overrides",
            json={
                "roster_month": "2026-09-01",
                "employee_code": "3",
                "category": "other",
                "excused_dates": ["2026-09-07"],
            },
            headers=auth_headers,
        )

        assert response.status_code == 200
        item = (await rows(client, auth_headers))["3"]
        assert item["excused_days"] == 1
        assert item["scheduled_days"] == 0
        assert "remark_review" not in item["exceptions"]

    async def test_a_new_keyword_changes_the_live_report(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        await client.post(
            "/api/remarks/keywords",
            json={"keyword": "Rahul", "category": "other"},
            headers=auth_headers,
        )

        item = (await rows(client, auth_headers))["3"]
        assert item["remark_category"] == "other"
        assert item["review_reason"] is None


class TestFilters:
    async def test_cuts_move_the_kpis_and_the_list(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        totals = await summary(client, auth_headers, department="eng")
        listed = await rows(client, auth_headers, leader="Lead")
        blank = await rows(client, auth_headers, department="Unassigned")

        assert (totals["employees"], totals["expected_days"], totals["present_days"]) == (2, 9, 5)
        assert sorted(listed) == ["1", "2"]
        assert sorted(blank) == ["3", "4", "5"]

    async def test_non_compliance_view_and_exception_filters(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        assert sorted(await rows(client, auth_headers, has_exceptions="true")) == ["2", "3"]
        assert sorted(await rows(client, auth_headers, exception_type="remark_review")) == ["3"]
        assert sorted(await rows(client, auth_headers, action_status="open")) == ["2"]

    async def test_swipe_only_people_appear_only_under_roster_gap(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        everyone = await rows(client, auth_headers)
        gaps = await rows(client, auth_headers, exception_type="roster_gap")
        totals = await summary(client, auth_headers)
        days = await client.get(
            "/api/reports/employees/70002/days", params=week_params(), headers=auth_headers
        )

        assert "70002" not in everyone
        assert totals["employees"] == 5
        assert gaps["70002"]["employee_name"] == "Security Staff"
        assert gaps["70002"]["on_roster"] is False
        assert gaps["70002"]["swipe_days"] == 1
        assert days.json()["data"]["days"][0]["status"] == "not_on_roster"

    async def test_filter_options(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        await seed(client, auth_headers)

        response = await client.get(
            "/api/reports/filter-options", params=week_params(), headers=auth_headers
        )

        data = response.json()["data"]
        assert data["manager_name"] == ["Manager One", "Manager Two", "Unassigned"]
        assert data["department"] == ["Eng", "Unassigned"]
        assert data["leader"] == ["Lead", "Unassigned"]

    async def test_data_errors_come_from_the_upload(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        response = await client.get(
            "/api/reports/data-errors", params=week_params(), headers=auth_headers
        )

        body = response.json()
        assert body["total"] == 2
        assert {item["row"] for item in body["data"]} == {6}
        assert body["data"][0]["sheet"] == "Sheet"

    async def test_monthly_trend_ignores_months_with_no_swipes(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        response = await client.get(
            "/api/reports/monthly-trend",
            params={"months": 2, "date_to": "2026-09-30"},
            headers=auth_headers,
        )

        assert response.json()["data"] == [
            {
                "month": "2026-08-01",
                "expected_days": 0,
                "present_days": 0,
                "compliance": None,
                "change": None,
            },
            {
                "month": "2026-09-01",
                "expected_days": 10,
                "present_days": 6,
                "compliance": 60.0,
                "change": None,
            },
        ]


class TestSavedReport:
    async def test_saved_report_keeps_everything_after_changes(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)
        report_id = await save(client, auth_headers)

        await client.put(
            "/api/remarks/overrides",
            json={"roster_month": "2026-09-01", "employee_code": "3", "category": "not_excused"},
            headers=auth_headers,
        )
        data = await rows(client, auth_headers, report_id=report_id)
        gaps = await rows(client, auth_headers, report_id=report_id, exception_type="roster_gap")
        day = await client.get(
            "/api/reports/employees/1/days", params={"report_id": report_id}, headers=auth_headers
        )
        swipe = await client.get(
            "/api/reports/employees/70002/days",
            params={"report_id": report_id},
            headers=auth_headers,
        )

        assert data["3"]["review_reason"] == "unrecognized"
        assert data["1"]["excused_days"] == 1
        assert data["1"]["department"] == "Eng"
        assert data["2"]["exceptions"] == ["rostered_absent", "low_compliance"]
        assert gaps["70002"]["employee_name"] == "Security Staff"
        assert day.json()["data"]["days"][1]["excuse"]["keyword"] == "leave"
        assert day.json()["data"]["days"][1]["status"] == "excused"
        assert swipe.json()["data"]["days"][0]["status"] == "not_on_roster"


async def download_packs(
    client: httpx.AsyncClient, headers: dict, report_id: str
) -> dict[str, bytes]:
    response = await client.post(f"/api/reports/{report_id}/manager-packs", headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    return {name: archive.read(name) for name in archive.namelist()}


def fill(pack: bytes, *rows_to_add: list[object], action: str | None = None) -> bytes:
    workbook = load_workbook(io.BytesIO(pack))
    summary_sheet = workbook["Summary"]
    if action is not None:
        summary_sheet["H2"] = action
    for row in rows_to_add:
        summary_sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def upload(
    client: httpx.AsyncClient, headers: dict, report_id: str, *files: tuple[str, bytes, str]
) -> httpx.Response:
    return await client.post(
        f"/api/reports/{report_id}/actions/import",
        files=[("files", item) for item in files],
        headers=headers,
    )


class TestManagerPacks:
    async def test_one_file_per_manager_with_exceptions(
        self, client: httpx.AsyncClient, auth_headers: dict, db_conn: asyncpg.Connection
    ) -> None:
        await seed(client, auth_headers)
        report_id = await save(client, auth_headers)

        packs = await download_packs(client, auth_headers, report_id)

        assert sorted(packs) == [
            "manager_pack_manager-one_2026-09-07_2026-09-13.xlsx",
            "manager_pack_manager-two_2026-09-07_2026-09-13.xlsx",
        ]
        workbook = load_workbook(
            io.BytesIO(packs["manager_pack_manager-one_2026-09-07_2026-09-13.xlsx"])
        )
        assert workbook.sheetnames == ["Summary", "Day detail"]
        summary_rows = list(workbook["Summary"].iter_rows(values_only=True))
        assert [row[0] for row in summary_rows[1:]] == ["2"]
        assert summary_rows[1][2:4] == (5, 4)
        assert (
            await db_conn.fetchval(
                "SELECT count(*) FROM audit_events WHERE action = 'manager_packs_exported'"
            )
            == 1
        )

    async def test_filled_pack_closes_the_open_item(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)
        report_id = await save(client, auth_headers)
        packs = await download_packs(client, auth_headers, report_id)
        pack = packs["manager_pack_manager-one_2026-09-07_2026-09-13.xlsx"]

        before = await summary(client, auth_headers, report_id=report_id)
        response = await upload(
            client,
            auth_headers,
            report_id,
            ("one.xlsx", fill(pack, action="Spoke to Bob"), XLSX_TYPE),
        )
        after = await summary(client, auth_headers, report_id=report_id)
        item = (await rows(client, auth_headers, report_id=report_id))["2"]

        assert before["open_items"] == 1
        assert response.status_code == 200
        assert response.json()["data"]["updated"] == 1
        assert after["open_items"] == 0
        assert item["action_taken"] == "Spoke to Bob"
        assert item["needs_action"] is False
        done = await rows(client, auth_headers, report_id=report_id, action_status="done")
        assert sorted(done) == ["2"]

    async def test_a_blank_cell_never_clears_a_saved_action(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)
        report_id = await save(client, auth_headers)
        packs = await download_packs(client, auth_headers, report_id)
        pack = packs["manager_pack_manager-one_2026-09-07_2026-09-13.xlsx"]
        await upload(
            client, auth_headers, report_id, ("a.xlsx", fill(pack, action="Warned"), XLSX_TYPE)
        )

        response = await upload(client, auth_headers, report_id, ("b.xlsx", pack, XLSX_TYPE))

        assert response.json()["data"]["updated"] == 0
        assert response.json()["data"]["blank_rows"] == 1
        item = (await rows(client, auth_headers, report_id=report_id))["2"]
        assert item["action_taken"] == "Warned"

    async def test_unknown_codes_are_listed_and_the_rest_are_saved(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)
        report_id = await save(client, auth_headers)
        packs = await download_packs(client, auth_headers, report_id)
        pack = packs["manager_pack_manager-one_2026-09-07_2026-09-13.xlsx"]
        extra = ["999", "Nobody", 0, 0, None, None, None, "Done", None]

        response = await upload(
            client,
            auth_headers,
            report_id,
            ("one.xlsx", fill(pack, extra, action="Warned"), XLSX_TYPE),
        )

        data = response.json()["data"]
        assert data["updated"] == 1
        assert data["error_count"] == 1
        assert "999" in data["errors"][0]["message"]

    async def test_one_bad_file_saves_nothing(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)
        report_id = await save(client, auth_headers)
        packs = await download_packs(client, auth_headers, report_id)
        pack = packs["manager_pack_manager-one_2026-09-07_2026-09-13.xlsx"]
        wrong = Workbook()
        wrong.active.append(["Something", "Else"])
        buffer = io.BytesIO()
        wrong.save(buffer)

        response = await upload(
            client,
            auth_headers,
            report_id,
            ("good.xlsx", fill(pack, action="Warned"), XLSX_TYPE),
            ("bad.xlsx", buffer.getvalue(), XLSX_TYPE),
        )

        assert response.status_code == 400
        item = (await rows(client, auth_headers, report_id=report_id))["2"]
        assert item["action_taken"] is None

    async def test_unknown_report_and_bad_ids(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        missing = "00000000-0000-0000-0000-000000000000"

        no_report = await client.post(f"/api/reports/{missing}/manager-packs", headers=auth_headers)
        bad_id = await client.post("/api/reports/nope/manager-packs", headers=auth_headers)

        assert no_report.status_code == 404
        assert bad_id.status_code == 400


class TestLeaderSummary:
    async def test_leader_summary_workbook(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        response = await client.post(
            "/api/reports/export",
            json=week_params(format="xlsx", view="leader_summary"),
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert 'filename="leader-summary_' in response.headers["content-disposition"]
        workbook = load_workbook(io.BytesIO(response.content))
        assert workbook.sheetnames == [
            "Summary",
            "Compliance by manager",
            "Compliance by category",
            "Repeat cases",
            "Top non-compliant teams",
            "Month on month",
        ]

    async def test_leader_summary_has_no_pdf(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.post(
            "/api/reports/export",
            json=week_params(format="pdf", view="leader_summary"),
            headers=auth_headers,
        )

        assert response.status_code == 400

    async def test_full_export_follows_the_new_filters(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        response = await client.post(
            "/api/reports/export",
            json=week_params(format="xlsx", department="Eng", has_exceptions=True),
            headers=auth_headers,
        )

        workbook = load_workbook(io.BytesIO(response.content))
        employees = list(workbook["Employees"].iter_rows(values_only=True))
        assert [row[0] for row in employees[1:]] == ["2"]
        data_errors = list(workbook["Data errors"].iter_rows(values_only=True))
        assert len(data_errors) == 3
        gaps = list(workbook["Roster gaps"].iter_rows(values_only=True))
        assert gaps[1:] == []

    async def test_manager_export_keeps_only_that_team(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed(client, auth_headers)

        everyone = await client.post(
            "/api/reports/export", json=week_params(format="xlsx"), headers=auth_headers
        )
        manager = await client.post(
            "/api/reports/export",
            json=week_params(format="xlsx", manager_name="Manager One"),
            headers=auth_headers,
        )

        full = load_workbook(io.BytesIO(everyone.content))
        assert "Data errors" in full.sheetnames
        assert ("70002", "Swipes, not on the roster") in [
            (row[0], row[3]) for row in full["Roster gaps"].iter_rows(values_only=True)
        ]
        team = load_workbook(io.BytesIO(manager.content))
        assert "Data errors" not in team.sheetnames
        assert list(team["Roster gaps"].iter_rows(values_only=True))[1:] == []
