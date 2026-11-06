from enum import Enum


class SortOrder(str, Enum):
    LATEST = "latest"
    OLDEST = "oldest"
    A_TO_Z = "a_to_z"
    Z_TO_A = "z_to_a"


class Weekday(str, Enum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


class AuditAction(str, Enum):
    ROSTER_VERSION_CREATED = "roster_version_created"
    ROSTER_DUPLICATE_SKIPPED = "roster_duplicate_skipped"
    PUNCH_IMPORT_COMPLETED = "punch_import_completed"
    PUNCH_FILE_DUPLICATE_SKIPPED = "punch_file_duplicate_skipped"
    PUNCH_IMPORT_BLOCKED = "punch_import_blocked"
    HOLIDAY_CREATED = "holiday_created"
    HOLIDAY_DELETED = "holiday_deleted"
    REPORT_SAVED = "report_saved"
    REVIEW_UPDATED = "review_updated"
    REPORT_EXPORTED = "report_exported"
    REMARK_KEYWORD_CREATED = "remark_keyword_created"
    REMARK_KEYWORD_UPDATED = "remark_keyword_updated"
    REMARK_KEYWORD_DELETED = "remark_keyword_deleted"
    REMARK_OVERRIDE_SAVED = "remark_override_saved"
    MANAGER_PACKS_EXPORTED = "manager_packs_exported"
    ACTIONS_IMPORTED = "actions_imported"


class AuditEntity(str, Enum):
    ROSTER_VERSION = "roster_version"
    PUNCH_IMPORT = "punch_import"
    HOLIDAY = "holiday"
    REPORT = "report"
    REMARK = "remark"


WEEKDAYS = tuple(Weekday)
OFFICE_WEEKDAYS = WEEKDAYS[:5]
UNASSIGNED_MANAGER = "Unassigned"
EMPLOYEE_CODE_ALIASES = (
    "Emp Code",
    "Employee Code",
    "Employee ID",
    "Emp ID",
    "Employee Number",
    "Personnel Number",
    "Emp No",
    "Emp Number",
    "Employee No",
    "Empl ID",
    "Empl Code",
    "E Code",
    "EID",
    "Personnel No",
    "Personnel ID",
    "Personnel Code",
    "PERNR",
    "Worker ID",
    "Worker Code",
    "Associate ID",
    "Associate Code",
    "Resource ID",
    "Member ID",
    "Payroll ID",
    "Payroll Number",
    "HR ID",
    "HRMS ID",
)
EMPLOYEE_NAME_ALIASES = (
    "Name",
    "Employee Name",
    "Full Name",
    "Emp Name",
    "Empl Name",
    "Employee Full Name",
    "Personnel Name",
    "Associate Name",
    "Worker Name",
    "Resource Name",
    "Member Name",
    "Person Name",
    "Display Name",
)
