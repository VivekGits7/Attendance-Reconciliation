from dataclasses import dataclass, field
from datetime import date

from app.common.enums import OFFICE_WEEKDAYS, Weekday
from app.common.spreadsheet import (
    TEMPLATE_GUIDE_SHEET,
    FileIssue,
    IssueCollector,
    SheetRow,
    SheetTemplate,
    TemplateColumn,
    cell_text,
    clean_name,
    data_rows,
    locate_header,
    normalize_code,
)
from app.error import BadRequestException
from app.roster.enums import DAY_COLUMNS, ROSTER_COLUMN_ALIASES, RosterColumn, RosterField

REQUIRED_COLUMNS = [
    RosterColumn.EMP_CODE.value,
    RosterColumn.NAME.value,
    RosterColumn.BASE_LOCATION.value,
    RosterColumn.OFFICE_LOCATION.value,
    *(column.value for column in DAY_COLUMNS),
]
ATTRIBUTE_FIELDS = {
    RosterColumn.LEADER: "leader",
    RosterColumn.DEPARTMENT: "department",
    RosterColumn.CATEGORY: "category",
    RosterColumn.BUSINESS_UNIT: "business_unit",
    RosterColumn.LEVEL: "level",
    RosterColumn.REMARKS: "remarks",
}
OPTIONAL_COLUMNS = [
    RosterColumn.MANAGER_NAME.value,
    *(column.value for column in ATTRIBUTE_FIELDS),
]
OFFICE_DAY_YES_VALUES = ("yes", "y", "1", "true", "present")
OFFICE_DAY_NO_VALUES = ("", "no", "n", "0", "false")
TEXT_LIMITS = {
    RosterColumn.EMP_CODE: 100,
    RosterColumn.NAME: 200,
    RosterColumn.MANAGER_NAME: 200,
    RosterColumn.BASE_LOCATION: 120,
    RosterColumn.OFFICE_LOCATION: 120,
    RosterColumn.LEADER: 200,
    RosterColumn.DEPARTMENT: 200,
    RosterColumn.CATEGORY: 200,
    RosterColumn.BUSINESS_UNIT: 200,
    RosterColumn.LEVEL: 200,
    RosterColumn.REMARKS: 1000,
}


@dataclass(frozen=True)
class RosterRow:
    employee_code: str
    employee_name: str
    manager_name: str | None
    weekdays: tuple[bool, bool, bool, bool, bool]
    base_location: str | None = None
    office_location: str | None = None
    leader: str | None = None
    department: str | None = None
    category: str | None = None
    business_unit: str | None = None
    level: str | None = None
    remarks: str | None = None
    source_sheet: str | None = None

    @property
    def office_days(self) -> list[Weekday]:
        return [
            day for day, scheduled in zip(OFFICE_WEEKDAYS, self.weekdays, strict=True) if scheduled
        ]


@dataclass(frozen=True)
class RosterSnapshot:
    effective_from: date
    employees: list[RosterRow]
    by_code: dict[str, RosterRow] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "by_code", {employee.employee_code: employee for employee in self.employees}
        )


@dataclass(frozen=True)
class UploadIssue:
    effective_from: date
    file_name: str
    issue: FileIssue


@dataclass
class ParsedRoster:
    employees: list[RosterRow]
    errors: list[FileIssue]
    error_count: int
    warnings: list[FileIssue]
    warning_count: int


@dataclass
class RosterChanges:
    added: list[RosterRow]
    removed: list[RosterRow]
    changed: list[tuple[RosterRow, list[RosterField]]]


def parse_record(
    record: SheetRow, columns: dict[str, int], sheet: str | None, errors: IssueCollector
) -> RosterRow | None:
    texts = {column: clean_name(record.value(columns, column.value)) for column in TEXT_LIMITS}
    texts[RosterColumn.EMP_CODE] = normalize_code(
        record.value(columns, RosterColumn.EMP_CODE.value)
    )
    row_valid = True
    for column, label in ((RosterColumn.EMP_CODE, "code"), (RosterColumn.NAME, "name")):
        if not texts[column]:
            errors.add(record.number, column.value, f"Employee {label} is required", sheet)
            row_valid = False
    for column, limit in TEXT_LIMITS.items():
        if len(texts[column]) > limit:
            errors.add(record.number, column.value, f"Keep this under {limit} characters", sheet)
            row_valid = False
    weekdays: list[bool] = []
    for column in DAY_COLUMNS:
        value = cell_text(record.value(columns, column.value)).lower()
        if value not in OFFICE_DAY_YES_VALUES and value not in OFFICE_DAY_NO_VALUES:
            errors.add(record.number, column.value, "Use Yes or No, or leave the cell blank", sheet)
            row_valid = False
        weekdays.append(value in OFFICE_DAY_YES_VALUES)
    if not row_valid:
        return None
    return RosterRow(
        employee_code=texts[RosterColumn.EMP_CODE],
        employee_name=texts[RosterColumn.NAME],
        manager_name=texts[RosterColumn.MANAGER_NAME] or None,
        base_location=texts[RosterColumn.BASE_LOCATION] or None,
        office_location=texts[RosterColumn.OFFICE_LOCATION] or None,
        weekdays=(weekdays[0], weekdays[1], weekdays[2], weekdays[3], weekdays[4]),
        source_sheet=sheet,
        **{field: texts[column] or None for column, field in ATTRIBUTE_FIELDS.items()},
    )


def parse_roster(
    sheets: list[tuple[str | None, list[tuple[object, ...]]]], max_rows: int, max_errors: int
) -> ParsedRoster:
    errors = IssueCollector(max_errors)
    warnings = IssueCollector(max_errors)
    by_code: dict[str, RosterRow] = {}
    first_seen: dict[str, tuple[str | None, int]] = {}
    record_count = 0
    header_found = False
    header_error: BadRequestException | None = None
    for sheet, rows in sheets:
        if sheet == TEMPLATE_GUIDE_SHEET:
            continue
        try:
            header_index, columns = locate_header(
                rows, REQUIRED_COLUMNS, OPTIONAL_COLUMNS, ROSTER_COLUMN_ALIASES
            )
        except BadRequestException as error:
            if any(cell_text(value) for row in rows for value in row):
                header_error = header_error or error
                warnings.add(None, None, f"This sheet was skipped. {error.detail}", sheet)
            continue
        header_found = True
        for position, value in enumerate(rows[header_index]):
            if cell_text(value) and position not in columns.values():
                warnings.add(
                    header_index + 1,
                    cell_text(value),
                    "This column is not recognised, so it was ignored",
                    sheet,
                )
        records = data_rows(rows, header_index)
        record_count += len(records)
        if record_count > max_rows:
            raise BadRequestException(f"The roster can hold at most {max_rows} employees")
        for record in records:
            row = parse_record(record, columns, sheet, errors)
            if row is None:
                continue
            code = row.employee_code
            first = by_code.get(code)
            if first is None:
                by_code[code] = row
                first_seen[code] = (sheet, record.number)
                if not any(row.weekdays) and not row.remarks:
                    warnings.add(
                        record.number,
                        RosterColumn.REMARKS.value,
                        "This person has no office days and no remark",
                        sheet,
                    )
                if not row.manager_name:
                    warnings.add(
                        record.number,
                        RosterColumn.MANAGER_NAME.value,
                        "Manager name is missing, so this person shows as Unassigned",
                        sheet,
                    )
                continue
            first_sheet, first_number = first_seen[code]
            place = (
                f"row {first_number}"
                if first_sheet == sheet
                else f'row {first_number} of "{first_sheet}"'
            )
            fields = changed_fields(first, row)
            if RosterField.OFFICE_DAYS in fields:
                errors.add(
                    record.number,
                    RosterColumn.EMP_CODE.value,
                    f"Employee code {code} is also on {place} with different office days. "
                    f"Only {place} was kept",
                    sheet,
                )
            elif fields:
                differences = ", ".join(field.value.replace("_", " ") for field in fields)
                warnings.add(
                    record.number,
                    RosterColumn.EMP_CODE.value,
                    f"Employee code {code} is also on {place} with a different {differences}. "
                    f"Only {place} was kept",
                    sheet,
                )
    if not header_found:
        raise header_error or BadRequestException("The roster has no employee records")
    if not record_count:
        raise BadRequestException("The roster has no employee records")
    employees = list(by_code.values())
    name_warnings = manager_warnings(employees)
    return ParsedRoster(
        employees=employees,
        errors=errors.items,
        error_count=errors.count,
        warnings=[*warnings.items, *name_warnings],
        warning_count=warnings.count + len(name_warnings),
    )


def manager_warnings(employees: list[RosterRow]) -> list[FileIssue]:
    groups: dict[str, set[str]] = {}
    for employee in employees:
        if not employee.manager_name:
            continue
        key = " ".join(sorted(employee.manager_name.lower().replace(",", " ").split()))
        groups.setdefault(key, set()).add(employee.manager_name)
    return [
        FileIssue(
            row=None,
            column=RosterColumn.MANAGER_NAME.value,
            message=f"These may be the same manager: {', '.join(sorted(names))}",
        )
        for names in groups.values()
        if len(names) > 1
    ]


def changed_fields(before: RosterRow, after: RosterRow) -> list[RosterField]:
    return [
        field
        for field in RosterField
        if getattr(before, field.value) != getattr(after, field.value)
    ]


def plan_changes(baseline: list[RosterRow], incoming: list[RosterRow]) -> RosterChanges:
    before = {employee.employee_code: employee for employee in baseline}
    after = {employee.employee_code: employee for employee in incoming}
    changed: list[tuple[RosterRow, list[RosterField]]] = []
    for employee in incoming:
        previous = before.get(employee.employee_code)
        if previous:
            fields = changed_fields(previous, employee)
            if fields:
                changed.append((employee, fields))
    return RosterChanges(
        added=[employee for employee in incoming if employee.employee_code not in before],
        removed=[employee for employee in baseline if employee.employee_code not in after],
        changed=changed,
    )


def upload_row(row: RosterRow) -> tuple[object, ...]:
    return (
        row.employee_code,
        row.employee_name,
        row.manager_name,
        row.base_location,
        row.office_location,
        *(OFFICE_DAY if day else None for day in row.weekdays),
        row.leader,
        row.department,
        row.category,
        row.business_unit,
        row.level,
        row.remarks,
    )


def manager_count(employees: list[RosterRow]) -> int:
    return len({employee.manager_name for employee in employees if employee.manager_name})


OFFICE_DAY = "Yes"
OFFICE_DAY_GUIDE = "Yes on days this person comes to office, leave blank on other days."

ROSTER_TEMPLATE = SheetTemplate(
    sheet_title="Roster",
    file_name="roster_template.xlsx",
    columns=(
        TemplateColumn(
            RosterColumn.EMP_CODE.value,
            "Required. The employee code exactly as it appears in the access-card export.",
            12,
        ),
        TemplateColumn(RosterColumn.NAME.value, "Required. The employee's full name.", 24),
        TemplateColumn(
            RosterColumn.MANAGER_NAME.value,
            "Optional. Their reporting manager. Leave blank and they show as unassigned.",
            24,
        ),
        TemplateColumn(RosterColumn.BASE_LOCATION.value, "The city the employee is based in.", 16),
        TemplateColumn(RosterColumn.OFFICE_LOCATION.value, "The office they attend.", 18),
        *(
            TemplateColumn(column.value, OFFICE_DAY_GUIDE, 12, (OFFICE_DAY,))
            for column in DAY_COLUMNS
        ),
        TemplateColumn(
            RosterColumn.LEADER.value, "Optional. The leader this person rolls up to.", 24
        ),
        TemplateColumn(RosterColumn.DEPARTMENT.value, "Optional. The person's department.", 18),
        TemplateColumn(
            RosterColumn.CATEGORY.value, "Optional. For example Delivery, Platform or Support.", 16
        ),
        TemplateColumn(RosterColumn.BUSINESS_UNIT.value, "Optional. The business unit.", 12),
        TemplateColumn(RosterColumn.LEVEL.value, "Optional. The person's level or grade.", 10),
        TemplateColumn(
            RosterColumn.REMARKS.value,
            "Optional. Leave, remote work or similar, for example Leave: 3-5 Nov.",
            30,
        ),
    ),
    samples=(
        (
            "10001",
            "Ananya Sen",
            "Sourav Mitra",
            "Kolkata",
            "Kolkata Office",
            "Yes",
            "",
            "Yes",
            "",
            "Yes",
            "Mita Roy",
            "Engineering",
            "Delivery",
            "Digital",
            "L3",
            "Leave: 3-5 Nov",
        ),
        (
            "10002",
            "Rahul Das",
            "Sourav Mitra",
            "Kolkata",
            "Kolkata Office",
            "",
            "Yes",
            "",
            "Yes",
            "",
            "Mita Roy",
            "Engineering",
            "Platform",
            "Digital",
            "L2",
            "",
        ),
        (
            "10003",
            "Priya Bose",
            "",
            "Kolkata",
            "Kolkata Office",
            "Yes",
            "Yes",
            "Yes",
            "Yes",
            "Yes",
            "",
            "",
            "",
            "",
            "",
            "",
        ),
    ),
    import_note="Every sheet is imported, so manager sheets can stay separate.",
)
