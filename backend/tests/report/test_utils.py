import io
from datetime import date, datetime
from fractions import Fraction

import pytest
from openpyxl import load_workbook

from app.report.enums import DayStatus, Finding
from app.report.utils import (
    DayEntry,
    EmployeeResult,
    ExportContent,
    ReviewState,
    TrendPoint,
    build_csv,
    build_pdf_html,
    build_workbook,
    describe_filters,
    dump_punch_times,
    filter_by_manager,
    live_days,
    load_punch_times,
    manager_rollup,
    percent,
    rank_employees,
    reconcile,
    render_pdf,
    saved_days,
    summarize,
    top_and_bottom,
    trend_chart,
    weekly_trend,
)
from app.roster import RosterRow, RosterSnapshot
from tests.factories import (
    FRIDAY,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK_END,
    WEEK_START,
    csv_sections,
)

ALL_DAYS = (True, True, True, True, True)


def employee(code: str, weekdays=ALL_DAYS, manager: str | None = "Manager One") -> RosterRow:
    return RosterRow(code, f"Employee {code}", manager, weekdays, "Kolkata", "Office")


def snapshot(effective: date, *employees: RosterRow) -> RosterSnapshot:
    return RosterSnapshot(effective_from=effective, employees=list(employees))


def result(
    code: str, expected: list[date], missed: list[date], manager: str | None = "M"
) -> EmployeeResult:
    return EmployeeResult(code, f"Employee {code}", manager, expected, missed)


class TestReconcile:
    def test_expected_present_and_missed_days(self) -> None:
        versions = [
            snapshot(
                date(2026, 9, 1),
                employee("1", (True, False, True, False, False)),
                employee("2", (False,) * 5),
            )
        ]
        punches = {("1", MONDAY), ("1", SATURDAY), ("2", MONDAY)}

        results = reconcile(WEEK_START, WEEK_END, versions, punches, set())

        first, second = results
        assert first.expected_dates == [MONDAY, WEDNESDAY]
        assert first.missed_dates == [WEDNESDAY]
        assert first.compliance == 50.0
        assert first.finding == Finding.SOME_MISSED
        assert second.scheduled_days == 0
        assert second.compliance is None
        assert second.finding == Finding.NOT_SCHEDULED

    def test_holidays_and_weekends_are_skipped(self) -> None:
        versions = [snapshot(date(2026, 9, 1), employee("1"))]

        results = reconcile(WEEK_START, WEEK_END, versions, set(), {WEDNESDAY})

        assert results[0].expected_dates == [MONDAY, TUESDAY, THURSDAY, FRIDAY]
        assert results[0].finding == Finding.ABSENT_ALL_DAYS

    def test_roster_versions_switch_mid_period(self) -> None:
        versions = [
            snapshot(date(2026, 9, 1), employee("1"), employee("2", manager="Old Manager")),
            snapshot(THURSDAY, employee("2", manager="New Manager"), employee("3")),
        ]

        results = {
            item.employee_code: item
            for item in reconcile(WEEK_START, WEEK_END, versions, set(), set())
        }

        assert results["1"].expected_dates == [MONDAY, TUESDAY, WEDNESDAY]
        assert results["2"].scheduled_days == 5
        assert results["2"].manager_name == "New Manager"
        assert results["3"].expected_dates == [THURSDAY, FRIDAY]

    def test_versions_older_than_the_baseline_are_ignored(self) -> None:
        versions = [
            snapshot(date(2026, 8, 1), employee("old")),
            snapshot(date(2026, 9, 1), employee("1")),
        ]

        codes = [
            item.employee_code for item in reconcile(WEEK_START, WEEK_END, versions, set(), set())
        ]

        assert codes == ["1"]

    def test_days_before_the_first_roster_are_not_expected(self) -> None:
        results = reconcile(WEEK_START, WEEK_END, [snapshot(TUESDAY, employee("1"))], set(), set())

        assert results[0].expected_dates == [TUESDAY, WEDNESDAY, THURSDAY, FRIDAY]
        assert reconcile(WEEK_START, WEEK_END, [], set(), set()) == []


class TestRanking:
    def test_competition_ranks_with_ties_by_code(self) -> None:
        results = [
            result("30", [MONDAY], []),
            result("20", [MONDAY], []),
            result("10", [MONDAY, TUESDAY], [TUESDAY]),
            result("40", [MONDAY], [MONDAY]),
            result("50", [], []),
        ]

        ranked = rank_employees(results)

        assert [(item.rank, item.result.employee_code) for item in ranked] == [
            (1, "20"),
            (1, "30"),
            (3, "10"),
            (4, "40"),
        ]

    def test_top_and_bottom_five(self) -> None:
        results = [
            result(str(code), [MONDAY, TUESDAY], [TUESDAY] if code % 2 else [])
            for code in range(10, 17)
        ]

        top, bottom = top_and_bottom(results)

        assert [item.result.employee_code for item in top] == ["10", "12", "14", "16", "11"]
        assert [item.result.employee_code for item in bottom] == ["11", "13", "15", "10", "12"]
        assert bottom[0].rank == 5

    def test_ranking_uses_exact_ratios_not_rounded_percent(self) -> None:
        results = [
            result("a", [MONDAY] * 3, [MONDAY]),
            result("b", [MONDAY] * 1000, [MONDAY] * 333),
        ]

        ranked = rank_employees(results)

        assert [item.result.employee_code for item in ranked] == ["b", "a"]
        assert ranked[0].result.compliance == ranked[1].result.compliance == 66.7
        assert ranked[1].rank == 2


@pytest.mark.parametrize(
    "ratio,expected",
    [
        (Fraction(1, 3), 33.3),
        (Fraction(2, 3), 66.7),
        (Fraction(1, 16), 6.3),
        (Fraction(1, 8), 12.5),
        (Fraction(0, 5), 0.0),
        (None, None),
    ],
    ids=["third", "two_thirds", "half_up", "exact", "zero", "none"],
)
def test_percent_rounds_half_up(ratio: Fraction | None, expected: float | None) -> None:
    assert percent(ratio) == expected


def test_summary_counts() -> None:
    results = [
        result("1", [MONDAY, TUESDAY], [TUESDAY]),
        result("2", [MONDAY], [MONDAY]),
        result("3", [], []),
    ]

    summary = summarize(results)

    assert (summary.expected_days, summary.present_days, summary.absent_days) == (3, 1, 2)
    assert summary.compliance == 33.3
    assert (summary.employees, summary.ranked_employees) == (3, 2)
    assert (summary.needs_attention, summary.absent_all_days, summary.not_scheduled) == (2, 1, 1)
    assert summarize([]).compliance is None


def test_weekly_trend_clips_weeks_to_the_period() -> None:
    results = [
        result("1", [date(2026, 9, 1), date(2026, 9, 7), date(2026, 9, 8)], [date(2026, 9, 8)])
    ]

    points = weekly_trend(results, date(2026, 9, 1), date(2026, 9, 8))

    assert [(point.week_start, point.week_end) for point in points] == [
        (date(2026, 9, 1), date(2026, 9, 6)),
        (date(2026, 9, 7), date(2026, 9, 8)),
    ]
    assert [(point.expected_days, point.present_days, point.compliance) for point in points] == [
        (1, 1, 100.0),
        (2, 1, 50.0),
    ]
    assert weekly_trend([], WEEK_START, WEEK_END)[0].compliance is None


def test_manager_rollup_ranks_and_unassigned() -> None:
    results = [
        result("1", [MONDAY, TUESDAY], [TUESDAY], "Manager One"),
        result("2", [MONDAY], [], "Manager One"),
        result("3", [MONDAY], [MONDAY], "Manager Two"),
        result("4", [MONDAY], [], None),
        result("5", [], [], "Manager Three"),
    ]

    stats = {stat.manager_name: stat for stat in manager_rollup(results)}

    assert stats["Unassigned"].rank == 1
    assert stats["Manager One"].rank == 2
    assert stats["Manager One"].compliance == 66.7
    assert stats["Manager One"].needs_attention == 1
    assert stats["Manager Two"].rank == 3
    assert stats["Manager Two"].absent_days == 1
    assert stats["Manager Three"].rank is None
    assert stats["Manager Three"].compliance is None


def test_filter_by_manager_is_case_insensitive() -> None:
    results = [result("1", [], [], "Manager One"), result("2", [], [], None)]

    assert [item.employee_code for item in filter_by_manager(results, " manager one ")] == ["1"]
    assert [item.employee_code for item in filter_by_manager(results, "unassigned")] == ["2"]
    assert filter_by_manager(results, None) == results
    assert filter_by_manager(results, "  ") == results


class TestDayViews:
    def test_live_days_cover_every_status(self) -> None:
        versions = [
            snapshot(TUESDAY, employee("1", (True, True, False, True, True))),
            snapshot(FRIDAY, employee("2")),
        ]
        times = {
            TUESDAY: (datetime(2026, 9, 8, 9), datetime(2026, 9, 8, 18)),
            SATURDAY: (datetime(2026, 9, 12, 10), None),
        }

        entries = live_days("1", WEEK_START, WEEK_END, versions, {THURSDAY: "Festival"}, times)

        assert [entry.status for entry in entries] == [
            DayStatus.NOT_ON_ROSTER,
            DayStatus.PRESENT,
            DayStatus.NOT_SCHEDULED,
            DayStatus.HOLIDAY,
            DayStatus.NOT_ON_ROSTER,
            DayStatus.WEEKEND,
            DayStatus.WEEKEND,
        ]
        assert entries[1].first_punch == datetime(2026, 9, 8, 9)
        assert entries[3].holiday == "Festival"
        assert entries[5].first_punch == datetime(2026, 9, 12, 10)

    def test_live_days_mark_absent_expected_days(self) -> None:
        entries = live_days("1", MONDAY, MONDAY, [snapshot(MONDAY, employee("1"))], {}, {})

        assert entries[0].status == DayStatus.ABSENT

    def test_saved_days_use_the_snapshot(self) -> None:
        saved = result("1", [MONDAY, TUESDAY], [TUESDAY])

        entries = saved_days(WEEK_START, WEEK_END, saved, {WEDNESDAY: "Festival"}, {})

        assert [entry.status for entry in entries] == [
            DayStatus.PRESENT,
            DayStatus.ABSENT,
            DayStatus.HOLIDAY,
            DayStatus.NOT_SCHEDULED,
            DayStatus.NOT_SCHEDULED,
            DayStatus.WEEKEND,
            DayStatus.WEEKEND,
        ]
        assert entries[-1].day == SUNDAY


def export_content(reviews: dict[str, ReviewState] | None = None) -> ExportContent:
    results = [
        result("1", [MONDAY, TUESDAY], [TUESDAY], "Manager One"),
        EmployeeResult("=cmd", "=HYPERLINK()", None, [], []),
    ]
    return ExportContent(
        title="Week 37",
        saved=reviews is not None,
        date_from=WEEK_START,
        date_to=WEEK_END,
        manager_name=None,
        scope_results=results,
        results=results,
        holidays=[(WEDNESDAY, "Festival")],
        reviews=reviews,
        days={
            "1": [
                DayEntry(
                    MONDAY,
                    DayStatus.PRESENT,
                    datetime(2026, 9, 7, 9, 5),
                    datetime(2026, 9, 7, 18, 10),
                    None,
                ),
                DayEntry(TUESDAY, DayStatus.ABSENT, None, None, None),
                DayEntry(WEDNESDAY, DayStatus.HOLIDAY, None, None, "Festival"),
            ]
        },
        filters=["Sorted by employee name, ascending"],
        generated_at=datetime(2026, 9, 14, 10, 30),
    )


def test_workbook_has_all_sheets_and_neutralises_formulas() -> None:
    reviews = {"1": ReviewState(True, "Checked", None, "tcg hr")}

    workbook = load_workbook(io.BytesIO(build_workbook(export_content(reviews))))

    assert workbook.sheetnames == [
        "Summary",
        "Exceptions",
        "Employees",
        "Compliance by manager",
        "Compliance trend",
        "Remarks",
        "Holidays",
        "Missed dates",
        "Daily attendance",
        "Roster gaps",
        "Data errors",
    ]
    summary = {row[0]: row[1] for row in workbook["Summary"].iter_rows(values_only=True)}
    assert summary["Compliance %"] == 50.0
    assert summary["Employees rostered"] == 2
    assert summary["Type"] == "Saved report"
    assert summary["Reviewed"] == 1
    assert summary["Holidays"] == "2026-09-09 Festival"
    assert summary["Employee list filters"] == "Sorted by employee name, ascending"
    employees = list(workbook["Employees"].iter_rows(values_only=True))
    assert employees[1][:7] == ("1", "Employee 1", "Manager One", 2, 1, 0, 50.0)
    assert employees[1][8:12] == ("Reviewed", 1, "Missed days", "2026-09-08")
    assert employees[1][13:15] == ("Yes", "Checked")
    assert employees[2][0] == "'=cmd"
    assert employees[2][6] == "Not applicable"
    exceptions = list(workbook["Exceptions"].iter_rows(values_only=True))
    assert exceptions[0] == ("Exception", "People")
    assert [row[0] for row in exceptions[1:]][:2] == [
        "Rostered but absent",
        "Repeat non-compliance",
    ]
    assert list(workbook["Holidays"].iter_rows(values_only=True))[1][1] == "Festival"
    trend = list(workbook["Compliance trend"].iter_rows(values_only=True))
    assert trend[1][2:] == (2, 1, 50.0)
    missed = list(workbook["Missed dates"].iter_rows(values_only=True))
    assert missed[1][:3] == ("1", "Employee 1", "Manager One")
    daily = list(workbook["Daily attendance"].iter_rows(values_only=True))
    assert daily[1][4:8] == ("Monday", "Present", "09:05", "18:10")
    assert daily[2][5] == "Absent"
    assert daily[3][5:9] == ("Holiday", None, None, "Festival")
    managers = list(workbook["Compliance by manager"].iter_rows(values_only=True))
    assert managers[1][:2] == (1, "Manager One")
    assert managers[2][0] == "Not applicable"


def test_csv_stacks_every_section_with_bom() -> None:
    data = build_csv(export_content())

    assert data.startswith(b"\xef\xbb\xbf")
    sections = csv_sections(data)
    assert list(sections) == [
        "Summary",
        "Exceptions",
        "Employees",
        "Compliance by manager",
        "Compliance trend",
        "Remarks",
        "Holidays",
        "Missed dates",
        "Daily attendance",
        "Roster gaps",
        "Data errors",
    ]
    employees = sections["Employees"]
    assert employees[0][0] == "Employee code"
    assert employees[1][:3] == ["1", "Employee 1", "Manager One"]
    assert employees[1][13:15] == ["", ""]
    assert sections["Daily attendance"][1][6:8] == ["09:05", "18:10"]


def test_pdf_html_mirrors_the_dashboard_and_escapes_names() -> None:
    content = export_content({"1": ReviewState(True, "Checked", None, "tcg hr")})
    content.results[1].employee_name = "<script>alert(1)</script>"

    html = build_pdf_html(content)

    assert "Week 37" in html
    assert "Saved report" in html
    for label in ("Employees rostered", "Rostered days", "Compliant days", "Open items"):
        assert label in html
    assert "Compliance by manager" in html and "Compliance trend" in html
    assert "50.0%" in html
    assert "Sorted by employee name, ascending" in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert '<td class="done">Reviewed</td>' in html


def test_trend_chart_skips_weeks_without_expected_days() -> None:
    points = [
        TrendPoint(date(2026, 9, 1), date(2026, 9, 6), 10, 5),
        TrendPoint(date(2026, 9, 7), date(2026, 9, 13), 0, 0),
        TrendPoint(date(2026, 9, 14), date(2026, 9, 20), 10, 10),
    ]

    chart = trend_chart(points)

    assert chart is not None
    assert len(chart["lines"]) == 2
    assert [point["value"] for point in chart["points"]] == ["50.0%", "—", "100.0%"]
    assert trend_chart(points[:1]) is None


def test_describe_filters_lists_every_active_filter() -> None:
    assert describe_filters("Sen", Finding.SOME_MISSED, True, False, "compliance", "z_to_a") == [
        "Search: Sen",
        "Finding: Missed days",
        "Needs attention only",
        "Not reviewed only",
        "Sorted by compliance, descending",
    ]


def test_punch_times_round_trip_through_json() -> None:
    times = {
        MONDAY: (datetime(2026, 9, 7, 9, 5), datetime(2026, 9, 7, 18, 10)),
        TUESDAY: (None, datetime(2026, 9, 8, 17, 0)),
    }

    assert load_punch_times(dump_punch_times(times)) == times
    assert load_punch_times(None) is None


async def test_render_pdf_prints_a_real_document() -> None:
    html = build_pdf_html(export_content())
    try:
        data = await render_pdf(html, 30)
    except Exception as error:
        pytest.skip(f"Chromium is not available here: {error}")

    assert data.startswith(b"%PDF")
    assert len(data) > 1000
