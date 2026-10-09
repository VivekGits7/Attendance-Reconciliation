from typing import Any

import asyncpg

from app.common.enums import SortOrder
from app.database import execute_query, execute_query_one


class SqlFilter:
    def __init__(self) -> None:
        self.conditions: list[str] = []
        self.args: list[Any] = []

    def param(self, value: Any) -> str:
        self.args.append(value)
        return f"${len(self.args)}"

    def add(self, template: str, *values: Any) -> None:
        placeholders = [self.param(value) for value in values]
        self.conditions.append(template.format(*placeholders))

    def where(self) -> str:
        return f"WHERE {' AND '.join(self.conditions)}" if self.conditions else ""


def created_order(
    sort_column: str, sort_order: SortOrder, created_column: str, tiebreaker: str
) -> str:
    if sort_order == SortOrder.LATEST:
        return f"{created_column} DESC, {tiebreaker}"
    if sort_order == SortOrder.OLDEST:
        return f"{created_column} ASC, {tiebreaker}"
    direction = "ASC" if sort_order == SortOrder.A_TO_Z else "DESC"
    return f"{sort_column} {direction} NULLS LAST, {tiebreaker}"


def is_descending(sort_order: SortOrder) -> bool:
    return sort_order in (SortOrder.LATEST, SortOrder.Z_TO_A)


def directional_order(sort_column: str, sort_order: SortOrder, tiebreaker: str) -> str:
    direction = "DESC" if is_descending(sort_order) else "ASC"
    return f"{sort_column} {direction} NULLS LAST, {tiebreaker}"


def search_pattern(search: str | None) -> str | None:
    if search is None or not search.strip():
        return None
    escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def paginate(
    base_query: str, filters: SqlFilter, order: str, limit: int, offset: int
) -> tuple[list[asyncpg.Record], int]:
    count_row = await execute_query_one(
        f"SELECT count(*) AS total FROM ({base_query}) AS counted", *filters.args
    )
    total = int(count_row["total"]) if count_row else 0
    if offset >= total:
        return [], total
    position = len(filters.args)
    page_query = f"{base_query} ORDER BY {order} LIMIT ${position + 1} OFFSET ${position + 2}"
    rows = await execute_query(page_query, *filters.args, limit, offset)
    return rows, total
