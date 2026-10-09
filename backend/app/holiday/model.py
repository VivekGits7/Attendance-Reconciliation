import uuid
from datetime import date

import asyncpg

from app.common.enums import SortOrder
from app.common.query import SqlFilter, directional_order, paginate, search_pattern
from app.database import execute_query, execute_query_one
from app.holiday.enums import HolidaySortBy

SORT_COLUMNS = {
    HolidaySortBy.HOLIDAY_DATE: "holiday_date",
    HolidaySortBy.CREATED_AT: "created_at",
}


class Holiday:
    def __init__(self, **kwargs: object) -> None:
        self.holiday_id = kwargs.get("holiday_id")
        self.holiday_date = kwargs.get("holiday_date")
        self.description = kwargs.get("description")
        self.created_by = kwargs.get("created_by")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_id(cls, holiday_id: uuid.UUID) -> "Holiday | None":
        result = await execute_query_one("SELECT * FROM holidays WHERE holiday_id = $1", holiday_id)
        return cls(**dict(result)) if result else None

    @classmethod
    async def create(
        cls,
        connection: asyncpg.Connection,
        holiday_date: date,
        description: str,
        created_by: uuid.UUID,
    ) -> "Holiday | None":
        # SQL
        query = """
            INSERT INTO holidays (holiday_date, description, created_by)
            VALUES ($1, $2, $3)
            ON CONFLICT (holiday_date) DO NOTHING
            RETURNING *
        """
        result = await connection.fetchrow(query, holiday_date, description, created_by)
        return cls(**dict(result)) if result else None

    @classmethod
    async def search(
        cls,
        year: int | None,
        date_from: date | None,
        date_to: date | None,
        search: str | None,
        sort_by: HolidaySortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list["Holiday"], int]:
        filters = SqlFilter()
        if year:
            filters.add("extract(year FROM holiday_date) = {}", year)
        if date_from:
            filters.add("holiday_date >= {}", date_from)
        if date_to:
            filters.add("holiday_date <= {}", date_to)
        pattern = search_pattern(search)
        if pattern:
            filters.add("description ILIKE {}", pattern)
        # SQL
        base_query = f"""
            SELECT * FROM holidays
            {filters.where()}
        """
        order = directional_order(SORT_COLUMNS[sort_by], sort_order, "holiday_id")
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [cls(**dict(row)) for row in rows], total

    @classmethod
    async def between(cls, date_from: date, date_to: date) -> list["Holiday"]:
        rows = await execute_query(
            "SELECT * FROM holidays WHERE holiday_date BETWEEN $1 AND $2 ORDER BY holiday_date",
            date_from,
            date_to,
        )
        return [cls(**dict(row)) for row in rows]

    async def delete(self, connection: asyncpg.Connection) -> bool:
        status = await connection.execute(
            "DELETE FROM holidays WHERE holiday_id = $1", self.holiday_id
        )
        return status.endswith(" 1")

    def to_dict(self) -> dict[str, object]:
        return {
            "holiday_id": str(self.holiday_id),
            "holiday_date": self.holiday_date,
            "description": self.description,
            "created_by": str(self.created_by),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_public_dict(self) -> dict[str, object]:
        data = self.to_dict()
        data.pop("created_by")
        data.pop("updated_at")
        return data
