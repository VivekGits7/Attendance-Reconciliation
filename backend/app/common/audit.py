import json
import uuid
from typing import Any

import asyncpg

from app.common.enums import AuditAction, AuditEntity
from app.database import execute_command

# SQL
INSERT_EVENT = """
    INSERT INTO audit_events (
        action, entity_type, entity_id, employee_code, actor_user_id, details
    )
    VALUES ($1, $2, $3, $4, $5, $6::jsonb)
"""


async def record_event(
    action: AuditAction,
    entity_type: AuditEntity,
    actor_user_id: uuid.UUID | None,
    entity_id: uuid.UUID | None = None,
    employee_code: str | None = None,
    details: dict[str, Any] | None = None,
    connection: asyncpg.Connection | None = None,
) -> None:
    args = (
        action.value,
        entity_type.value,
        entity_id,
        employee_code,
        actor_user_id,
        json.dumps(details or {}, default=str),
    )
    if connection is not None:
        await connection.execute(INSERT_EVENT, *args)
    else:
        await execute_command(INSERT_EVENT, *args)
