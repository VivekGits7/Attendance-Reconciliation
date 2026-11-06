from enum import Enum


class Finding(str, Enum):
    ALL_RECORDED = "all_recorded"
    SOME_MISSED = "some_missed"
    ABSENT_ALL_DAYS = "absent_all_days"
    NOT_SCHEDULED = "not_scheduled"


class DayStatus(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    NOT_SCHEDULED = "not_scheduled"
    HOLIDAY = "holiday"
    WEEKEND = "weekend"
    NOT_ON_ROSTER = "not_on_roster"
    EXCUSED = "excused"
    UNROSTERED_PRESENT = "unrostered_present"


class ExceptionType(str, Enum):
    ROSTERED_ABSENT = "rostered_absent"
    UNROSTERED_PRESENCE = "unrostered_presence"
    LOW_COMPLIANCE = "low_compliance"
    REPEAT = "repeat"
    ROSTER_GAP = "roster_gap"
    REMARK_REVIEW = "remark_review"


class ActionStatus(str, Enum):
    OPEN = "open"
    DONE = "done"


class ReportEmployeeSortBy(str, Enum):
    EMPLOYEE_CODE = "employee_code"
    EMPLOYEE_NAME = "employee_name"
    MANAGER_NAME = "manager_name"
    COMPLIANCE = "compliance"
    MISSED_DAYS = "missed_days"
    EXCEPTIONS = "exceptions"


class ManagerSortBy(str, Enum):
    MANAGER_NAME = "manager_name"
    COMPLIANCE = "compliance"
    EMPLOYEES = "employees"
    ABSENT_DAYS = "absent_days"


class SavedReportSortBy(str, Enum):
    CREATED_AT = "created_at"
    DATE_FROM = "date_from"


class ExportFormat(str, Enum):
    PDF = "pdf"
    XLSX = "xlsx"
    CSV = "csv"


class TrendView(str, Enum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class ExportView(str, Enum):
    FULL = "full"
    LEADER_SUMMARY = "leader_summary"


class ImportSource(str, Enum):
    ROSTER = "roster"
    PUNCHES = "punches"


FINDING_LABELS = {
    Finding.ALL_RECORDED: "All days recorded",
    Finding.SOME_MISSED: "Missed days",
    Finding.ABSENT_ALL_DAYS: "Absent on all expected days",
    Finding.NOT_SCHEDULED: "Not scheduled",
}
EXCEPTION_LABELS = {
    ExceptionType.ROSTERED_ABSENT: "Rostered but absent",
    ExceptionType.UNROSTERED_PRESENCE: "Unrostered presence",
    ExceptionType.LOW_COMPLIANCE: "Low compliance",
    ExceptionType.REPEAT: "Repeat non-compliance",
    ExceptionType.ROSTER_GAP: "Roster gap",
    ExceptionType.REMARK_REVIEW: "Remark review",
}
ACTIONABLE_EXCEPTIONS = frozenset(
    {ExceptionType.ROSTERED_ABSENT, ExceptionType.LOW_COMPLIANCE, ExceptionType.REPEAT}
)
