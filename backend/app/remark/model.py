import uuid
from datetime import date

import asyncpg

from app.database import execute_query, execute_query_one
from app.remark.enums import RemarkCategory


class RemarkKeyword:
    def __init__(self, **kwargs: object) -> None:
        self.remark_keyword_id = kwargs.get("remark_keyword_id")
        self.keyword = kwargs.get("keyword")
        self.category = kwargs.get("category")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_id(cls, remark_keyword_id: uuid.UUID) -> "RemarkKeyword | None":
        result = await execute_query_one(
            "SELECT * FROM remark_keywords WHERE remark_keyword_id = $1", remark_keyword_id
        )
        return cls(**dict(result)) if result else None

    @classmethod
    async def list_all(cls) -> list["RemarkKeyword"]:
        rows = await execute_query(
            "SELECT * FROM remark_keywords ORDER BY category, lower(keyword)"
        )
        return [cls(**dict(row)) for row in rows]

    @classmethod
    async def create(
        cls, connection: asyncpg.Connection, keyword: str, category: RemarkCategory
    ) -> "RemarkKeyword | None":
        # SQL
        query = """
            INSERT INTO remark_keywords (keyword, category)
            VALUES ($1, $2)
            ON CONFLICT ((lower(keyword))) DO NOTHING
            RETURNING *
        """
        result = await connection.fetchrow(query, keyword, category.value)
        return cls(**dict(result)) if result else None

    async def update(
        self, connection: asyncpg.Connection, keyword: str, category: RemarkCategory
    ) -> "RemarkKeyword | None":
        # SQL
        query = """
            UPDATE remark_keywords
            SET keyword = $2, category = $3, updated_at = clock_timestamp()
            WHERE remark_keyword_id = $1
            RETURNING *
        """
        result = await connection.fetchrow(query, self.remark_keyword_id, keyword, category.value)
        return RemarkKeyword(**dict(result)) if result else None

    async def delete(self, connection: asyncpg.Connection) -> bool:
        status = await connection.execute(
            "DELETE FROM remark_keywords WHERE remark_keyword_id = $1", self.remark_keyword_id
        )
        return status.endswith(" 1")


class RemarkOverride:
    def __init__(self, **kwargs: object) -> None:
        self.remark_override_id = kwargs.get("remark_override_id")
        self.roster_month = kwargs.get("roster_month")
        self.employee_code = kwargs.get("employee_code")
        self.remark_text = kwargs.get("remark_text")
        self.category = kwargs.get("category")
        self.excused_dates = kwargs.get("excused_dates")
        self.overridden_by = kwargs.get("overridden_by")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def for_month(cls, roster_month: date) -> list["RemarkOverride"]:
        rows = await execute_query(
            "SELECT * FROM remark_overrides WHERE roster_month = $1", roster_month
        )
        return [cls(**dict(row)) for row in rows]

    @classmethod
    async def save(
        cls,
        connection: asyncpg.Connection,
        roster_month: date,
        employee_code: str,
        remark_text: str,
        category: RemarkCategory,
        excused_dates: list[date] | None,
        overridden_by: uuid.UUID,
    ) -> "RemarkOverride":
        # SQL
        query = """
            INSERT INTO remark_overrides (
                roster_month, employee_code, remark_text, category, excused_dates, overridden_by
            )
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (roster_month, employee_code) DO UPDATE
            SET remark_text = EXCLUDED.remark_text,
                category = EXCLUDED.category,
                excused_dates = EXCLUDED.excused_dates,
                overridden_by = EXCLUDED.overridden_by,
                updated_at = clock_timestamp()
            RETURNING *
        """
        result = await connection.fetchrow(
            query,
            roster_month,
            employee_code,
            remark_text,
            category.value,
            excused_dates,
            overridden_by,
        )
        return cls(**dict(result))


class RosterRemark:
    @classmethod
    async def for_month(
        cls, roster_month: date, employee_code: str | None = None
    ) -> list[asyncpg.Record]:
        # SQL
        query = """
            WITH version AS (
                SELECT roster_version_id
                FROM roster_versions
                WHERE effective_from >= $1 AND effective_from < ($1::date + interval '1 month')
                ORDER BY effective_from DESC, created_at DESC
                LIMIT 1
            )
            SELECT r.employee_code, r.employee_name, r.manager_name, r.remarks
            FROM roster_employees r
            JOIN version v ON v.roster_version_id = r.roster_version_id
            WHERE r.remarks IS NOT NULL AND ($2::text IS NULL OR r.employee_code = $2)
            ORDER BY r.employee_code
        """
        return await execute_query(query, roster_month, employee_code)
