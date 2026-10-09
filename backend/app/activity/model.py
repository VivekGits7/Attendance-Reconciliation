import json
import uuid
from datetime import date
from typing import Any

import asyncpg

from app.activity.enums import ActivitySortBy
from app.common.enums import AuditAction, AuditEntity, SortOrder
from app.common.query import SqlFilter, created_order, paginate

SORT_COLUMNS = {
    ActivitySortBy.CREATED_AT: "a.created_at",
    ActivitySortBy.ACTION: "a.action",
}


class AuditEvent:
    def __init__(self, **kwargs: object) -> None:
        self.audit_event_id = kwargs.get("audit_event_id")
        self.actor_user_id = kwargs.get("actor_user_id")
        self.actor_name = kwargs.get("actor_name")
        self.action = kwargs.get("action")
        self.entity_type = kwargs.get("entity_type")
        self.entity_id = kwargs.get("entity_id")
        self.employee_code = kwargs.get("employee_code")
        self.details = kwargs.get("details")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @property
    def detail_values(self) -> dict[str, Any]:
        raw = self.details
        return json.loads(raw) if isinstance(raw, str) else dict(raw or {})  # type: ignore[call-overload]

    @classmethod
    async def search(
        cls,
        action: AuditAction | None,
        entity_type: AuditEntity | None,
        report_id: uuid.UUID | None,
        employee_code: str | None,
        date_from: date | None,
        date_to: date | None,
        sort_by: ActivitySortBy,
        sort_order: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list["AuditEvent"], int]:
        filters = SqlFilter()
        if action:
            filters.add("a.action = {}", action.value)
        if entity_type:
            filters.add("a.entity_type = {}", entity_type.value)
        if report_id:
            filters.add(
                "a.entity_type = {} AND a.entity_id = {}", AuditEntity.REPORT.value, report_id
            )
        if employee_code:
            filters.add("a.employee_code = {}", employee_code.strip().upper())
        if date_from:
            filters.add("a.created_at::date >= {}", date_from)
        if date_to:
            filters.add("a.created_at::date <= {}", date_to)
        # SQL
        base_query = f"""
            SELECT a.*, u.full_name AS actor_name
            FROM audit_events a
            LEFT JOIN users u ON u.user_id = a.actor_user_id
            {filters.where()}
        """
        order = created_order(SORT_COLUMNS[sort_by], sort_order, "a.created_at", "a.audit_event_id")
        rows: list[asyncpg.Record]
        rows, total = await paginate(base_query, filters, order, limit, offset)
        return [cls(**dict(row)) for row in rows], total
