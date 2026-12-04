import uuid
from datetime import date, datetime

import asyncpg

from app.common.enums import SortOrder
from app.common.query import SqlFilter, created_order, directional_order, paginate, search_pattern
from app.database import execute_query, execute_query_one
from app.punch.enums import PunchImportSortBy, PunchSortBy, UnmatchedSortBy
from app.punch.utils import PunchRecord

IMPORT_SORT_COLUMNS = {
    PunchImportSortBy.CREATED_AT: "i.created_at",
    PunchImportSortBy.DATE_FROM: "i.date_from",
}
PUNCH_SORT_COLUMNS = {
    PunchSortBy.CREATED_AT: "created_at",
    PunchSortBy.ATTENDANCE_DATE: "attendance_date",
    PunchSortBy.EMPLOYEE_CODE: "employee_code",
}
UNMATCHED_SORT_COLUMNS = {
    UnmatchedSortBy.EMPLOYEE_CODE: "employee_code",
    UnmatchedSortBy.DAYS: "days",
}

# SQL
EFFECTIVE_ROSTER_CTE = """
    effective AS (
        SELECT DISTINCT ON (d.attendance_date) d.attendance_date, v.roster_version_id
        FROM (SELECT DISTINCT attendance_date FROM {source}) AS d
        JOIN roster_versions v ON v.effective_from <= d.attendance_date
        ORDER BY d.attendance_date, v.effective_from DESC, v.created_at DESC
    )
"""

# SQL
OFF_ROSTER_JOIN = """
    LEFT JOIN effective e ON e.attendance_date = s.attendance_date
    LEFT JOIN roster_employees r
        ON r.roster_version_id = e.roster_version_id AND r.employee_code = s.employee_code
    WHERE r.roster_employee_id IS NULL
"""

SavedTimes = dict[tuple[str, date], tuple[datetime | None, datetime | None]]


class PunchImport:
    def __init__(self, **kwargs: object) -> None:
        self.punch_import_id = kwargs.get("punch_import_id")
        self.file_name = kwargs.get("file_name")
        self.file_hash = kwargs.get("file_hash")
        self.source_rows = kwargs.get("source_rows")
        self.added_count = kwargs.get("added_count")
        self.skipped_count = kwargs.get("skipped_count")
        self.date_from = kwargs.get("date_from")
        self.date_to = kwargs.get("date_to")
        self.created_by = kwargs.get("created_by")
        self.created_by_name = kwargs.get("created_by_name")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_hash(
        cls, file_hash: str, connection: asyncpg.Connection | None = None
    ) -> "PunchImport | None":
        query = "SELECT * FROM punch_imports WHERE file_hash = $1"
        if connection is not None:
            result = await connection.fetchrow(query, file_hash)
        else:
            result = await execute_query_one(query, file_hash)
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_by_id(cls, punch_import_id: uuid.UUID) -> "PunchImport | None":
        result = await execute_query_one(
            "SELECT * FROM punch_imports WHERE punch_import_id = $1", punch_import_id
        )
        return cls(**dict(result)) if result else None

    @classmethod
    async def save_file(
        cls, connection: asyncpg.Connection, punch_import_id: uuid.UUID, content: bytes
    ) -> None:
        await connection.execute(
            "INSERT INTO punch_files (punch_import_id, content) VALUES ($1, $2)",
            punch_import_id,
            content,
        )

    @classmethod
    async def file_content(cls, punch_import_id: uuid.UUID) -> bytes | None:
        result = await execute_query_one(
            "SELECT content FROM punch_files WHERE punch_import_id = $1", punch_import_id
        )
        return result["content"] if result else None

    @classmethod
    async def create(
        cls,
        connection: asyncpg.Connection,
        file_name: str,
        file_hash: str,
        source_rows: int,
        added_count: int,
        skipped_count: int,
        date_from: date,
        date_to: date,
        created_by: uuid.UUID,
    ) -> "PunchImport":
        # SQL
        query = """
            INSERT INTO punch_imports (
                file_name, file_hash, source_rows, added_count,
                skipped_count, date_from, date_to, created_by
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            RETURNING *
        """
        result = await connection.fetchrow(
            query,
            file_name,
            file_hash,
            source_rows,
            added_count,
            skipped_count,
            date_from,
            date_to,
            created_by,
        )
        return cls(**dict(result))

    @classmethod
    async def search(
        cls,
        date_from: date | None,
        date_to: date | None,
        search: str | None,
        sort_by: PunchImportSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list["PunchImport"], int]:
        filters = SqlFilter()
        if date_from:
            filters.add("i.created_at::date >= {}", date_from)
        if date_to:
            filters.add("i.created_at::date <= {}", date_to)
        pattern = search_pattern(search)
        if pattern:
            filters.add("i.file_name ILIKE {}", pattern)
        # SQL
        base_query = f"""
            SELECT i.*, u.full_name AS created_by_name
            FROM punch_imports i
            JOIN users u ON u.user_id = i.created_by
            {filters.where()}
        """
        order = created_order(
            IMPORT_SORT_COLUMNS[sort_by], sort_order, "i.created_at", "i.punch_import_id"
        )
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [cls(**dict(row)) for row in rows], total

    def to_dict(self) -> dict[str, object]:
        return {
            "punch_import_id": str(self.punch_import_id),
            "file_name": self.file_name,
            "file_hash": self.file_hash,
            "source_rows": self.source_rows,
            "added_count": self.added_count,
            "skipped_count": self.skipped_count,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "created_by": str(self.created_by),
            "created_at": self.created_at,
        }

    def to_public_dict(self) -> dict[str, object]:
        data = self.to_dict()
        data.pop("file_hash")
        return data


class Punch:
    @classmethod
    async def roster_exists(cls) -> bool:
        result = await execute_query_one("SELECT EXISTS (SELECT 1 FROM roster_versions) AS found")
        return bool(result and result["found"])

    @classmethod
    async def saved_times(
        cls, records: list[PunchRecord], connection: asyncpg.Connection | None = None
    ) -> SavedTimes:
        if not records:
            return {}
        # SQL
        query = """
            SELECT p.employee_code, p.attendance_date, p.first_punch, p.last_punch
            FROM punches p
            JOIN unnest($1::text[], $2::date[]) AS i(employee_code, attendance_date)
                ON i.employee_code = p.employee_code AND i.attendance_date = p.attendance_date
        """
        args = (
            [record.employee_code for record in records],
            [record.attendance_date for record in records],
        )
        if connection is not None:
            rows = await connection.fetch(query, *args)
        else:
            rows = await execute_query(query, *args)
        return {
            (row["employee_code"], row["attendance_date"]): (row["first_punch"], row["last_punch"])
            for row in rows
        }

    @classmethod
    async def bulk_create(
        cls,
        connection: asyncpg.Connection,
        punch_import_id: uuid.UUID,
        records: list[PunchRecord],
    ) -> int:
        if not records:
            return 0
        # SQL
        query = """
            INSERT INTO punches (
                employee_code, attendance_date, first_punch, last_punch, card_name, punch_import_id
            )
            SELECT i.employee_code, i.attendance_date, i.first_punch, i.last_punch, i.card_name, $5
            FROM unnest($1::text[], $2::date[], $3::timestamp[], $4::timestamp[], $6::text[])
                AS i(employee_code, attendance_date, first_punch, last_punch, card_name)
            ON CONFLICT (employee_code, attendance_date) DO NOTHING
        """
        status = await connection.execute(
            query,
            [record.employee_code for record in records],
            [record.attendance_date for record in records],
            [record.first_punch for record in records],
            [record.last_punch for record in records],
            punch_import_id,
            [record.card_name for record in records],
        )
        return int(status.split()[-1])

    @classmethod
    async def upload_rows(cls, punch_import_id: uuid.UUID) -> list[tuple[object, ...]]:
        """Rows still tagged with this import, in the access card template columns."""
        # SQL
        query = """
            SELECT employee_code, card_name, NULL AS card_no, attendance_date,
                   first_punch, last_punch
            FROM punches
            WHERE punch_import_id = $1
            ORDER BY employee_code, attendance_date
        """
        return [tuple(row) for row in await execute_query(query, punch_import_id)]

    @classmethod
    async def bulk_update(
        cls,
        connection: asyncpg.Connection,
        punch_import_id: uuid.UUID,
        records: list[PunchRecord],
    ) -> int:
        if not records:
            return 0
        # SQL
        query = """
            UPDATE punches p
            SET first_punch = i.first_punch, last_punch = i.last_punch,
                card_name = COALESCE(i.card_name, p.card_name),
                punch_import_id = $5, updated_at = clock_timestamp()
            FROM unnest($1::text[], $2::date[], $3::timestamp[], $4::timestamp[], $6::text[])
                AS i(employee_code, attendance_date, first_punch, last_punch, card_name)
            WHERE p.employee_code = i.employee_code AND p.attendance_date = i.attendance_date
        """
        status = await connection.execute(
            query,
            [record.employee_code for record in records],
            [record.attendance_date for record in records],
            [record.first_punch for record in records],
            [record.last_punch for record in records],
            punch_import_id,
            [record.card_name for record in records],
        )
        return int(status.split()[-1])

    @classmethod
    async def roster_without_punches(cls, records: list[PunchRecord]) -> list[asyncpg.Record]:
        if not records:
            return []
        effective = EFFECTIVE_ROSTER_CTE.format(source="s")
        # SQL
        query = f"""
            WITH s AS (SELECT unnest($1::date[]) AS attendance_date),
            {effective}
            SELECT DISTINCT ON (r.employee_code) r.employee_code, r.employee_name
            FROM roster_employees r
            WHERE r.roster_version_id IN (SELECT roster_version_id FROM effective)
              AND r.employee_code <> ALL($2::text[])
            ORDER BY r.employee_code
        """
        return await execute_query(
            query,
            [record.attendance_date for record in records],
            [record.employee_code for record in records],
        )

    @classmethod
    async def off_roster_days(cls, records: list[PunchRecord]) -> set[tuple[str, date]]:
        if not records:
            return set()
        effective = EFFECTIVE_ROSTER_CTE.format(source="s")
        # SQL
        query = f"""
            WITH s AS (
                SELECT DISTINCT employee_code, attendance_date
                FROM unnest($1::text[], $2::date[]) AS t(employee_code, attendance_date)
            ),
            {effective}
            SELECT s.employee_code, s.attendance_date
            FROM s
            {OFF_ROSTER_JOIN}
        """
        rows = await execute_query(
            query,
            [record.employee_code for record in records],
            [record.attendance_date for record in records],
        )
        return {(row["employee_code"], row["attendance_date"]) for row in rows}

    @classmethod
    async def search(
        cls,
        employee_code: str | None,
        date_from: date | None,
        date_to: date | None,
        punch_import_id: uuid.UUID | None,
        unmatched_only: bool,
        search: str | None,
        sort_by: PunchSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list[asyncpg.Record], int]:
        filters = SqlFilter()
        if employee_code:
            filters.add("employee_code = {}", employee_code.strip().upper())
        if date_from:
            filters.add("attendance_date >= {}", date_from)
        if date_to:
            filters.add("attendance_date <= {}", date_to)
        if punch_import_id:
            filters.add("punch_import_id = {}", punch_import_id)
        pattern = search_pattern(search)
        if pattern:
            filters.add("employee_code ILIKE {}", pattern)
        if unmatched_only:
            effective = EFFECTIVE_ROSTER_CTE.format(source="s")
            # SQL
            base_query = f"""
                WITH s AS (SELECT * FROM punches {filters.where()}),
                {effective}
                SELECT s.* FROM s
                {OFF_ROSTER_JOIN}
            """
        else:
            # SQL
            base_query = f"""
                SELECT * FROM punches
                {filters.where()}
            """
        order = created_order(PUNCH_SORT_COLUMNS[sort_by], sort_order, "created_at", "punch_id")
        return await paginate(base_query, filters, order, limit, offset)

    @classmethod
    async def unmatched_summary(
        cls,
        date_from: date,
        date_to: date,
        search: str | None,
        sort_by: UnmatchedSortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list[asyncpg.Record], int]:
        filters = SqlFilter()
        filters.add("attendance_date BETWEEN {} AND {}", date_from, date_to)
        pattern = search_pattern(search)
        code_filter = f"WHERE employee_code ILIKE {filters.param(pattern)}" if pattern else ""
        effective = EFFECTIVE_ROSTER_CTE.format(source="s")
        # SQL
        base_query = f"""
            WITH s AS (SELECT * FROM punches {filters.where()}),
            {effective},
            off_roster AS (
                SELECT s.employee_code, s.attendance_date, s.card_name FROM s
                {OFF_ROSTER_JOIN}
            )
            SELECT employee_code, max(card_name) AS card_name, count(*) AS days,
                   min(attendance_date) AS first_date, max(attendance_date) AS last_date
            FROM off_roster
            {code_filter}
            GROUP BY employee_code
        """
        order = directional_order(UNMATCHED_SORT_COLUMNS[sort_by], sort_order, "employee_code")
        return await paginate(base_query, filters, order, limit, offset)

    @classmethod
    async def days_between(cls, date_from: date, date_to: date) -> set[tuple[str, date]]:
        # SQL
        query = """
            SELECT employee_code, attendance_date
            FROM punches
            WHERE attendance_date BETWEEN $1 AND $2
        """
        rows = await execute_query(query, date_from, date_to)
        return {(row["employee_code"], row["attendance_date"]) for row in rows}

    @classmethod
    async def card_names_between(cls, date_from: date, date_to: date) -> dict[str, str]:
        # SQL
        query = """
            SELECT employee_code, max(card_name) AS card_name
            FROM punches
            WHERE attendance_date BETWEEN $1 AND $2 AND card_name IS NOT NULL
            GROUP BY employee_code
        """
        rows = await execute_query(query, date_from, date_to)
        return {row["employee_code"]: row["card_name"] for row in rows}

    @classmethod
    async def times_between(
        cls, date_from: date, date_to: date
    ) -> dict[str, dict[date, tuple[datetime | None, datetime | None]]]:
        # SQL
        query = """
            SELECT employee_code, attendance_date, first_punch, last_punch
            FROM punches
            WHERE attendance_date BETWEEN $1 AND $2
        """
        times: dict[str, dict[date, tuple[datetime | None, datetime | None]]] = {}
        for row in await execute_query(query, date_from, date_to):
            times.setdefault(row["employee_code"], {})[row["attendance_date"]] = (
                row["first_punch"],
                row["last_punch"],
            )
        return times

    @classmethod
    async def times_for(
        cls, employee_code: str, date_from: date, date_to: date
    ) -> dict[date, tuple[datetime | None, datetime | None]]:
        # SQL
        query = """
            SELECT attendance_date, first_punch, last_punch
            FROM punches
            WHERE employee_code = $1 AND attendance_date BETWEEN $2 AND $3
        """
        rows = await execute_query(query, employee_code, date_from, date_to)
        return {row["attendance_date"]: (row["first_punch"], row["last_punch"]) for row in rows}
