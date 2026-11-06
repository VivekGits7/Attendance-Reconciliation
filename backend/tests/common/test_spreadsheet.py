import io
from datetime import date, datetime, time

import pytest
from openpyxl import Workbook

from app.common.spreadsheet import (
    CSV_CONTENT_TYPE,
    FILE_NAME_MAX_LENGTH,
    TYPO_SCAN_ROWS,
    XLSX_CONTENT_TYPE,
    IssueCollector,
    cell_text,
    clean_file_name,
    clean_name,
    data_rows,
    file_sha256,
    locate_header,
    normalize_code,
    parse_date,
    parse_timestamp,
    read_rows,
    read_sheets,
    whole_seconds,
)
from app.error import BadRequestException
from tests.factories import csv_bytes, xlsx_bytes

HEADER_ALIASES = {"Emp Code": ("Employee Code", "Employee ID", "Personnel Number")}


class TestFileNames:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("roster.xlsx", "roster.xlsx"),
            ("../../etc/roster.csv", "roster.csv"),
            ("C:\\Users\\hr\\Roster 2026.xlsx", "Roster 2026.xlsx"),
            (None, ""),
        ],
        ids=["plain", "relative_path", "windows_path", "missing"],
    )
    def test_keeps_only_the_base_name(self, raw: str | None, expected: str) -> None:
        assert clean_file_name(raw) == expected

    def test_long_names_are_trimmed_but_keep_the_extension(self) -> None:
        cleaned = clean_file_name("a" * 400 + ".xlsx")

        assert len(cleaned) == FILE_NAME_MAX_LENGTH
        assert cleaned.endswith(".xlsx")


class TestTextHelpers:
    @pytest.mark.parametrize(
        "value,expected",
        [
            (30407, "30407"),
            (30407.0, "30407"),
            (" ab-01 ", "AB-01"),
            ("0123", "0123"),
            (None, ""),
            ("a  b", "A  B"),
        ],
        ids=["int", "whole_float", "trimmed_lower", "leading_zero", "none", "inner_spaces_kept"],
    )
    def test_normalize_code_keeps_inner_characters(self, value: object, expected: str) -> None:
        assert normalize_code(value) == expected

    def test_cell_text_keeps_fractional_numbers(self) -> None:
        assert cell_text(12.5) == "12.5"

    def test_clean_name_collapses_spaces(self) -> None:
        assert clean_name("  Sayantani   Maity ") == "Sayantani Maity"

    def test_file_hash_is_sha256_hex(self) -> None:
        digest = file_sha256(b"abc")

        assert len(digest) == 64
        assert digest == file_sha256(b"abc")
        assert digest != file_sha256(b"abd")


class TestReadRows:
    def test_reads_first_sheet_of_xlsx(self) -> None:
        rows = read_rows(xlsx_bytes([["a", "b"], [1, 2]]), XLSX_CONTENT_TYPE)

        assert rows == [("a", "b"), (1, 2)]

    def test_read_rows_ignores_later_sheets_and_read_sheets_returns_them_all(self) -> None:
        workbook = Workbook()
        workbook.active.title = "Team A"
        workbook.active.append(["a"])
        workbook.create_sheet("Team B").append(["b"])
        buffer = io.BytesIO()
        workbook.save(buffer)

        assert read_rows(buffer.getvalue(), XLSX_CONTENT_TYPE) == [("a",)]
        assert read_sheets(buffer.getvalue(), XLSX_CONTENT_TYPE) == [
            ("Team A", [("a",)]),
            ("Team B", [("b",)]),
        ]

    def test_csv_is_one_sheet_with_no_name(self) -> None:
        assert read_sheets(b"a,b\n", CSV_CONTENT_TYPE) == [(None, [("a", "b")])]

    def test_reads_csv_with_bom(self) -> None:
        data = "﻿a,b\n1,2\n".encode()

        assert read_rows(data, CSV_CONTENT_TYPE) == [("a", "b"), ("1", "2")]

    def test_rejects_garbage_xlsx(self) -> None:
        with pytest.raises(BadRequestException):
            read_rows(b"not a zip file", XLSX_CONTENT_TYPE)

    def test_rejects_non_utf8_csv(self) -> None:
        with pytest.raises(BadRequestException):
            read_rows("café".encode("latin-1"), CSV_CONTENT_TYPE)

    def test_rejects_other_types(self) -> None:
        with pytest.raises(BadRequestException):
            read_rows(b"%PDF", "application/pdf")


class TestHeaders:
    def test_finds_header_below_title_rows_case_insensitively(self) -> None:
        rows = read_rows(
            csv_bytes([["Report"], ["emp code", "NAME", "Extra"], [1, "x", "y"]]), CSV_CONTENT_TYPE
        )

        index, columns = locate_header(rows, ["Emp Code", "Name"], ["Missing"])

        assert index == 1
        assert columns == {"Emp Code": 0, "Name": 1}

    def test_missing_header_raises(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header([("a", "b")], ["Emp Code"])

        assert "Emp Code" in error.value.detail

    @pytest.mark.parametrize(
        "label",
        ["Emp_Code", "EMP-CODE", "empcode", "Employee ID", "Personnel Number", "Employe Code"],
        ids=["underscore", "dash", "joined", "alias", "alias_two", "typo"],
    )
    def test_alternative_labels_map_to_the_standard_name(self, label: str) -> None:
        _, columns = locate_header([("x", label)], ["Emp Code"], aliases=HEADER_ALIASES)

        assert columns == {"Emp Code": 1}

    def test_standard_name_beats_aliases(self) -> None:
        _, columns = locate_header(
            [("Employee ID", "Emp Code")], ["Emp Code"], aliases=HEADER_ALIASES
        )

        assert columns == {"Emp Code": 1}

    def test_alias_beats_a_typo(self) -> None:
        _, columns = locate_header(
            [("Employe Code", "Employee ID")], ["Emp Code"], aliases=HEADER_ALIASES
        )

        assert columns == {"Emp Code": 1}

    def test_two_aliases_for_one_column_stop_the_upload(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header(
                [("Employee ID", "Personnel Number")], ["Emp Code"], aliases=HEADER_ALIASES
            )

        assert '"Employee ID" and "Personnel Number"' in error.value.detail
        assert "Emp Code" in error.value.detail

    def test_typo_close_to_two_columns_is_not_guessed(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header(
                [("Tu Status",)],
                ["Tuesday", "Thursday"],
                aliases={"Tuesday": ("Tue Status",), "Thursday": ("Thu Status",)},
            )

        assert '"Tu Status" could be Thursday or Tuesday' in error.value.detail

    def test_known_name_with_an_extra_word_is_not_a_typo(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header(
                [("Manager ID",)], ["Manager Name"], aliases={"Manager Name": ("Manager",)}
            )

        assert "Missing columns: Manager Name" in error.value.detail

    def test_a_word_lost_from_a_known_name_is_not_a_typo(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header([("Employee",)], ["Emp Code"], aliases={"Emp Code": ("Employee ID",)})

        assert "Missing columns: Emp Code" in error.value.detail

    def test_short_vague_words_are_not_treated_as_typos(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header([("Code",)], ["Emp Code"], aliases={"Emp Code": ("E Code",)})

        assert "Missing columns: Emp Code" in error.value.detail

    def test_typos_are_only_checked_near_the_top_of_the_file(self) -> None:
        rows = [("x",)] * TYPO_SCAN_ROWS + [("Emp Cod",)]

        with pytest.raises(BadRequestException):
            locate_header(rows, ["Emp Code"])

    def test_error_names_only_the_missing_columns(self) -> None:
        with pytest.raises(BadRequestException) as error:
            locate_header([("Emp Code", "Name")], ["Emp Code", "Name", "Friday"])

        assert error.value.detail == "Missing columns: Friday"

    def test_data_rows_skip_template_example_rows(self) -> None:
        rows = [
            ("Code", "Name"),
            ("e.g. 10001", "Sample"),
            ("E.G. 10002", "Sample"),
            ("10003", "Real"),
        ]

        records = data_rows(rows, 0)

        assert [record.cells[0] for record in records] == ["10003"]
        assert records[0].number == 4

    def test_data_rows_skip_blank_lines_and_keep_row_numbers(self) -> None:
        rows = [("h",), ("a",), (None,), ("",), ("b",)]

        records = data_rows(rows, 0)

        assert [record.number for record in records] == [2, 5]

    def test_value_returns_none_for_missing_column(self) -> None:
        record = data_rows([("h",), ("a",)], 0)[0]

        assert record.value({"x": 4}, "x") is None
        assert record.value({}, "y") is None


class TestDates:
    def test_parse_date_accepts_datetime_date_serial_and_iso(self) -> None:
        assert parse_date(datetime(2026, 9, 3, 10, 0)) == date(2026, 9, 3)
        assert parse_date(date(2026, 9, 3)) == date(2026, 9, 3)
        assert parse_date(46268) == date(2026, 9, 3)
        assert parse_date("2026-09-03") == date(2026, 9, 3)
        assert parse_date("2026-09-03 00:00:00") == date(2026, 9, 3)

    @pytest.mark.parametrize("value", ["", None, "03/09/2026"], ids=["empty", "none", "not_iso"])
    def test_parse_date_rejects_missing_or_non_iso(self, value: object) -> None:
        with pytest.raises(ValueError):
            parse_date(value)

    def test_parse_timestamp_rounds_to_whole_seconds(self) -> None:
        value = datetime(2026, 9, 3, 8, 25, 31, 999_999)

        assert parse_timestamp(value, date(2026, 9, 3)) == datetime(2026, 9, 3, 8, 25, 32)

    def test_parse_timestamp_combines_time_only_cells(self) -> None:
        assert parse_timestamp(time(9, 15), date(2026, 9, 3)) == datetime(2026, 9, 3, 9, 15)
        assert parse_timestamp("09:15:00", date(2026, 9, 3)) == datetime(2026, 9, 3, 9, 15)

    def test_parse_timestamp_handles_dates_serials_and_iso_text(self) -> None:
        day = date(2026, 9, 3)

        assert parse_timestamp(day, day) == datetime(2026, 9, 3)
        assert parse_timestamp(46268.5, day) == datetime(2026, 9, 3, 12, 0)
        assert parse_timestamp("2026-09-03 08:25:32", day) == datetime(2026, 9, 3, 8, 25, 32)
        assert parse_timestamp("2026-09-03T08:25:32", day) == datetime(2026, 9, 3, 8, 25, 32)

    def test_parse_timestamp_blank_is_none(self) -> None:
        assert parse_timestamp(None, date(2026, 9, 3)) is None
        assert parse_timestamp("  ", date(2026, 9, 3)) is None

    def test_parse_timestamp_rejects_garbage(self) -> None:
        with pytest.raises(ValueError):
            parse_timestamp("late morning", date(2026, 9, 3))

    def test_whole_seconds_drops_timezone(self) -> None:
        from datetime import UTC

        assert whole_seconds(datetime(2026, 9, 3, 8, 0, tzinfo=UTC)).tzinfo is None


def test_issue_collector_counts_everything_but_keeps_only_the_limit() -> None:
    collector = IssueCollector(limit=2)

    for number in range(5):
        collector.add(number, "Column", "Problem")

    assert collector.count == 5
    assert len(collector.items) == 2
