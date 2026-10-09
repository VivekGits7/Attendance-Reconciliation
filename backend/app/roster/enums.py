from enum import Enum


class RosterVersionSortBy(str, Enum):
    CREATED_AT = "created_at"
    EFFECTIVE_FROM = "effective_from"


class RosterEmployeeSortBy(str, Enum):
    EMPLOYEE_CODE = "employee_code"
    EMPLOYEE_NAME = "employee_name"
    MANAGER_NAME = "manager_name"


class RosterManagerSortBy(str, Enum):
    MANAGER_NAME = "manager_name"
    EMPLOYEE_COUNT = "employee_count"


class RosterColumn(str, Enum):
    EMP_CODE = "Emp Code"
    NAME = "Name"
    MANAGER_NAME = "Manager Name"
    BASE_LOCATION = "Base Location"
    OFFICE_LOCATION = "Office Location"
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"


class RosterField(str, Enum):
    EMPLOYEE_NAME = "employee_name"
    MANAGER_NAME = "manager_name"
    BASE_LOCATION = "base_location"
    OFFICE_LOCATION = "office_location"
    OFFICE_DAYS = "office_days"


DAY_COLUMNS = (
    RosterColumn.MONDAY,
    RosterColumn.TUESDAY,
    RosterColumn.WEDNESDAY,
    RosterColumn.THURSDAY,
    RosterColumn.FRIDAY,
)
