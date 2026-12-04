import json
import uuid
from datetime import date

import asyncpg

from app.common.enums import SortOrder
from app.common.query import SqlFilter, created_order, paginate, search_pattern
from app.database import execute_query, execute_query_one
from app.report.enums import SavedReportSortBy
from app.report.utils import (
    EmployeeResult,
    PunchTimes,
    dump_excused,
    dump_punch_times,
    dump_swipe_only,
)

SORT_COLUMNS = {
    SavedReportSortBy.CREATED_AT: "r.created_at",
    SavedReportSortBy.DATE_FROM: "r.date_from",
}


class Report:
    def __init__(self, **kwargs: object) -> None:
        self.report_id = kwargs.get("report_id")
        self.label = kwargs.get("label")
        self.date_from = kwargs.get("date_from")
        self.date_to = kwargs.get("date_to")
        self.holidays = kwargs.get("holidays")
        self.unmatched_codes = kwargs.get("unmatched_codes")
        self.swipe_only = kwargs.get("swipe_only")
        self.rules_version = kwargs.get("rules_version")
        self.view = kwargs.get("view")
        self.created_by = kwargs.get("created_by")
        self.created_by_name = kwargs.get("created_by_name")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")
        self.employees = kwargs.get("employees")
        self.expected_days = kwargs.get("expected_days")
        self.present_days = kwargs.get("present_days")
        self.reviewed = kwargs.get("reviewed")
        self.needs_attention = kwargs.get("needs_attention")

    @property
    def holiday_list(self) -> list[tuple[date, str]]:
        raw = self.holidays
        items = json.loads(raw) if isinstance(raw, str) else (raw or [])
        return [
            (date.fromisoformat(item["holiday_date"]), str(item["description"])) for item in items
        ]

    @property
    def view_settings(self) -> dict[str, str]:
        raw = self.view
        return json.loads(raw) if isinstance(raw, str) else dict(raw or {})  # type: ignore[call-overload]

    @classmethod
    async def find_by_id(cls, report_id: uuid.UUID) -> "Report | None":
        result = await execute_query_one("SELECT * FROM reports WHERE report_id = $1", report_id)
        return cls(**dict(result)) if result else None

    @classmethod
    async def create(
        cls,
        connection: asyncpg.Connection,
        label: str,
        date_from: date,
        date_to: date,
        holidays: list[tuple[date, str]],
        unmatched_codes: int,
        swipe_only: list[EmployeeResult],
        view: dict[str, str],
        created_by: uuid.UUID,
    ) -> "Report":
        # SQL
        query = """
            INSERT INTO reports (
                label, date_from, date_to, holidays, unmatched_codes, swipe_only, view, created_by
            )
            VALUES ($1, $2, $3, $4::jsonb, $5, $6::jsonb, $7::jsonb, $8)
            RETURNING *
        """
        holiday_json = json.dumps(
            [{"holiday_date": day.isoformat(), "description": name} for day, name in holidays]
        )
        result = await connection.fetchrow(
            query,
            label,
            date_from,
            date_to,
            holiday_json,
            unmatched_codes,
            dump_swipe_only(swipe_only),
            json.dumps(view),
            created_by,
        )
        return cls(**dict(result))

    @classmethod
    async def search(
        cls,
        search: str | None,
        date_from: date | None,
        date_to: date | None,
        sort_by: SavedReportSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list["Report"], int]:
        filters = SqlFilter()
        pattern = search_pattern(search)
        if pattern:
            filters.add("r.label ILIKE {}", pattern)
        if date_from:
            filters.add("r.date_to >= {}", date_from)
        if date_to:
            filters.add("r.date_from <= {}", date_to)
        # SQL
        base_query = f"""
            SELECT r.*, u.full_name AS created_by_name,
                   count(e.report_employee_id) AS employees,
                   COALESCE(sum(cardinality(e.expected_dates)), 0) AS expected_days,
                   COALESCE(
                       sum(cardinality(e.expected_dates) - cardinality(e.missed_dates)), 0
                   ) AS present_days,
                   count(*) FILTER (WHERE e.reviewed) AS reviewed,
                   count(*) FILTER (WHERE cardinality(e.missed_dates) > 0) AS needs_attention
            FROM reports r
            JOIN users u ON u.user_id = r.created_by
            LEFT JOIN report_employees e ON e.report_id = r.report_id
            {filters.where()}
            GROUP BY r.report_id, u.full_name
        """
        order = created_order(SORT_COLUMNS[sort_by], sort_order, "r.created_at", "r.report_id")
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [cls(**dict(row)) for row in rows], total


class ReportEmployee:
    @classmethod
    async def bulk_create(
        cls,
        connection: asyncpg.Connection,
        report_id: uuid.UUID,
        results: list[EmployeeResult],
        times: PunchTimes,
    ) -> None:
        # SQL
        query = """
            INSERT INTO report_employees (
                report_id, employee_code, employee_name, manager_name,
                expected_dates, missed_dates, punch_times,
                office_location, leader, department, category, business_unit, level,
                remarks, remark_category, remark_keyword, review_reason,
                excused_days, unrostered_dates, repeat_previous_month
            )
            VALUES (
                $1, $2, $3, $4, $5, $6, $7::jsonb,
                $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18::jsonb, $19, $20
            )
        """
        await connection.executemany(
            query,
            [
                (
                    report_id,
                    result.employee_code,
                    result.employee_name,
                    result.manager_name,
                    result.expected_dates,
                    result.missed_dates,
                    dump_punch_times(times.get(result.employee_code, {})),
                    result.office_location,
                    result.leader,
                    result.department,
                    result.category,
                    result.business_unit,
                    result.level,
                    result.remark,
                    result.remark_category.value if result.remark_category else None,
                    result.remark_keyword,
                    result.review_reason.value if result.review_reason else None,
                    dump_excused(result.excused),
                    result.unrostered_dates,
                    result.repeat_previous_month,
                )
                for result in results
            ],
        )

    @classmethod
    async def for_report(cls, report_id: uuid.UUID) -> list[asyncpg.Record]:
        # SQL
        query = """
            SELECT e.*, u.full_name AS reviewed_by_name
            FROM report_employees e
            LEFT JOIN users u ON u.user_id = e.reviewed_by
            WHERE e.report_id = $1
            ORDER BY e.employee_code
        """
        return await execute_query(query, report_id)

    @classmethod
    async def find(cls, report_id: uuid.UUID, employee_code: str) -> asyncpg.Record | None:
        return await execute_query_one(
            "SELECT * FROM report_employees WHERE report_id = $1 AND employee_code = $2",
            report_id,
            employee_code,
        )

    @classmethod
    async def update_review(
        cls,
        connection: asyncpg.Connection,
        report_id: uuid.UUID,
        employee_code: str,
        reviewed: bool,
        note: str | None,
        reviewed_by: uuid.UUID,
    ) -> asyncpg.Record | None:
        # SQL
        query = """
            UPDATE report_employees
            SET reviewed = $3,
                review_note = COALESCE($4, review_note),
                reviewed_by = $5,
                reviewed_at = clock_timestamp(),
                updated_at = clock_timestamp()
            WHERE report_id = $1 AND employee_code = $2
            RETURNING *
        """
        return await connection.fetchrow(
            query, report_id, employee_code, reviewed, note, reviewed_by
        )

    @classmethod
    async def update_actions(
        cls,
        connection: asyncpg.Connection,
        report_id: uuid.UUID,
        actions: dict[str, tuple[str | None, str | None]],
    ) -> int:
        # SQL
        query = """
            UPDATE report_employees e
            SET action_taken = COALESCE(i.action_taken, e.action_taken),
                action_remarks = COALESCE(i.action_remarks, e.action_remarks),
                action_recorded_at = clock_timestamp(),
                updated_at = clock_timestamp()
            FROM unnest($2::text[], $3::text[], $4::text[])
                AS i(employee_code, action_taken, action_remarks)
            WHERE e.report_id = $1 AND e.employee_code = i.employee_code
        """
        status = await connection.execute(
            query,
            report_id,
            list(actions),
            [action for action, _ in actions.values()],
            [remarks for _, remarks in actions.values()],
        )
        return int(status.split()[-1])
