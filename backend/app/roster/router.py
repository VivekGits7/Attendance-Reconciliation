import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.auth import User, get_current_user
from app.common import (
    COMMON_ERROR_RESPONSES,
    BadRequestResponse,
    NotFoundResponse,
    PayloadTooLargeResponse,
    SortOrder,
    Weekday,
)
from app.common.spreadsheet import UPLOAD_FILE_RESPONSE, attachment_header
from app.error import AppException, DatabaseException
from app.limiter import limiter
from app.logger import get_logger
from app.roster.enums import RosterEmployeeSortBy, RosterManagerSortBy, RosterVersionSortBy
from app.roster.schemas import (
    EffectiveFromForm,
    RosterEmployeeListResponse,
    RosterFile,
    RosterManagerListResponse,
    RosterPreviewResponse,
    RosterVersionListResponse,
    RosterVersionResponse,
)
from app.roster.service import (
    list_employees,
    list_managers,
    list_versions,
    preview_roster,
    save_roster,
    version_file,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/api/roster", tags=["Roster"])

FILE_ERROR_RESPONSES = {
    400: {
        "model": BadRequestResponse,
        "description": "File is empty, not xlsx or csv, unreadable, or has no usable rows",
    },
    413: {"model": PayloadTooLargeResponse, "description": "File is larger than the import limit"},
}


@router.post(
    "/preview",
    response_model=RosterPreviewResponse,
    summary="Preview a roster file",
    responses={
        **COMMON_ERROR_RESPONSES,
        **FILE_ERROR_RESPONSES,
        200: {"model": RosterPreviewResponse, "description": "Roster parsed and compared"},
    },
)
@limiter.limit("10/minute")
async def preview_roster_file(
    request: Request,
    file: RosterFile,
    effective_from: EffectiveFromForm,
    current_user: User = Depends(get_current_user),
) -> RosterPreviewResponse:
    """
    Parse a roster file and compare it with the roster effective on that date. Nothing is saved.

    - **file**: roster file, required, xlsx or csv, sent as multipart form data
    - **effective_from**: first day the roster applies, required, a date like 2026-09-01
    - columns are Emp Code, Name, Manager Name, Base Location, Office Location, Monday to Friday
    - Manager Name, Leader, Department, Category, BU, Level and Remarks are optional
    - every sheet of a workbook is read and merged into one roster
    - common alternative header names and small spelling slips are accepted
    - weekday cells accept Yes, Y, 1, True, Present, No, N, 0, False or blank
    - errors list rows left out, warnings list kept rows worth checking, neither blocks a save
    - files above the import size limit are rejected with 413
    """
    try:
        preview = await preview_roster(file, effective_from)
        return RosterPreviewResponse(success=True, message="Roster preview ready", data=preview)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Roster preview failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/versions",
    response_model=RosterVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a roster version",
    responses={
        **COMMON_ERROR_RESPONSES,
        **FILE_ERROR_RESPONSES,
        200: {
            "model": RosterVersionResponse,
            "description": "Same file already saved for that date",
        },
        201: {"model": RosterVersionResponse, "description": "Roster version saved"},
    },
)
@limiter.limit("10/minute")
async def create_roster_version(
    request: Request,
    response: Response,
    file: RosterFile,
    effective_from: EffectiveFromForm,
    current_user: User = Depends(get_current_user),
) -> RosterVersionResponse:
    """
    Save a roster file as a new version effective from the given date.

    - **file**: roster file, required, xlsx or csv, sent as multipart form data
    - **effective_from**: first day the roster applies, required, a date like 2026-09-01
    - returns 201 for a new version, or 200 with duplicate true for the same file and date
    - saves the usable rows and keeps the preview errors and warnings with the version
    - rejects a file with no usable rows
    - files above the import size limit are rejected with 413
    """
    try:
        version, created = await save_roster(current_user, file, effective_from)
        if not created:
            response.status_code = status.HTTP_200_OK
        message = (
            "Roster version saved" if created else "This roster is already saved for that date"
        )
        return RosterVersionResponse(success=True, message=message, data=version)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Roster save failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/versions",
    response_model=RosterVersionListResponse,
    summary="List roster versions",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RosterVersionListResponse, "description": "Roster versions returned"},
    },
)
@limiter.limit("60/minute")
async def get_roster_versions(
    request: Request,
    date_from: date | None = Query(None, description="Earliest effective date"),
    date_to: date | None = Query(None, description="Latest effective date"),
    search: str | None = Query(None, max_length=200, description="Partial match on file name"),
    sort_by: RosterVersionSortBy = Query(
        RosterVersionSortBy.CREATED_AT, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.LATEST, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> RosterVersionListResponse:
    """
    List saved roster versions.

    - **date_from**, **date_to**: optional range on the effective date
    - **search**: optional partial match on file name
    - **sort_by**: created_at or effective_from, defaults to created_at
    - **sort_order**: latest, oldest, a_to_z or z_to_a, defaults to latest
    - **limit**: 1 to 100, defaults to 50, **offset** defaults to 0
    """
    try:
        items, total = await list_versions(
            date_from, date_to, search, sort_by, sort_order, limit, offset
        )
        return RosterVersionListResponse(
            success=True,
            message="Roster versions retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Roster version list failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/versions/{roster_version_id}/file",
    response_class=Response,
    summary="Download a roster upload",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: UPLOAD_FILE_RESPONSE,
        404: {"model": NotFoundResponse, "description": "No roster version with that id"},
    },
)
@limiter.limit("30/minute")
async def get_roster_version_file(
    request: Request,
    roster_version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Download the file behind a roster version.

    - **roster_version_id**: required, the version to download
    - versions saved now give back the exact file that was uploaded
    - older versions kept no original, so they give an Excel of the saved rows in the upload layout
    - the file name comes back in the Content-Disposition header
    """
    try:
        upload = await version_file(roster_version_id)
        return Response(
            content=upload.data,
            media_type=upload.content_type,
            headers={
                "Content-Disposition": attachment_header(upload.file_name),
                "Cache-Control": "no-store",
            },
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Roster file download failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/employees",
    response_model=RosterEmployeeListResponse,
    summary="List roster employees",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RosterEmployeeListResponse, "description": "Roster employees returned"},
        404: {"model": NotFoundResponse, "description": "No roster for that date or id"},
    },
)
@limiter.limit("60/minute")
async def get_roster_employees(
    request: Request,
    as_of: date | None = Query(None, description="Use the roster effective on this date"),
    roster_version_id: uuid.UUID | None = Query(None, description="Use this roster version"),
    search: str | None = Query(None, max_length=200, description="Partial match on name or code"),
    manager_name: str | None = Query(None, max_length=200, description="Exact manager name"),
    office_day: Weekday | None = Query(None, description="Only people in office that day"),
    not_scheduled: bool | None = Query(None, description="Only people with no office days"),
    sort_by: RosterEmployeeSortBy = Query(
        RosterEmployeeSortBy.EMPLOYEE_CODE, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> RosterEmployeeListResponse:
    """
    List employees on the roster effective on a date.

    - **as_of**: optional, defaults to today in the report timezone
    - **roster_version_id**: optional, takes priority over as_of
    - **search**: optional partial match on name or code
    - **manager_name**: optional exact manager, use Unassigned for blank managers
    - **office_day**: optional, monday to friday
    - **not_scheduled**: optional, true for people with no office days
    - **sort_by**: employee_code, employee_name or manager_name, defaults to employee_code
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    """
    try:
        data, total = await list_employees(
            as_of,
            roster_version_id,
            search,
            manager_name,
            office_day,
            not_scheduled,
            sort_by,
            sort_order,
            limit,
            offset,
        )
        return RosterEmployeeListResponse(
            success=True,
            message="Roster employees retrieved",
            data=data,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Roster employee list failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/managers",
    response_model=RosterManagerListResponse,
    summary="List roster managers",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": RosterManagerListResponse, "description": "Managers returned"},
        400: {"model": BadRequestResponse, "description": "Date range is incomplete or reversed"},
    },
)
@limiter.limit("60/minute")
async def get_roster_managers(
    request: Request,
    as_of: date | None = Query(None, description="Use the roster effective on this date"),
    date_from: date | None = Query(None, description="Period start, needs date_to"),
    date_to: date | None = Query(None, description="Period end, needs date_from"),
    search: str | None = Query(None, max_length=200, description="Partial match on manager"),
    sort_by: RosterManagerSortBy = Query(
        RosterManagerSortBy.MANAGER_NAME, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> RosterManagerListResponse:
    """
    List L1 managers for the reporting manager dropdown.

    - **as_of**: optional, defaults to today in the report timezone
    - **date_from**, **date_to**: optional, covers every roster version used in that period
    - **search**: optional partial match on manager name
    - **sort_by**: manager_name or employee_count, defaults to manager_name
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    - blank managers are grouped as Unassigned
    """
    try:
        items, total = await list_managers(
            as_of, date_from, date_to, search, sort_by, sort_order, limit, offset
        )
        return RosterManagerListResponse(
            success=True,
            message="Managers retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Roster manager list failed: %s", error)
        raise DatabaseException() from error
