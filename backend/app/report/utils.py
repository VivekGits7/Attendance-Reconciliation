import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from openpyxl import Workbook
from openpyxl.styles import Font

from app.common.dates import iter_dates
from app.common.enums import UNASSIGNED_MANAGER
from app.error import BadRequestException
from app.report.enums import FINDING_LABELS, DayStatus, Finding
from app.roster import RosterSnapshot

NOT_APPLICABLE = "Not applicable"
FORMULA_PREFIXES = ("=", "+", "-", "@")
EMPLOYEE_HEADERS = [
    "Employee code",
    "Employee name",
    "Manager",
    "Scheduled days",
    "Recorded days",
    "Missed days",
    "Compliance %",
    "Finding",
    "Missed dates",
    "Reviewed",
    "Review note",
]
MANAGER_HEADERS = [
    "Rank",
    "Manager",
    "Employees",
    "Expected days",
    "Present days",
    "Absent days",
    "Compliance %",
    "Needs attention",
]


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

    @property
    def absent_days(self) -> int:
        return self.expected_days - self.present_days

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
) -> list[EmployeeResult]:
    ordered = sorted(versions, key=lambda version: version.effective_from)
    if not ordered or ordered[0].effective_from > date_from:
        raise BadRequestException(
            "No roster covers the start date. Choose a later date or save an earlier roster"
        )
    latest_rows = {}
    expected: dict[str, list[date]] = {}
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
            latest_rows[row.employee_code] = row
            dates = expected.setdefault(row.employee_code, [])
            for weekday, scheduled in enumerate(row.weekdays):
                if scheduled:
                    dates.extend(office_days[weekday])
    results: list[EmployeeResult] = []
    for code, row in latest_rows.items():
        dates = sorted(expected.get(code, []))
        results.append(
            EmployeeResult(
                employee_code=code,
                employee_name=row.employee_name,
                manager_name=row.manager_name,
                expected_dates=dates,
                missed_dates=[day for day in dates if (code, day) not in punch_days],
            )
        )
    return results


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


def manager_rollup(results: list[EmployeeResult]) -> list[ManagerStat]:
    groups: dict[str, ManagerStat] = {}
    for result in results:
        stat = groups.setdefault(result.manager_label, ManagerStat(result.manager_label))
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


def live_days(
    employee_code: str,
    date_from: date,
    date_to: date,
    versions: list[RosterSnapshot],
    holidays: dict[date, str],
    times: dict[date, tuple[datetime | None, datetime | None]],
) -> list[DayEntry]:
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
        elif row.weekdays[weekday]:
            status = DayStatus.PRESENT if day in times else DayStatus.ABSENT
        else:
            status = DayStatus.NOT_SCHEDULED
        entries.append(DayEntry(day, status, first, last, holidays.get(day)))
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
    entries: list[DayEntry] = []
    for day in iter_dates(date_from, date_to):
        first, last = times.get(day, (None, None))
        if day.weekday() >= 5:
            status = DayStatus.WEEKEND
        elif day in holidays:
            status = DayStatus.HOLIDAY
        elif day in expected:
            status = DayStatus.ABSENT if day in missed else DayStatus.PRESENT
        else:
            status = DayStatus.NOT_SCHEDULED
        entries.append(DayEntry(day, status, first, last, holidays.get(day)))
    return entries


def safe_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def compliance_cell(value: float | None) -> object:
    return NOT_APPLICABLE if value is None else value


def employee_row(result: EmployeeResult, review: ReviewState | None) -> list[object]:
    return [
        safe_cell(result.employee_code),
        safe_cell(result.employee_name),
        safe_cell(result.manager_label),
        result.scheduled_days,
        result.recorded_days,
        result.missed_days,
        compliance_cell(result.compliance),
        FINDING_LABELS[result.finding],
        ", ".join(day.isoformat() for day in result.missed_dates),
        "" if review is None else ("Yes" if review.reviewed else "No"),
        "" if review is None else safe_cell(review.note),
    ]


@dataclass
class ExportContent:
    title: str
    date_from: date
    date_to: date
    manager_name: str | None
    results: list[EmployeeResult]
    holidays: list[tuple[date, str]]
    reviews: dict[str, ReviewState] | None


def build_csv(content: ExportContent) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EMPLOYEE_HEADERS)
    for result in content.results:
        review = content.reviews.get(result.employee_code) if content.reviews is not None else None
        writer.writerow(employee_row(result, review))
    return buffer.getvalue().encode("utf-8-sig")


def build_workbook(content: ExportContent) -> bytes:
    summary = summarize(content.results)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Summary"
    holiday_text = "; ".join(f"{day.isoformat()} {name}" for day, name in content.holidays)
    rows: list[tuple[str, object]] = [
        ("Report", safe_cell(content.title)),
        ("Period", f"{content.date_from.isoformat()} to {content.date_to.isoformat()}"),
        ("Manager", safe_cell(content.manager_name or "All managers")),
        ("Overall compliance %", compliance_cell(summary.compliance)),
        ("Expected days", summary.expected_days),
        ("Present days", summary.present_days),
        ("Absent days", summary.absent_days),
        ("Employees", summary.employees),
        ("Needs attention", summary.needs_attention),
        ("Absent on all expected days", summary.absent_all_days),
        ("Not scheduled", summary.not_scheduled),
        ("Holidays", safe_cell(holiday_text or "None")),
    ]
    for label, value in rows:
        sheet.append([label, value])
    for cell in sheet["A"]:
        cell.font = Font(bold=True)

    employees = workbook.create_sheet("Employees")
    employees.append(EMPLOYEE_HEADERS)
    missed = workbook.create_sheet("Missed dates")
    missed.append(["Employee code", "Employee name", "Manager", "Missed date"])
    for result in content.results:
        review = content.reviews.get(result.employee_code) if content.reviews is not None else None
        employees.append(employee_row(result, review))
        for day in result.missed_dates:
            missed.append(
                [
                    safe_cell(result.employee_code),
                    safe_cell(result.employee_name),
                    safe_cell(result.manager_label),
                    day,
                ]
            )

    managers = workbook.create_sheet("Managers")
    managers.append(MANAGER_HEADERS)
    for stat in sorted(
        manager_rollup(content.results),
        key=lambda item: (item.rank is None, item.rank or 0, item.manager_name.casefold()),
    ):
        managers.append(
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
        )
    for worksheet in (employees, missed, managers):
        for cell in worksheet[1]:
            cell.font = Font(bold=True)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
