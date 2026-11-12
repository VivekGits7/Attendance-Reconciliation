import io
from datetime import date, datetime, timedelta

import pytest
from openpyxl import load_workbook

from app.common.spreadsheet import XLSX_CONTENT_TYPE, IssueCollector, read_sheets
from app.error import BadRequestException
from app.remark import KeywordRule, OverrideRule, RemarkCategory, RemarkResult, RemarkReviewReason
from app.report.enums import ActionStatus, DayStatus, ExceptionType
from app.report.utils import (
    DayEntry,
    DayExcuse,
    EmployeeFilters,
    EmployeeResult,
    ExportContent,
    build_workbook,
    covered_days,
    describe_filters,
    dump_excused,
    dump_swipe_only,
    filter_choices,
    filter_results,
    filter_scope,
    leader_sections,
    live_days,
    load_excused,
    load_swipe_only,
    manager_pack_sections,
    manager_rollup,
    monthly_trend,
    parse_actions,
    read_remarks,
    reconcile,
    saved_days,
    summarize,
    swipe_only_results,
    tag_exceptions,
    workbook_bytes,
)
from app.report.utils import MonthPoint as Month
from app.roster import RosterRow, RosterSnapshot, UploadIssue
from tests.factories import FRIDAY, MONDAY, SATURDAY, THURSDAY, TUESDAY, WEDNESDAY

ALL_DAYS = (True, True, True, True, True)
SEP = date(2026, 9, 1)
RULES = [
    KeywordRule("leave", RemarkCategory.LEAVE),
    KeywordRule("remote", RemarkCategory.REMOTE),
    KeywordRule("in office", RemarkCategory.FLAG_ONLY),
]


def employee(code: str, weekdays=ALL_DAYS, remarks: str | None = None) -> RosterRow:
    return RosterRow(
        code, f"Employee {code}", "Manager", weekdays, "Kolkata", "Office", remarks=remarks
    )


def weekdays_from(start: date, count: int) -> list[date]:
    days: list[date] = []
    current = start
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def result(code: str = "1", expected=(), missed=(), **changes: object) -> EmployeeResult:
    return EmployeeResult(
        code, f"Employee {code}", "Manager", list(expected), list(missed), **changes
    )


def excused(*days: date) -> RemarkResult:
    return RemarkResult(RemarkCategory.LEAVE, "leave", frozenset(days))


class TestExcusedDays:
    def test_excused_days_leave_the_denominator(self) -> None:
        days = weekdays_from(date(2026, 9, 7), 20)
        punches = {("1", day) for day in days[:14]}
        remarks = {(SEP, "1"): excused(*days[14:17])}

        first = reconcile(
            days[0],
            days[-1],
            [RosterSnapshot(SEP, [employee("1", remarks="Leave")])],
            punches,
            set(),
            remarks,
        )[0]

        assert first.scheduled_days == 17
        assert first.recorded_days == 14
        assert first.missed_days == 3
        assert first.compliance == 82.4
        assert sorted(first.excused) == days[14:17]
        assert first.excused[days[14]].keyword == "leave"
        assert first.excused[days[14]].remark == "Leave"

    def test_no_remarks_keeps_todays_numbers(self) -> None:
        days = weekdays_from(date(2026, 9, 7), 20)
        punches = {("1", day) for day in days[:14]}

        first = reconcile(
            days[0], days[-1], [RosterSnapshot(SEP, [employee("1")])], punches, set()
        )[0]

        assert first.compliance == 70.0
        assert first.excused == {}

    def test_a_swipe_on_an_excused_day_stays_excused(self) -> None:
        remarks = {(SEP, "1"): excused(MONDAY)}

        first = reconcile(
            MONDAY, MONDAY, [RosterSnapshot(SEP, [employee("1")])], {("1", MONDAY)}, set(), remarks
        )[0]

        assert first.scheduled_days == 0
        assert MONDAY in first.excused

    def test_excusing_every_day_gives_no_compliance(self) -> None:
        remarks = {(SEP, "1"): excused(MONDAY)}

        first = reconcile(
            MONDAY, MONDAY, [RosterSnapshot(SEP, [employee("1")])], set(), set(), remarks
        )[0]

        assert first.compliance is None
        assert first.missed_dates == []

    def test_only_rostered_days_are_excused(self) -> None:
        tuesday_only = (False, True, False, False, False)
        remarks = {(SEP, "1"): excused(MONDAY, TUESDAY)}

        first = reconcile(
            MONDAY,
            TUESDAY,
            [RosterSnapshot(SEP, [employee("1", tuesday_only)])],
            set(),
            set(),
            remarks,
        )[0]

        assert sorted(first.excused) == [TUESDAY]

    def test_holidays_win_over_an_excuse(self) -> None:
        remarks = {(SEP, "1"): excused(MONDAY)}

        first = reconcile(
            MONDAY, MONDAY, [RosterSnapshot(SEP, [employee("1")])], set(), {MONDAY}, remarks
        )[0]

        assert first.excused == {}


class TestReadRemarks:
    def test_undated_remark_stops_at_the_end_of_the_roster_month(self) -> None:
        versions = [RosterSnapshot(SEP, [employee("1", remarks="Remote: Pune")])]
        remarks = read_remarks(versions, RULES, {})
        september_day, october_day = date(2026, 9, 30), date(2026, 10, 1)

        first = reconcile(september_day, october_day, versions, set(), set(), remarks)[0]

        assert sorted(first.excused) == [september_day]
        assert first.expected_dates == [october_day]

    def test_named_dates_still_apply_while_the_roster_is_active(self) -> None:
        versions = [RosterSnapshot(SEP, [employee("1", remarks="Leave: 5 Oct")])]
        remarks = read_remarks(versions, RULES, {})
        day = date(2026, 10, 5)

        first = reconcile(day, day, versions, set(), set(), remarks)[0]

        assert sorted(first.excused) == [day]

    def test_override_is_found_by_roster_month_and_code(self) -> None:
        versions = [RosterSnapshot(date(2026, 9, 15), [employee("1", remarks="Leave")])]
        overrides = {(SEP, "1"): OverrideRule("Leave", RemarkCategory.LEAVE, (date(2026, 9, 21),))}

        remarks = read_remarks(versions, RULES, overrides)

        assert remarks[(date(2026, 9, 15), "1")].excused_dates == {date(2026, 9, 21)}
        assert remarks[(date(2026, 9, 15), "1")].overridden is True

    def test_blank_remarks_are_skipped(self) -> None:
        assert read_remarks([RosterSnapshot(SEP, [employee("1")])], RULES, {}) == {}

    def test_review_reason_and_attributes_reach_the_result(self) -> None:
        row = RosterRow(
            "1", "A", "M", ALL_DAYS, "K", "Office", "Lead", "Eng", "Delivery", "BU1", "L3", "Leave"
        )
        versions = [RosterSnapshot(SEP, [row])]

        first = reconcile(
            MONDAY, MONDAY, versions, set(), set(), read_remarks(versions, RULES, {})
        )[0]

        assert first.review_reason == RemarkReviewReason.UNDATED_LEAVE
        assert first.remark_category == RemarkCategory.LEAVE
        assert first.remark == "Leave"
        assert (first.leader, first.department, first.category) == ("Lead", "Eng", "Delivery")
        assert (first.business_unit, first.level, first.office_location) == ("BU1", "L3", "Office")


class TestUnrostered:
    def test_swipe_on_a_day_not_rostered_is_reported(self) -> None:
        tuesday_only = (False, True, False, False, False)
        punches = {("1", MONDAY), ("1", TUESDAY), ("1", SATURDAY)}

        first = reconcile(
            MONDAY, SATURDAY, [RosterSnapshot(SEP, [employee("1", tuesday_only)])], punches, set()
        )[0]

        assert first.unrostered_dates == [MONDAY]
        assert first.compliance == 100.0

    def test_swipe_on_a_holiday_is_not_unrostered(self) -> None:
        tuesday_only = (False, True, False, False, False)

        first = reconcile(
            MONDAY,
            MONDAY,
            [RosterSnapshot(SEP, [employee("1", tuesday_only)])],
            {("1", MONDAY)},
            {MONDAY},
        )[0]

        assert first.unrostered_dates == []


class TestTags:
    def tags(self, item: EmployeeResult, punched: set[str] | None = None) -> list[ExceptionType]:
        tag_exceptions([item], {"1"} if punched is None else punched, 80)
        return item.exceptions

    def test_clean_employee_has_no_tags(self) -> None:
        assert self.tags(result(expected=[MONDAY])) == []

    def test_absent_and_low_compliance(self) -> None:
        item = result(expected=[MONDAY, TUESDAY], missed=[TUESDAY])

        assert self.tags(item) == [ExceptionType.ROSTERED_ABSENT, ExceptionType.LOW_COMPLIANCE]

    def test_threshold_is_exclusive(self) -> None:
        item = result(expected=weekdays_from(MONDAY, 5), missed=[MONDAY])

        assert self.tags(item) == [ExceptionType.ROSTERED_ABSENT]

    def test_unrostered_is_tagged_and_is_not_open(self) -> None:
        item = result(unrostered_dates=[MONDAY])

        assert self.tags(item) == [ExceptionType.UNROSTERED_PRESENCE]
        assert item.needs_action is False

    def test_three_different_weeks_is_repeat(self) -> None:
        days = [MONDAY, MONDAY + timedelta(days=7), MONDAY + timedelta(days=14)]

        assert ExceptionType.REPEAT in self.tags(result(expected=days, missed=days))

    def test_two_weeks_is_not_repeat(self) -> None:
        days = [MONDAY, TUESDAY, MONDAY + timedelta(days=7)]

        assert ExceptionType.REPEAT not in self.tags(result(expected=days, missed=days))

    def test_absent_two_months_running_is_repeat(self) -> None:
        item = result(expected=[MONDAY], missed=[MONDAY], repeat_previous_month=True)

        assert ExceptionType.REPEAT in self.tags(item)

    def test_clean_this_month_is_not_repeat(self) -> None:
        item = result(expected=[MONDAY], repeat_previous_month=True)

        assert self.tags(item) == []

    def test_rostered_with_no_swipes_is_a_gap(self) -> None:
        item = result(expected=[MONDAY], missed=[MONDAY])

        assert ExceptionType.ROSTER_GAP in self.tags(item, set())

    def test_nobody_expected_means_no_gap(self) -> None:
        blank = result()
        fully_excused = result(
            excused={MONDAY: DayExcuse(RemarkCategory.REMOTE, "remote", "Remote")}
        )

        assert self.tags(blank, set()) == []
        assert self.tags(fully_excused, set()) == []

    def test_remark_review_is_tagged_but_is_not_open(self) -> None:
        item = result(review_reason=RemarkReviewReason.UNRECOGNIZED)

        assert self.tags(item) == [ExceptionType.REMARK_REVIEW]
        assert item.needs_action is False

    def test_summary_counts_tags_and_open_items(self) -> None:
        first = result("1", [MONDAY], [MONDAY])
        second = result("2", [MONDAY], [MONDAY], action_taken="Spoke to them")
        third = result("3", [MONDAY])
        tag_exceptions([first, second, third], {"1", "2", "3"}, 80)

        summary = summarize([first, second, third])

        assert summary.exceptions == 4
        assert summary.open_items == 1

    def test_summary_totals_excused_and_extra_days(self) -> None:
        excuse = DayExcuse(RemarkCategory.LEAVE, "leave", "Leave")
        first = result("1", [MONDAY], excused={TUESDAY: excuse}, unrostered_dates=[WEDNESDAY])
        second = result("2", excused={MONDAY: excuse, TUESDAY: excuse})

        summary = summarize([first, second])

        assert (summary.excused_days, summary.extra_days) == (3, 1)


class TestFilters:
    people = [
        result("1", department="Eng", category="Delivery", level="L1", office_location="Salt Lake"),
        result("2", department="eng", leader="Lead"),
        result("3", exceptions=[ExceptionType.ROSTERED_ABSENT]),
        result("4", exceptions=[ExceptionType.ROSTERED_ABSENT], action_taken="Done"),
    ]

    def codes(self, **filters: object) -> list[str]:
        return [
            item.employee_code for item in filter_results(self.people, EmployeeFilters(**filters))
        ]

    def test_no_filters_keeps_everyone(self) -> None:
        assert self.codes() == ["1", "2", "3", "4"]

    def test_attribute_filters_ignore_case_and_spaces(self) -> None:
        assert self.codes(department=" ENG ") == ["1", "2"]
        assert self.codes(leader="lead") == ["2"]
        assert self.codes(office_location="salt lake") == ["1"]
        assert self.codes(category="Delivery", level="L1") == ["1"]

    def test_unassigned_finds_blank_values(self) -> None:
        assert self.codes(department="Unassigned") == ["3", "4"]

    def test_exception_and_action_filters(self) -> None:
        assert self.codes(exception_type=ExceptionType.ROSTERED_ABSENT) == ["3", "4"]
        assert self.codes(has_exceptions=True) == ["3", "4"]
        assert self.codes(has_exceptions=False) == ["1", "2"]
        assert self.codes(action_status=ActionStatus.OPEN) == ["3"]
        assert self.codes(action_status=ActionStatus.DONE) == ["4"]

    def test_scope_ignores_exception_filters(self) -> None:
        filters = EmployeeFilters(department="Eng", exception_type=ExceptionType.REPEAT)

        assert [item.employee_code for item in filter_scope(self.people, filters)] == ["1", "2"]

    def test_choices_list_each_value_once_with_unassigned(self) -> None:
        choices = filter_choices(self.people)

        assert set(choices["department"]) == {"Eng", "eng", "Unassigned"}
        assert choices["level"] == ["L1", "Unassigned"]
        assert choices["manager_name"] == ["Manager"]

    def test_describe_filters_lists_the_cuts(self) -> None:
        cuts = EmployeeFilters(
            business_unit="Digital",
            exception_type=ExceptionType.REPEAT,
            has_exceptions=True,
            action_status=ActionStatus.OPEN,
        )

        assert describe_filters(None, None, False, None, "compliance", "z_to_a", cuts) == [
            "Business unit: Digital",
            "Exception: Repeat non-compliance",
            "With exceptions",
            "Action: open",
            "Sorted by compliance, descending",
        ]


class TestTrendAndRollup:
    def test_monthly_trend_shows_each_month_and_the_change(self) -> None:
        sep, oct_, oct_late, dec = (
            date(2026, 9, 7),
            date(2026, 10, 5),
            date(2026, 10, 6),
            date(2026, 12, 7),
        )
        people = [result(expected=[sep, oct_, oct_late, dec], missed=[oct_])]

        covered = {sep, oct_, oct_late, dec}

        points = monthly_trend(people, date(2026, 9, 1), date(2026, 12, 31), covered)

        assert [point.month for point in points] == [
            date(2026, 9, 1),
            date(2026, 10, 1),
            date(2026, 11, 1),
            date(2026, 12, 1),
        ]
        assert [point.compliance for point in points] == [100.0, 50.0, None, 100.0]
        assert [point.change for point in points] == [None, -50.0, None, None]

    def test_days_with_no_swipe_data_are_not_counted_as_absent(self) -> None:
        august, september = date(2026, 8, 3), date(2026, 9, 7)
        people = [result(expected=[august, september, date(2026, 9, 28)], missed=[august])]
        loaded = {september: (None, None)}

        points = monthly_trend(
            people, date(2026, 8, 1), date(2026, 9, 30), covered_days({"1": loaded})
        )

        assert [(point.expected_days, point.compliance) for point in points] == [
            (0, None),
            (1, 100.0),
        ]
        assert points[1].change is None

    def test_rollup_can_group_by_category(self) -> None:
        people = [
            result("1", [MONDAY], [], category="Delivery"),
            result("2", [MONDAY], [MONDAY], category="Delivery"),
            result("3", [MONDAY], []),
        ]

        stats = {
            stat.manager_name: stat
            for stat in manager_rollup(people, lambda item: item.category_label)
        }

        assert stats["Delivery"].compliance == 50.0
        assert stats["Unassigned"].compliance == 100.0


class TestSwipeOnly:
    def test_codes_with_no_roster_row_are_listed_by_card_name(self) -> None:
        times = {
            "70002": {MONDAY: (None, None), TUESDAY: (None, None)},
            "1": {MONDAY: (None, None)},
            "9": {},
        }

        people = swipe_only_results(times, [result("1")], {"70002": "Security Staff"})

        assert [item.employee_code for item in people] == ["70002"]
        assert people[0].employee_name == "Security Staff"
        assert people[0].on_roster is False
        assert people[0].exceptions == [ExceptionType.ROSTER_GAP]
        assert people[0].swipe_dates == [MONDAY, TUESDAY]

    def test_name_falls_back_when_the_card_has_none(self) -> None:
        people = swipe_only_results({"7": {MONDAY: (None, None)}}, [], {})

        assert people[0].employee_name == "Not on roster"

    def test_round_trip_through_json(self) -> None:
        people = swipe_only_results({"7": {MONDAY: (None, None)}}, [], {"7": "Card"})

        loaded = load_swipe_only(dump_swipe_only(people))

        assert loaded[0].employee_name == "Card"
        assert loaded[0].swipe_dates == [MONDAY]
        assert loaded[0].on_roster is False
        assert load_swipe_only("[]") == []
        assert load_swipe_only([]) == []


def test_excused_days_round_trip_through_json() -> None:
    days = {MONDAY: DayExcuse(RemarkCategory.LEAVE, None, "Leave", True)}

    assert load_excused(dump_excused(days)) == days
    assert load_excused("{}") == {}
    assert load_excused(None) == {}


class TestDayViews:
    excuse = DayExcuse(RemarkCategory.LEAVE, "leave", "Leave: 7 Sep")

    def test_live_days_show_excused_and_unrostered(self) -> None:
        row = employee("1", (True, False, False, False, False))
        times = {MONDAY: (None, None), TUESDAY: (datetime(2026, 9, 8, 9), None)}

        entries = live_days(
            "1", MONDAY, WEDNESDAY, [RosterSnapshot(SEP, [row])], {}, times, {MONDAY: self.excuse}
        )

        assert [entry.status for entry in entries] == [
            DayStatus.EXCUSED,
            DayStatus.UNROSTERED_PRESENT,
            DayStatus.NOT_SCHEDULED,
        ]
        assert entries[0].excuse == self.excuse
        assert entries[1].excuse is None

    def test_a_holiday_is_shown_before_an_excuse(self) -> None:
        entries = live_days(
            "1",
            MONDAY,
            MONDAY,
            [RosterSnapshot(SEP, [employee("1")])],
            {MONDAY: "Festival"},
            {},
            {MONDAY: self.excuse},
        )

        assert entries[0].status == DayStatus.HOLIDAY

    def test_saved_days_show_excused_and_unrostered(self) -> None:
        saved = result(
            expected=[WEDNESDAY],
            missed=[WEDNESDAY],
            excused={MONDAY: self.excuse},
            unrostered_dates=[TUESDAY],
        )

        entries = saved_days(MONDAY, THURSDAY, saved, {}, {})

        assert [entry.status for entry in entries] == [
            DayStatus.EXCUSED,
            DayStatus.UNROSTERED_PRESENT,
            DayStatus.ABSENT,
            DayStatus.NOT_SCHEDULED,
        ]
        assert entries[0].excuse == self.excuse

    def test_saved_days_for_someone_not_on_the_roster(self) -> None:
        entries = saved_days(MONDAY, MONDAY, result(on_roster=False), {}, {})

        assert entries[0].status == DayStatus.NOT_ON_ROSTER


class TestManagerPack:
    def pack(self) -> bytes:
        team = [
            result("1", [MONDAY, TUESDAY], [TUESDAY], exceptions=[ExceptionType.ROSTERED_ABSENT]),
            result("2", [MONDAY], [MONDAY], action_taken="Warned", action_remarks="Second time"),
        ]
        excuse = DayExcuse(RemarkCategory.LEAVE, "leave", "Leave: 9 Sep")
        days = {
            "1": [
                DayEntry(
                    MONDAY,
                    DayStatus.PRESENT,
                    datetime(2026, 9, 7, 9),
                    datetime(2026, 9, 7, 18),
                    None,
                ),
                DayEntry(TUESDAY, DayStatus.ABSENT, None, None, None),
                DayEntry(WEDNESDAY, DayStatus.EXCUSED, None, None, None, excuse),
                DayEntry(THURSDAY, DayStatus.NOT_SCHEDULED, None, None, None),
                DayEntry(FRIDAY, DayStatus.HOLIDAY, None, None, "Festival"),
            ]
        }
        return workbook_bytes(manager_pack_sections(team, days))

    def test_has_the_summary_and_the_day_detail(self) -> None:
        workbook = load_workbook(io.BytesIO(self.pack()))

        assert workbook.sheetnames == ["Summary", "Day detail"]
        rows = list(workbook["Summary"].iter_rows(values_only=True))
        assert rows[0] == (
            "Employee code",
            "Employee name",
            "Rostered days",
            "Absent days",
            "Absent dates",
            "Compliance %",
            "Exceptions",
            "Action",
            "Remarks",
        )
        assert rows[1][:7] == ("1", "Employee 1", 2, 1, "2026-09-08", 50.0, "Rostered but absent")
        assert rows[2][7:] == ("Warned", "Second time")

    def test_day_detail_keeps_only_days_that_matter(self) -> None:
        workbook = load_workbook(io.BytesIO(self.pack()))

        rows = list(workbook["Day detail"].iter_rows(values_only=True))

        assert [row[4] for row in rows[1:]] == ["Present", "Absent", "Excused"]
        assert rows[1][5:7] == ("09:00", "18:00")
        assert rows[3][7:] == ("leave, Keyword leave", "Leave: 9 Sep")

    def test_a_filled_pack_reads_back_from_the_first_sheet(self) -> None:
        workbook = load_workbook(io.BytesIO(self.pack()))
        workbook["Summary"]["H2"] = "  Spoke to   the employee "
        buffer = io.BytesIO()
        workbook.save(buffer)
        issues = IssueCollector(10)

        parsed = parse_actions(
            read_sheets(buffer.getvalue(), XLSX_CONTENT_TYPE), 100, "pack.xlsx", issues
        )

        assert parsed.actions["1"] == ("Spoke to the employee", None)
        assert parsed.actions["2"] == ("Warned", "Second time")
        assert issues.count == 0


class TestParseActions:
    HEAD = ("Employee code", "Action", "Remarks")

    def parse(self, *rows: tuple[object, ...]):
        issues = IssueCollector(10)
        return parse_actions([(None, [self.HEAD, *rows])], 100, "pack.xlsx", issues), issues

    def test_blank_rows_are_counted_not_saved(self) -> None:
        parsed, issues = self.parse(("1", None, ""), ("2", "Done", None), ("3", None, "Noted"))

        assert parsed.blank_rows == 1
        assert parsed.actions == {"2": ("Done", None), "3": (None, "Noted")}
        assert issues.count == 0

    def test_codes_are_normalised(self) -> None:
        parsed, _ = self.parse((" ab1 ", "Done", None), (30407, "Done", None))

        assert set(parsed.actions) == {"AB1", "30407"}

    def test_action_with_no_code_is_reported(self) -> None:
        parsed, issues = self.parse((None, "Done", None))

        assert parsed.actions == {}
        assert issues.items[0].row == 2
        assert issues.items[0].message.startswith("pack.xlsx:")

    def test_long_text_is_reported(self) -> None:
        parsed, issues = self.parse(("1", "x" * 2001, None))

        assert parsed.actions == {}
        assert issues.count == 1

    def test_a_file_without_the_columns_is_rejected(self) -> None:
        with pytest.raises(BadRequestException):
            parse_actions(
                [(None, [("Employee code", "Name"), ("1", "A")])], 100, "x.xlsx", IssueCollector(5)
            )

    def test_the_full_export_reads_back_from_its_employees_sheet(self) -> None:
        summary = [("Item", "Value"), ("Report", "September")]
        employees = [
            ("Employee code", "Remark", "Action", "Action remarks"),
            ("1", "In office 8 days a month", "Warned", "Warning letter issued"),
        ]
        issues = IssueCollector(10)

        parsed = parse_actions(
            [("Summary", summary), ("Employees", employees)], 100, "attendance.xlsx", issues
        )

        assert parsed.actions == {"1": ("Warned", "Warning letter issued")}
        assert issues.count == 0

    def test_too_many_rows_is_rejected(self) -> None:
        with pytest.raises(BadRequestException):
            parse_actions(
                [(None, [self.HEAD, ("1", "A", None), ("2", "A", None)])],
                1,
                "x.xlsx",
                IssueCollector(5),
            )


def content(results: list[EmployeeResult], **changes: object) -> ExportContent:
    values = {
        "title": "September",
        "saved": False,
        "date_from": date(2026, 9, 1),
        "date_to": date(2026, 9, 30),
        "manager_name": None,
        "scope_results": results,
        "results": results,
        "holidays": [],
        "reviews": None,
        "days": {},
        "filters": [],
        "generated_at": datetime(2026, 10, 1, 9, 0),
        **changes,
    }
    return ExportContent(**values)  # type: ignore[arg-type]


class TestExports:
    def test_new_sheets_list_reviews_gaps_and_data_errors(self) -> None:
        on_roster = result(
            "1", [MONDAY], [MONDAY], remark="=cmd", review_reason=RemarkReviewReason.UNRECOGNIZED
        )
        on_roster.exceptions = [ExceptionType.ROSTER_GAP]
        swipe = swipe_only_results({"70002": {MONDAY: (None, None)}}, [], {"70002": "Security"})
        issue = UploadIssue(SEP, "roster.xlsx", _issue())

        workbook = load_workbook(
            io.BytesIO(
                build_workbook(content([on_roster, *swipe], swipe_only=swipe, data_errors=[issue]))
            )
        )

        reviews = list(workbook["Remarks"].iter_rows(values_only=True))
        assert reviews[1][3:] == ("'=cmd", None, None, 0, "No keyword matched")
        gaps = list(workbook["Roster gaps"].iter_rows(values_only=True))
        assert [(row[0], row[3], row[4]) for row in gaps[1:]] == [
            ("1", "On the roster, no swipes", 0),
            ("70002", "Swipes, not on the roster", 1),
        ]
        errors = list(workbook["Data errors"].iter_rows(values_only=True))
        assert errors[1][0] == "roster.xlsx"
        assert errors[1][2:] == ("Roster", 4, "Monday", "Bad value")

    def test_employee_sheet_has_the_new_columns(self) -> None:
        person = result(
            "1",
            [MONDAY],
            [MONDAY],
            leader="Lead",
            remark="Leave",
            remark_category=RemarkCategory.LEAVE,
            unrostered_dates=[TUESDAY],
            action_taken="Warned",
            excused={WEDNESDAY: DayExcuse(RemarkCategory.LEAVE, "leave", "Leave")},
            exceptions=[ExceptionType.ROSTERED_ABSENT, ExceptionType.REPEAT],
        )

        workbook = load_workbook(io.BytesIO(build_workbook(content([person]))))

        rows = list(workbook["Employees"].iter_rows(values_only=True))
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["Exceptions"] == "Rostered but absent, Repeat non-compliance"
        assert row["Leader"] == "Lead"
        assert row["Remark category"] == "leave"
        assert row["Excused days"] == 1
        assert row["Unrostered dates"] == "2026-09-08"
        assert row["Action"] == "Warned"

    def test_leader_summary_sections(self) -> None:
        repeat = result(
            "1", [MONDAY], [MONDAY], category="Delivery", exceptions=[ExceptionType.REPEAT]
        )
        clean = result("2", [MONDAY], [], category="Support")
        months = [Month(date(2026, 8, 1), 10, 5), Month(date(2026, 9, 1), 10, 8, 30.0)]

        sections = {item.title: item for item in leader_sections(content([repeat, clean]), months)}

        assert list(sections) == [
            "Summary",
            "Compliance by manager",
            "Compliance by category",
            "Repeat cases",
            "Top non-compliant teams",
            "Month on month",
        ]
        assert [row[1] for row in sections["Compliance by category"].rows] == [
            "Support",
            "Delivery",
        ]
        assert sections["Compliance by category"].headers[1] == "Category"
        assert [row[0] for row in sections["Repeat cases"].rows] == ["1"]
        assert [row[1] for row in sections["Top non-compliant teams"].rows] == ["Manager"]
        assert sections["Month on month"].rows[1] == ["Sep 2026", 10, 8, 80.0, 30.0]
        assert sections["Month on month"].rows[0][4] == ""


def _issue():
    from app.common.spreadsheet import FileIssue

    return FileIssue(4, "Monday", "Bad value", "Roster")
