from datetime import date, datetime

import pytest

from app.common.spreadsheet import header_key
from app.error import BadRequestException
from app.punch.enums import PUNCH_COLUMN_ALIASES
from app.punch.utils import PunchRecord, parse_punches, plan_import
from tests.factories import MONDAY, PUNCH_HEADERS, SATURDAY, punch_row


def parse(rows: list[list[object]], max_rows: int = 100):
    return parse_punches([tuple(PUNCH_HEADERS), *(tuple(row) for row in rows)], max_rows, 50)


def at(day: date, clock: str) -> datetime:
    return datetime.fromisoformat(f"{day.isoformat()}T{clock}")


class TestParsePunches:
    def test_parses_codes_dates_and_times(self) -> None:
        parsed = parse([punch_row(" 0042 ", MONDAY, "09:05:00", "18:10:00", name="Card Name")])

        assert parsed.error_count == 0
        record = parsed.records[0]
        assert record.employee_code == "0042"
        assert record.attendance_date == MONDAY
        assert record.first_punch == at(MONDAY, "09:05:00")
        assert record.last_punch == at(MONDAY, "18:10:00")
        assert parsed.card_names == {"0042": "Card Name"}
        assert parsed.date_from == parsed.date_to == MONDAY

    def test_identical_rows_collapse_into_one(self) -> None:
        parsed = parse([punch_row(1, MONDAY), punch_row(1, MONDAY)])

        assert len(parsed.records) == 1
        assert parsed.merged_rows == 1
        assert parsed.source_rows == 2

    def test_rows_for_same_day_merge_earliest_and_latest(self) -> None:
        parsed = parse(
            [
                punch_row(1, MONDAY, "10:00:00", "12:00:00"),
                punch_row(1, MONDAY, "08:30:00", None),
                punch_row(1, MONDAY, None, "19:45:00"),
            ]
        )

        record = parsed.records[0]
        assert record.first_punch == at(MONDAY, "08:30:00")
        assert record.last_punch == at(MONDAY, "19:45:00")
        assert parsed.merged_rows == 2

    def test_single_punch_flag(self) -> None:
        parsed = parse(
            [
                punch_row(1, MONDAY, "09:00:00", "09:00:00"),
                punch_row(2, MONDAY, "09:00:00", None),
                punch_row(3, MONDAY, "09:00:00", "17:00:00"),
            ]
        )

        assert [record.single_punch for record in parsed.records] == [True, True, False]

    @pytest.mark.parametrize(
        "bad_row,column,message",
        [
            ([None, "x", 1, MONDAY, None, None], "EmployeeCode", "Employee code is required"),
            (["1" * 101, "x", 1, MONDAY, None, None], "EmployeeCode", "Keep this under"),
            ([1, "x", 1, "someday", None, None], "AttDate", "Use a date"),
            ([1, "x", 1, MONDAY, "soon", None], "FirstPunch", "Use a time"),
            ([1, "x", 1, MONDAY, None, "later"], "EndPunch", "Use a time"),
            (
                [1, "x", 1, MONDAY, at(MONDAY, "18:00:00"), at(MONDAY, "09:00:00")],
                "EndPunch",
                "End punch is before",
            ),
            (
                [1, "x", 1, MONDAY, at(SATURDAY, "09:00:00"), None],
                "FirstPunch",
                "differs from the attendance date",
            ),
        ],
        ids=[
            "no_code",
            "long_code",
            "bad_date",
            "bad_first",
            "bad_last",
            "end_before_first",
            "date_mismatch",
        ],
    )
    def test_invalid_rows_become_errors(
        self, bad_row: list[object], column: str, message: str
    ) -> None:
        parsed = parse([bad_row])

        assert parsed.error_count == 1
        assert parsed.records == []
        assert parsed.errors[0].column == column
        assert message in parsed.errors[0].message

    def test_csv_style_text_values(self) -> None:
        parsed = parse([["7", "x", "1", "2026-09-07", "2026-09-07 09:15:00", "18:00:00"]])

        assert parsed.records[0].first_punch == at(MONDAY, "09:15:00")
        assert parsed.records[0].last_punch == at(MONDAY, "18:00:00")

    def test_alternative_headers_are_read_without_card_or_name_columns(self) -> None:
        rows = [
            ("Employee ID", "Attendance Date", "In Time", "Out Time"),
            ("7", "2026-09-07", "09:15:00", "18:00:00"),
        ]

        parsed = parse_punches(rows, 100, 50)

        assert parsed.error_count == 0
        assert parsed.card_names == {}
        assert parsed.records[0].employee_code == "7"
        assert parsed.records[0].first_punch == at(MONDAY, "09:15:00")
        assert parsed.records[0].last_punch == at(MONDAY, "18:00:00")

    def test_a_file_with_only_code_and_date_is_accepted(self) -> None:
        parsed = parse_punches(
            [("Employee Code", "Date"), ("7", "2026-09-07"), ("7", "2026-09-07")], 100, 50
        )

        assert parsed.error_count == 0
        assert len(parsed.records) == 1
        record = parsed.records[0]
        assert (record.first_punch, record.last_punch) == (None, None)
        assert record.has_times is False
        assert record.single_punch is False

    def test_blank_times_in_a_full_file_still_count_as_a_swipe(self) -> None:
        parsed = parse([punch_row(1, MONDAY, None, None)])

        assert parsed.error_count == 0
        assert parsed.records[0].attendance_date == MONDAY

    def test_date_only_row_merges_with_a_row_that_has_times(self) -> None:
        parsed = parse(
            [punch_row(1, MONDAY, None, None), punch_row(1, MONDAY, "09:00:00", "18:00:00")]
        )

        assert parsed.records[0].first_punch == at(MONDAY, "09:00:00")
        assert parsed.records[0].last_punch == at(MONDAY, "18:00:00")

    def test_card_name_is_kept_on_the_record_and_capped(self) -> None:
        parsed = parse([punch_row(1, MONDAY, name="N" * 300), punch_row(2, MONDAY, name="")])

        assert parsed.records[0].card_name == "N" * 200
        assert parsed.records[1].card_name is None

    def test_no_alias_belongs_to_two_columns(self) -> None:
        owners: dict[str, str] = {}
        for standard, aliases in PUNCH_COLUMN_ALIASES.items():
            for label in (standard, *aliases):
                assert owners.setdefault(header_key(label), standard) == standard

    def test_empty_file_is_rejected(self) -> None:
        with pytest.raises(BadRequestException):
            parse([])

    def test_too_many_rows_is_rejected(self) -> None:
        with pytest.raises(BadRequestException):
            parse([punch_row(1, MONDAY), punch_row(2, MONDAY)], max_rows=1)


class TestPlanImport:
    def test_splits_new_identical_and_conflicting_days(self) -> None:
        first = at(MONDAY, "09:00:00")
        last = at(MONDAY, "18:00:00")
        records = [
            PunchRecord("1", MONDAY, first, last),
            PunchRecord("2", MONDAY, first, last),
            PunchRecord("3", MONDAY, first, None),
        ]
        existing = {
            ("2", MONDAY): (first, last),
            ("3", MONDAY): (first, last),
        }

        plan = plan_import(existing, records)

        assert [record.employee_code for record in plan.to_add] == ["1"]
        assert [record.employee_code for record in plan.to_update] == ["3"]
        assert plan.skipped == 1
        assert len(plan.conflicts) == 1
        conflict = plan.conflicts[0]
        assert conflict.employee_code == "3"
        assert conflict.saved_last == last
        assert conflict.incoming_last is None

    def test_date_only_row_never_overwrites_saved_times(self) -> None:
        first = at(MONDAY, "09:00:00")
        last = at(MONDAY, "18:00:00")

        plan = plan_import({("1", MONDAY): (first, last)}, [PunchRecord("1", MONDAY, None, None)])

        assert plan.to_update == []
        assert plan.conflicts == []
        assert plan.skipped == 1

    def test_times_can_fill_in_a_saved_date_only_row(self) -> None:
        first = at(MONDAY, "09:00:00")

        plan = plan_import({("1", MONDAY): (None, None)}, [PunchRecord("1", MONDAY, first, None)])

        assert [record.employee_code for record in plan.to_update] == ["1"]
