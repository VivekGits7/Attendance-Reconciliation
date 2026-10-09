from enum import Enum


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
