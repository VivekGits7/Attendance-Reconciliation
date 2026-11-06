from datetime import date

import pytest

from app.common.enums import Weekday
from app.common.spreadsheet import TEMPLATE_GUIDE_SHEET, header_key
from app.error import BadRequestException
from app.roster.enums import ROSTER_COLUMN_ALIASES, RosterColumn, RosterField
from app.roster.utils import (
    ATTRIBUTE_FIELDS,
    RosterRow,
    RosterSnapshot,
    manager_count,
    parse_roster,
    plan_changes,
)
from tests.factories import ROSTER_HEADERS, roster_row

LEGACY_HEADERS = [header for header in ROSTER_HEADERS if header != "Manager Name"]


def parse(rows: list[list[object]], headers: list[str] = ROSTER_HEADERS, max_rows: int = 100):
    return parse_roster([(None, [tuple(headers), *(tuple(row) for row in rows)])], max_rows, 50)


def row(code: str, **changes: object) -> RosterRow:
    values = {
        "employee_code": code,
        "employee_name": f"Employee {code}",
        "manager_name": "Manager One",
        "base_location": "Kolkata",
        "office_location": "Kolkata Office",
        "weekdays": (True, False, True, False, False),
    }
    values.update(changes)
    return RosterRow(**values)  # type: ignore[arg-type]


def roster_value(employee: RosterRow, column: str) -> object:
    return dict(
        zip(
            ROSTER_HEADERS,
            [
                employee.employee_code,
                employee.employee_name,
                employee.manager_name,
                employee.base_location,
                employee.office_location,
                *employee.weekdays,
            ],
            strict=True,
        )
    )[column]


class TestParseRoster:
    def test_parses_codes_names_managers_and_weekdays(self) -> None:
        parsed = parse(
            [
                roster_row(30407, " Sayantani  Maity ", "Manager One", ("tuesday", "thursday")),
                roster_row("ab-9", "Employee Two", None, ()),
            ]
        )

        assert parsed.error_count == 0
        first, second = parsed.employees
        assert first.employee_code == "30407"
        assert first.employee_name == "Sayantani Maity"
        assert first.office_days == [Weekday.TUESDAY, Weekday.THURSDAY]
        assert second.employee_code == "AB-9"
        assert second.manager_name is None
        assert second.office_days == []

    def test_manager_column_is_optional(self) -> None:
        parsed = parse(
            [["101", "Employee", "Kolkata", "Office", "Yes", None, None, None, None]],
            LEGACY_HEADERS,
        )

        assert parsed.error_count == 0
        assert parsed.employees[0].manager_name is None
        assert parsed.employees[0].weekdays == (True, False, False, False, False)

    def test_weekday_values_are_case_insensitive(self) -> None:
        parsed = parse([["101", "Employee", "M", "K", "O", "YES", "yes", " Yes ", None, ""]])

        assert parsed.employees[0].weekdays == (True, True, True, False, False)

    def test_weekday_cells_accept_other_yes_and_no_values(self) -> None:
        parsed = parse([["101", "Employee", "M", "K", "O", "Y", 1, "TRUE", "Present", "No"]])
        other = parse([["102", "Employee", "M", "K", "O", "N", 0, "FALSE", "", True]])

        assert parsed.employees[0].weekdays == (True, True, True, True, False)
        assert other.employees[0].weekdays == (False, False, False, False, True)

    def test_alternative_headers_from_the_mapping_sheet_are_read(self) -> None:
        headers = [
            "Personnel Number",
            "Full Name",
            "Reporting Manager Name",
            "Employee Location",
            "Work Location",
            "MondayPresent",
            "TuesdayPresent",
            "WednesdayPresent",
            "ThursdayPresent",
            "FridayPresent",
        ]

        parsed = parse([["101", "Ann", "Mia", "Kolkata", "Salt Lake", "Yes"]], headers)

        assert parsed.error_count == 0
        assert parsed.employees[0] == RosterRow(
            "101", "Ann", "Mia", (True, False, False, False, False), "Kolkata", "Salt Lake"
        )

    @pytest.mark.parametrize(
        "standard,alias",
        [
            (standard, alias)
            for standard, aliases in ROSTER_COLUMN_ALIASES.items()
            if standard in ROSTER_HEADERS
            for alias in aliases
        ],
    )
    def test_every_alias_reaches_its_column(self, standard: str, alias: str) -> None:
        headers = [alias if header == standard else header for header in ROSTER_HEADERS]

        parsed = parse([["101", "Ann", "Mia", "Kolkata", "Salt Lake", "Yes"]], headers)

        expected = ["101", "Ann", "Mia", "Kolkata", "Salt Lake", True, False, False, False, False]
        assert (
            roster_value(parsed.employees[0], standard) == expected[ROSTER_HEADERS.index(standard)]
        )

    @pytest.mark.parametrize(
        "field,label",
        [
            (ATTRIBUTE_FIELDS[RosterColumn(standard)], label)
            for standard, aliases in ROSTER_COLUMN_ALIASES.items()
            if RosterColumn(standard) in ATTRIBUTE_FIELDS
            for label in (standard, *aliases)
        ],
    )
    def test_optional_attribute_headers_are_read(self, field: str, label: str) -> None:
        parsed = parse([[*roster_row(101, "Ann"), "value"]], [*ROSTER_HEADERS, label])

        assert parsed.warning_count == 0
        assert getattr(parsed.employees[0], field) == "value"

    def test_missing_optional_columns_do_not_stop_the_upload(self) -> None:
        parsed = parse([roster_row(101, "Ann")])

        employee = parsed.employees[0]
        assert parsed.error_count == 0
        assert (employee.leader, employee.department, employee.remarks) == (None, None, None)

    def test_blank_locations_become_none(self) -> None:
        parsed = parse([[101, "Ann", "Mia", "", " ", "Yes", None, None, None, None]])

        assert parsed.error_count == 0
        assert parsed.employees[0].base_location is None
        assert parsed.employees[0].office_location is None

    def test_no_alias_belongs_to_two_columns(self) -> None:
        owners: dict[str, str] = {}
        for standard, aliases in ROSTER_COLUMN_ALIASES.items():
            for label in (standard, *aliases):
                assert owners.setdefault(header_key(label), standard) == standard

    @pytest.mark.parametrize(
        "bad_row,column",
        [
            ([None, "Name", "M", "K", "O", "Yes", None, None, None, None], "Emp Code"),
            (["101", None, "M", "K", "O", "Yes", None, None, None, None], "Name"),
            (["101", "Name", "M", "K", "O", "Maybe", None, None, None, None], "Monday"),
            (["1" * 101, "Name", "M", "K", "O", None, None, None, None, None], "Emp Code"),
            (["101", "N" * 201, "M", "K", "O", None, None, None, None, None], "Name"),
            (["101", "Name", "M" * 201, "K", "O", None, None, None, None, None], "Manager Name"),
        ],
        ids=["no_code", "no_name", "bad_weekday", "long_code", "long_name", "long_manager"],
    )
    def test_invalid_rows_become_errors(self, bad_row: list[object], column: str) -> None:
        parsed = parse([bad_row])

        assert parsed.error_count == 1
        assert parsed.employees == []
        assert parsed.errors[0].column == column
        assert parsed.errors[0].row == 2

    def test_identical_duplicate_rows_merge_quietly(self) -> None:
        parsed = parse([roster_row(" a1", "One"), roster_row("A1 ", "One")])

        assert parsed.error_count == 0
        assert parsed.warning_count == 0
        assert len(parsed.employees) == 1

    def test_duplicate_with_different_office_days_keeps_the_first_and_reports_it(self) -> None:
        parsed = parse(
            [
                roster_row("a1", "One", days=("monday",)),
                roster_row("A1", "One", days=("friday",)),
            ]
        )

        assert parsed.error_count == 1
        assert "also on row 2 with different office days" in parsed.errors[0].message
        assert parsed.employees[0].office_days == [Weekday.MONDAY]

    def test_duplicate_with_a_different_name_or_level_is_a_warning(self) -> None:
        headers = [*ROSTER_HEADERS, "Level"]
        parsed = parse(
            [[*roster_row(1, "One"), "L1"], [*roster_row(1, "Uno"), "L2"]],
            headers,
        )

        assert parsed.error_count == 0
        assert parsed.warning_count == 1
        assert "different employee name, level" in parsed.warnings[0].message
        assert parsed.employees[0].employee_name == "One"

    def test_blank_roster_needs_a_remark(self) -> None:
        headers = [*ROSTER_HEADERS, "Remarks"]
        parsed = parse(
            [[*roster_row(1, "One", days=()), None], [*roster_row(2, "Two", days=()), "Remote"]],
            headers,
        )

        assert parsed.warning_count == 1
        assert parsed.warnings[0].row == 2
        assert parsed.warnings[0].message == "This person has no office days and no remark"
        assert len(parsed.employees) == 2

    def test_missing_manager_is_kept_and_reported(self) -> None:
        parsed = parse([roster_row(1, "One", None)])

        assert parsed.error_count == 0
        assert parsed.warnings[0].column == "Manager Name"
        assert parsed.employees[0].manager_name is None

    def test_unrecognised_columns_are_reported(self) -> None:
        parsed = parse([[*roster_row(1, "One"), "x"]], [*ROSTER_HEADERS, "Favourite Colour"])

        assert parsed.warnings[0].column == "Favourite Colour"
        assert parsed.warnings[0].row == 1
        assert len(parsed.employees) == 1

    def test_sheets_are_merged_and_remember_where_each_row_came_from(self) -> None:
        parsed = parse_roster(
            [
                ("Team A", [tuple(ROSTER_HEADERS), tuple(roster_row(1, "One"))]),
                ("Team B", [tuple(ROSTER_HEADERS), tuple(roster_row(2, "Two"))]),
            ],
            100,
            50,
        )

        assert [(row.employee_code, row.source_sheet) for row in parsed.employees] == [
            ("1", "Team A"),
            ("2", "Team B"),
        ]

    def test_duplicate_across_sheets_names_the_first_sheet(self) -> None:
        parsed = parse_roster(
            [
                ("Team A", [tuple(ROSTER_HEADERS), tuple(roster_row(1, "One", days=("monday",)))]),
                ("Team B", [tuple(ROSTER_HEADERS), tuple(roster_row(1, "One", days=("friday",)))]),
            ],
            100,
            50,
        )

        assert parsed.errors[0].sheet == "Team B"
        assert 'also on row 2 of "Team A"' in parsed.errors[0].message

    def test_sheet_without_a_header_is_skipped_and_reported(self) -> None:
        parsed = parse_roster(
            [
                ("Notes", [("Please read me",)]),
                ("Empty", []),
                ("Team A", [tuple(ROSTER_HEADERS), tuple(roster_row(1, "One"))]),
            ],
            100,
            50,
        )

        assert len(parsed.employees) == 1
        assert parsed.warning_count == 1
        assert parsed.warnings[0].sheet == "Notes"
        assert "skipped" in parsed.warnings[0].message

    def test_template_guide_sheet_is_ignored(self) -> None:
        parsed = parse_roster(
            [
                ("Roster", [tuple(ROSTER_HEADERS), tuple(roster_row(1, "One"))]),
                (TEMPLATE_GUIDE_SHEET, [("Fill the Roster sheet",)]),
            ],
            100,
            50,
        )

        assert parsed.warning_count == 0

    def test_row_limit_counts_every_sheet(self) -> None:
        with pytest.raises(BadRequestException):
            parse_roster(
                [
                    ("A", [tuple(ROSTER_HEADERS), tuple(roster_row(1, "One"))]),
                    ("B", [tuple(ROSTER_HEADERS), tuple(roster_row(2, "Two"))]),
                ],
                1,
                50,
            )

    def test_empty_roster_is_rejected(self) -> None:
        with pytest.raises(BadRequestException):
            parse([])

    def test_too_many_rows_is_rejected(self) -> None:
        with pytest.raises(BadRequestException) as error:
            parse([roster_row(code, "x") for code in range(3)], max_rows=2)

        assert "at most 2" in error.value.detail

    def test_missing_columns_are_rejected(self) -> None:
        with pytest.raises(BadRequestException):
            parse_roster([(None, [("Emp Code", "Name")])], 10, 10)

    def test_manager_name_variants_produce_warnings(self) -> None:
        parsed = parse(
            [
                roster_row(1, "A", "Ray Debabrata"),
                roster_row(2, "B", "Debabrata Ray"),
                roster_row(3, "C", "Mondal, Tamojit"),
                roster_row(4, "D", "Tamojit Mondal"),
                roster_row(5, "E", "Manager One"),
            ]
        )

        messages = sorted(warning.message for warning in parsed.warnings)
        assert messages == [
            "These may be the same manager: Debabrata Ray, Ray Debabrata",
            "These may be the same manager: Mondal, Tamojit, Tamojit Mondal",
        ]
        assert manager_count(parsed.employees) == 5


class TestPlanChanges:
    def test_reports_added_removed_and_changed_fields(self) -> None:
        baseline = [row("1"), row("2"), row("3")]
        incoming = [
            row("1"),
            row("2", manager_name="Manager Two", weekdays=(False,) * 5),
            row("4"),
        ]

        changes = plan_changes(baseline, incoming)

        assert [item.employee_code for item in changes.added] == ["4"]
        assert [item.employee_code for item in changes.removed] == ["3"]
        assert [(item.employee_code, fields) for item, fields in changes.changed] == [
            ("2", [RosterField.MANAGER_NAME, RosterField.OFFICE_DAYS])
        ]

    def test_every_field_is_compared(self) -> None:
        before = row("1")
        after = row(
            "1",
            employee_name="Renamed",
            base_location="Delhi",
            office_location="Delhi Office",
        )

        changes = plan_changes([before], [after])

        assert changes.changed[0][1] == [
            RosterField.EMPLOYEE_NAME,
            RosterField.BASE_LOCATION,
            RosterField.OFFICE_LOCATION,
        ]

    def test_new_attributes_are_compared_but_the_source_sheet_is_not(self) -> None:
        changes = plan_changes(
            [row("1", source_sheet="Team A")],
            [row("1", source_sheet="Team B", remarks="Leave: 3-5 Nov", level="L2")],
        )

        assert changes.changed[0][1] == [RosterField.LEVEL, RosterField.REMARKS]

    def test_first_roster_marks_everyone_added(self) -> None:
        changes = plan_changes([], [row("1"), row("2")])

        assert len(changes.added) == 2
        assert changes.removed == []
        assert changes.changed == []


def test_snapshot_indexes_employees_by_code() -> None:
    snapshot = RosterSnapshot(effective_from=date(2026, 9, 1), employees=[row("1"), row("2")])

    assert snapshot.by_code["2"].employee_code == "2"
