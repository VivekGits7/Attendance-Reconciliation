from dataclasses import dataclass, field
from datetime import date

from app.common.enums import OFFICE_WEEKDAYS, Weekday
from app.common.spreadsheet import (
    FileIssue,
    IssueCollector,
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
OPTIONAL_COLUMNS = [RosterColumn.MANAGER_NAME.value]
OFFICE_DAY_YES_VALUES = ("yes", "y", "1", "true", "present")
OFFICE_DAY_NO_VALUES = ("", "no", "n", "0", "false")
TEXT_LIMITS = {
    RosterColumn.EMP_CODE: 100,
    RosterColumn.NAME: 200,
    RosterColumn.MANAGER_NAME: 200,
    RosterColumn.BASE_LOCATION: 120,
    RosterColumn.OFFICE_LOCATION: 120,
}


@dataclass(frozen=True)
class RosterRow:
    employee_code: str
    employee_name: str
    manager_name: str | None
    base_location: str
    office_location: str
    weekdays: tuple[bool, bool, bool, bool, bool]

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


@dataclass
class ParsedRoster:
    employees: list[RosterRow]
    errors: list[FileIssue]
    error_count: int
    warnings: list[FileIssue]


@dataclass
class RosterChanges:
    added: list[RosterRow]
    removed: list[RosterRow]
    changed: list[tuple[RosterRow, list[RosterField]]]


def parse_roster(rows: list[tuple[object, ...]], max_rows: int, max_errors: int) -> ParsedRoster:
    header_index, columns = locate_header(
        rows, REQUIRED_COLUMNS, OPTIONAL_COLUMNS, ROSTER_COLUMN_ALIASES
    )
    records = data_rows(rows, header_index)
    if not records:
        raise BadRequestException("The roster has no employee records")
    if len(records) > max_rows:
        raise BadRequestException(f"The roster can hold at most {max_rows} employees")

    issues = IssueCollector(max_errors)
    employees: list[RosterRow] = []
    first_row_by_code: dict[str, int] = {}
    for record in records:
        code = normalize_code(record.value(columns, RosterColumn.EMP_CODE.value))
        name = clean_name(record.value(columns, RosterColumn.NAME.value))
        manager = clean_name(record.value(columns, RosterColumn.MANAGER_NAME.value))
        base = clean_name(record.value(columns, RosterColumn.BASE_LOCATION.value))
        office = clean_name(record.value(columns, RosterColumn.OFFICE_LOCATION.value))
        row_valid = True
        if not code:
            issues.add(record.number, RosterColumn.EMP_CODE.value, "Employee code is required")
            row_valid = False
        if not name:
            issues.add(record.number, RosterColumn.NAME.value, "Employee name is required")
            row_valid = False
        for column, text in (
            (RosterColumn.EMP_CODE, code),
            (RosterColumn.NAME, name),
            (RosterColumn.MANAGER_NAME, manager),
            (RosterColumn.BASE_LOCATION, base),
            (RosterColumn.OFFICE_LOCATION, office),
        ):
            if len(text) > TEXT_LIMITS[column]:
                issues.add(
                    record.number,
                    column.value,
                    f"Keep this under {TEXT_LIMITS[column]} characters",
                )
                row_valid = False
        weekdays: list[bool] = []
        for column in DAY_COLUMNS:
            value = cell_text(record.value(columns, column.value)).lower()
            if value not in OFFICE_DAY_YES_VALUES and value not in OFFICE_DAY_NO_VALUES:
                issues.add(record.number, column.value, "Use Yes or No, or leave the cell blank")
                row_valid = False
            weekdays.append(value in OFFICE_DAY_YES_VALUES)
        if code and code in first_row_by_code:
            issues.add(
                record.number,
                RosterColumn.EMP_CODE.value,
                f"Employee code {code} is also on row {first_row_by_code[code]}",
            )
            continue
        if code:
            first_row_by_code[code] = record.number
        if row_valid:
            employees.append(
                RosterRow(
                    employee_code=code,
                    employee_name=name,
                    manager_name=manager or None,
                    base_location=base,
                    office_location=office,
                    weekdays=(weekdays[0], weekdays[1], weekdays[2], weekdays[3], weekdays[4]),
                )
            )
    return ParsedRoster(
        employees=employees,
        errors=issues.items,
        error_count=issues.count,
        warnings=manager_warnings(employees),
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
    fields: list[RosterField] = []
    if before.employee_name != after.employee_name:
        fields.append(RosterField.EMPLOYEE_NAME)
    if before.manager_name != after.manager_name:
        fields.append(RosterField.MANAGER_NAME)
    if before.base_location != after.base_location:
        fields.append(RosterField.BASE_LOCATION)
    if before.office_location != after.office_location:
        fields.append(RosterField.OFFICE_LOCATION)
    if before.weekdays != after.weekdays:
        fields.append(RosterField.OFFICE_DAYS)
    return fields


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
        ),
        ("10003", "Priya Bose", "", "Kolkata", "Kolkata Office", "Yes", "Yes", "Yes", "Yes", "Yes"),
    ),
)
