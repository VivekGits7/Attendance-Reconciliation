import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.activity.enums import ActivitySortBy
from app.activity.schemas import ActivityListResponse
from app.activity.service import list_activity
from app.auth import User, get_current_user
from app.common import (
    COMMON_ERROR_RESPONSES,
    AuditAction,
    AuditEntity,
    BadRequestResponse,
    SortOrder,
)
from app.error import AppException, DatabaseException
from app.limiter import limiter
from app.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/activity", tags=["Activity"])


@router.get(
    "",
    response_model=ActivityListResponse,
    summary="List workspace activity",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ActivityListResponse, "description": "Activity returned"},
        400: {"model": BadRequestResponse, "description": "Date range is reversed"},
    },
)
@limiter.limit("60/minute")
async def get_activity(
    request: Request,
    action: AuditAction | None = Query(None, description="Only this action"),
    entity_type: AuditEntity | None = Query(None, description="Only this kind of record"),
    report_id: uuid.UUID | None = Query(None, description="Only events for this saved report"),
    employee_code: str | None = Query(None, max_length=100, description="Only this employee"),
    date_from: date | None = Query(None, description="Events on or after this day"),
    date_to: date | None = Query(None, description="Events on or before this day"),
    sort_by: ActivitySortBy = Query(ActivitySortBy.CREATED_AT, description="Column to sort on"),
    sort_order: SortOrder = Query(SortOrder.LATEST, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> ActivityListResponse:
    """
    List imports, roster saves, holiday changes, saved reports, reviews and exports.

    - **action**: optional, for example punch_import_completed or review_updated
    - **entity_type**: optional, roster_version, punch_import, holiday or report
    - **report_id**: optional, events for one saved report, including its reviews
    - **employee_code**: optional, review events for one employee
    - **date_from**, **date_to**: optional range on the event day
    - **sort_by**: created_at or action, defaults to created_at
    - **sort_order**: latest, oldest, a_to_z or z_to_a, defaults to latest
    """
    try:
        items, total = await list_activity(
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
        return ActivityListResponse(
            success=True,
            message="Activity retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Activity list failed: %s", error)
        raise DatabaseException() from error
