import asyncio
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from typing import Any
from zoneinfo import ZoneInfo

from app.auth import User
from app.common.audit import record_event
from app.common.dates import last_complete_week, local_today
from app.common.enums import WEEKDAYS, AuditAction, AuditEntity, SortOrder
from app.common.query import is_descending
from app.common.spreadsheet import (
    CSV_CONTENT_TYPE,
    PDF_CONTENT_TYPE,
    XLSX_CONTENT_TYPE,
    build_template,
)
from app.config import settings
from app.database import transaction
from app.error import BadRequestException, NotFoundException, ServiceUnavailableException
from app.holiday import holidays_between
from app.logger import get_logger
from app.punch import PUNCH_TEMPLATE, punch_times_between
from app.report.enums import (
    ExportFormat,
    Finding,
    ImportSource,
    ManagerSortBy,
    ReportEmployeeSortBy,
    SavedReportSortBy,
)
from app.report.model import Report, ReportEmployee
from app.report.schemas import (
    DashboardData,
    DayItem,
    EmployeeDaysData,
    ExportRequest,
    HolidayNoteData,
    ManagerComplianceItem,
    RankedEmployeeData,
    ReportEmployeeItem,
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
    EmployeeResult,
    ExportContent,
    ManagerStat,
    PunchTimes,
    RankedEmployee,
    ReviewState,
    build_csv,
    build_pdf_html,
    build_workbook,
    describe_filters,
    filter_by_manager,
    live_days,
    load_punch_times,
    manager_rollup,
    percent,
    reconcile,
    render_pdf,
    saved_days,
    summarize,
    top_and_bottom,
    weekly_trend,
)
from app.roster import ROSTER_TEMPLATE, RosterSnapshot, roster_history

logger = get_logger(__name__)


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

    @property
    def punch_codes(self) -> set[str]:
        return {code for code, days in self.times.items() if days}


def user_uuid(user: User) -> uuid.UUID:
    return uuid.UUID(str(user.user_id))


def resolve_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    if date_from is None and date_to is None:
        return last_complete_week(local_today())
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
        )
    start, end = resolve_period(date_from, date_to)
    versions = await roster_history(start, end)
    holidays = await holidays_between(start, end)
    times = await punch_times_between(start, end)
    punch_days = {(code, day) for code, days in times.items() for day in days}
    results = reconcile(start, end, versions, punch_days, {day for day, _ in holidays})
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
    manager_name: str | None,
) -> DashboardData:
    context = await load_context(date_from, date_to, report_id)
    results = filter_by_manager(context.results, manager_name)
    summary = summarize(results)
    top, bottom = top_and_bottom(results)
    punch_codes = context.punch_codes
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
    manager_name: str | None,
    search: str | None,
    finding: Finding | None,
    needs_attention: bool | None,
    reviewed: bool | None,
    sort_by: ReportEmployeeSortBy,
    sort_order: SortOrder,
) -> list[EmployeeResult]:
    if reviewed is not None and context.reviews is None:
        raise BadRequestException("The reviewed filter works on saved reports only")
    results = filter_by_manager(context.results, manager_name)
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
        )
    return saved_days(context.date_from, context.date_to, result, holidays, times)


async def employee_rows(
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
    manager_name: str | None,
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
        context, manager_name, search, finding, needs_attention, reviewed, sort_by, sort_order
    )
    reviews = context.reviews
    page = ordered[offset : offset + limit]
    items = [
        ReportEmployeeItem(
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
        )
        for result in page
    ]
    return items, len(ordered)


async def employee_days(
    employee_code: str,
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
) -> EmployeeDaysData:
    code = employee_code.strip().upper()
    context = await load_context(date_from, date_to, report_id)
    result = next((item for item in context.results if item.employee_code == code), None)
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
            )
            for entry in entries
        ],
    )


async def manager_rows(
    date_from: date | None,
    date_to: date | None,
    report_id: uuid.UUID | None,
    manager_name: str | None,
    search: str | None,
    sort_by: ManagerSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[ManagerComplianceItem], int]:
    context = await load_context(date_from, date_to, report_id)
    stats = manager_rollup(filter_by_manager(context.results, manager_name))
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
            connection, label, start, end, context.holidays, context.unmatched_codes, actor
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


async def export_report(user: User, request: ExportRequest) -> ExportFile:
    context = await load_context(request.date_from, request.date_to, request.report_id)
    manager = request.manager_name.strip() if request.manager_name else None
    listed = select_employees(
        context,
        manager,
        request.search,
        request.finding,
        True if request.needs_attention_only else None,
        request.reviewed,
        request.sort_by,
        request.sort_order,
    )
    content = ExportContent(
        title=context.label or "Live attendance report",
        saved=context.report_id is not None,
        date_from=context.date_from,
        date_to=context.date_to,
        manager_name=manager,
        scope_results=filter_by_manager(context.results, manager),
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
        ),
        generated_at=datetime.now(ZoneInfo(settings.REPORT_TIMEZONE)),
    )
    if request.format == ExportFormat.PDF:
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
    name_parts = ["attendance", context.date_from.isoformat(), context.date_to.isoformat()]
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
        },
    )
    return ExportFile(file_name=file_name, content_type=content_type, data=data)
