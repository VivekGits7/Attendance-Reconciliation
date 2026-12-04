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
)
from app.common.dates import last_complete_week, local_today
from app.common.spreadsheet import UPLOAD_FILE_RESPONSE, attachment_header
from app.error import AppException, DatabaseException
from app.limiter import limiter
from app.logger import get_logger
from app.punch.enums import PunchImportSortBy, PunchSortBy, UnmatchedSortBy
from app.punch.schemas import (
    PunchFile,
    PunchImportListResponse,
    PunchImportResponse,
    PunchListResponse,
    PunchPreviewResponse,
    UnmatchedListResponse,
)
from app.punch.service import (
    import_file,
    import_punches,
    list_imports,
    list_punches,
    list_unmatched,
    preview_punches,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/api/punches", tags=["Punches"])

FILE_ERROR_RESPONSES = {
    400: {
        "model": BadRequestResponse,
        "description": "No roster yet, empty or unreadable file, wrong type, or rows with errors",
    },
    413: {"model": PayloadTooLargeResponse, "description": "File is larger than the import limit"},
}


@router.post(
    "/imports/preview",
    response_model=PunchPreviewResponse,
    summary="Preview an access card file",
    responses={
        **COMMON_ERROR_RESPONSES,
        **FILE_ERROR_RESPONSES,
        200: {"model": PunchPreviewResponse, "description": "File parsed and checked"},
    },
)
@limiter.limit("10/minute")
async def preview_punch_file(
    request: Request,
    file: PunchFile,
    current_user: User = Depends(get_current_user),
) -> PunchPreviewResponse:
    """
    Parse an access card file and check it against saved punches and the roster. Nothing is saved.

    - **file**: access card file, required, xlsx or csv, sent as multipart form data
    - columns are EmployeeCode and AttDate, while EmployeeName, FirstPunch and EndPunch are optional
    - a row with only a code and a date counts as present, and never clears times already saved
    - common alternative header names and small spelling slips are accepted
    - csv dates use ISO format like 2026-09-03 and 2026-09-03 09:15:00
    - needs at least one saved roster version
    - previously imported files can be approved again when punches are missing
    - changed saved times are listed in conflicts as before and after values for approval
    - unmatched lists codes not on the roster, roster_without_swipes lists the reverse
    - files above the import size limit are rejected with 413
    """
    try:
        preview = await preview_punches(file)
        return PunchPreviewResponse(success=True, message="Import preview ready", data=preview)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Punch preview failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/imports",
    response_model=PunchImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Import an access card file",
    responses={
        **COMMON_ERROR_RESPONSES,
        **FILE_ERROR_RESPONSES,
        200: {"model": PunchImportResponse, "description": "Existing import verified or repaired"},
        201: {"model": PunchImportResponse, "description": "Punches imported"},
    },
)
@limiter.limit("10/minute")
async def create_punch_import(
    request: Request,
    response: Response,
    file: PunchFile,
    current_user: User = Depends(get_current_user),
) -> PunchImportResponse:
    """
    Import an access card file. The whole file is saved or nothing is.

    - **file**: access card file, required, xlsx or csv, sent as multipart form data
    - identical days already saved are skipped
    - returns 200 with duplicate true when this exact file was imported before
    - reimport restores missing days under the original import and skips identical days
    - changed times replace the saved record for the same employee code and date
    - days absent from the uploaded file are retained
    - added, updated, and skipped counts describe this request
    """
    try:
        result, created = await import_punches(current_user, file)
        if not created:
            response.status_code = status.HTTP_200_OK
        if result.updated:
            message = (
                f"{result.added} new records saved, {result.updated} existing records updated, "
                f"{result.skipped} identical records skipped"
            )
        elif created:
            message = (
                f"{result.added} new records saved, {result.skipped} identical records skipped"
            )
        elif result.added:
            message = (
                f"{result.added} missing records restored, "
                f"{result.skipped} identical records skipped"
            )
        else:
            message = "This file was already imported, nothing changed"
        return PunchImportResponse(success=True, message=message, data=result)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Punch import failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/imports",
    response_model=PunchImportListResponse,
    summary="List punch imports",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": PunchImportListResponse, "description": "Imports returned"},
    },
)
@limiter.limit("60/minute")
async def get_punch_imports(
    request: Request,
    date_from: date | None = Query(None, description="Imports on or after this day"),
    date_to: date | None = Query(None, description="Imports on or before this day"),
    search: str | None = Query(None, max_length=200, description="Partial match on file name"),
    sort_by: PunchImportSortBy = Query(
        PunchImportSortBy.CREATED_AT, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.LATEST, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> PunchImportListResponse:
    """
    List completed punch imports.

    - **date_from**, **date_to**: optional range on the import day
    - **search**: optional partial match on file name
    - **sort_by**: created_at or date_from, defaults to created_at
    - **sort_order**: latest, oldest, a_to_z or z_to_a, defaults to latest
    """
    try:
        items, total = await list_imports(
            date_from, date_to, search, sort_by, sort_order, limit, offset
        )
        return PunchImportListResponse(
            success=True,
            message="Imports retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Punch import list failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/imports/{punch_import_id}/file",
    response_class=Response,
    summary="Download a swipe upload",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: UPLOAD_FILE_RESPONSE,
        404: {"model": NotFoundResponse, "description": "No swipe upload with that id"},
    },
)
@limiter.limit("30/minute")
async def get_punch_import_file(
    request: Request,
    punch_import_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Download the file behind a swipe upload.

    - **punch_import_id**: required, the upload to download
    - uploads made now give back the exact file that was uploaded
    - older uploads kept no original, so they give an Excel of the swipes still saved under them
    - the file name comes back in the Content-Disposition header
    """
    try:
        upload = await import_file(punch_import_id)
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
        logger.error("Swipe file download failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "",
    response_model=PunchListResponse,
    summary="List punch records",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": PunchListResponse, "description": "Punches returned"},
        400: {"model": BadRequestResponse, "description": "Date range is reversed"},
    },
)
@limiter.limit("60/minute")
async def get_punches(
    request: Request,
    employee_code: str | None = Query(None, max_length=100, description="Exact employee code"),
    date_from: date | None = Query(None, description="Earliest attendance date"),
    date_to: date | None = Query(None, description="Latest attendance date"),
    punch_import_id: uuid.UUID | None = Query(None, description="Only rows from this import"),
    unmatched_only: bool = Query(False, description="Only codes missing from the roster"),
    search: str | None = Query(None, max_length=100, description="Partial match on code"),
    sort_by: PunchSortBy = Query(PunchSortBy.CREATED_AT, description="Column to sort on"),
    sort_order: SortOrder = Query(SortOrder.LATEST, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> PunchListResponse:
    """
    List saved punch records.

    - **employee_code**: optional exact code
    - **date_from**, **date_to**: optional range on the attendance date
    - **punch_import_id**: optional, rows saved by one import
    - **unmatched_only**: optional, rows whose code is not on that day's roster
    - **search**: optional partial match on code
    - **sort_by**: created_at, attendance_date or employee_code, defaults to created_at
    - **sort_order**: latest, oldest, a_to_z or z_to_a, defaults to latest
    """
    try:
        items, total = await list_punches(
            employee_code,
            date_from,
            date_to,
            punch_import_id,
            unmatched_only,
            search,
            sort_by,
            sort_order,
            limit,
            offset,
        )
        return PunchListResponse(
            success=True,
            message="Punches retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Punch list failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/unmatched",
    response_model=UnmatchedListResponse,
    summary="List codes missing from the roster",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": UnmatchedListResponse, "description": "Unmatched codes returned"},
        400: {"model": BadRequestResponse, "description": "Date range is reversed"},
    },
)
@limiter.limit("60/minute")
async def get_unmatched_codes(
    request: Request,
    date_from: date | None = Query(None, description="Period start, defaults to last week"),
    date_to: date | None = Query(None, description="Period end, defaults to last week"),
    search: str | None = Query(None, max_length=100, description="Partial match on code"),
    sort_by: UnmatchedSortBy = Query(
        UnmatchedSortBy.EMPLOYEE_CODE, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> UnmatchedListResponse:
    """
    List punch codes that are not on the roster effective on their punch date.

    - **date_from**, **date_to**: optional, default to the last full Monday to Sunday week
    - **search**: optional partial match on code
    - **sort_by**: employee_code or days, defaults to employee_code
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    """
    try:
        default_start, default_end = last_complete_week(local_today())
        items, total = await list_unmatched(
            date_from or default_start,
            date_to or default_end,
            search,
            sort_by,
            sort_order,
            limit,
            offset,
        )
        return UnmatchedListResponse(
            success=True,
            message="Unmatched codes retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Unmatched code list failed: %s", error)
        raise DatabaseException() from error
