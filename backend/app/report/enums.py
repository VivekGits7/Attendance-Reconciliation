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


class ReportEmployeeSortBy(str, Enum):
    EMPLOYEE_CODE = "employee_code"
    EMPLOYEE_NAME = "employee_name"
    MANAGER_NAME = "manager_name"
    COMPLIANCE = "compliance"
    MISSED_DAYS = "missed_days"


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


class ImportSource(str, Enum):
    ROSTER = "roster"
    PUNCHES = "punches"


FINDING_LABELS = {
    Finding.ALL_RECORDED: "All days recorded",
    Finding.SOME_MISSED: "Missed days",
    Finding.ABSENT_ALL_DAYS: "Absent on all expected days",
    Finding.NOT_SCHEDULED: "Not scheduled",
}
