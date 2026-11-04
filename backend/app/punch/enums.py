from enum import Enum

from app.common.enums import EMPLOYEE_CODE_ALIASES, EMPLOYEE_NAME_ALIASES


class PunchImportSortBy(str, Enum):
    CREATED_AT = "created_at"
    DATE_FROM = "date_from"


class PunchSortBy(str, Enum):
    CREATED_AT = "created_at"
    ATTENDANCE_DATE = "attendance_date"
    EMPLOYEE_CODE = "employee_code"


class UnmatchedSortBy(str, Enum):
    EMPLOYEE_CODE = "employee_code"
    DAYS = "days"


class PunchColumn(str, Enum):
    EMPLOYEE_CODE = "EmployeeCode"
    EMPLOYEE_NAME = "EmployeeName"
    CARD_NO = "Cardno"
    ATT_DATE = "AttDate"
    FIRST_PUNCH = "FirstPunch"
    END_PUNCH = "EndPunch"


PUNCH_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    PunchColumn.EMPLOYEE_CODE.value: EMPLOYEE_CODE_ALIASES,
    PunchColumn.EMPLOYEE_NAME.value: EMPLOYEE_NAME_ALIASES,
    PunchColumn.ATT_DATE.value: (
        "Date",
        "Attendance Date",
        "Punch Date",
        "Swipe Date",
        "Log Date",
        "Entry Date",
        "Access Date",
        "Transaction Date",
        "Work Date",
        "Working Date",
        "Shift Date",
        "Day",
    ),
    PunchColumn.FIRST_PUNCH.value: (
        "First Punch Time",
        "First In",
        "First Swipe",
        "In",
        "In Time",
        "In Punch",
        "Time In",
        "Punch In",
        "Punch In Time",
        "Check In",
        "Check In Time",
        "Clock In",
        "Clock In Time",
        "Swipe In",
        "Entry Time",
        "Login Time",
        "Start Time",
        "Start Punch",
        "Arrival Time",
    ),
    PunchColumn.END_PUNCH.value: (
        "Last Punch",
        "Last Punch Time",
        "End Punch Time",
        "Last Out",
        "Last Swipe",
        "Out",
        "Out Time",
        "Out Punch",
        "Time Out",
        "Punch Out",
        "Punch Out Time",
        "Check Out",
        "Check Out Time",
        "Clock Out",
        "Clock Out Time",
        "Swipe Out",
        "Exit Time",
        "Logout Time",
        "End Time",
        "Departure Time",
    ),
}
