import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from playwright.async_api import async_playwright

from app.common.dates import iter_dates
from app.common.enums import UNASSIGNED_MANAGER
from app.error import BadRequestException
from app.report.enums import FINDING_LABELS, DayStatus, Finding
from app.roster import RosterSnapshot

NOT_APPLICABLE = "Not applicable"
HEADER_FONT = Font(bold=True, color="262A3D")
HEADER_FILL = PatternFill("solid", fgColor="EEECF8")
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
}
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
RANKED_HEADERS = [
    "Position",
    "Rank",
    "Employee code",
    "Employee name",
    "Manager",
    "Present days",
    "Expected days",
    "Compliance %",
]
TREND_HEADERS = ["Week start", "Week end", "Expected days", "Present days", "Compliance %"]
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
]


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

    @property
    def summary(self) -> Summary:
        return summarize(self.scope_results)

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
    filters.append(
        f"Sorted by {SORT_LABELS.get(sort_by, sort_by)}, {ORDER_LABELS.get(sort_order, sort_order)}"
    )
    return filters


def ranked_rows(items: list[RankedEmployee]) -> list[list[object]]:
    return [
        [
            position,
            item.rank,
            safe_cell(item.result.employee_code),
            safe_cell(item.result.employee_name),
            safe_cell(item.result.manager_label),
            item.result.recorded_days,
            item.result.scheduled_days,
            compliance_cell(item.result.compliance),
        ]
        for position, item in enumerate(items, start=1)
    ]


def export_sections(content: ExportContent) -> list[ExportSection]:
    summary = content.summary
    top, bottom = top_and_bottom(content.scope_results)
    holiday_text = "; ".join(f"{day.isoformat()} {name}" for day, name in content.holidays)
    overview: list[list[object]] = [
        ["Report", safe_cell(content.title)],
        ["Type", "Saved report" if content.saved else "Live attendance"],
        ["Period", f"{content.date_from.isoformat()} to {content.date_to.isoformat()}"],
        ["Manager", safe_cell(content.manager_name or "All managers")],
        ["Employee list filters", safe_cell("; ".join(content.filters))],
        ["Generated", content.generated_at.strftime("%Y-%m-%d %H:%M")],
        ["Overall compliance %", compliance_cell(summary.compliance)],
        ["Expected days", summary.expected_days],
        ["Present days", summary.present_days],
        ["Absent days", summary.absent_days],
        ["Employees", summary.employees],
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
                ]
            )

    managers = sorted(
        manager_rollup(content.scope_results),
        key=lambda item: (item.rank is None, item.rank or 0, item.manager_name.casefold()),
    )
    return [
        ExportSection("Summary", ["Item", "Value"], overview, [30, 60]),
        ExportSection("Top 5", RANKED_HEADERS, ranked_rows(top), [10, 8, 15, 28, 28, 14, 14, 14]),
        ExportSection(
            "Bottom 5", RANKED_HEADERS, ranked_rows(bottom), [10, 8, 15, 28, 28, 14, 14, 14]
        ),
        ExportSection(
            "Weekly trend",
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
            [14, 14, 15, 14, 14],
        ),
        ExportSection(
            "Employees",
            EMPLOYEE_HEADERS,
            [employee_row(result, content.review_for(result)) for result in content.results],
            [15, 28, 28, 15, 15, 13, 14, 26, 40, 10, 40],
        ),
        ExportSection("Missed dates", MISSED_HEADERS, missed_rows, [15, 28, 28, 14]),
        ExportSection(
            "Daily attendance", DAILY_HEADERS, daily_rows, [15, 28, 28, 12, 12, 15, 12, 12, 24]
        ),
        ExportSection(
            "Managers",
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
    ]


def build_csv(content: ExportContent) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for index, section in enumerate(export_sections(content)):
        if index:
            writer.writerow([])
        writer.writerow([section.title])
        writer.writerow(section.headers)
        writer.writerows(section.rows)
    return buffer.getvalue().encode("utf-8-sig")


def build_workbook(content: ExportContent) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for section in export_sections(content):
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
FINDING_TONES = {
    Finding.ALL_RECORDED: "good",
    Finding.NOT_SCHEDULED: "neutral",
    Finding.SOME_MISSED: "warning",
    Finding.ABSENT_ALL_DAYS: "warning",
}
CHART_WIDTH, CHART_HEIGHT = 1000, 190
CHART_LEFT, CHART_RIGHT, CHART_TOP, CHART_BOTTOM = 44, 960, 22, 160


def percent_text(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}%"


def short_date(value: date) -> str:
    return f"{value.day} {value.strftime('%b')} {value.year}"


def finding_text(result: EmployeeResult) -> str:
    if result.finding in (Finding.SOME_MISSED, Finding.ABSENT_ALL_DAYS):
        return f"{result.missed_days} {'day' if result.missed_days == 1 else 'days'} missed"
    return FINDING_LABELS[result.finding]


def week_label(point: TrendPoint) -> str:
    if point.week_start.month == point.week_end.month:
        return f"{point.week_start.day}–{point.week_end.day} {point.week_end.strftime('%b')}"
    return (
        f"{point.week_start.day} {point.week_start.strftime('%b')} – "
        f"{point.week_end.day} {point.week_end.strftime('%b')}"
    )


def trend_chart(points: list[TrendPoint]) -> dict[str, object] | None:
    if len(points) < 2:
        return None
    span = CHART_RIGHT - CHART_LEFT
    step = span / (len(points) - 1)

    def y_of(value: float) -> float:
        return round(CHART_BOTTOM - (value / 100) * (CHART_BOTTOM - CHART_TOP), 1)

    plotted: list[dict[str, object]] = []
    segments: list[list[tuple[float, float]]] = [[]]
    for index, point in enumerate(points):
        x = round(CHART_LEFT + index * step, 1)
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
        areas.append(f"{path} L{segment[-1][0]},{CHART_BOTTOM} L{segment[0][0]},{CHART_BOTTOM} Z")
    return {
        "width": CHART_WIDTH,
        "height": CHART_HEIGHT,
        "left": CHART_LEFT,
        "right": CHART_RIGHT,
        "ticks": [{"y": y_of(tick), "label": f"{tick}%"} for tick in (0, 25, 50, 75, 100)],
        "lines": lines,
        "areas": areas,
        "points": plotted,
    }


def ranking_items(items: list[RankedEmployee]) -> list[dict[str, object]]:
    return [
        {
            "name": item.result.employee_name,
            "code": item.result.employee_code,
            "present": item.result.recorded_days,
            "expected": item.result.scheduled_days,
            "compliance": percent_text(item.result.compliance),
        }
        for item in items
    ]


def build_pdf_html(content: ExportContent) -> str:
    summary = content.summary
    top, bottom = top_and_bottom(content.scope_results)
    expected = summary.expected_days
    managers = sorted(
        manager_rollup(content.scope_results),
        key=lambda item: (item.rank is None, item.rank or 0, item.manager_name.casefold()),
    )
    employees = []
    for result in content.results:
        review = content.review_for(result)
        employees.append(
            {
                "name": result.employee_name,
                "code": result.employee_code,
                "manager": result.manager_label,
                "expected": result.scheduled_days,
                "present": result.recorded_days,
                "compliance": percent_text(result.compliance),
                "complete": result.compliance == 100,
                "meter": result.compliance,
                "finding": finding_text(result),
                "tone": FINDING_TONES[result.finding],
                "reviewed": bool(review and review.reviewed),
                "note": review.note if review else "",
            }
        )
    return TEMPLATES.get_template("report.html").render(
        title=content.title,
        saved=content.saved,
        state_text="Saved report" if content.saved else "Live attendance",
        period_text=f"{short_date(content.date_from)} to {short_date(content.date_to)}",
        generated_text=content.generated_at.strftime("%d %b %Y, %H:%M"),
        manager_text=content.manager_name or "All reporting managers",
        employees_total=summary.employees,
        filters=content.filters,
        holidays="; ".join(f"{short_date(day)} {name}" for day, name in content.holidays),
        metrics=[
            {
                "label": "Overall compliance",
                "value": percent_text(summary.compliance),
                "hint": "Recorded vs. expected office days",
                "icon": "gauge",
                "tone": "purple",
            },
            {
                "label": "Expected days",
                "value": f"{summary.expected_days:,}",
                "hint": "Based on the team’s schedules",
                "icon": "calendar",
                "tone": "neutral",
            },
            {
                "label": "Present days",
                "value": f"{summary.present_days:,}",
                "hint": "Confirmed by access-card records",
                "icon": "user-check",
                "tone": "green",
            },
            {
                "label": "Absent days",
                "value": f"{summary.absent_days:,}",
                "hint": "Expected days without a record",
                "icon": "user-x",
                "tone": "amber",
            },
        ],
        compliance_text=percent_text(summary.compliance),
        present_days=f"{summary.present_days:,}",
        absent_days=f"{summary.absent_days:,}",
        present_share=round(summary.present_days / expected * 100, 2) if expected else 0,
        rankings=[
            {
                "title": "Top 5 compliance",
                "tone": "top",
                "icon": "trophy",
                "people": ranking_items(top),
            },
            {
                "title": "Bottom 5 compliance",
                "tone": "bottom",
                "icon": "alert",
                "people": ranking_items(bottom),
            },
        ],
        trend=trend_chart(weekly_trend(content.scope_results, content.date_from, content.date_to)),
        employees=employees,
        managers=[
            {
                "rank": stat.rank if stat.rank is not None else "—",
                "name": stat.manager_name,
                "employees": stat.employees,
                "expected": stat.expected_days,
                "present": stat.present_days,
                "absent": stat.absent_days,
                "compliance": percent_text(stat.compliance),
                "attention": stat.needs_attention,
            }
            for stat in managers
        ],
    )


PDF_FOOTER = (
    '<div style="width:100%;padding:0 12mm;font-family:Arial,sans-serif;font-size:8px;'
    'color:#667085;display:flex;justify-content:space-between">'
    "<span>TCG Digital · Attendance report</span>"
    '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>'
)


async def render_pdf(html: str, timeout_seconds: int) -> bytes:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            page = await browser.new_page()
            await page.set_content(html, wait_until="load", timeout=timeout_seconds * 1000)
            return await page.pdf(
                prefer_css_page_size=True,
                print_background=True,
                display_header_footer=True,
                header_template="<span></span>",
                footer_template=PDF_FOOTER,
            )
        finally:
            await browser.close()
