import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status

from app.auth import User, get_current_user
from app.common import (
    COMMON_ERROR_RESPONSES,
    BadRequestResponse,
    NotFoundResponse,
    ServiceUnavailableResponse,
    SortOrder,
)
from app.common.spreadsheet import CSV_CONTENT_TYPE, PDF_CONTENT_TYPE, XLSX_CONTENT_TYPE
from app.error import AppException, DatabaseException, validate_uuid
from app.limiter import limiter
from app.logger import get_logger
from app.report.enums import (
    Finding,
    ImportSource,
    ManagerSortBy,
    ReportEmployeeSortBy,
    SavedReportSortBy,
)
from app.report.schemas import (
    DashboardResponse,
    EmployeeDaysResponse,
    ExportRequest,
    ManagerComplianceListResponse,
    ReportEmployeeListResponse,
    ReviewUpdateRequest,
    ReviewUpdateResponse,
    SavedReportListResponse,
    SavedReportResponse,
    SaveReportRequest,
)
from app.report.service import (
    dashboard,
    employee_days,
    employee_rows,
    export_report,
    import_template,
    list_saved_reports,
    manager_rows,
    save_report,
    update_review,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/api/reports", tags=["Reports"])

REPORT_ERROR_RESPONSES = {
    400: {
        "model": BadRequestResponse,
        "description": "Bad period, period longer than allowed, or no roster covers the start",
    },
    404: {"model": NotFoundResponse, "description": "Saved report not found"},
}
DATE_FROM_QUERY = Query(None, description="Period start, defaults to last full week")
DATE_TO_QUERY = Query(None, description="Period end, defaults to last full week")
REPORT_ID_QUERY = Query(None, description="Saved report id, overrides the dates")
MANAGER_QUERY = Query(None, max_length=200, description="Only this L1 manager's team")
EXPORT_FILE_SCHEMA = {"schema": {"type": "string", "format": "binary"}}
EXPORT_CONTENT = {
    PDF_CONTENT_TYPE: EXPORT_FILE_SCHEMA,
    XLSX_CONTENT_TYPE: EXPORT_FILE_SCHEMA,
    CSV_CONTENT_TYPE: EXPORT_FILE_SCHEMA,
}


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Get the dashboard",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        200: {"model": DashboardResponse, "description": "Dashboard returned"},
    },
)
@limiter.limit("60/minute")
async def get_dashboard(
    request: Request,
    date_from: date | None = DATE_FROM_QUERY,
    date_to: date | None = DATE_TO_QUERY,
    report_id: uuid.UUID | None = REPORT_ID_QUERY,
    manager_name: str | None = MANAGER_QUERY,
    current_user: User = Depends(get_current_user),
) -> DashboardResponse:
    """
    Summary cards, top and bottom 5, weekly trend and data notes for a period.

    - **date_from**, **date_to**: optional, both or neither, defaults to last full week
    - **report_id**: optional saved report, its snapshot is used instead of live data
    - **manager_name**: optional, one L1 manager, use Unassigned for blank managers
    - compliance is present days divided by expected days, rounded to one decimal
    """
    try:
        data = await dashboard(date_from, date_to, report_id, manager_name)
        return DashboardResponse(success=True, message="Dashboard ready", data=data)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Dashboard failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/employees",
    response_model=ReportEmployeeListResponse,
    summary="List employee attendance",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        200: {"model": ReportEmployeeListResponse, "description": "Employee rows returned"},
    },
)
@limiter.limit("60/minute")
async def get_report_employees(
    request: Request,
    date_from: date | None = DATE_FROM_QUERY,
    date_to: date | None = DATE_TO_QUERY,
    report_id: uuid.UUID | None = REPORT_ID_QUERY,
    manager_name: str | None = MANAGER_QUERY,
    search: str | None = Query(None, max_length=200, description="Partial match on name or code"),
    finding: Finding | None = Query(None, description="Only this attendance finding"),
    needs_attention: bool | None = Query(None, description="Only people with missed days"),
    reviewed: bool | None = Query(None, description="Review state, saved reports only"),
    sort_by: ReportEmployeeSortBy = Query(
        ReportEmployeeSortBy.EMPLOYEE_CODE, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> ReportEmployeeListResponse:
    """
    The employee attendance table for a period or a saved report.

    - **date_from**, **date_to**, **report_id**, **manager_name**: same as the dashboard
    - **search**: optional partial match on name or code
    - **finding**: optional, all_recorded, some_missed, absent_all_days or not_scheduled
    - **needs_attention**: optional, true for people with missed days
    - **reviewed**: optional, saved reports only
    - **sort_by**: employee_code, employee_name, manager_name, compliance or missed_days
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    - review is null on live reports
    """
    try:
        items, total = await employee_rows(
            date_from,
            date_to,
            report_id,
            manager_name,
            search,
            finding,
            needs_attention,
            reviewed,
            sort_by,
            sort_order,
            limit,
            offset,
        )
        return ReportEmployeeListResponse(
            success=True,
            message="Employee attendance retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Employee attendance list failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/employees/{employee_code}/days",
    response_model=EmployeeDaysResponse,
    summary="Get one employee day by day",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        200: {"model": EmployeeDaysResponse, "description": "Daily attendance returned"},
        404: {"model": NotFoundResponse, "description": "Employee or saved report not found"},
    },
)
@limiter.limit("60/minute")
async def get_employee_days(
    request: Request,
    employee_code: str = Path(min_length=1, max_length=100, description="Employee code"),
    date_from: date | None = DATE_FROM_QUERY,
    date_to: date | None = DATE_TO_QUERY,
    report_id: uuid.UUID | None = REPORT_ID_QUERY,
    current_user: User = Depends(get_current_user),
) -> EmployeeDaysResponse:
    """
    Every date in the period for one employee, for week and month calendar views.

    - **employee_code**: passed in the path, matched after trimming and uppercasing
    - **date_from**, **date_to**, **report_id**: same as the dashboard
    - status is present, absent, not_scheduled, holiday, weekend or not_on_roster
    - punch times are shown on any day that has them
    """
    try:
        data = await employee_days(employee_code, date_from, date_to, report_id)
        return EmployeeDaysResponse(success=True, message="Daily attendance retrieved", data=data)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Employee day view failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/managers",
    response_model=ManagerComplianceListResponse,
    summary="List manager compliance",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        200: {"model": ManagerComplianceListResponse, "description": "Manager rows returned"},
    },
)
@limiter.limit("60/minute")
async def get_manager_compliance(
    request: Request,
    date_from: date | None = DATE_FROM_QUERY,
    date_to: date | None = DATE_TO_QUERY,
    report_id: uuid.UUID | None = REPORT_ID_QUERY,
    manager_name: str | None = MANAGER_QUERY,
    search: str | None = Query(None, max_length=200, description="Partial match on manager"),
    sort_by: ManagerSortBy = Query(ManagerSortBy.MANAGER_NAME, description="Column to sort on"),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> ManagerComplianceListResponse:
    """
    Compliance per L1 manager, ranked by compliance.

    - **date_from**, **date_to**, **report_id**, **manager_name**: same as the dashboard
    - **search**: optional partial match on manager name
    - **sort_by**: manager_name, compliance, employees or absent_days
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    - managers with no expected days have no rank
    """
    try:
        items, total = await manager_rows(
            date_from,
            date_to,
            report_id,
            manager_name,
            search,
            sort_by,
            sort_order,
            limit,
            offset,
        )
        return ManagerComplianceListResponse(
            success=True,
            message="Manager compliance retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Manager compliance list failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "",
    response_model=SavedReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a report for review",
    responses={
        **COMMON_ERROR_RESPONSES,
        201: {"model": SavedReportResponse, "description": "Report saved"},
        400: REPORT_ERROR_RESPONSES[400],
    },
)
@limiter.limit("20/minute")
async def create_saved_report(
    request: Request,
    data: SaveReportRequest,
    current_user: User = Depends(get_current_user),
) -> SavedReportResponse:
    """
    Snapshot a period so HR can review it. Later punches or holiday edits never change it.

    - **date_from**, **date_to**: required
    - **label**: optional, defaults to the date range
    """
    try:
        saved = await save_report(current_user, data)
        return SavedReportResponse(success=True, message="Report saved for review", data=saved)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Report save failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "",
    response_model=SavedReportListResponse,
    summary="List saved reports",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": SavedReportListResponse, "description": "Saved reports returned"},
        400: {"model": BadRequestResponse, "description": "Date range is reversed"},
    },
)
@limiter.limit("60/minute")
async def get_saved_reports(
    request: Request,
    search: str | None = Query(None, max_length=200, description="Partial match on label"),
    date_from: date | None = Query(None, description="Reports overlapping on or after this day"),
    date_to: date | None = Query(None, description="Reports overlapping on or before this day"),
    sort_by: SavedReportSortBy = Query(
        SavedReportSortBy.CREATED_AT, description="Column to sort on"
    ),
    sort_order: SortOrder = Query(SortOrder.LATEST, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> SavedReportListResponse:
    """
    List saved reports for the saved reports dropdown.

    - **search**: optional partial match on label
    - **date_from**, **date_to**: optional, reports whose period overlaps this range
    - **sort_by**: created_at or date_from, defaults to created_at
    - **sort_order**: latest, oldest, a_to_z or z_to_a, defaults to latest
    """
    try:
        items, total = await list_saved_reports(
            search, date_from, date_to, sort_by, sort_order, limit, offset
        )
        return SavedReportListResponse(
            success=True,
            message="Saved reports retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Saved report list failed: %s", error)
        raise DatabaseException() from error


@router.patch(
    "/{report_id}/employees/{employee_code}/review",
    response_model=ReviewUpdateResponse,
    summary="Mark an employee reviewed",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ReviewUpdateResponse, "description": "Review updated"},
        400: {"model": BadRequestResponse, "description": "Report id is not a valid UUID"},
        404: {"model": NotFoundResponse, "description": "Report or employee not found"},
    },
)
@limiter.limit("60/minute")
async def patch_review(
    request: Request,
    data: ReviewUpdateRequest,
    report_id: str,
    employee_code: str = Path(min_length=1, max_length=100, description="Employee code"),
    current_user: User = Depends(get_current_user),
) -> ReviewUpdateResponse:
    """
    Mark an employee reviewed on a saved report, or undo it.

    - **report_id**: saved report UUID, passed in the path
    - **employee_code**: passed in the path
    - **reviewed**: required, true or false
    - **note**: optional, up to 2000 characters, keeps the old note when left out
    - review never changes compliance
    """
    try:
        validate_uuid((report_id, "report_id"))
        data_out = await update_review(current_user, uuid.UUID(report_id), employee_code, data)
        return ReviewUpdateResponse(success=True, message="Review updated", data=data_out)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Review update failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/export",
    response_class=Response,
    summary="Export a report",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        503: {"model": ServiceUnavailableResponse, "description": "PDF printer unavailable"},
        200: {
            "description": "Report file sent as a download",
            "content": EXPORT_CONTENT,
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment header with the download file name",
                    "schema": {
                        "type": "string",
                        "example": 'attachment; filename="attendance_2026-09-07_2026-09-13.pdf"',
                    },
                }
            },
        },
    },
)
@limiter.limit("10/minute")
async def post_export(
    request: Request,
    data: ExportRequest,
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Build a PDF, Excel or CSV report and send it straight back as a file download.

    - **date_from**, **date_to**: optional live period, both or neither
    - **report_id**: optional saved report, overrides the dates
    - **manager_name**: optional, one manager's span of control
    - **needs_attention_only**: optional, defaults to false
    - **search**: optional, employee name or code contains this text
    - **finding**: optional, one of all_recorded, some_missed, absent_all_days, not_scheduled
    - **reviewed**: optional, saved reports only, true or false
    - **sort_by**: optional, employee_name, employee_code, manager_name, compliance, missed_days
    - **sort_order**: optional, one of a_to_z, z_to_a, latest, oldest, defaults to a_to_z
    - **format**: pdf, xlsx or csv, defaults to pdf
    - summary, top and bottom 5, weekly trend and managers follow the dates and manager
    - employee lists follow every filter above, in the chosen sort order
    - pdf mirrors the dashboard look, xlsx has one sheet per section, csv stacks the same sections
    - returns 503 when the PDF printer is unavailable
    - the file name comes back in the Content-Disposition header
    """
    try:
        export = await export_report(current_user, data)
        return Response(
            content=export.data,
            media_type=export.content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{export.file_name}"',
                "Cache-Control": "no-store",
            },
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Report export failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/templates",
    response_class=Response,
    summary="Download an import template",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "description": "Empty Excel template sent as a download",
            "content": {XLSX_CONTENT_TYPE: EXPORT_FILE_SCHEMA},
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment header with the template file name",
                    "schema": {
                        "type": "string",
                        "example": 'attachment; filename="roster_template.xlsx"',
                    },
                }
            },
        },
    },
)
@limiter.limit("30/minute")
async def get_import_template(
    request: Request,
    source: ImportSource = Query(..., description="Which template to download"),
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Download the Excel template for a roster or access-card upload.

    - **source**: required, either roster or punches
    - the first sheet is the empty upload sheet with the exact column headers the import expects
    - an Example rows sheet shows filled sample rows, and a How to fill sheet explains every column
    - roster office day columns only accept Yes or blank
    - the file name comes back in the Content-Disposition header
    """
    try:
        template = import_template(source)
        return Response(
            content=template.data,
            media_type=template.content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{template.file_name}"',
                "Cache-Control": "no-store",
            },
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Import template build failed: %s", error)
        raise HTTPException(status_code=500, detail="Internal server error") from error
