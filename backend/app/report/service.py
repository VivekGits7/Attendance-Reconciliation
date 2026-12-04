import asyncio
import io
import re
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import UploadFile

from app.auth import User
from app.common.audit import record_event
from app.common.dates import last_complete_month, local_today
from app.common.enums import WEEKDAYS, AuditAction, AuditEntity, SortOrder
from app.common.query import is_descending
from app.common.schemas import FileIssueData
from app.common.spreadsheet import (
    CSV_CONTENT_TYPE,
    PDF_CONTENT_TYPE,
    XLSX_CONTENT_TYPE,
    ZIP_CONTENT_TYPE,
    IssueCollector,
    build_template,
    read_sheets,
    read_upload,
)
from app.config import settings
from app.database import transaction
from app.error import BadRequestException, NotFoundException, ServiceUnavailableException
from app.holiday import holidays_between
from app.logger import get_logger
from app.punch import PUNCH_TEMPLATE, card_names_between, punch_times_between
from app.remark import (
    KeywordRule,
    RemarkCategory,
    RemarkReviewReason,
    keyword_rules,
    overrides_for_months,
)
from app.report.enums import (
    EXCEPTION_LABELS,
    FINDING_LABELS,
    ActionStatus,
    ExceptionType,
    ExportFormat,
    ExportView,
    Finding,
    ImportSource,
    ManagerSortBy,
    ReportEmployeeSortBy,
    SavedReportSortBy,
    TrendView,
)
from app.report.model import Report, ReportEmployee
from app.report.schemas import (
    ActionImportData,
    DashboardData,
    DataErrorItem,
    DayExcuseData,
    DayItem,
    EmployeeDaysData,
    ExceptionCountsData,
    ExportRequest,
    HolidayNoteData,
    ManagerComplianceItem,
    MonthlyTrendPointData,
    RankedEmployeeData,
    ReportEmployeeItem,
    ReportFilterOptionsData,
    ReportNotesData,
    ReportPeriodData,
    ReportSummaryData,
    ReviewData,
    ReviewUpdateData,
    ReviewUpdateRequest,
    SavedReportData,
    SavedReportListItem,
    SaveReportRequest,
    TrendPointData,
)
from app.report.utils import (
    DayEntry,
    EmployeeFilters,
    EmployeeResult,
    ExportContent,
    ManagerStat,
    MonthPoint,
    PunchTimes,
    RankedEmployee,
    ReviewState,
    build_csv,
    build_pdf_html,
    build_workbook,
    covered_days,
    describe_filters,
    exception_counts,
    filter_choices,
    filter_results,
    filter_scope,
    leader_sections,
    live_days,
    load_excused,
    load_punch_times,
    load_swipe_only,
    manager_pack_sections,
    manager_rollup,
    monthly_trend,
    parse_actions,
    percent,
    read_remarks,
    reconcile,
    render_pdf,
    saved_days,
    sections_csv,
    summarize,
    swipe_only_results,
    tag_exceptions,
    top_and_bottom,
    weekly_trend,
    workbook_bytes,
)
from app.roster import ROSTER_TEMPLATE, RosterSnapshot, roster_history, upload_issues_between

logger = get_logger(__name__)

TREND_MONTHS = 6


@dataclass
class ReportContext:
    date_from: date
    date_to: date
    report_id: uuid.UUID | None
    label: str | None
    results: list[EmployeeResult]
    holidays: list[tuple[date, str]]
    reviews: dict[str, ReviewState] | None
    versions: list[RosterSnapshot] | None
    times: PunchTimes
    unmatched_codes: int
    swipe_only: list[EmployeeResult]

    @property
    def punch_codes(self) -> set[str]:
        return {code for code, days in self.times.items() if days}


def user_uuid(user: User) -> uuid.UUID:
    return uuid.UUID(str(user.user_id))


def resolve_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    if date_from is None and date_to is None:
        return last_complete_month(local_today())
    if date_from is None or date_to is None:
        raise BadRequestException("Send both date_from and date_to, or neither")
    if date_from > date_to:
        raise BadRequestException("date_from must be on or before date_to")
    if (date_to - date_from).days > settings.MAX_REPORT_DAYS:
        raise BadRequestException(f"A report can cover at most {settings.MAX_REPORT_DAYS} days")
    return date_from, date_to


def count_unmatched(times: PunchTimes, results: list[EmployeeResult]) -> int:
    roster_codes = {result.employee_code for result in results}
    return sum(1 for code, days in times.items() if days and code not in roster_codes)


async def live_period(
    start: date, end: date, rules: list[KeywordRule]
) -> tuple[list[RosterSnapshot], list[tuple[date, str]], PunchTimes, list[EmployeeResult]]:
    versions = await roster_history(start, end)
    overrides = await overrides_for_months(
        sorted({version.effective_from.replace(day=1) for version in versions})
    )
    holidays = await holidays_between(start, end)
    times = await punch_times_between(start, end)
    punch_days = {(code, day) for code, days in times.items() for day in days}
    results = reconcile(
        start,
        end,
        versions,
        punch_days,
        {day for day, _ in holidays},
        read_remarks(versions, rules, overrides),
    )
    return versions, holidays, times, results


def punched_codes(times: PunchTimes) -> set[str]:
    return {code for code, days in times.items() if days}


async def load_context(
    date_from: date | None, date_to: date | None, report_id: uuid.UUID | None
) -> ReportContext:
    if report_id is not None:
        report = await Report.find_by_id(report_id)
        if report is None:
            raise NotFoundException("Saved report not found")
        rows = await ReportEmployee.for_report(report_id)
        report_from: date = report.date_from  # type: ignore[assignment]
        report_to: date = report.date_to  # type: ignore[assignment]
        results = [
            EmployeeResult(
                employee_code=row["employee_code"],
                employee_name=row["employee_name"],
                manager_name=row["manager_name"],
                expected_dates=list(row["expected_dates"]),
                missed_dates=list(row["missed_dates"]),
                office_location=row["office_location"],
                leader=row["leader"],
                department=row["department"],
                category=row["category"],
                business_unit=row["business_unit"],
                level=row["level"],
                remark=row["remarks"],
                remark_category=(
                    RemarkCategory(row["remark_category"]) if row["remark_category"] else None
                ),
                remark_keyword=row["remark_keyword"],
                review_reason=(
                    RemarkReviewReason(row["review_reason"]) if row["review_reason"] else None
                ),
                excused=load_excused(row["excused_days"]),
                unrostered_dates=list(row["unrostered_dates"]),
                repeat_previous_month=row["repeat_previous_month"],
                action_taken=row["action_taken"],
                action_remarks=row["action_remarks"],
                action_recorded_at=row["action_recorded_at"],
            )
            for row in rows
        ]
        stored = {row["employee_code"]: load_punch_times(row["punch_times"]) for row in rows}
        # Reports saved before punch times were frozen fall back to the live punches.
        if any(value is None for value in stored.values()) or report.unmatched_codes is None:
            times = await punch_times_between(report_from, report_to)
        else:
            times = {code: value for code, value in stored.items() if value}
        unmatched = (
            int(report.unmatched_codes)  # type: ignore[call-overload]
            if report.unmatched_codes is not None
            else count_unmatched(times, results)
        )
        tag_exceptions(results, punched_codes(times), settings.LOW_COMPLIANCE_PERCENT)
        swipe_only = load_swipe_only(report.swipe_only)
        for person in swipe_only:
            times.setdefault(
                person.employee_code, {day: (None, None) for day in person.swipe_dates}
            )
        return ReportContext(
            date_from=report_from,
            date_to=report_to,
            report_id=report_id,
            label=str(report.label),
            results=results,
            holidays=report.holiday_list,
            reviews={
                row["employee_code"]: ReviewState(
                    reviewed=row["reviewed"],
                    note=row["review_note"],
                    reviewed_at=row["reviewed_at"],
                    reviewed_by=row["reviewed_by_name"],
                )
                for row in rows
            },
            versions=None,
            times=times,
            unmatched_codes=unmatched,
            swipe_only=swipe_only,
        )
    start, end = resolve_period(date_from, date_to)
    rules = await keyword_rules()
    versions, holidays, times, results = await live_period(start, end, rules)
    last_month_start, last_month_end = last_complete_month(start)
    _, _, last_times, last_month = await live_period(last_month_start, last_month_end, rules)
    last_covered = covered_days(last_times)
    absent_last_month = {
        result.employee_code
        for result in last_month
        if last_covered.intersection(result.missed_dates)
    }
    for result in results:
        result.repeat_previous_month = result.employee_code in absent_last_month
    tag_exceptions(results, punched_codes(times), settings.LOW_COMPLIANCE_PERCENT)
    swipe_only = swipe_only_results(times, results, await card_names_between(start, end))
    return ReportContext(
        date_from=start,
        date_to=end,
        report_id=None,
        label=None,
        results=results,
        holidays=holidays,
        reviews=None,
        versions=versions,
        times=times,
        unmatched_codes=count_unmatched(times, results),
        swipe_only=swipe_only,
    )


def ranked_data(item: RankedEmployee) -> RankedEmployeeData:
    return RankedEmployeeData(
        rank=item.rank,
        employee_code=item.result.employee_code,
        employee_name=item.result.employee_name,
        manager_name=item.result.manager_label,
        recorded_days=item.result.recorded_days,
        scheduled_days=item.result.scheduled_days,
        compliance=item.result.compliance or 0.0,
    )


def reviewed_count(context: ReportContext, results: list[EmployeeResult]) -> int:
    if context.reviews is None:
        return 0
    return sum(
        1
        for result in results
        if (review := context.reviews.get(result.employee_code)) is not None and review.reviewed
    )


async def dashboard(
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
    filters: EmployeeFilters,
) -> DashboardData:
    context = await load_context(date_from, date_to, report_id)
    results = filter_scope(context.results, filters)
    summary = summarize(results)
    top, bottom = top_and_bottom(results)
    punch_codes = context.punch_codes
    counts = exception_counts(results, filter_scope(context.swipe_only, filters))
    return DashboardData(
        period=ReportPeriodData(
            date_from=context.date_from,
            date_to=context.date_to,
            report_id=str(context.report_id) if context.report_id else None,
            label=context.label,
        ),
        summary=ReportSummaryData(
            compliance=summary.compliance,
            expected_days=summary.expected_days,
            present_days=summary.present_days,
            absent_days=summary.absent_days,
            employees=summary.employees,
            ranked_employees=summary.ranked_employees,
            needs_attention=summary.needs_attention,
            absent_all_days=summary.absent_all_days,
            not_scheduled=summary.not_scheduled,
            reviewed=reviewed_count(context, results),
            exceptions=summary.exceptions,
            open_items=summary.open_items,
            excused_days=summary.excused_days,
            extra_days=summary.extra_days,
            exception_counts=ExceptionCountsData(
                **{tag.value: counts[tag] for tag in ExceptionType}
            ),
        ),
        top=[ranked_data(item) for item in top],
        bottom=[ranked_data(item) for item in bottom],
        weekly_trend=[
            TrendPointData(
                week_start=point.week_start,
                week_end=point.week_end,
                expected_days=point.expected_days,
                present_days=point.present_days,
                compliance=point.compliance,
            )
            for point in weekly_trend(results, context.date_from, context.date_to)
        ],
        notes=ReportNotesData(
            holidays=[
                HolidayNoteData(holiday_date=day, description=name)
                for day, name in context.holidays
            ],
            unmatched_codes=context.unmatched_codes,
            roster_without_punches=sum(
                1 for result in results if result.employee_code not in punch_codes
            ),
        ),
    )


EMPLOYEE_SORT_KEYS: dict[ReportEmployeeSortBy, Callable[[EmployeeResult], Any]] = {
    ReportEmployeeSortBy.EMPLOYEE_CODE: lambda result: result.employee_code,
    ReportEmployeeSortBy.EMPLOYEE_NAME: lambda result: result.employee_name.casefold(),
    ReportEmployeeSortBy.MANAGER_NAME: lambda result: result.manager_label.casefold(),
    ReportEmployeeSortBy.COMPLIANCE: lambda result: result.ratio,
    ReportEmployeeSortBy.MISSED_DAYS: lambda result: result.missed_days,
    ReportEmployeeSortBy.EXCEPTIONS: lambda result: len(result.exceptions),
}
MANAGER_SORT_KEYS: dict[ManagerSortBy, Callable[[ManagerStat], Any]] = {
    ManagerSortBy.MANAGER_NAME: lambda stat: stat.manager_name.casefold(),
    ManagerSortBy.COMPLIANCE: lambda stat: stat.ratio,
    ManagerSortBy.EMPLOYEES: lambda stat: stat.employees,
    ManagerSortBy.ABSENT_DAYS: lambda stat: stat.absent_days,
}


def sort_rows(rows: list, key: Callable[[Any], Any], sort_order: SortOrder) -> list:
    with_value = [row for row in rows if key(row) is not None]
    without_value = [row for row in rows if key(row) is None]
    return sorted(with_value, key=key, reverse=is_descending(sort_order)) + without_value


def review_data(review: ReviewState | None) -> ReviewData | None:
    if review is None:
        return None
    return ReviewData(reviewed=review.reviewed, note=review.note, reviewed_at=review.reviewed_at)


def select_employees(
    context: ReportContext,
    filters: EmployeeFilters,
    search: str | None,
    finding: Finding | None,
    needs_attention: bool | None,
    reviewed: bool | None,
    sort_by: ReportEmployeeSortBy,
    sort_order: SortOrder,
) -> list[EmployeeResult]:
    if reviewed is not None and context.reviews is None:
        raise BadRequestException("The reviewed filter works on saved reports only")
    # Swipe only people stay out of everything except the list asking for roster gaps.
    pool = (
        [*context.results, *context.swipe_only]
        if filters.exception_type == ExceptionType.ROSTER_GAP
        else context.results
    )
    results = filter_results(pool, filters)
    if search and search.strip():
        needle = search.strip().casefold()
        results = [
            result
            for result in results
            if needle in result.employee_code.casefold()
            or needle in result.employee_name.casefold()
        ]
    if finding is not None:
        results = [result for result in results if result.finding == finding]
    if needs_attention is not None:
        results = [result for result in results if result.needs_attention == needs_attention]
    reviews = context.reviews
    if reviewed is not None and reviews is not None:
        results = [
            result
            for result in results
            if (review := reviews.get(result.employee_code)) is not None
            and review.reviewed == reviewed
        ]
    return sort_rows(
        sorted(results, key=lambda result: result.employee_code),
        EMPLOYEE_SORT_KEYS[sort_by],
        sort_order,
    )


def day_entries(context: ReportContext, result: EmployeeResult) -> list[DayEntry]:
    holidays = dict(context.holidays)
    times = context.times.get(result.employee_code, {})
    if context.versions is not None:
        return live_days(
            result.employee_code,
            context.date_from,
            context.date_to,
            context.versions,
            holidays,
            times,
            result.excused,
        )
    return saved_days(context.date_from, context.date_to, result, holidays, times)


def employee_item(context: ReportContext, result: EmployeeResult) -> ReportEmployeeItem:
    reviews = context.reviews
    return ReportEmployeeItem(
        employee_code=result.employee_code,
        employee_name=result.employee_name,
        manager_name=result.manager_label,
        scheduled_days=result.scheduled_days,
        recorded_days=result.recorded_days,
        missed_days=result.missed_days,
        compliance=result.compliance,
        finding=result.finding,
        missed_dates=result.missed_dates,
        review=review_data(reviews.get(result.employee_code) if reviews else None),
        exceptions=result.exceptions,
        on_roster=result.on_roster,
        swipe_days=len(context.times.get(result.employee_code, {})),
        excused_days=len(result.excused),
        unrostered_dates=result.unrostered_dates,
        leader=result.leader,
        department=result.department,
        category=result.category,
        business_unit=result.business_unit,
        level=result.level,
        office_location=result.office_location,
        remark=result.remark,
        remark_category=result.remark_category,
        remark_keyword=result.remark_keyword,
        review_reason=result.review_reason,
        action_taken=result.action_taken,
        action_remarks=result.action_remarks,
        needs_action=result.needs_action,
    )


async def employee_rows(
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
    filters: EmployeeFilters,
    search: str | None,
    finding: Finding | None,
    needs_attention: bool | None,
    reviewed: bool | None,
    sort_by: ReportEmployeeSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[ReportEmployeeItem], int]:
    context = await load_context(date_from, date_to, report_id)
    ordered = select_employees(
        context, filters, search, finding, needs_attention, reviewed, sort_by, sort_order
    )
    return [employee_item(context, result) for result in ordered[offset : offset + limit]], len(
        ordered
    )


async def employee_days(
    employee_code: str,
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
) -> EmployeeDaysData:
    code = employee_code.strip().upper()
    context = await load_context(date_from, date_to, report_id)
    result = next(
        (item for item in [*context.results, *context.swipe_only] if item.employee_code == code),
        None,
    )
    if result is None:
        raise NotFoundException(
            "This employee is not in that saved report"
            if report_id
            else "This employee is not on the roster in that period"
        )
    entries = day_entries(context, result)
    return EmployeeDaysData(
        employee_code=result.employee_code,
        employee_name=result.employee_name,
        manager_name=result.manager_label,
        scheduled_days=result.scheduled_days,
        recorded_days=result.recorded_days,
        compliance=result.compliance,
        days=[
            DayItem(
                date=entry.day,
                weekday=WEEKDAYS[entry.day.weekday()],
                status=entry.status,
                first_punch=entry.first_punch,
                last_punch=entry.last_punch,
                holiday=entry.holiday,
                excuse=(
                    DayExcuseData(
                        category=entry.excuse.category,
                        keyword=entry.excuse.keyword,
                        remark=entry.excuse.remark,
                        overridden=entry.excuse.overridden,
                    )
                    if entry.excuse
                    else None
                ),
            )
            for entry in entries
        ],
    )


async def manager_rows(
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
    filters: EmployeeFilters,
    search: str | None,
    sort_by: ManagerSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[ManagerComplianceItem], int]:
    context = await load_context(date_from, date_to, report_id)
    stats = manager_rollup(filter_scope(context.results, filters))
    if search and search.strip():
        needle = search.strip().casefold()
        stats = [stat for stat in stats if needle in stat.manager_name.casefold()]
    ordered = sort_rows(
        sorted(stats, key=lambda stat: stat.manager_name.casefold()),
        MANAGER_SORT_KEYS[sort_by],
        sort_order,
    )
    return [
        ManagerComplianceItem(
            rank=stat.rank,
            manager_name=stat.manager_name,
            employees=stat.employees,
            expected_days=stat.expected_days,
            present_days=stat.present_days,
            absent_days=stat.absent_days,
            compliance=stat.compliance,
            needs_attention=stat.needs_attention,
        )
        for stat in ordered[offset : offset + limit]
    ], len(ordered)


async def save_report(user: User, request: SaveReportRequest) -> SavedReportData:
    start, end = resolve_period(request.date_from, request.date_to)
    context = await load_context(start, end, None)
    if not context.results:
        raise BadRequestException(
            "No roster covers these dates yet. Save a roster first, then save the report"
        )
    label = request.label or f"{start.isoformat()} to {end.isoformat()}"
    actor = user_uuid(user)
    async with transaction() as connection:
        report = await Report.create(
            connection,
            label,
            start,
            end,
            context.holidays,
            context.unmatched_codes,
            context.swipe_only,
            request.view,
            actor,
        )
        await ReportEmployee.bulk_create(
            connection,
            report.report_id,  # type: ignore[arg-type]
            context.results,
            context.times,
        )
        await record_event(
            AuditAction.REPORT_SAVED,
            AuditEntity.REPORT,
            actor,
            entity_id=report.report_id,  # type: ignore[arg-type]
            details={"label": label, "date_from": start, "date_to": end},
            connection=connection,
        )
    summary = summarize(context.results)
    return SavedReportData(
        report_id=str(report.report_id),
        label=label,
        date_from=start,
        date_to=end,
        employees=summary.employees,
        expected_days=summary.expected_days,
        present_days=summary.present_days,
        compliance=summary.compliance,
        created_at=report.created_at,  # type: ignore[arg-type]
        view=request.view,
    )


async def list_saved_reports(
    search: str | None,
    date_from: date | None,
    date_to: date | None,
    sort_by: SavedReportSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[SavedReportListItem], int]:
    if date_from and date_to and date_from > date_to:
        raise BadRequestException("date_from must be on or before date_to")
    reports, total = await Report.search(
        search, date_from, date_to, sort_by, sort_order, limit, offset
    )
    items = []
    for report in reports:
        expected = int(str(report.expected_days))
        present = int(str(report.present_days))
        items.append(
            SavedReportListItem(
                report_id=str(report.report_id),
                label=str(report.label),
                date_from=report.date_from,  # type: ignore[arg-type]
                date_to=report.date_to,  # type: ignore[arg-type]
                employees=int(str(report.employees)),
                expected_days=expected,
                present_days=present,
                compliance=percent(Fraction(present, expected)) if expected else None,
                created_at=report.created_at,  # type: ignore[arg-type]
                view=report.view_settings,
                reviewed=int(str(report.reviewed)),
                needs_attention=int(str(report.needs_attention)),
                created_by=str(report.created_by_name),
            )
        )
    return items, total


async def update_review(
    user: User, report_id: uuid.UUID, employee_code: str, request: ReviewUpdateRequest
) -> ReviewUpdateData:
    code = employee_code.strip().upper()
    if await Report.find_by_id(report_id) is None:
        raise NotFoundException("Saved report not found")
    existing = await ReportEmployee.find(report_id, code)
    if existing is None:
        raise NotFoundException("This employee is not in that saved report")
    actor = user_uuid(user)
    async with transaction() as connection:
        row = await ReportEmployee.update_review(
            connection, report_id, code, request.reviewed, request.note, actor
        )
        if row is None:
            raise NotFoundException("This employee is not in that saved report")
        await record_event(
            AuditAction.REVIEW_UPDATED,
            AuditEntity.REPORT,
            actor,
            entity_id=report_id,
            employee_code=code,
            details={
                "reviewed": request.reviewed,
                "previous_reviewed": existing["reviewed"],
                "note": row["review_note"],
            },
            connection=connection,
        )
    return ReviewUpdateData(
        employee_code=code,
        reviewed=row["reviewed"],
        note=row["review_note"],
        reviewed_by=str(user.full_name),
        reviewed_at=row["reviewed_at"],
    )


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "team"


@dataclass(frozen=True)
class ExportFile:
    file_name: str
    content_type: str
    data: bytes


IMPORT_TEMPLATES = {ImportSource.ROSTER: ROSTER_TEMPLATE, ImportSource.PUNCHES: PUNCH_TEMPLATE}


def import_template(source: ImportSource) -> ExportFile:
    template = IMPORT_TEMPLATES[source]
    return ExportFile(
        file_name=template.file_name,
        content_type=XLSX_CONTENT_TYPE,
        data=build_template(template),
    )


ACTION_STATE_LABELS = {
    None: "Any action state",
    ActionStatus.OPEN: "Open items",
    ActionStatus.DONE: "Action recorded",
}
SORT_COLUMN_LABELS = {
    ReportEmployeeSortBy.EMPLOYEE_CODE: "Code",
    ReportEmployeeSortBy.EMPLOYEE_NAME: "Employee",
    ReportEmployeeSortBy.MANAGER_NAME: "Manager",
    ReportEmployeeSortBy.COMPLIANCE: "Compliance",
    ReportEmployeeSortBy.MISSED_DAYS: "Absent",
    ReportEmployeeSortBy.EXCEPTIONS: "Exceptions",
}


def export_selections(request: ExportRequest, label: str | None) -> list[tuple[str, str]]:
    """Every filter and choice on screen, worded like the screen, blanks shown as All."""

    def chosen(value: str | None, empty: str) -> str:
        return value.strip() if value and value.strip() else empty

    selections = [
        ("Saved report", label or "Live attendance"),
        ("Manager", chosen(request.manager_name, "All reporting managers")),
        ("Leader", chosen(request.leader, "All leaders")),
        ("Department", chosen(request.department, "All departments")),
        ("Category", chosen(request.category, "All categories")),
        ("BU", chosen(request.business_unit, "All BUs")),
        ("Level", chosen(request.level, "All levels")),
        ("Office", chosen(request.office_location, "All offices")),
        ("Search", chosen(request.search, "None")),
        (
            "Showing",
            {True: "Non-compliance", None: "Everyone", False: "No exceptions"}[
                request.has_exceptions
            ],
        ),
        (
            "Exception",
            EXCEPTION_LABELS[request.exception_type] if request.exception_type else "All",
        ),
        ("Action state", ACTION_STATE_LABELS[request.action_status]),
    ]
    if request.report_id is not None:
        review = {None: "Any HR review", True: "Reviewed", False: "Not reviewed"}
        selections.append(("HR review", review[request.reviewed]))
    if request.finding is not None:
        selections.append(("Finding", FINDING_LABELS[request.finding]))
    if request.needs_attention_only:
        selections.append(("Needs attention only", "Yes"))
    order = "descending" if request.sort_order == SortOrder.Z_TO_A else "ascending"
    selections.append(("Sorted by", f"{SORT_COLUMN_LABELS[request.sort_by]}, {order}"))
    selections.append(("Trend", "Month" if request.trend_view == TrendView.MONTHLY else "Week"))
    return selections


def export_filters(request: ExportRequest) -> EmployeeFilters:
    return EmployeeFilters(
        manager_name=request.manager_name,
        leader=request.leader,
        department=request.department,
        category=request.category,
        business_unit=request.business_unit,
        level=request.level,
        office_location=request.office_location,
        exception_type=request.exception_type,
        has_exceptions=request.has_exceptions,
        action_status=request.action_status,
    )


async def monthly_points(months: int, end: date, filters: EmployeeFilters) -> list[MonthPoint]:
    start = end.replace(day=1)
    for _ in range(months - 1):
        start = last_complete_month(start)[0]
    context = await load_context(start, end, None)
    return monthly_trend(
        filter_scope(context.results, filters), start, end, covered_days(context.times)
    )


async def monthly_rows(
    months: int, date_to: date | None, filters: EmployeeFilters
) -> list[MonthlyTrendPointData]:
    end = date_to or last_complete_month(local_today())[1]
    return [
        MonthlyTrendPointData(
            month=point.month,
            expected_days=point.expected_days,
            present_days=point.present_days,
            compliance=point.compliance,
            change=point.change,
        )
        for point in await monthly_points(months, end, filters)
    ]


async def filter_options(
    date_from: date | None, date_to: date | None, report_id: uuid.UUID | None
) -> ReportFilterOptionsData:
    context = await load_context(date_from, date_to, report_id)
    return ReportFilterOptionsData(**filter_choices(context.results))


async def data_errors(
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[DataErrorItem], int]:
    if report_id is not None:
        report = await Report.find_by_id(report_id)
        if report is None:
            raise NotFoundException("Saved report not found")
        start, end = report.date_from, report.date_to
    else:
        start, end = resolve_period(date_from, date_to)
    errors = await upload_issues_between(start, end)  # type: ignore[arg-type]
    return [
        DataErrorItem(
            file_name=error.file_name,
            effective_from=error.effective_from,
            sheet=error.issue.sheet,
            row=error.issue.row,
            column=error.issue.column,
            message=error.issue.message,
        )
        for error in errors[offset : offset + limit]
    ], len(errors)


async def manager_packs(user: User, report_id: uuid.UUID) -> ExportFile:
    context = await load_context(None, None, report_id)
    teams: dict[str, list[EmployeeResult]] = {}
    for result in context.results:
        if result.exceptions:
            teams.setdefault(result.manager_label, []).append(result)
    if not teams:
        raise BadRequestException("Nobody in this report has an exception")
    period = f"{context.date_from.isoformat()}_{context.date_to.isoformat()}"
    buffer = io.BytesIO()
    used_names: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for manager in sorted(teams, key=str.casefold):
            team = teams[manager]
            days = {result.employee_code: day_entries(context, result) for result in team}
            # Different names can slug alike, and a zip entry must not be overwritten.
            name = slug(manager)
            while name in used_names:
                name = f"{name}-2"
            used_names.add(name)
            archive.writestr(
                f"manager_pack_{name}_{period}.xlsx",
                workbook_bytes(manager_pack_sections(team, days)),
            )
    file_name = f"manager_packs_{period}.zip"
    await record_event(
        AuditAction.MANAGER_PACKS_EXPORTED,
        AuditEntity.REPORT,
        user_uuid(user),
        entity_id=report_id,
        details={"file_name": file_name, "managers": len(teams)},
    )
    return ExportFile(file_name=file_name, content_type=ZIP_CONTENT_TYPE, data=buffer.getvalue())


async def import_actions(
    user: User, report_id: uuid.UUID, files: list[UploadFile]
) -> ActionImportData:
    if await Report.find_by_id(report_id) is None:
        raise NotFoundException("Saved report not found")
    known = {row["employee_code"] for row in await ReportEmployee.for_report(report_id)}
    issues = IssueCollector(settings.MAX_IMPORT_ERRORS)
    actions: dict[str, tuple[str | None, str | None]] = {}
    blank_rows = 0
    # Every file is read first, so one bad file changes nothing.
    for file in files:
        uploaded = await read_upload(file, settings.MAX_IMPORT_BYTES)
        parsed = parse_actions(
            read_sheets(uploaded.data, uploaded.content_type),
            settings.MAX_IMPORT_ROWS,
            uploaded.file_name,
            issues,
        )
        blank_rows += parsed.blank_rows
        for code, action in parsed.actions.items():
            if code in known:
                actions[code] = action
            else:
                issues.add(
                    None,
                    "Employee code",
                    f"{uploaded.file_name}: Employee code {code} is not in this report",
                )
    actor = user_uuid(user)
    updated = 0
    if actions:
        async with transaction() as connection:
            updated = await ReportEmployee.update_actions(connection, report_id, actions)
            await record_event(
                AuditAction.ACTIONS_IMPORTED,
                AuditEntity.REPORT,
                actor,
                entity_id=report_id,
                details={"updated": updated, "files": len(files)},
                connection=connection,
            )
    return ActionImportData(
        updated=updated,
        blank_rows=blank_rows,
        error_count=issues.count,
        errors=[FileIssueData(**vars(issue)) for issue in issues.items],
    )


async def export_report(user: User, request: ExportRequest) -> ExportFile:
    if request.view == ExportView.LEADER_SUMMARY and request.format == ExportFormat.PDF:
        raise BadRequestException("The leader summary comes as Excel or CSV")
    context = await load_context(request.date_from, request.date_to, request.report_id)
    manager = request.manager_name.strip() if request.manager_name else None
    filters = export_filters(request)
    listed = select_employees(
        context,
        filters,
        request.search,
        request.finding,
        True if request.needs_attention_only else None,
        request.reviewed,
        request.sort_by,
        request.sort_order,
    )
    months = (
        await monthly_points(TREND_MONTHS, context.date_to, filters)
        if request.trend_view == TrendView.MONTHLY and request.view == ExportView.FULL
        else None
    )
    content = ExportContent(
        title=context.label or "Live attendance report",
        saved=context.report_id is not None,
        date_from=context.date_from,
        date_to=context.date_to,
        manager_name=manager,
        scope_results=filter_scope(context.results, filters),
        results=listed,
        holidays=context.holidays,
        reviews=context.reviews,
        days={result.employee_code: day_entries(context, result) for result in listed},
        filters=describe_filters(
            request.search,
            request.finding,
            request.needs_attention_only,
            request.reviewed,
            request.sort_by.value,
            request.sort_order.value,
            filters,
        ),
        generated_at=datetime.now(ZoneInfo(settings.REPORT_TIMEZONE)),
        swipe_only=filter_scope(context.swipe_only, filters),
        selections=export_selections(request, context.label),
        months=months,
        data_errors=await upload_issues_between(context.date_from, context.date_to),
    )
    if request.view == ExportView.LEADER_SUMMARY:
        sections = leader_sections(
            content, await monthly_points(TREND_MONTHS, context.date_to, filters)
        )
        if request.format == ExportFormat.XLSX:
            data, content_type = workbook_bytes(sections), XLSX_CONTENT_TYPE
        else:
            data, content_type = sections_csv(sections), CSV_CONTENT_TYPE
    elif request.format == ExportFormat.PDF:
        try:
            data = await asyncio.wait_for(
                render_pdf(build_pdf_html(content), settings.PDF_RENDER_TIMEOUT_SECONDS),
                timeout=settings.PDF_RENDER_TIMEOUT_SECONDS,
            )
        except Exception as error:
            logger.error("PDF render failed: %s", error)
            raise ServiceUnavailableException(
                "The PDF could not be created right now. Try again or export Excel instead"
            ) from error
        content_type = PDF_CONTENT_TYPE
    elif request.format == ExportFormat.XLSX:
        data, content_type = build_workbook(content), XLSX_CONTENT_TYPE
    else:
        data, content_type = build_csv(content), CSV_CONTENT_TYPE
    prefix = "leader-summary" if request.view == ExportView.LEADER_SUMMARY else "attendance"
    name_parts = [prefix, context.date_from.isoformat(), context.date_to.isoformat()]
    if manager:
        name_parts.append(slug(manager))
    if request.needs_attention_only:
        name_parts.append("needs-attention")
    file_name = f"{'_'.join(name_parts)}.{request.format.value}"
    await record_event(
        AuditAction.REPORT_EXPORTED,
        AuditEntity.REPORT,
        user_uuid(user),
        entity_id=context.report_id,
        details={
            "file_name": file_name,
            "format": request.format.value,
            "manager_name": manager,
            "employees": len(listed),
            "view": request.view.value,
        },
    )
    return ExportFile(file_name=file_name, content_type=content_type, data=data)
