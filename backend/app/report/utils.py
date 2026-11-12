import asyncio
import csv
import io
import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from playwright.async_api import async_playwright

from app.common.dates import iter_dates
from app.common.enums import UNASSIGNED_MANAGER
from app.common.spreadsheet import (
    IssueCollector,
    clean_name,
    data_rows,
    locate_header,
    normalize_code,
)
from app.error import BadRequestException
from app.remark import (
    KeywordRule,
    OverrideRule,
    RemarkCategory,
    RemarkResult,
    RemarkReviewReason,
    classify_remark,
)
from app.report.enums import (
    ACTIONABLE_EXCEPTIONS,
    EXCEPTION_LABELS,
    FINDING_LABELS,
    ActionStatus,
    DayStatus,
    ExceptionType,
    Finding,
)
from app.roster import RosterSnapshot, UploadIssue

NOT_APPLICABLE = "Not applicable"
NOT_ON_ROSTER_NAME = "Not on roster"
REPEAT_WEEKS = 3
ACTION_TEXT_LIMIT = 2000
TOP_TEAMS = 10
ATTRIBUTE_FILTERS = (
    "leader",
    "department",
    "category",
    "business_unit",
    "level",
    "office_location",
)
HEADER_FONT = Font(bold=True, color="262A3D")
HEADER_FILL = PatternFill("solid", fgColor="EEECF8")
FORMULA_PREFIXES = ("=", "+", "-", "@")
# The first nine columns follow the table on screen; the rest are the detail behind it.
EMPLOYEE_HEADERS = [
    "Employee code",
    "Employee name",
    "Manager",
    "Rostered days",
    "Absent days",
    "Excused days",
    "Compliance %",
    "Exceptions",
    "Status",
    "Present days",
    "Finding",
    "Missed dates",
    "Unrostered dates",
    "Reviewed",
    "Review note",
    "Leader",
    "Department",
    "Category",
    "BU",
    "Level",
    "Office location",
    "Remark",
    "Remark category",
    "Action",
    "Action remarks",
]
MANAGER_HEADERS = [
    "Rank",
    "Manager",
    "Employees",
    "Rostered days",
    "Present days",
    "Absent days",
    "Compliance %",
    "Needs attention",
]
# Same order and short names as the Exceptions panel and the table tags.
EXCEPTION_ORDER = (
    (ExceptionType.ROSTERED_ABSENT, "Absent"),
    (ExceptionType.LOW_COMPLIANCE, "Low"),
    (ExceptionType.REPEAT, "Repeat"),
    (ExceptionType.UNROSTERED_PRESENCE, "Unrostered"),
    (ExceptionType.ROSTER_GAP, "Roster gap"),
    (ExceptionType.REMARK_REVIEW, "Remark"),
)
REMARK_CATEGORY_LABELS = {
    RemarkCategory.LEAVE: "Leave",
    RemarkCategory.REMOTE: "Remote",
    RemarkCategory.ONSITE: "Onsite or client",
    RemarkCategory.NOTICE_PERIOD: "Notice period",
    RemarkCategory.OTHER: "Other exemption",
    RemarkCategory.FLAG_ONLY: "Flag for HR",
    RemarkCategory.NOT_EXCUSED: "Not excused",
}


DayTimes = dict[date, tuple[datetime | None, datetime | None]]
PunchTimes = dict[str, DayTimes]


def dump_punch_times(times: DayTimes) -> str:
    return json.dumps(
        {
            day.isoformat(): [
                first.isoformat() if first else None,
                last.isoformat() if last else None,
            ]
            for day, (first, last) in sorted(times.items())
        }
    )


def load_punch_times(raw: object) -> DayTimes | None:
    if raw is None:
        return None
    data = json.loads(raw) if isinstance(raw, str) else raw
    return {
        date.fromisoformat(day): (
            datetime.fromisoformat(first) if first else None,
            datetime.fromisoformat(last) if last else None,
        )
        for day, (first, last) in data.items()
    }


@dataclass(frozen=True)
class DayExcuse:
    category: RemarkCategory
    keyword: str | None
    remark: str
    overridden: bool = False


def dump_excused(excused: dict[date, DayExcuse]) -> str:
    return json.dumps(
        {
            day.isoformat(): {
                "category": excuse.category.value,
                "keyword": excuse.keyword,
                "remark": excuse.remark,
                "overridden": excuse.overridden,
            }
            for day, excuse in sorted(excused.items())
        }
    )


def load_excused(raw: object) -> dict[date, DayExcuse]:
    data: Any = json.loads(raw) if isinstance(raw, str) else (raw or {})
    return {
        date.fromisoformat(day): DayExcuse(
            RemarkCategory(item["category"]), item["keyword"], item["remark"], item["overridden"]
        )
        for day, item in data.items()
    }


def percent(ratio: Fraction | None) -> float | None:
    if ratio is None:
        return None
    value = Decimal(ratio.numerator * 100) / Decimal(ratio.denominator)
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


@dataclass
class EmployeeResult:
    employee_code: str
    employee_name: str
    manager_name: str | None
    expected_dates: list[date]
    missed_dates: list[date]
    office_location: str | None = None
    leader: str | None = None
    department: str | None = None
    category: str | None = None
    business_unit: str | None = None
    level: str | None = None
    remark: str | None = None
    remark_category: RemarkCategory | None = None
    remark_keyword: str | None = None
    review_reason: RemarkReviewReason | None = None
    excused: dict[date, DayExcuse] = field(default_factory=dict)
    unrostered_dates: list[date] = field(default_factory=list)
    repeat_previous_month: bool = False
    exceptions: list[ExceptionType] = field(default_factory=list)
    on_roster: bool = True
    swipe_dates: list[date] = field(default_factory=list)
    action_taken: str | None = None
    action_remarks: str | None = None
    action_recorded_at: datetime | None = None

    @property
    def scheduled_days(self) -> int:
        return len(self.expected_dates)

    @property
    def missed_days(self) -> int:
        return len(self.missed_dates)

    @property
    def recorded_days(self) -> int:
        return self.scheduled_days - self.missed_days

    @property
    def ratio(self) -> Fraction | None:
        return Fraction(self.recorded_days, self.scheduled_days) if self.scheduled_days else None

    @property
    def compliance(self) -> float | None:
        return percent(self.ratio)

    @property
    def needs_attention(self) -> bool:
        return self.missed_days > 0

    @property
    def manager_label(self) -> str:
        return self.manager_name or UNASSIGNED_MANAGER

    @property
    def category_label(self) -> str:
        return self.category or UNASSIGNED_MANAGER

    @property
    def needs_action(self) -> bool:
        return not self.action_taken and any(
            tag in ACTIONABLE_EXCEPTIONS for tag in self.exceptions
        )

    @property
    def finding(self) -> Finding:
        if not self.scheduled_days:
            return Finding.NOT_SCHEDULED
        if not self.missed_days:
            return Finding.ALL_RECORDED
        if not self.recorded_days:
            return Finding.ABSENT_ALL_DAYS
        return Finding.SOME_MISSED


@dataclass
class RankedEmployee:
    rank: int
    result: EmployeeResult


@dataclass
class Summary:
    expected_days: int
    present_days: int
    employees: int
    ranked_employees: int
    needs_attention: int
    absent_all_days: int
    not_scheduled: int
    exceptions: int = 0
    open_items: int = 0
    excused_days: int = 0
    extra_days: int = 0

    @property
    def absent_days(self) -> int:
        return self.expected_days - self.present_days

    @property
    def compliance(self) -> float | None:
        if not self.expected_days:
            return None
        return percent(Fraction(self.present_days, self.expected_days))


@dataclass
class MonthPoint:
    month: date
    expected_days: int = 0
    present_days: int = 0
    change: float | None = None

    @property
    def compliance(self) -> float | None:
        if not self.expected_days:
            return None
        return percent(Fraction(self.present_days, self.expected_days))


@dataclass
class TrendPoint:
    week_start: date
    week_end: date
    expected_days: int = 0
    present_days: int = 0

    @property
    def compliance(self) -> float | None:
        if not self.expected_days:
            return None
        return percent(Fraction(self.present_days, self.expected_days))


@dataclass
class ManagerStat:
    manager_name: str
    employees: int = 0
    expected_days: int = 0
    present_days: int = 0
    needs_attention: int = 0
    rank: int | None = None

    @property
    def absent_days(self) -> int:
        return self.expected_days - self.present_days

    @property
    def ratio(self) -> Fraction | None:
        return Fraction(self.present_days, self.expected_days) if self.expected_days else None

    @property
    def compliance(self) -> float | None:
        return percent(self.ratio)


@dataclass
class ReviewState:
    reviewed: bool
    note: str
    reviewed_at: datetime | None
    reviewed_by: str | None


@dataclass
class DayEntry:
    day: date
    status: DayStatus
    first_punch: datetime | None
    last_punch: datetime | None
    holiday: str | None
    excuse: DayExcuse | None = None


@dataclass(frozen=True)
class EmployeeFilters:
    manager_name: str | None = None
    leader: str | None = None
    department: str | None = None
    category: str | None = None
    business_unit: str | None = None
    level: str | None = None
    office_location: str | None = None
    exception_type: ExceptionType | None = None
    has_exceptions: bool | None = None
    action_status: ActionStatus | None = None


def read_remarks(
    versions: list[RosterSnapshot],
    rules: list[KeywordRule],
    overrides: dict[tuple[date, str], OverrideRule],
) -> dict[tuple[date, str], RemarkResult]:
    results: dict[tuple[date, str], RemarkResult] = {}
    for version in versions:
        # An undated remark only covers the month its roster was uploaded for.
        month = version.effective_from.replace(day=1)
        for row in version.employees:
            if row.remarks:
                results[(version.effective_from, row.employee_code)] = classify_remark(
                    row.remarks, rules, month, overrides.get((month, row.employee_code))
                )
    return results


def segment_end(versions: list[RosterSnapshot], index: int, date_to: date) -> date:
    if index + 1 == len(versions):
        return date_to
    return min(versions[index + 1].effective_from - timedelta(days=1), date_to)


def reconcile(
    date_from: date,
    date_to: date,
    versions: list[RosterSnapshot],
    punch_days: set[tuple[str, date]],
    holidays: set[date],
    remarks: dict[tuple[date, str], RemarkResult] | None = None,
) -> list[EmployeeResult]:
    # Days before the first roster have no schedule, so they simply add no expected days.
    ordered = sorted(versions, key=lambda version: version.effective_from)
    latest_rows = {}
    latest_remarks: dict[str, RemarkResult | None] = {}
    expected: dict[str, list[date]] = {}
    excused: dict[str, dict[date, DayExcuse]] = {}
    unrostered: dict[str, list[date]] = {}
    for index, version in enumerate(ordered):
        start = max(version.effective_from, date_from)
        end = segment_end(ordered, index, date_to)
        if start > end:
            continue
        office_days: dict[int, list[date]] = {weekday: [] for weekday in range(5)}
        for day in iter_dates(start, end):
            if day.weekday() < 5 and day not in holidays:
                office_days[day.weekday()].append(day)
        for row in version.employees:
            code = row.employee_code
            remark = (remarks or {}).get((version.effective_from, code))
            latest_rows[code] = row
            latest_remarks[code] = remark
            dates = expected.setdefault(code, [])
            for weekday, scheduled in enumerate(row.weekdays):
                for day in office_days[weekday]:
                    if not scheduled:
                        if (code, day) in punch_days:
                            unrostered.setdefault(code, []).append(day)
                    elif remark is not None and day in remark.excused_dates:
                        excused.setdefault(code, {})[day] = DayExcuse(
                            remark.category,  # type: ignore[arg-type]
                            remark.keyword,
                            row.remarks or "",
                            remark.overridden,
                        )
                    else:
                        dates.append(day)
    results: list[EmployeeResult] = []
    for code, row in latest_rows.items():
        dates = sorted(expected.get(code, []))
        remark = latest_remarks[code]
        results.append(
            EmployeeResult(
                employee_code=code,
                employee_name=row.employee_name,
                manager_name=row.manager_name,
                expected_dates=dates,
                missed_dates=[day for day in dates if (code, day) not in punch_days],
                office_location=row.office_location,
                leader=row.leader,
                department=row.department,
                category=row.category,
                business_unit=row.business_unit,
                level=row.level,
                remark=row.remarks,
                remark_category=remark.category if remark else None,
                remark_keyword=remark.keyword if remark else None,
                review_reason=remark.review_reason if remark else None,
                excused=excused.get(code, {}),
                unrostered_dates=sorted(unrostered.get(code, [])),
            )
        )
    return results


def absent_weeks(result: EmployeeResult) -> int:
    return len({day - timedelta(days=day.weekday()) for day in result.missed_dates})


def tag_exceptions(results: list[EmployeeResult], punch_codes: set[str], threshold: float) -> None:
    for result in results:
        tags: list[ExceptionType] = []
        if result.missed_dates:
            tags.append(ExceptionType.ROSTERED_ABSENT)
        if result.unrostered_dates:
            tags.append(ExceptionType.UNROSTERED_PRESENCE)
        if result.compliance is not None and result.compliance < threshold:
            tags.append(ExceptionType.LOW_COMPLIANCE)
        if result.missed_dates and (
            absent_weeks(result) >= REPEAT_WEEKS or result.repeat_previous_month
        ):
            tags.append(ExceptionType.REPEAT)
        # Fully excused or blank rosters expect no swipes, so they are not a gap.
        if result.scheduled_days and result.employee_code not in punch_codes:
            tags.append(ExceptionType.ROSTER_GAP)
        if result.review_reason is not None:
            tags.append(ExceptionType.REMARK_REVIEW)
        result.exceptions = tags


def swipe_only_results(
    times: "PunchTimes", results: list[EmployeeResult], names: dict[str, str]
) -> list[EmployeeResult]:
    on_roster = {result.employee_code for result in results}
    return [
        EmployeeResult(
            employee_code=code,
            employee_name=names.get(code) or NOT_ON_ROSTER_NAME,
            manager_name=None,
            expected_dates=[],
            missed_dates=[],
            exceptions=[ExceptionType.ROSTER_GAP],
            on_roster=False,
            swipe_dates=sorted(days),
        )
        for code, days in sorted(times.items())
        if days and code not in on_roster
    ]


def dump_swipe_only(results: list[EmployeeResult]) -> str:
    return json.dumps(
        [
            {
                "employee_code": result.employee_code,
                "employee_name": result.employee_name,
                "dates": [day.isoformat() for day in result.swipe_dates],
            }
            for result in results
        ]
    )


def load_swipe_only(raw: object) -> list[EmployeeResult]:
    data: Any = json.loads(raw) if isinstance(raw, str) else (raw or [])
    return [
        EmployeeResult(
            employee_code=item["employee_code"],
            employee_name=item["employee_name"],
            manager_name=None,
            expected_dates=[],
            missed_dates=[],
            exceptions=[ExceptionType.ROSTER_GAP],
            on_roster=False,
            swipe_dates=[date.fromisoformat(day) for day in item["dates"]],
        )
        for item in data
    ]


def assign_competition_ranks(items: list, ratio_of, assign) -> None:
    previous = None
    rank = 0
    for index, item in enumerate(items):
        ratio = ratio_of(item)
        if index == 0 or ratio != previous:
            rank = index + 1
        previous = ratio
        assign(item, rank)


def rank_employees(results: list[EmployeeResult]) -> list[RankedEmployee]:
    eligible = [result for result in results if result.scheduled_days]
    ordered = sorted(eligible, key=lambda result: (-result.ratio, result.employee_code))  # type: ignore[operator]
    ranked = [RankedEmployee(rank=0, result=result) for result in ordered]
    assign_competition_ranks(
        ranked,
        lambda item: item.result.ratio,
        lambda item, rank: setattr(item, "rank", rank),
    )
    return ranked


def top_and_bottom(
    results: list[EmployeeResult], size: int = 5
) -> tuple[list[RankedEmployee], list[RankedEmployee]]:
    ranked = rank_employees(results)
    bottom = sorted(ranked, key=lambda item: (item.result.ratio, item.result.employee_code))
    return ranked[:size], bottom[:size]


def summarize(results: list[EmployeeResult]) -> Summary:
    return Summary(
        expected_days=sum(result.scheduled_days for result in results),
        present_days=sum(result.recorded_days for result in results),
        employees=len(results),
        ranked_employees=sum(1 for result in results if result.scheduled_days),
        needs_attention=sum(1 for result in results if result.needs_attention),
        absent_all_days=sum(1 for result in results if result.finding == Finding.ABSENT_ALL_DAYS),
        not_scheduled=sum(1 for result in results if not result.scheduled_days),
        exceptions=sum(len(result.exceptions) for result in results),
        open_items=sum(1 for result in results if result.needs_action),
        excused_days=sum(len(result.excused) for result in results),
        extra_days=sum(len(result.unrostered_dates) for result in results),
    )


def weekly_trend(results: list[EmployeeResult], date_from: date, date_to: date) -> list[TrendPoint]:
    weeks: dict[date, TrendPoint] = {}
    start = date_from
    while start <= date_to:
        week_end = min(start + timedelta(days=6 - start.weekday()), date_to)
        weeks[start - timedelta(days=start.weekday())] = TrendPoint(start, week_end)
        start = week_end + timedelta(days=1)
    for result in results:
        missed = set(result.missed_dates)
        for day in result.expected_dates:
            point = weeks[day - timedelta(days=day.weekday())]
            point.expected_days += 1
            if day not in missed:
                point.present_days += 1
    return list(weeks.values())


def covered_days(times: "PunchTimes") -> set[date]:
    # On a day with no swipe from anyone no file was loaded, so nobody can be called absent.
    return {day for days in times.values() for day in days}


def monthly_trend(
    results: list[EmployeeResult], date_from: date, date_to: date, covered: set[date]
) -> list[MonthPoint]:
    months: dict[date, MonthPoint] = {}
    month = date_from.replace(day=1)
    while month <= date_to:
        months[month] = MonthPoint(month)
        month = (month + timedelta(days=32)).replace(day=1)
    for result in results:
        missed = set(result.missed_dates)
        for day in result.expected_dates:
            if day not in covered:
                continue
            point = months[day.replace(day=1)]
            point.expected_days += 1
            if day not in missed:
                point.present_days += 1
    points = list(months.values())
    for previous, current in zip(points, points[1:], strict=False):
        if previous.compliance is not None and current.compliance is not None:
            current.change = round(current.compliance - previous.compliance, 1)
    return points


def manager_rollup(
    results: list[EmployeeResult], label: Callable[[EmployeeResult], str] | None = None
) -> list[ManagerStat]:
    groups: dict[str, ManagerStat] = {}
    for result in results:
        name = label(result) if label else result.manager_label
        stat = groups.setdefault(name, ManagerStat(name))
        stat.employees += 1
        stat.expected_days += result.scheduled_days
        stat.present_days += result.recorded_days
        if result.needs_attention:
            stat.needs_attention += 1
    eligible = sorted(
        (stat for stat in groups.values() if stat.expected_days),
        key=lambda stat: (-stat.ratio, stat.manager_name.casefold()),  # type: ignore[operator]
    )
    assign_competition_ranks(
        eligible,
        lambda stat: stat.ratio,
        lambda stat, rank: setattr(stat, "rank", rank),
    )
    return list(groups.values())


def filter_by_manager(
    results: list[EmployeeResult], manager_name: str | None
) -> list[EmployeeResult]:
    if manager_name is None or not manager_name.strip():
        return results
    wanted = manager_name.strip().casefold()
    return [result for result in results if result.manager_label.casefold() == wanted]


def filter_scope(results: list[EmployeeResult], filters: EmployeeFilters) -> list[EmployeeResult]:
    """Apply the cuts that also move the KPIs and charts: who is being looked at."""
    kept = filter_by_manager(results, filters.manager_name)
    for name in ATTRIBUTE_FILTERS:
        wanted = getattr(filters, name)
        if wanted and wanted.strip():
            target = wanted.strip().casefold()
            kept = [
                result
                for result in kept
                if (getattr(result, name) or UNASSIGNED_MANAGER).casefold() == target
            ]
    return kept


def filter_results(results: list[EmployeeResult], filters: EmployeeFilters) -> list[EmployeeResult]:
    kept = filter_scope(results, filters)
    if filters.exception_type is not None:
        kept = [result for result in kept if filters.exception_type in result.exceptions]
    if filters.has_exceptions is not None:
        kept = [result for result in kept if bool(result.exceptions) == filters.has_exceptions]
    if filters.action_status == ActionStatus.OPEN:
        kept = [result for result in kept if result.needs_action]
    elif filters.action_status == ActionStatus.DONE:
        kept = [result for result in kept if result.action_taken]
    return kept


def filter_choices(results: list[EmployeeResult]) -> dict[str, list[str]]:
    def labels(values: Iterable[str | None]) -> list[str]:
        return sorted({value or UNASSIGNED_MANAGER for value in values}, key=str.casefold)

    choices = {
        name: labels(getattr(result, name) for result in results) for name in ATTRIBUTE_FILTERS
    }
    choices["manager_name"] = labels(result.manager_name for result in results)
    return choices


def live_days(
    employee_code: str,
    date_from: date,
    date_to: date,
    versions: list[RosterSnapshot],
    holidays: dict[date, str],
    times: dict[date, tuple[datetime | None, datetime | None]],
    excused: dict[date, DayExcuse] | None = None,
) -> list[DayEntry]:
    excused = excused or {}
    ordered = sorted(versions, key=lambda version: version.effective_from)
    entries: list[DayEntry] = []
    pointer = 0
    for day in iter_dates(date_from, date_to):
        while pointer + 1 < len(ordered) and ordered[pointer + 1].effective_from <= day:
            pointer += 1
        version = ordered[pointer] if ordered and ordered[pointer].effective_from <= day else None
        row = version.by_code.get(employee_code) if version else None
        first, last = times.get(day, (None, None))
        weekday = day.weekday()
        if weekday >= 5:
            status = DayStatus.WEEKEND
        elif day in holidays:
            status = DayStatus.HOLIDAY
        elif row is None:
            status = DayStatus.NOT_ON_ROSTER
        elif day in excused:
            status = DayStatus.EXCUSED
        elif row.weekdays[weekday]:
            status = DayStatus.PRESENT if day in times else DayStatus.ABSENT
        elif day in times:
            status = DayStatus.UNROSTERED_PRESENT
        else:
            status = DayStatus.NOT_SCHEDULED
        entries.append(DayEntry(day, status, first, last, holidays.get(day), excused.get(day)))
    return entries


def saved_days(
    date_from: date,
    date_to: date,
    result: EmployeeResult,
    holidays: dict[date, str],
    times: dict[date, tuple[datetime | None, datetime | None]],
) -> list[DayEntry]:
    expected = set(result.expected_dates)
    missed = set(result.missed_dates)
    unrostered = set(result.unrostered_dates)
    entries: list[DayEntry] = []
    for day in iter_dates(date_from, date_to):
        first, last = times.get(day, (None, None))
        if day.weekday() >= 5:
            status = DayStatus.WEEKEND
        elif day in holidays:
            status = DayStatus.HOLIDAY
        elif not result.on_roster:
            status = DayStatus.NOT_ON_ROSTER
        elif day in result.excused:
            status = DayStatus.EXCUSED
        elif day in expected:
            status = DayStatus.ABSENT if day in missed else DayStatus.PRESENT
        elif day in unrostered:
            status = DayStatus.UNROSTERED_PRESENT
        else:
            status = DayStatus.NOT_SCHEDULED
        entries.append(
            DayEntry(day, status, first, last, holidays.get(day), result.excused.get(day))
        )
    return entries


def safe_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def compliance_cell(value: float | None) -> object:
    return NOT_APPLICABLE if value is None else value


def status_text(result: EmployeeResult, review: ReviewState | None) -> str:
    if result.action_taken:
        return "Action recorded"
    if result.needs_action:
        return "Open"
    return "Reviewed" if review is not None and review.reviewed else ""


def employee_row(result: EmployeeResult, review: ReviewState | None) -> list[object]:
    return [
        safe_cell(result.employee_code),
        safe_cell(result.employee_name),
        safe_cell(result.manager_label),
        result.scheduled_days,
        result.missed_days,
        len(result.excused),
        compliance_cell(result.compliance),
        exception_text(result),
        status_text(result, review),
        result.recorded_days,
        FINDING_LABELS[result.finding],
        ", ".join(day.isoformat() for day in result.missed_dates),
        ", ".join(day.isoformat() for day in result.unrostered_dates),
        "" if review is None else ("Yes" if review.reviewed else "No"),
        "" if review is None else safe_cell(review.note),
        safe_cell(result.leader or ""),
        safe_cell(result.department or ""),
        safe_cell(result.category or ""),
        safe_cell(result.business_unit or ""),
        safe_cell(result.level or ""),
        safe_cell(result.office_location or ""),
        safe_cell(result.remark or ""),
        result.remark_category.value if result.remark_category else "",
        safe_cell(result.action_taken or ""),
        safe_cell(result.action_remarks or ""),
    ]


def exception_counts(
    results: list[EmployeeResult], swipe_only: list[EmployeeResult]
) -> Counter[ExceptionType]:
    counts = Counter(tag for result in results for tag in result.exceptions)
    counts[ExceptionType.ROSTER_GAP] += len(swipe_only)
    return counts


def remark_status(result: EmployeeResult) -> str:
    return REVIEW_REASON_LABELS[result.review_reason] if result.review_reason else "Settled"


def exception_text(result: EmployeeResult) -> str:
    return ", ".join(EXCEPTION_LABELS[tag] for tag in result.exceptions)


SORT_LABELS = {
    "employee_name": "employee name",
    "employee_code": "employee code",
    "manager_name": "manager name",
    "compliance": "compliance",
    "missed_days": "missed days",
}
ORDER_LABELS = {
    "a_to_z": "ascending",
    "z_to_a": "descending",
    "latest": "latest first",
    "oldest": "oldest first",
}
DAY_STATUS_LABELS = {
    DayStatus.PRESENT: "Present",
    DayStatus.ABSENT: "Absent",
    DayStatus.HOLIDAY: "Holiday",
    DayStatus.NOT_SCHEDULED: "Not scheduled",
    DayStatus.WEEKEND: "Weekend",
    DayStatus.NOT_ON_ROSTER: "Not on roster",
    DayStatus.EXCUSED: "Excused",
    DayStatus.UNROSTERED_PRESENT: "Present, not rostered",
}
REVIEW_REASON_LABELS = {
    RemarkReviewReason.UNRECOGNIZED: "No keyword matched",
    RemarkReviewReason.FLAG_ONLY: "Partial or conditional remark",
    RemarkReviewReason.UNDATED_LEAVE: "Leave with no dates",
    RemarkReviewReason.UNREADABLE_DATES: "Dates could not be read",
}
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
TREND_HEADERS = ["Week start", "Week end", "Rostered days", "Compliant days", "Compliance %"]
MISSED_HEADERS = ["Employee code", "Employee name", "Manager", "Missed date"]
DAILY_HEADERS = [
    "Employee code",
    "Employee name",
    "Manager",
    "Date",
    "Weekday",
    "Status",
    "First punch",
    "Last punch",
    "Holiday",
    "Excuse",
    "Remark",
]
REMARK_HEADERS = [
    "Employee code",
    "Employee name",
    "Manager",
    "Remark",
    "Read as",
    "Keyword",
    "Days excused",
    "Status",
]
ROSTER_GAP_HEADERS = ["Employee code", "Employee name", "Manager", "Gap", "Swipe days"]
DATA_ERROR_HEADERS = ["Roster file", "Effective from", "Sheet", "Row", "Column", "Problem"]
PACK_SUMMARY_HEADERS = [
    "Employee code",
    "Employee name",
    "Rostered days",
    "Absent days",
    "Absent dates",
    "Compliance %",
    "Exceptions",
    "Action",
    "Remarks",
]
PACK_DETAIL_HEADERS = [
    "Employee code",
    "Employee name",
    "Date",
    "Weekday",
    "Status",
    "First punch",
    "Last punch",
    "Excuse",
    "Remark",
]
PACK_DETAIL_STATUSES = (
    DayStatus.PRESENT,
    DayStatus.ABSENT,
    DayStatus.EXCUSED,
    DayStatus.UNROSTERED_PRESENT,
)
REPEAT_HEADERS = ["Employee code", "Employee name", "Manager", "Absent days", "Absent dates"]
MONTH_HEADERS = ["Month", "Expected days", "Present days", "Compliance %", "Change"]


@dataclass
class ExportContent:
    title: str
    saved: bool
    date_from: date
    date_to: date
    manager_name: str | None
    scope_results: list[EmployeeResult]
    results: list[EmployeeResult]
    holidays: list[tuple[date, str]]
    reviews: dict[str, ReviewState] | None
    days: dict[str, list[DayEntry]]
    filters: list[str]
    generated_at: datetime
    # Swipe-only codes inside the active filters, so a manager's file holds no strangers.
    swipe_only: list[EmployeeResult] = field(default_factory=list)
    data_errors: list[UploadIssue] = field(default_factory=list)
    # Every filter and choice on screen at export time, in the screen's words.
    selections: list[tuple[str, str]] = field(default_factory=list)
    months: list[MonthPoint] | None = None

    @property
    def summary(self) -> Summary:
        return summarize(self.scope_results)

    @property
    def counts(self) -> Counter[ExceptionType]:
        return exception_counts(self.scope_results, self.swipe_only)

    def review_for(self, result: EmployeeResult) -> ReviewState | None:
        return self.reviews.get(result.employee_code) if self.reviews is not None else None

    @property
    def reviewed_count(self) -> int:
        return sum(
            1
            for result in self.scope_results
            if (review := self.review_for(result)) is not None and review.reviewed
        )


@dataclass
class ExportSection:
    title: str
    headers: list[str]
    rows: list[list[object]]
    widths: list[int]


def clock(value: datetime | None) -> str:
    return value.strftime("%H:%M") if value else ""


def describe_filters(
    search: str | None,
    finding: Finding | None,
    needs_attention_only: bool,
    reviewed: bool | None,
    sort_by: str,
    sort_order: str,
    cuts: EmployeeFilters | None = None,
) -> list[str]:
    filters: list[str] = []
    if search and search.strip():
        filters.append(f"Search: {search.strip()}")
    if finding is not None:
        filters.append(f"Finding: {FINDING_LABELS[finding]}")
    if needs_attention_only:
        filters.append("Needs attention only")
    if reviewed is not None:
        filters.append("Reviewed only" if reviewed else "Not reviewed only")
    if cuts is not None:
        for name in ATTRIBUTE_FILTERS:
            if getattr(cuts, name):
                filters.append(f"{name.replace('_', ' ').capitalize()}: {getattr(cuts, name)}")
        if cuts.exception_type is not None:
            filters.append(f"Exception: {EXCEPTION_LABELS[cuts.exception_type]}")
        if cuts.has_exceptions is not None:
            filters.append("With exceptions" if cuts.has_exceptions else "Without exceptions")
        if cuts.action_status is not None:
            filters.append(f"Action: {cuts.action_status.value}")
    filters.append(
        f"Sorted by {SORT_LABELS.get(sort_by, sort_by)}, {ORDER_LABELS.get(sort_order, sort_order)}"
    )
    return filters


def export_sections(content: ExportContent) -> list[ExportSection]:
    summary = content.summary
    counts = content.counts
    holiday_text = "; ".join(f"{day.isoformat()} {name}" for day, name in content.holidays)
    overview: list[list[object]] = [
        ["Report", safe_cell(content.title)],
        ["Type", "Saved report" if content.saved else "Live attendance"],
        ["Period", f"{content.date_from.isoformat()} to {content.date_to.isoformat()}"],
        *(
            [[label, safe_cell(value)] for label, value in content.selections]
            or [["Manager", safe_cell(content.manager_name or "All managers")]]
        ),
        ["Employee list filters", safe_cell("; ".join(content.filters))],
        ["Generated", content.generated_at.strftime("%Y-%m-%d %H:%M")],
        ["Employees rostered", summary.employees],
        ["Rostered days", summary.expected_days],
        ["Compliant days", summary.present_days],
        ["Compliance %", compliance_cell(summary.compliance)],
        ["Exceptions", summary.exceptions],
        ["Open items", summary.open_items],
        ["Absent days", summary.absent_days],
        ["Employees listed", len(content.results)],
        ["Needs attention", summary.needs_attention],
        ["Absent on all expected days", summary.absent_all_days],
        ["Not scheduled", summary.not_scheduled],
    ]
    if content.saved:
        overview.append(["Reviewed", content.reviewed_count])
    overview.append(["Holidays", safe_cell(holiday_text or "None")])

    missed_rows: list[list[object]] = []
    daily_rows: list[list[object]] = []
    for result in content.results:
        identity = [
            safe_cell(result.employee_code),
            safe_cell(result.employee_name),
            safe_cell(result.manager_label),
        ]
        missed_rows.extend([*identity, day] for day in result.missed_dates)
        for entry in content.days.get(result.employee_code, []):
            daily_rows.append(
                [
                    *identity,
                    entry.day,
                    WEEKDAY_NAMES[entry.day.weekday()],
                    DAY_STATUS_LABELS[entry.status],
                    clock(entry.first_punch),
                    clock(entry.last_punch),
                    safe_cell(entry.holiday or ""),
                    excuse_text(entry),
                    safe_cell(entry.excuse.remark if entry.excuse else ""),
                ]
            )

    managers = sorted(
        manager_rollup(content.scope_results),
        key=lambda item: (item.rank is None, item.rank or 0, item.manager_name.casefold()),
    )
    # Same order as the screen: KPIs, exceptions, the table, the side panels, HR review.
    sections = [
        ExportSection("Summary", ["Item", "Value"], overview, [30, 60]),
        ExportSection(
            "Exceptions",
            ["Exception", "People"],
            [[EXCEPTION_LABELS[tag], counts[tag]] for tag, _ in EXCEPTION_ORDER],
            [28, 12],
        ),
        ExportSection(
            "Employees",
            EMPLOYEE_HEADERS,
            [employee_row(result, content.review_for(result)) for result in content.results],
            [15, 28, 28, 14, 13, 13, 14, 40, 16, 13, 26, 40, 30, 10, 40],
        ),
        ExportSection(
            "Compliance by manager",
            MANAGER_HEADERS,
            [
                [
                    stat.rank if stat.rank is not None else NOT_APPLICABLE,
                    safe_cell(stat.manager_name),
                    stat.employees,
                    stat.expected_days,
                    stat.present_days,
                    stat.absent_days,
                    compliance_cell(stat.compliance),
                    stat.needs_attention,
                ]
                for stat in managers
            ],
            [8, 28, 12, 15, 14, 13, 14, 16],
        ),
        trend_section(content),
        ExportSection(
            "Remarks",
            REMARK_HEADERS,
            [
                [
                    safe_cell(result.employee_code),
                    safe_cell(result.employee_name),
                    safe_cell(result.manager_label),
                    safe_cell(result.remark),
                    REMARK_CATEGORY_LABELS[result.remark_category]
                    if result.remark_category
                    else "",
                    safe_cell(result.remark_keyword or ""),
                    len(result.excused),
                    remark_status(result),
                ]
                for result in content.scope_results
                if result.remark
            ],
            [15, 28, 28, 40, 18, 18, 13, 30],
        ),
        ExportSection(
            "Holidays",
            ["Date", "Holiday"],
            [[day, safe_cell(name)] for day, name in content.holidays],
            [14, 40],
        ),
        ExportSection("Missed dates", MISSED_HEADERS, missed_rows, [15, 28, 28, 14]),
        ExportSection(
            "Daily attendance",
            DAILY_HEADERS,
            daily_rows,
            [15, 28, 28, 12, 12, 15, 12, 12, 24, 24, 40],
        ),
        ExportSection(
            "Roster gaps",
            ROSTER_GAP_HEADERS,
            [
                *(
                    [
                        safe_cell(result.employee_code),
                        safe_cell(result.employee_name),
                        safe_cell(result.manager_label),
                        "On the roster, no swipes",
                        0,
                    ]
                    for result in content.results
                    if result.on_roster and ExceptionType.ROSTER_GAP in result.exceptions
                ),
                *(
                    [
                        safe_cell(result.employee_code),
                        safe_cell(result.employee_name),
                        safe_cell(result.manager_label),
                        "Swipes, not on the roster",
                        len(result.swipe_dates),
                    ]
                    for result in content.swipe_only
                ),
            ],
            [15, 28, 28, 28, 12],
        ),
    ]
    # Roster upload errors are HR's to fix, so a manager's file leaves them out.
    if not content.manager_name:
        sections.append(
            ExportSection(
                "Data errors",
                DATA_ERROR_HEADERS,
                [
                    [
                        safe_cell(error.file_name),
                        error.effective_from,
                        safe_cell(error.issue.sheet or ""),
                        error.issue.row,
                        safe_cell(error.issue.column or ""),
                        safe_cell(error.issue.message),
                    ]
                    for error in content.data_errors
                ],
                [30, 14, 18, 8, 18, 70],
            )
        )
    return sections


def trend_section(content: ExportContent) -> ExportSection:
    if content.months is not None:
        return ExportSection(
            "Compliance trend",
            ["Month", "Rostered days", "Compliant days", "Compliance %", "Change"],
            [
                [
                    point.month.strftime("%b %Y"),
                    point.expected_days,
                    point.present_days,
                    compliance_cell(point.compliance),
                    point.change if point.change is not None else "",
                ]
                for point in content.months
            ],
            [12, 15, 15, 14, 10],
        )
    return ExportSection(
        "Compliance trend",
        TREND_HEADERS,
        [
            [
                point.week_start,
                point.week_end,
                point.expected_days,
                point.present_days,
                compliance_cell(point.compliance),
            ]
            for point in weekly_trend(content.scope_results, content.date_from, content.date_to)
        ],
        [14, 14, 15, 15, 14],
    )


def excuse_text(entry: DayEntry) -> str:
    if entry.excuse is None:
        return ""
    source = "HR decision" if entry.excuse.overridden else f"Keyword {entry.excuse.keyword}"
    return safe_cell(f"{entry.excuse.category.value}, {source}")  # type: ignore[return-value]


def manager_pack_sections(
    team: list[EmployeeResult], days: dict[str, list[DayEntry]]
) -> list[ExportSection]:
    detail: list[list[object]] = []
    for result in team:
        for entry in days.get(result.employee_code, []):
            if entry.status in PACK_DETAIL_STATUSES:
                detail.append(
                    [
                        safe_cell(result.employee_code),
                        safe_cell(result.employee_name),
                        entry.day,
                        WEEKDAY_NAMES[entry.day.weekday()],
                        DAY_STATUS_LABELS[entry.status],
                        clock(entry.first_punch),
                        clock(entry.last_punch),
                        excuse_text(entry),
                        safe_cell(entry.excuse.remark if entry.excuse else ""),
                    ]
                )
    return [
        ExportSection(
            "Summary",
            PACK_SUMMARY_HEADERS,
            [
                [
                    safe_cell(result.employee_code),
                    safe_cell(result.employee_name),
                    result.scheduled_days,
                    result.missed_days,
                    ", ".join(day.isoformat() for day in result.missed_dates),
                    compliance_cell(result.compliance),
                    exception_text(result),
                    safe_cell(result.action_taken or ""),
                    safe_cell(result.action_remarks or ""),
                ]
                for result in team
            ],
            [15, 28, 13, 12, 40, 13, 34, 30, 30],
        ),
        ExportSection(
            "Day detail", PACK_DETAIL_HEADERS, detail, [15, 28, 12, 12, 20, 12, 12, 24, 40]
        ),
    ]


def rollup_rows(stats: list[ManagerStat]) -> list[list[object]]:
    return [
        [
            stat.rank if stat.rank is not None else NOT_APPLICABLE,
            safe_cell(stat.manager_name),
            stat.employees,
            stat.expected_days,
            stat.present_days,
            stat.absent_days,
            compliance_cell(stat.compliance),
            stat.needs_attention,
        ]
        for stat in stats
    ]


def ranked_stats(stats: list[ManagerStat]) -> list[ManagerStat]:
    return sorted(
        stats, key=lambda item: (item.rank is None, item.rank or 0, item.manager_name.casefold())
    )


def leader_sections(content: ExportContent, months: list[MonthPoint]) -> list[ExportSection]:
    summary = content.summary
    teams = ranked_stats(manager_rollup(content.scope_results))
    worst = sorted(
        (team for team in teams if team.absent_days),
        key=lambda team: (team.ratio, team.manager_name.casefold()),  # type: ignore[arg-type, return-value]
    )
    category_headers = ["Rank", "Category", *MANAGER_HEADERS[2:]]
    return [
        ExportSection(
            "Summary",
            ["Item", "Value"],
            [
                ["Period", f"{content.date_from.isoformat()} to {content.date_to.isoformat()}"],
                ["Employee list filters", safe_cell("; ".join(content.filters))],
                ["Generated", content.generated_at.strftime("%Y-%m-%d %H:%M")],
                ["Overall compliance %", compliance_cell(summary.compliance)],
                ["Employees", summary.employees],
                ["Expected days", summary.expected_days],
                ["Present days", summary.present_days],
                ["Exceptions", summary.exceptions],
                ["Open items", summary.open_items],
            ],
            [30, 60],
        ),
        ExportSection(
            "Compliance by manager",
            MANAGER_HEADERS,
            rollup_rows(teams),
            [8, 28, 12, 15, 14, 13, 14, 16],
        ),
        ExportSection(
            "Compliance by category",
            category_headers,
            rollup_rows(
                ranked_stats(
                    manager_rollup(content.scope_results, lambda item: item.category_label)
                )
            ),
            [8, 28, 12, 15, 14, 13, 14, 16],
        ),
        ExportSection(
            "Repeat cases",
            REPEAT_HEADERS,
            [
                [
                    safe_cell(result.employee_code),
                    safe_cell(result.employee_name),
                    safe_cell(result.manager_label),
                    result.missed_days,
                    ", ".join(day.isoformat() for day in result.missed_dates),
                ]
                for result in content.results
                if ExceptionType.REPEAT in result.exceptions
            ],
            [15, 28, 28, 12, 60],
        ),
        ExportSection(
            "Top non-compliant teams",
            MANAGER_HEADERS,
            rollup_rows(worst[:TOP_TEAMS]),
            [8, 28, 12, 15, 14, 13, 14, 16],
        ),
        ExportSection(
            "Month on month",
            MONTH_HEADERS,
            [
                [
                    point.month.strftime("%b %Y"),
                    point.expected_days,
                    point.present_days,
                    compliance_cell(point.compliance),
                    "" if point.change is None else point.change,
                ]
                for point in months
            ],
            [12, 15, 14, 14, 10],
        ),
    ]


@dataclass
class ParsedActions:
    actions: dict[str, tuple[str | None, str | None]]
    blank_rows: int


def parse_actions(
    sheets: list[tuple[str | None, list[tuple[object, ...]]]],
    max_rows: int,
    file_name: str,
    issues: IssueCollector,
) -> ParsedActions:
    # A pack keeps actions on its first sheet, the full export on Employees, so take the first fit.
    header_error: BadRequestException | None = None
    for _, rows in sheets:
        try:
            # The alias outranks the export's Remark column, which is the roster remark.
            header_index, columns = locate_header(
                rows,
                ["Employee code", "Action", "Remarks"],
                aliases={"Remarks": ("Action remarks",)},
            )
            break
        except BadRequestException as error:
            header_error = header_error or error
    else:
        raise header_error or BadRequestException("The file has no sheets")
    records = data_rows(rows, header_index)
    if len(records) > max_rows:
        raise BadRequestException(f"{file_name} has more than {max_rows} rows")
    actions: dict[str, tuple[str | None, str | None]] = {}
    blank_rows = 0
    for record in records:
        code = normalize_code(record.value(columns, "Employee code"))
        action = clean_name(record.value(columns, "Action"))
        remarks = clean_name(record.value(columns, "Remarks"))
        if not action and not remarks:
            blank_rows += 1
        elif not code:
            issues.add(record.number, "Employee code", f"{file_name}: Employee code is required")
        elif len(action) > ACTION_TEXT_LIMIT or len(remarks) > ACTION_TEXT_LIMIT:
            issues.add(
                record.number,
                "Action",
                f"{file_name}: Keep Action and Remarks under {ACTION_TEXT_LIMIT} characters",
            )
        else:
            actions[code] = (action or None, remarks or None)
    return ParsedActions(actions, blank_rows)


def build_csv(content: ExportContent) -> bytes:
    return sections_csv(export_sections(content))


def sections_csv(sections: list[ExportSection]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for index, section in enumerate(sections):
        if index:
            writer.writerow([])
        writer.writerow([section.title])
        writer.writerow(section.headers)
        writer.writerows(section.rows)
    return buffer.getvalue().encode("utf-8-sig")


def build_workbook(content: ExportContent) -> bytes:
    return workbook_bytes(export_sections(content))


def workbook_bytes(sections: list[ExportSection]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for section in sections:
        sheet = workbook.create_sheet(section.title)
        sheet.append(section.headers)
        for row in section.rows:
            sheet.append(row)
        for cell in sheet[1]:
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
        sheet.freeze_panes = "A2"
        for position, width in enumerate(section.widths, start=1):
            sheet.column_dimensions[get_column_letter(position)].width = width
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)
CHART_WIDTH, CHART_HEIGHT = 1000, 190
CHART_LEFT, CHART_RIGHT, CHART_TOP, CHART_BOTTOM = 44, 960, 22, 160
# The trend panel in the PDF is the same size and shape as the one on screen.
PANEL_CHART = {"width": 300, "height": 150, "left": 38, "right": 258, "top": 12, "bottom": 124}


def percent_text(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}%"


def short_date(value: date) -> str:
    return f"{value.day} {value.strftime('%b')} {value.year}"


def week_label(point: TrendPoint) -> str:
    if point.week_start.month == point.week_end.month:
        return f"{point.week_start.day}–{point.week_end.day} {point.week_end.strftime('%b')}"
    return (
        f"{point.week_start.day} {point.week_start.strftime('%b')} – "
        f"{point.week_end.day} {point.week_end.strftime('%b')}"
    )


def trend_chart(
    points: list[TrendPoint],
    width: int = CHART_WIDTH,
    height: int = CHART_HEIGHT,
    left: int = CHART_LEFT,
    right: int = CHART_RIGHT,
    top: int = CHART_TOP,
    bottom: int = CHART_BOTTOM,
    ticks: tuple[int, ...] = (0, 25, 50, 75, 100),
    short_label: Callable[[TrendPoint], str] | None = None,
) -> dict[str, object] | None:
    if len(points) < 2:
        return None
    span = right - left
    step = span / (len(points) - 1)

    def y_of(value: float) -> float:
        return round(bottom - (value / 100) * (bottom - top), 1)

    plotted: list[dict[str, object]] = []
    segments: list[list[tuple[float, float]]] = [[]]
    for index, point in enumerate(points):
        x = round(left + index * step, 1)
        y = None if point.compliance is None else y_of(point.compliance)
        if y is None:
            segments.append([])
        else:
            segments[-1].append((x, y))
        plotted.append(
            {
                "x": x,
                "y": y,
                "value": percent_text(point.compliance),
                "label": week_label(point),
                "short": short_label(point)
                if short_label
                else f"{point.week_start.day} {point.week_start.strftime('%b')}",
                "anchor": "start"
                if index == 0
                else "end"
                if index == len(points) - 1
                else "middle",
            }
        )
    lines, areas = [], []
    for segment in (item for item in segments if item):
        path = " ".join(
            f"{'M' if order == 0 else 'L'}{x},{y}" for order, (x, y) in enumerate(segment)
        )
        lines.append(path)
        areas.append(f"{path} L{segment[-1][0]},{bottom} L{segment[0][0]},{bottom} Z")
    drawn = [item for item in plotted if item["y"] is not None]
    return {
        "width": width,
        "height": height,
        "left": left,
        "right": right,
        "ticks": [{"y": y_of(tick), "label": f"{tick}%"} for tick in ticks],
        "lines": lines,
        "areas": areas,
        "points": plotted,
        "last": drawn[-1] if drawn else None,
    }


def manager_bars(managers: list[ManagerStat]) -> list[dict[str, object]]:
    return [
        {
            "name": stat.manager_name,
            "compliance": percent_text(stat.compliance),
            "share": stat.compliance or 0,
            "rank": stat.rank if stat.rank is not None else "—",
            "employees": stat.employees,
            "expected": stat.expected_days,
            "present": stat.present_days,
            "absent": stat.absent_days,
        }
        for stat in managers
    ]


def build_pdf_html(content: ExportContent) -> str:
    summary = content.summary
    counts = content.counts
    largest = max([counts[tag] for tag, _ in EXCEPTION_ORDER] + [1])
    # Lowest first, the way the Compliance by manager panel reads.
    managers = sorted(
        (stat for stat in manager_rollup(content.scope_results) if stat.compliance is not None),
        key=lambda stat: (stat.compliance, stat.manager_name.casefold()),
    )
    employees = []
    for result in content.results:
        status = status_text(result, content.review_for(result))
        employees.append(
            {
                "name": result.employee_name,
                "code": result.employee_code,
                "manager": result.manager_label if result.on_roster else "—",
                "rostered": result.scheduled_days,
                "absent": result.missed_days,
                "excused": len(result.excused) or "—",
                "compliance": percent_text(result.compliance),
                "meter": result.compliance,
                "tags": [
                    {"key": tag.value, "label": short}
                    for tag, short in EXCEPTION_ORDER
                    if tag in result.exceptions
                ],
                "status": status or "—",
                "tone": {"Open": "open", "Action recorded": "done", "Reviewed": "done"}.get(
                    status, "none"
                ),
            }
        )
    return TEMPLATES.get_template("report.html").render(
        title=content.title,
        state_text="Saved report" if content.saved else "Live attendance",
        period_text=f"{short_date(content.date_from)} to {short_date(content.date_to)}",
        generated_text=content.generated_at.strftime("%d %b %Y, %H:%M"),
        manager_text=content.manager_name or "All reporting managers",
        filters=content.filters,
        kpis=[
            ("Employees rostered", f"{summary.employees:,}"),
            ("Rostered days", f"{summary.expected_days:,}"),
            ("Compliant days", f"{summary.present_days:,}"),
            ("Compliance", percent_text(summary.compliance)),
            ("Exceptions", f"{summary.exceptions:,}"),
            ("Open items", f"{summary.open_items:,}"),
        ],
        exceptions=[
            {
                "key": tag.value,
                "label": short,
                "count": counts[tag],
                "share": round(counts[tag] / largest * 100, 1),
            }
            for tag, short in EXCEPTION_ORDER
        ],
        lowest=manager_bars(managers[:10]),
        managers=manager_bars(managers),
        trend_text="Monthly" if content.months is not None else "Weekly",
        trend=trend_chart(
            [TrendPoint(m.month, m.month, m.expected_days, m.present_days) for m in content.months]
            if content.months is not None
            else weekly_trend(content.scope_results, content.date_from, content.date_to),
            ticks=(0, 50, 100),
            short_label=(lambda point: point.week_start.strftime("%b %y"))
            if content.months is not None
            else None,
            **PANEL_CHART,
        ),
        selections=content.selections,
        employees=employees,
        remarks=[
            {
                "name": result.employee_name,
                "code": result.employee_code,
                "manager": result.manager_label,
                "remark": result.remark,
                "read_as": REMARK_CATEGORY_LABELS[result.remark_category]
                if result.remark_category
                else "—",
                "keyword": result.remark_keyword or "—",
                "excused": len(result.excused),
                "status": remark_status(result),
                "open": result.review_reason is not None,
            }
            for result in content.scope_results
            if result.remark
        ],
        holidays=[(short_date(day), name) for day, name in content.holidays],
    )


PDF_FOOTER = (
    '<div style="width:100%;padding:0 12mm;font-family:Arial,sans-serif;font-size:8px;'
    'color:#667085;display:flex;justify-content:space-between">'
    "<span>TCG Digital · Attendance report</span>"
    '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>'
)


class PdfPrinter:
    """Keeps one Chromium running so each export only opens a page, not a whole browser."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.lock: asyncio.Lock | None = None
        self.playwright: Any = None
        self.browser: Any = None

    async def page(self) -> Any:
        loop = asyncio.get_running_loop()
        if self.loop is not loop:
            self.loop, self.lock, self.playwright, self.browser = loop, asyncio.Lock(), None, None
        assert self.lock is not None
        async with self.lock:
            if self.browser is None or not self.browser.is_connected():
                if self.playwright is None:
                    self.playwright = await async_playwright().start()
                self.browser = await self.playwright.chromium.launch()
        return await self.browser.new_page()

    async def close(self) -> None:
        if self.browser is not None:
            await self.browser.close()
        if self.playwright is not None:
            await self.playwright.stop()
        self.loop = self.lock = self.playwright = self.browser = None


PDF_PRINTER = PdfPrinter()


async def render_pdf(html: str, timeout_seconds: int) -> bytes:
    page = await PDF_PRINTER.page()
    try:
        await page.set_content(html, wait_until="load", timeout=timeout_seconds * 1000)
        return await page.pdf(
            prefer_css_page_size=True,
            print_background=True,
            display_header_footer=True,
            header_template="<span></span>",
            footer_template=PDF_FOOTER,
        )
    finally:
        await page.close()
