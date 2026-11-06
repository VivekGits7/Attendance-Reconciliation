from dataclasses import dataclass
from datetime import date, datetime

from app.common.spreadsheet import (
    FileIssue,
    IssueCollector,
    SheetTemplate,
    TemplateColumn,
    clean_name,
    data_rows,
    locate_header,
    normalize_code,
    parse_date,
    parse_timestamp,
)
from app.error import BadRequestException
from app.punch.enums import PUNCH_COLUMN_ALIASES, PunchColumn

REQUIRED_COLUMNS = [
    PunchColumn.EMPLOYEE_CODE.value,
    PunchColumn.ATT_DATE.value,
]
OPTIONAL_COLUMNS = [
    PunchColumn.EMPLOYEE_NAME.value,
    PunchColumn.FIRST_PUNCH.value,
    PunchColumn.END_PUNCH.value,
]
CODE_LIMIT = 100


@dataclass
class PunchRecord:
    employee_code: str
    attendance_date: date
    first_punch: datetime | None
    last_punch: datetime | None
    card_name: str | None = None

    @property
    def key(self) -> tuple[str, date]:
        return self.employee_code, self.attendance_date

    @property
    def has_times(self) -> bool:
        return self.first_punch is not None or self.last_punch is not None

    @property
    def single_punch(self) -> bool:
        return self.has_times and (
            self.first_punch is None
            or self.last_punch is None
            or self.first_punch == self.last_punch
        )


@dataclass
class ParsedPunches:
    records: list[PunchRecord]
    errors: list[FileIssue]
    error_count: int
    source_rows: int
    merged_rows: int
    card_names: dict[str, str]

    @property
    def date_from(self) -> date | None:
        return min((record.attendance_date for record in self.records), default=None)

    @property
    def date_to(self) -> date | None:
        return max((record.attendance_date for record in self.records), default=None)


@dataclass
class PunchConflict:
    employee_code: str
    attendance_date: date
    saved_first: datetime | None
    saved_last: datetime | None
    incoming_first: datetime | None
    incoming_last: datetime | None


@dataclass
class ImportPlan:
    to_add: list[PunchRecord]
    to_update: list[PunchRecord]
    skipped: int
    conflicts: list[PunchConflict]


def parse_punches(rows: list[tuple[object, ...]], max_rows: int, max_errors: int) -> ParsedPunches:
    header_index, columns = locate_header(
        rows, REQUIRED_COLUMNS, OPTIONAL_COLUMNS, PUNCH_COLUMN_ALIASES
    )
    records = data_rows(rows, header_index)
    if not records:
        raise BadRequestException("The access card file has no records")
    if len(records) > max_rows:
        raise BadRequestException(f"Split the file into parts of at most {max_rows} rows")

    issues = IssueCollector(max_errors)
    merged: dict[tuple[str, date], PunchRecord] = {}
    card_names: dict[str, str] = {}
    merged_rows = 0
    for record in records:
        code = normalize_code(record.value(columns, PunchColumn.EMPLOYEE_CODE.value))
        if not code:
            issues.add(record.number, PunchColumn.EMPLOYEE_CODE.value, "Employee code is required")
            continue
        if len(code) > CODE_LIMIT:
            issues.add(
                record.number,
                PunchColumn.EMPLOYEE_CODE.value,
                f"Keep this under {CODE_LIMIT} characters",
            )
            continue
        try:
            attendance_date = parse_date(record.value(columns, PunchColumn.ATT_DATE.value))
        except ValueError as error:
            issues.add(record.number, PunchColumn.ATT_DATE.value, str(error))
            continue
        try:
            first = parse_timestamp(
                record.value(columns, PunchColumn.FIRST_PUNCH.value), attendance_date
            )
        except ValueError as error:
            issues.add(record.number, PunchColumn.FIRST_PUNCH.value, str(error))
            continue
        try:
            last = parse_timestamp(
                record.value(columns, PunchColumn.END_PUNCH.value), attendance_date
            )
        except ValueError as error:
            issues.add(record.number, PunchColumn.END_PUNCH.value, str(error))
            continue
        if first and last and last < first:
            issues.add(
                record.number, PunchColumn.END_PUNCH.value, "End punch is before first punch"
            )
            continue
        observed = first or last
        if observed and observed.date() != attendance_date:
            issues.add(
                record.number,
                PunchColumn.FIRST_PUNCH.value,
                "Punch date differs from the attendance date",
            )
            continue
        name = clean_name(record.value(columns, PunchColumn.EMPLOYEE_NAME.value))[:200]
        if name and code not in card_names:
            card_names[code] = name
        key = (code, attendance_date)
        previous = merged.get(key)
        if previous is None:
            merged[key] = PunchRecord(code, attendance_date, first, last, card_names.get(code))
            continue
        merged_rows += 1
        if previous.first_punch == first and previous.last_punch == last:
            continue
        times = sorted(
            value
            for value in (previous.first_punch, previous.last_punch, first, last)
            if value is not None
        )
        previous.first_punch = times[0]
        previous.last_punch = times[-1]
    return ParsedPunches(
        records=list(merged.values()),
        errors=issues.items,
        error_count=issues.count,
        source_rows=len(records),
        merged_rows=merged_rows,
        card_names=card_names,
    )


def plan_import(
    existing: dict[tuple[str, date], tuple[datetime | None, datetime | None]],
    records: list[PunchRecord],
) -> ImportPlan:
    to_add: list[PunchRecord] = []
    to_update: list[PunchRecord] = []
    conflicts: list[PunchConflict] = []
    skipped = 0
    for record in records:
        saved = existing.get(record.key)
        if saved is None:
            to_add.append(record)
        # A date only row proves presence and must never wipe the times already saved.
        elif not record.has_times or saved == (record.first_punch, record.last_punch):
            skipped += 1
        else:
            to_update.append(record)
            conflicts.append(
                PunchConflict(
                    employee_code=record.employee_code,
                    attendance_date=record.attendance_date,
                    saved_first=saved[0],
                    saved_last=saved[1],
                    incoming_first=record.first_punch,
                    incoming_last=record.last_punch,
                )
            )
    return ImportPlan(to_add=to_add, to_update=to_update, skipped=skipped, conflicts=conflicts)


PUNCH_TEMPLATE = SheetTemplate(
    sheet_title="Card records",
    file_name="access_card_records_template.xlsx",
    columns=(
        TemplateColumn(
            PunchColumn.EMPLOYEE_CODE.value,
            "Required. The employee code, the same one used in the roster.",
            15,
        ),
        TemplateColumn(
            PunchColumn.EMPLOYEE_NAME.value, "The employee's name as the card system shows it.", 24
        ),
        TemplateColumn(
            PunchColumn.CARD_NO.value, "The access card number. It can be left blank.", 12
        ),
        TemplateColumn(
            PunchColumn.ATT_DATE.value,
            "Required. The attendance day, written like 2026-09-03.",
            14,
        ),
        TemplateColumn(
            PunchColumn.FIRST_PUNCH.value,
            "Optional. The first punch that day, written like 2026-09-03 09:15:00 or just 09:15.",
            21,
        ),
        TemplateColumn(
            PunchColumn.END_PUNCH.value,
            "Optional. The last punch that day in the same format.",
            21,
        ),
    ),
    samples=(
        (
            "10001",
            "Ananya Sen",
            "000451",
            "2026-09-07",
            "2026-09-07 09:12:00",
            "2026-09-07 18:05:00",
        ),
        (
            "10002",
            "Rahul Das",
            "000452",
            "2026-09-08",
            "2026-09-08 10:01:00",
            "2026-09-08 18:40:00",
        ),
        ("10003", "Priya Bose", "000453", "2026-09-08", "2026-09-08 09:47:00", ""),
    ),
)
