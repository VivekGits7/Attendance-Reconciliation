import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.auth import User, get_current_user
from app.common import (
    COMMON_ERROR_RESPONSES,
    BadRequestResponse,
    ConflictResponse,
    NotFoundResponse,
    SortOrder,
)
from app.error import AppException, DatabaseException, validate_uuid
from app.holiday.enums import HolidaySortBy
from app.holiday.schemas import HolidayCreateRequest, HolidayListResponse, HolidayResponse
from app.holiday.service import create_holiday, delete_holiday, list_holidays
from app.limiter import limiter
from app.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/holidays", tags=["Holidays"])


@router.get(
    "",
    response_model=HolidayListResponse,
    summary="List holidays",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": HolidayListResponse, "description": "Holidays returned"},
        400: {"model": BadRequestResponse, "description": "Date range is reversed"},
    },
)
@limiter.limit("60/minute")
async def get_holidays(
    request: Request,
    year: int | None = Query(None, ge=2000, le=2100, description="Holidays in this year"),
    date_from: date | None = Query(None, description="Earliest holiday date"),
    date_to: date | None = Query(None, description="Latest holiday date"),
    search: str | None = Query(None, max_length=200, description="Partial match on name"),
    sort_by: HolidaySortBy = Query(HolidaySortBy.HOLIDAY_DATE, description="Column to sort on"),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> HolidayListResponse:
    """
    List holidays used to skip office days in reports.

    - **year**: optional, 2000 to 2100
    - **date_from**, **date_to**: optional range on the holiday date
    - **search**: optional partial match on the holiday name
    - **sort_by**: holiday_date or created_at, defaults to holiday_date
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    """
    try:
        items, total = await list_holidays(
            year, date_from, date_to, search, sort_by, sort_order, limit, offset
        )
        return HolidayListResponse(
            success=True,
            message="Holidays retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Holiday list failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "",
    response_model=HolidayResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a holiday",
    responses={
        **COMMON_ERROR_RESPONSES,
        201: {"model": HolidayResponse, "description": "Holiday added"},
        409: {"model": ConflictResponse, "description": "That date already has a holiday"},
    },
)
@limiter.limit("30/minute")
async def add_holiday(
    request: Request,
    data: HolidayCreateRequest,
    current_user: User = Depends(get_current_user),
) -> HolidayResponse:
    """
    Add a holiday so reports skip that date.

    - **holiday_date**: required, one holiday per date
    - **description**: required, 1 to 200 characters
    - only reports generated afterwards use it, saved reports stay unchanged
    """
    try:
        holiday = await create_holiday(current_user, data)
        return HolidayResponse(success=True, message="Holiday added", data=holiday)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Holiday creation failed: %s", error)
        raise DatabaseException() from error


@router.delete(
    "/{holiday_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a holiday",
    responses={
        **COMMON_ERROR_RESPONSES,
        204: {"description": "Holiday removed, no response body"},
        400: {"model": BadRequestResponse, "description": "Holiday id is not a valid UUID"},
        404: {"model": NotFoundResponse, "description": "Holiday not found"},
    },
)
@limiter.limit("30/minute")
async def remove_holiday(
    request: Request,
    holiday_id: str,
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Remove a holiday.

    - **holiday_id**: the holiday's UUID, passed in the path
    - only reports generated afterwards change, saved reports stay unchanged
    """
    try:
        validate_uuid((holiday_id, "holiday_id"))
        await delete_holiday(current_user, uuid.UUID(holiday_id))
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Holiday removal failed: %s", error)
        raise DatabaseException() from error
