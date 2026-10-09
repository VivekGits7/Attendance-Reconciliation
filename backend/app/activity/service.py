import uuid
from datetime import date

from app.activity.enums import ActivitySortBy
from app.activity.model import AuditEvent
from app.activity.schemas import ActivityDetails, ActivityItem
from app.common.enums import AuditAction, AuditEntity, SortOrder
from app.error import BadRequestException


async def list_activity(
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
) -> tuple[list[ActivityItem], int]:
    if date_from and date_to and date_from > date_to:
        raise BadRequestException("date_from must be on or before date_to")
    events, total = await AuditEvent.search(
        action,
        entity_type,
        report_id,
        employee_code,
        date_from,
        date_to,
        sort_by,
        sort_order,
        limit,
        offset,
    )
    return [
        ActivityItem(
            audit_event_id=str(event.audit_event_id),
            action=AuditAction(str(event.action)),
            entity_type=AuditEntity(str(event.entity_type)),
            entity_id=str(event.entity_id) if event.entity_id else None,
            employee_code=str(event.employee_code) if event.employee_code else None,
            actor=str(event.actor_name) if event.actor_name else None,
            details=ActivityDetails.model_validate(event.detail_values),
            created_at=event.created_at,  # type: ignore[arg-type]
        )
        for event in events
    ], total
