import uuid
from dataclasses import replace
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status

from app.auth import User, get_current_user
from app.common import (
    COMMON_ERROR_RESPONSES,
    BadRequestResponse,
    NotFoundResponse,
    PayloadTooLargeResponse,
    ServiceUnavailableResponse,
    SortOrder,
)
from app.common.spreadsheet import (
    CSV_CONTENT_TYPE,
    PDF_CONTENT_TYPE,
    XLSX_CONTENT_TYPE,
    ZIP_CONTENT_TYPE,
)
from app.error import AppException, DatabaseException, validate_uuid
from app.limiter import limiter
from app.logger import get_logger
from app.report.enums import (
    ActionStatus,
    ExceptionType,
    Finding,
    ImportSource,
    ManagerSortBy,
    ReportEmployeeSortBy,
    SavedReportSortBy,
)
from app.report.schemas import (
    ActionFiles,
    ActionImportResponse,
    DashboardResponse,
    DataErrorListResponse,
    EmployeeDaysResponse,
    ExportRequest,
    ManagerComplianceListResponse,
    MonthlyTrendResponse,
    ReportEmployeeListResponse,
    ReportFilterOptionsResponse,
    ReviewUpdateRequest,
    ReviewUpdateResponse,
    SavedReportListResponse,
    SavedReportResponse,
    SaveReportRequest,
)
from app.report.service import (
    dashboard,
    data_errors,
    employee_days,
    employee_rows,
    export_report,
    filter_options,
    import_actions,
    import_template,
    list_saved_reports,
    manager_packs,
    manager_rows,
    monthly_rows,
    save_report,
    update_review,
)
from app.report.utils import EmployeeFilters

logger = get_logger(__name__)
router = APIRouter(prefix="/api/reports", tags=["Reports"])

REPORT_ERROR_RESPONSES = {
    400: {
        "model": BadRequestResponse,
        "description": "Bad period, period longer than allowed, or no roster covers the start",
    },
    404: {"model": NotFoundResponse, "description": "Saved report not found"},
}
DATE_FROM_QUERY = Query(None, description="Period start, defaults to last full month")
DATE_TO_QUERY = Query(None, description="Period end, defaults to last full month")
REPORT_ID_QUERY = Query(None, description="Saved report id, overrides the dates")
MANAGER_QUERY = Query(None, max_length=200, description="Only this L1 manager's team")
EXPORT_FILE_SCHEMA = {"schema": {"type": "string", "format": "binary"}}
EXPORT_CONTENT = {
    PDF_CONTENT_TYPE: EXPORT_FILE_SCHEMA,
    XLSX_CONTENT_TYPE: EXPORT_FILE_SCHEMA,
    CSV_CONTENT_TYPE: EXPORT_FILE_SCHEMA,
}


def cut_filters(
    manager_name: str | None = MANAGER_QUERY,
    leader: str | None = Query(None, max_length=200, description="Only this leader"),
    department: str | None = Query(None, max_length=200, description="Only this department"),
    category: str | None = Query(None, max_length=200, description="Only this category"),
    business_unit: str | None = Query(None, max_length=200, description="Only this business unit"),
    level: str | None = Query(None, max_length=200, description="Only this level"),
    office_location: str | None = Query(None, max_length=120, description="Only this office"),
) -> EmployeeFilters:
    return EmployeeFilters(
        manager_name=manager_name,
        leader=leader,
        department=department,
        category=category,
        business_unit=business_unit,
        level=level,
        office_location=office_location,
    )


def employee_filters(
    cuts: EmployeeFilters = Depends(cut_filters),
    exception_type: ExceptionType | None = Query(None, description="Only this exception"),
    has_exceptions: bool | None = Query(None, description="Only people with exceptions, or not"),
    action_status: ActionStatus | None = Query(None, description="Only open or done items"),
) -> EmployeeFilters:
    return replace(
        cuts,
        exception_type=exception_type,
        has_exceptions=has_exceptions,
        action_status=action_status,
    )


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
    filters: EmployeeFilters = Depends(cut_filters),
    current_user: User = Depends(get_current_user),
) -> DashboardResponse:
    """
    Summary cards, top and bottom 5, weekly trend and data notes for a period.

    - **date_from**, **date_to**: optional, both or neither, defaults to last full month
    - **report_id**: optional saved report, its snapshot is used instead of live data
    - **manager_name**: optional, one L1 manager, use Unassigned for blank managers
    - **leader**, **department**, **category**, **business_unit**, **level**: optional
    - **office_location**: optional, use Unassigned for blank values on any of these
    - compliance is present days divided by expected days, rounded to one decimal
    - days excused by a remark and holidays are not expected days
    - exceptions counts every tag, open_items counts people still waiting for an action
    """
    try:
        data = await dashboard(date_from, date_to, report_id, filters)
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
    filters: EmployeeFilters = Depends(employee_filters),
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

    - **date_from**, **date_to**, **report_id**: same as the dashboard
    - **manager_name**, **leader**, **department**, **category**, **business_unit**: optional
    - **level**, **office_location**: optional, same as the dashboard
    - **exception_type**: optional, rostered_absent, unrostered_presence, low_compliance, repeat
    - exception_type also takes roster_gap or remark_review
    - **has_exceptions**: optional, true is the non-compliance view
    - **action_status**: optional, open or done
    - **search**: optional partial match on name or code
    - **finding**: optional, all_recorded, some_missed, absent_all_days or not_scheduled
    - **needs_attention**: optional, true for people with missed days
    - **reviewed**: optional, saved reports only
    - **sort_by**: employee_code, employee_name, manager_name, compliance, missed_days, exceptions
    - **sort_order**: defaults to a_to_z, latest and oldest act like z_to_a and a_to_z here
    - review is null on live reports
    - people with swipes but no roster row only appear when exception_type is roster_gap
    """
    try:
        items, total = await employee_rows(
            date_from,
            date_to,
            report_id,
            filters,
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
    - status is present, absent, not_scheduled, holiday, weekend, not_on_roster, excused
    - status can also be unrostered_present, a swipe on a day not rostered
    - punch times are shown on any day that has them
    - excuse shows the keyword and remark on an excused day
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
    filters: EmployeeFilters = Depends(cut_filters),
    search: str | None = Query(None, max_length=200, description="Partial match on manager"),
    sort_by: ManagerSortBy = Query(ManagerSortBy.MANAGER_NAME, description="Column to sort on"),
    sort_order: SortOrder = Query(SortOrder.A_TO_Z, description="Sort direction"),
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> ManagerComplianceListResponse:
    """
    Compliance per L1 manager, ranked by compliance.

    - **date_from**, **date_to**, **report_id**: same as the dashboard
    - **manager_name**, **leader**, **department**, **category**, **business_unit**: optional
    - **level**, **office_location**: optional, same as the dashboard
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
            filters,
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


@router.get(
    "/monthly-trend",
    response_model=MonthlyTrendResponse,
    summary="Get compliance month by month",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": MonthlyTrendResponse, "description": "Monthly trend returned"},
    },
)
@limiter.limit("60/minute")
async def get_monthly_trend(
    request: Request,
    months: int = Query(6, ge=1, le=12, description="How many months to show"),
    date_to: date | None = Query(None, description="Last day, defaults to last full month end"),
    filters: EmployeeFilters = Depends(cut_filters),
    current_user: User = Depends(get_current_user),
) -> MonthlyTrendResponse:
    """
    Compliance per month from live data, oldest first, with the change on the month before.

    - **months**: optional, 1 to 12, defaults to 6
    - **date_to**: optional last day to include
    - **manager_name**, **leader**, **department**, **category**, **business_unit**: optional
    - **level**, **office_location**: optional, same as the dashboard
    - change is null when either month has no expected days
    """
    try:
        data = await monthly_rows(months, date_to, filters)
        return MonthlyTrendResponse(success=True, message="Monthly trend ready", data=data)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Monthly trend failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/filter-options",
    response_model=ReportFilterOptionsResponse,
    summary="List the values the filter bar can offer",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        200: {"model": ReportFilterOptionsResponse, "description": "Filter values returned"},
    },
)
@limiter.limit("60/minute")
async def get_filter_options(
    request: Request,
    date_from: date | None = DATE_FROM_QUERY,
    date_to: date | None = DATE_TO_QUERY,
    report_id: uuid.UUID | None = REPORT_ID_QUERY,
    current_user: User = Depends(get_current_user),
) -> ReportFilterOptionsResponse:
    """
    The distinct manager, leader, department, category, BU, level and office values in a period.

    - **date_from**, **date_to**, **report_id**: same as the dashboard
    - blank values come back as Unassigned
    """
    try:
        data = await filter_options(date_from, date_to, report_id)
        return ReportFilterOptionsResponse(success=True, message="Filter options ready", data=data)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Filter options failed: %s", error)
        raise DatabaseException() from error


@router.get(
    "/data-errors",
    response_model=DataErrorListResponse,
    summary="List problems found in roster uploads",
    responses={
        **COMMON_ERROR_RESPONSES,
        **REPORT_ERROR_RESPONSES,
        200: {"model": DataErrorListResponse, "description": "Data errors returned"},
    },
)
@limiter.limit("60/minute")
async def get_data_errors(
    request: Request,
    date_from: date | None = DATE_FROM_QUERY,
    date_to: date | None = DATE_TO_QUERY,
    report_id: uuid.UUID | None = REPORT_ID_QUERY,
    limit: int = Query(50, ge=1, le=100, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    current_user: User = Depends(get_current_user),
) -> DataErrorListResponse:
    """
    The data errors exception report, from the rosters that cover a period.

    - **date_from**, **date_to**, **report_id**: same as the dashboard
    - **limit**: rows per page, 1 to 100, defaults to 50
    - **offset**: rows to skip, defaults to 0
    - covers duplicates, blank rosters, missing managers and unrecognised columns
    """
    try:
        items, total = await data_errors(date_from, date_to, report_id, limit, offset)
        return DataErrorListResponse(
            success=True,
            message="Data errors retrieved",
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Data error list failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/{report_id}/manager-packs",
    response_class=Response,
    summary="Download every manager pack as a zip",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "description": "Zip with one Excel file per manager",
            "content": {ZIP_CONTENT_TYPE: EXPORT_FILE_SCHEMA},
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment header with the download file name",
                    "schema": {
                        "type": "string",
                        "example": 'attachment; filename="manager_packs_2026-09-01_2026-09-30.zip"',
                    },
                }
            },
        },
        400: {"model": BadRequestResponse, "description": "Bad UUID or nobody has an exception"},
        404: {"model": NotFoundResponse, "description": "Saved report not found"},
    },
)
@limiter.limit("10/minute")
async def post_manager_packs(
    request: Request,
    report_id: str,
    current_user: User = Depends(get_current_user),
) -> Response:
    """
    Build one Excel per manager with exceptions, from a saved report, and send them as a zip.

    - **report_id**: saved report UUID, passed in the path
    - the first sheet has one line per employee with Action and Remarks columns to fill in
    - the second sheet has the day level detail
    - managers with no exceptions in their team get no file
    """
    try:
        validate_uuid((report_id, "report_id"))
        packs = await manager_packs(current_user, uuid.UUID(report_id))
        return Response(
            content=packs.data,
            media_type=packs.content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{packs.file_name}"',
                "Cache-Control": "no-store",
            },
        )
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Manager pack export failed: %s", error)
        raise DatabaseException() from error


@router.post(
    "/{report_id}/actions/import",
    response_model=ActionImportResponse,
    summary="Save actions from filled manager packs",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ActionImportResponse, "description": "Actions saved"},
        400: {"model": BadRequestResponse, "description": "Bad UUID or an unreadable file"},
        404: {"model": NotFoundResponse, "description": "Saved report not found"},
        413: {"model": PayloadTooLargeResponse, "description": "A file is over the import limit"},
    },
)
@limiter.limit("10/minute")
async def post_action_import(
    request: Request,
    report_id: str,
    files: ActionFiles,
    current_user: User = Depends(get_current_user),
) -> ActionImportResponse:
    """
    Read filled manager packs and record each action on the saved report.

    - **report_id**: saved report UUID, passed in the path
    - **files**: required, one or more filled packs, sent as multipart form data
    - needs the Employee code, Action and Remarks columns on the first sheet
    - a blank cell never clears an action already saved
    - a person stays an open item until Action has text
    - one unreadable file stops the whole import and nothing is saved
    - codes not in the report are listed in errors and the rest are still saved
    """
    try:
        validate_uuid((report_id, "report_id"))
        data = await import_actions(current_user, uuid.UUID(report_id), files)
        return ActionImportResponse(success=True, message="Actions saved", data=data)
    except (HTTPException, AppException):
        raise
    except Exception as error:
        logger.error("Action import failed: %s", error)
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
    - **view**: optional screen settings such as filters, search, sort and Week or Month view
    - opening the report later brings back exactly that view
    - this is the shared version, so settle remark overrides before saving
    - later keyword or override changes do not change a saved report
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
    - **leader**, **department**, **category**, **business_unit**, **level**: optional
    - **office_location**: optional, same as the dashboard
    - **needs_attention_only**: optional, defaults to false
    - **search**: optional, employee name or code contains this text
    - **finding**: optional, one of all_recorded, some_missed, absent_all_days, not_scheduled
    - **reviewed**: optional, saved reports only, true or false
    - **exception_type**: optional, same as the employee list
    - **has_exceptions**: optional, true or false
    - **action_status**: optional, open or done
    - **view**: full or leader_summary, defaults to full, leader_summary is xlsx or csv only
    - **sort_by**: optional, employee_name, employee_code, manager_name, compliance, missed_days
    - sort_by also takes exceptions
    - **sort_order**: optional, one of a_to_z, z_to_a, latest, oldest, defaults to a_to_z
    - **format**: pdf, xlsx or csv, defaults to pdf
    - summary, top and bottom 5, weekly trend and managers follow the dates and the cuts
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
