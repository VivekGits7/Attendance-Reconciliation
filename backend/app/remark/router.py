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
from app.limiter import limiter
from app.logger import get_logger
from app.remark.enums import RemarkCategory, RemarkSortBy
from app.remark.schemas import (
    RemarkItemResponse,
    RemarkKeywordCreateRequest,
    RemarkKeywordListResponse,
    RemarkKeywordResponse,
    RemarkKeywordUpdateRequest,
    RemarkListResponse,
    RemarkOverrideRequest,
)
from app.remark.service import (
    create_keyword,
    delete_keyword,
    list_keywords,
    list_remarks,
    save_override,
    update_keyword,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/api/remarks", tags=["Remarks"])


@router.get(
    "",
    response_model=RemarkListResponse,
    summary="List roster remarks and how each was read",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RemarkListResponse, "description": "Remarks returned"},
    },
)
@limiter.limit("60/minute")
async def get_remarks(
    request: Request,
    roster_month: date = Query(description="Any day in the roster month"),
    needs_review: bool | None = Query(None, description="Only remarks HR needs to check, or not"),
    category: RemarkCategory | None = Query(None, description="Only this category"),
    search: str | None = Query(None, max_length=200, description="Partial match on any text"),
    manager_name: str | None = Query(
        None, max_length=200, description="Exact manager, use Unassigned for blank managers"
    ),
    sort_by: RemarkSortBy = Query(RemarkSortBy.EMPLOYEE_CODE, description="Column to sort by"),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="a_to_z or z_to_a"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> RemarkListResponse:
    """
    List the remarks in a month's roster and how the system read each one.

    - **roster_month**: required, any day in the month, reads that month's latest roster
    - **needs_review**: optional, true is the remarks needing review list
    - **category**: optional, leave, remote, onsite, notice_period, other, flag_only, not_excused
    - **search**: optional partial match on code, name or remark
    - **manager_name**: optional exact manager, case does not matter, Unassigned for blank
    - **sort_by**: employee_code, employee_name, manager_name or excused_days, default employee_code
    - **sort_order**: a_to_z or z_to_a, defaults to a_to_z
    - **limit**: rows per page, 1 to 100, defaults to 50
    - **offset**: rows to skip, defaults to 0
    - review_reason is unrecognized, flag_only, undated_leave or unreadable_dates
    """
    try:
        items, total = await list_remarks(
            roster_month,
            needs_review,
            category,
            search,
            limit,
            offset,
            manager_name,
            sort_by,
            sort_order,
        )
        return RemarkListResponse(
            success=True,
            message="Remarks retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Remark list failed: %s", error)
        raise DatabaseException() from error


@router.put(
    "/overrides",
    response_model=RemarkItemResponse,
    summary="Set how a remark should be read",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RemarkItemResponse, "description": "Override saved"},
        404: {"model": NotFoundResponse, "description": "No remark in that month's roster"},
    },
)
@limiter.limit("30/minute")
async def put_override(
    request: Request,
    data: RemarkOverrideRequest,
    current_user: User = Depends(get_current_user),
) -> RemarkItemResponse:
    """
    Save HR's decision on one remark, replacing any earlier decision for that month.

    - **roster_month**: required, any day in the month
    - **employee_code**: required, must have a remark in that month's roster
    - **category**: required, leave, remote, onsite, notice_period, other or not_excused
    - **excused_dates**: optional, days inside that month, leave out to excuse the whole month
    - not_excused keeps every day in the reconciliation and takes no dates
    - the decision stops applying if the remark text changes in a later upload
    """
    try:
        item = await save_override(current_user, data)
        return RemarkItemResponse(success=True, message="Remark updated", data=item)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Remark override failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/keywords",
    response_model=RemarkKeywordListResponse,
    summary="List remark keywords",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RemarkKeywordListResponse, "description": "Keywords returned"},
    },
)
@limiter.limit("60/minute")
async def get_keywords(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> RemarkKeywordListResponse:
    """
    List every keyword used to read remarks, ordered by category then keyword.
    """
    try:
        return RemarkKeywordListResponse(
            success=True, message="Keywords retrieved", data=await list_keywords()
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Keyword list failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/keywords",
    response_model=RemarkKeywordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a remark keyword",
    responses={
        **COMMON_ERROR_RESPONSES,
        201: {"model": RemarkKeywordResponse, "description": "Keyword added"},
        409: {"model": ConflictResponse, "description": "That keyword already exists"},
    },
)
@limiter.limit("30/minute")
async def post_keyword(
    request: Request,
    data: RemarkKeywordCreateRequest,
    current_user: User = Depends(get_current_user),
) -> RemarkKeywordResponse:
    """
    Add a keyword without a code change, for example a client name.

    - **keyword**: required, 1 to 100 characters
    - keywords match whole words and ignore case and punctuation
    - **category**: required, leave, remote, onsite, notice_period, other or flag_only
    - flag_only remarks are listed for HR and excuse nothing, even if they match another keyword
    """
    try:
        keyword = await create_keyword(current_user, data)
        return RemarkKeywordResponse(success=True, message="Keyword added", data=keyword)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Keyword creation failed: %s", error)
        raise DatabaseException() from error


@router.patch(
    "/keywords/{remark_keyword_id}",
    response_model=RemarkKeywordResponse,
    summary="Edit a remark keyword",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RemarkKeywordResponse, "description": "Keyword updated"},
        400: {"model": BadRequestResponse, "description": "Keyword id is not a valid UUID"},
        404: {"model": NotFoundResponse, "description": "Keyword not found"},
        409: {"model": ConflictResponse, "description": "That keyword already exists"},
    },
)
@limiter.limit("30/minute")
async def patch_keyword(
    request: Request,
    remark_keyword_id: str,
    data: RemarkKeywordUpdateRequest,
    current_user: User = Depends(get_current_user),
) -> RemarkKeywordResponse:
    """
    Change a keyword's text or category.

    - **remark_keyword_id**: the keyword's UUID, passed in the path
    - **keyword**: optional, 1 to 100 characters
    - **category**: optional, leave, remote, onsite, notice_period, other or flag_only
    - send at least one of them
    """
    try:
        validate_uuid((remark_keyword_id, "remark_keyword_id"))
        keyword = await update_keyword(current_user, uuid.UUID(remark_keyword_id), data)
        return RemarkKeywordResponse(success=True, message="Keyword updated", data=keyword)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Keyword update failed: %s", error)
        raise DatabaseException() from error


@router.delete(
    "/keywords/{remark_keyword_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a remark keyword",
    responses={
        **COMMON_ERROR_RESPONSES,
        204: {"description": "Keyword removed, no response body"},
        400: {"model": BadRequestResponse, "description": "Keyword id is not a valid UUID"},
        404: {"model": NotFoundResponse, "description": "Keyword not found"},
    },
)
@limiter.limit("30/minute")
async def remove_keyword(
    request: Request,
    remark_keyword_id: str,
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Remove a keyword.

    - **remark_keyword_id**: the keyword's UUID, passed in the path
    - remarks that only matched this keyword go to the review list
    """
    try:
        validate_uuid((remark_keyword_id, "remark_keyword_id"))
        await delete_keyword(current_user, uuid.UUID(remark_keyword_id))
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Keyword removal failed: %s", error)
        raise DatabaseException() from error
