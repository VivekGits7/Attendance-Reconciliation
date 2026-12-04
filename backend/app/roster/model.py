import json
import uuid
from datetime import date

import asyncpg

from app.common.enums import UNASSIGNED_MANAGER, SortOrder, Weekday
from app.common.query import (
    SqlFilter,
    created_order,
    directional_order,
    paginate,
    search_pattern,
)
from app.common.spreadsheet import FileIssue
from app.database import execute_query, execute_query_one
from app.roster.enums import RosterEmployeeSortBy, RosterManagerSortBy, RosterVersionSortBy
from app.roster.utils import RosterRow, RosterSnapshot

VERSION_SORT_COLUMNS = {
    RosterVersionSortBy.CREATED_AT: "v.created_at",
    RosterVersionSortBy.EFFECTIVE_FROM: "v.effective_from",
}
EMPLOYEE_SORT_COLUMNS = {
    RosterEmployeeSortBy.EMPLOYEE_CODE: "employee_code",
    RosterEmployeeSortBy.EMPLOYEE_NAME: "lower(employee_name)",
    RosterEmployeeSortBy.MANAGER_NAME: "lower(manager_name)",
}
MANAGER_SORT_COLUMNS = {
    RosterManagerSortBy.MANAGER_NAME: "lower(manager_name)",
    RosterManagerSortBy.EMPLOYEE_COUNT: "employee_count",
}
WEEKDAY_COLUMNS = {
    Weekday.MONDAY: "monday",
    Weekday.TUESDAY: "tuesday",
    Weekday.WEDNESDAY: "wednesday",
    Weekday.THURSDAY: "thursday",
    Weekday.FRIDAY: "friday",
}
SCHEDULED_SQL = "(monday OR tuesday OR wednesday OR thursday OR friday)"


def row_from_record(record: asyncpg.Record) -> RosterRow:
    return RosterRow(
        employee_code=record["employee_code"],
        employee_name=record["employee_name"],
        manager_name=record["manager_name"],
        base_location=record["base_location"],
        office_location=record["office_location"],
        weekdays=(
            record["monday"],
            record["tuesday"],
            record["wednesday"],
            record["thursday"],
            record["friday"],
        ),
        leader=record["leader"],
        department=record["department"],
        category=record["category"],
        business_unit=record["business_unit"],
        level=record["level"],
        remarks=record["remarks"],
        source_sheet=record["source_sheet"],
    )


class RosterVersion:
    def __init__(self, **kwargs: object) -> None:
        self.roster_version_id = kwargs.get("roster_version_id")
        self.effective_from = kwargs.get("effective_from")
        self.file_name = kwargs.get("file_name")
        self.file_hash = kwargs.get("file_hash")
        self.employee_count = kwargs.get("employee_count")
        self.manager_count = kwargs.get("manager_count")
        self.upload_issues = kwargs.get("upload_issues")
        self.created_by = kwargs.get("created_by")
        self.created_by_name = kwargs.get("created_by_name")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_id(cls, roster_version_id: uuid.UUID) -> "RosterVersion | None":
        result = await execute_query_one(
            "SELECT * FROM roster_versions WHERE roster_version_id = $1", roster_version_id
        )
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_by_file(cls, effective_from: date, file_hash: str) -> "RosterVersion | None":
        result = await execute_query_one(
            "SELECT * FROM roster_versions WHERE effective_from = $1 AND file_hash = $2",
            effective_from,
            file_hash,
        )
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_effective_on(cls, day: date) -> "RosterVersion | None":
        # SQL
        query = """
            SELECT * FROM roster_versions
            WHERE effective_from <= $1
            ORDER BY effective_from DESC, created_at DESC
            LIMIT 1
        """
        result = await execute_query_one(query, day)
        return cls(**dict(result)) if result else None

    @classmethod
    async def for_period(cls, date_from: date, date_to: date) -> list["RosterVersion"]:
        # SQL
        query = """
            WITH latest_per_date AS (
                SELECT DISTINCT ON (effective_from) *
                FROM roster_versions
                WHERE effective_from <= $2
                ORDER BY effective_from, created_at DESC
            )
            SELECT * FROM latest_per_date
            WHERE effective_from > $1
               OR effective_from = (
                   SELECT max(effective_from) FROM latest_per_date WHERE effective_from <= $1
               )
            ORDER BY effective_from
        """
        rows = await execute_query(query, date_from, date_to)
        return [cls(**dict(row)) for row in rows]

    @classmethod
    async def create(
        cls,
        connection: asyncpg.Connection,
        effective_from: date,
        file_name: str,
        file_hash: str,
        employee_count: int,
        manager_count: int,
        upload_issues: list[FileIssue],
        created_by: uuid.UUID,
    ) -> "RosterVersion | None":
        # SQL
        query = """
            INSERT INTO roster_versions (
                effective_from, file_name, file_hash, employee_count, manager_count,
                upload_issues, created_by
            )
            VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
            ON CONFLICT (effective_from, file_hash) DO NOTHING
            RETURNING *
        """
        result = await connection.fetchrow(
            query,
            effective_from,
            file_name,
            file_hash,
            employee_count,
            manager_count,
            json.dumps([vars(issue) for issue in upload_issues]),
            created_by,
        )
        return cls(**dict(result)) if result else None

    @classmethod
    async def search(
        cls,
        date_from: date | None,
        date_to: date | None,
        search: str | None,
        sort_by: RosterVersionSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list["RosterVersion"], int]:
        filters = SqlFilter()
        if date_from:
            filters.add("v.effective_from >= {}", date_from)
        if date_to:
            filters.add("v.effective_from <= {}", date_to)
        pattern = search_pattern(search)
        if pattern:
            filters.add("v.file_name ILIKE {}", pattern)
        # SQL
        base_query = f"""
            SELECT v.*, u.full_name AS created_by_name
            FROM roster_versions v
            JOIN users u ON u.user_id = v.created_by
            {filters.where()}
        """
        order = created_order(
            VERSION_SORT_COLUMNS[sort_by], sort_order, "v.created_at", "v.roster_version_id"
        )
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [cls(**dict(row)) for row in rows], total

    @classmethod
    async def save_file(
        cls, connection: asyncpg.Connection, roster_version_id: uuid.UUID, content: bytes
    ) -> None:
        await connection.execute(
            "INSERT INTO roster_files (roster_version_id, content) VALUES ($1, $2)",
            roster_version_id,
            content,
        )

    @classmethod
    async def file_content(cls, roster_version_id: uuid.UUID) -> bytes | None:
        result = await execute_query_one(
            "SELECT content FROM roster_files WHERE roster_version_id = $1", roster_version_id
        )
        return result["content"] if result else None

    def to_dict(self) -> dict[str, object]:
        return {
            "roster_version_id": str(self.roster_version_id),
            "effective_from": self.effective_from,
            "file_name": self.file_name,
            "file_hash": self.file_hash,
            "employee_count": self.employee_count,
            "manager_count": self.manager_count,
            "created_by": str(self.created_by),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_public_dict(self) -> dict[str, object]:
        data = self.to_dict()
        data.pop("file_hash")
        return data


class RosterEmployee:
    @classmethod
    async def bulk_create(
        cls,
        connection: asyncpg.Connection,
        roster_version_id: uuid.UUID,
        employees: list[RosterRow],
    ) -> int:
        # SQL
        query = """
            INSERT INTO roster_employees (
                roster_version_id, employee_code, employee_name, manager_name,
                base_location, office_location, monday, tuesday, wednesday, thursday, friday,
                leader, department, category, business_unit, level, remarks, source_sheet
            )
            SELECT $1, *
            FROM unnest(
                $2::text[], $3::text[], $4::text[], $5::text[], $6::text[],
                $7::boolean[], $8::boolean[], $9::boolean[], $10::boolean[], $11::boolean[],
                $12::text[], $13::text[], $14::text[], $15::text[], $16::text[], $17::text[],
                $18::text[]
            )
        """
        status = await connection.execute(
            query,
            roster_version_id,
            [employee.employee_code for employee in employees],
            [employee.employee_name for employee in employees],
            [employee.manager_name for employee in employees],
            [employee.base_location for employee in employees],
            [employee.office_location for employee in employees],
            *([employee.weekdays[index] for employee in employees] for index in range(5)),
            [employee.leader for employee in employees],
            [employee.department for employee in employees],
            [employee.category for employee in employees],
            [employee.business_unit for employee in employees],
            [employee.level for employee in employees],
            [employee.remarks for employee in employees],
            [employee.source_sheet for employee in employees],
        )
        return int(status.split()[-1])

    @classmethod
    async def for_version(cls, roster_version_id: uuid.UUID) -> list[RosterRow]:
        rows = await execute_query(
            "SELECT * FROM roster_employees WHERE roster_version_id = $1 ORDER BY employee_code",
            roster_version_id,
        )
        return [row_from_record(row) for row in rows]

    @classmethod
    async def snapshots(cls, versions: list[RosterVersion]) -> list[RosterSnapshot]:
        if not versions:
            return []
        ids = [version.roster_version_id for version in versions]
        # SQL
        query = """
            SELECT * FROM roster_employees
            WHERE roster_version_id = ANY($1::uuid[])
            ORDER BY employee_code
        """
        rows = await execute_query(query, ids)
        grouped: dict[object, list[RosterRow]] = {version_id: [] for version_id in ids}
        for row in rows:
            grouped[row["roster_version_id"]].append(row_from_record(row))
        return [
            RosterSnapshot(
                effective_from=version.effective_from,  # type: ignore[arg-type]
                employees=grouped[version.roster_version_id],
            )
            for version in versions
        ]

    @classmethod
    async def search(
        cls,
        roster_version_id: uuid.UUID,
        search: str | None,
        manager_name: str | None,
        office_day: Weekday | None,
        not_scheduled: bool | None,
        sort_by: RosterEmployeeSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list[RosterRow], int]:
        filters = SqlFilter()
        filters.add("roster_version_id = {}", roster_version_id)
        pattern = search_pattern(search)
        if pattern:
            filters.add("(employee_code ILIKE {0} OR employee_name ILIKE {0})", pattern)
        if manager_name and manager_name.strip():
            if manager_name.strip().casefold() == UNASSIGNED_MANAGER.casefold():
                filters.conditions.append("manager_name IS NULL")
            else:
                filters.add("lower(manager_name) = lower({})", manager_name.strip())
        if office_day:
            filters.conditions.append(f"{WEEKDAY_COLUMNS[office_day]} = true")
        if not_scheduled is not None:
            filters.conditions.append(f"NOT {SCHEDULED_SQL}" if not_scheduled else SCHEDULED_SQL)
        # SQL
        base_query = f"""
            SELECT * FROM roster_employees
            {filters.where()}
        """
        order = directional_order(EMPLOYEE_SORT_COLUMNS[sort_by], sort_order, "employee_code")
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [row_from_record(row) for row in rows], total

    @classmethod
    async def managers(
        cls,
        roster_version_ids: list[uuid.UUID],
        search: str | None,
        sort_by: RosterManagerSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[str, int]], int]:
        filters = SqlFilter()
        unassigned = filters.param(UNASSIGNED_MANAGER)
        filters.add("roster_version_id = ANY({}::uuid[])", roster_version_ids)
        pattern = search_pattern(search)
        name_filter = ""
        if pattern:
            name_filter = f"WHERE manager_name ILIKE {filters.param(pattern)}"
        # SQL
        base_query = f"""
            SELECT * FROM (
                SELECT COALESCE(manager_name, {unassigned}) AS manager_name,
                       count(DISTINCT employee_code) AS employee_count
                FROM roster_employees
                {filters.where()}
                GROUP BY 1
            ) AS grouped
            {name_filter}
        """
        order = directional_order(MANAGER_SORT_COLUMNS[sort_by], sort_order, "manager_name")
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [(row["manager_name"], int(row["employee_count"])) for row in rows], total
