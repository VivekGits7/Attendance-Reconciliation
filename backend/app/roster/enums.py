from enum import Enum

from app.common.enums import EMPLOYEE_CODE_ALIASES, EMPLOYEE_NAME_ALIASES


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
    LEADER = "Leader"
    DEPARTMENT = "Department"
    CATEGORY = "Category"
    BUSINESS_UNIT = "BU"
    LEVEL = "Level"
    REMARKS = "Remarks"


class RosterField(str, Enum):
    EMPLOYEE_NAME = "employee_name"
    MANAGER_NAME = "manager_name"
    BASE_LOCATION = "base_location"
    OFFICE_LOCATION = "office_location"
    OFFICE_DAYS = "office_days"
    LEADER = "leader"
    DEPARTMENT = "department"
    CATEGORY = "category"
    BUSINESS_UNIT = "business_unit"
    LEVEL = "level"
    REMARKS = "remarks"


DAY_COLUMNS = (
    RosterColumn.MONDAY,
    RosterColumn.TUESDAY,
    RosterColumn.WEDNESDAY,
    RosterColumn.THURSDAY,
    RosterColumn.FRIDAY,
)
DAY_SHORT_NAMES = {
    RosterColumn.MONDAY: ("Mon",),
    RosterColumn.TUESDAY: ("Tue", "Tues"),
    RosterColumn.WEDNESDAY: ("Wed", "Weds"),
    RosterColumn.THURSDAY: ("Thu", "Thur", "Thurs"),
    RosterColumn.FRIDAY: ("Fri",),
}
DAY_SUFFIXES = ("Present", "Attendance", "Status", "WFO", "Office", "In Office")
ROSTER_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    RosterColumn.EMP_CODE.value: EMPLOYEE_CODE_ALIASES,
    RosterColumn.NAME.value: EMPLOYEE_NAME_ALIASES,
    RosterColumn.MANAGER_NAME.value: (
        "Reporting Manager",
        "Reporting Manager Name",
        "Manager",
        "Mgr",
        "Mgr Name",
        "Manager Full Name",
        "Line Manager",
        "Line Manager Name",
        "Direct Manager",
        "Immediate Manager",
        "People Manager",
        "Functional Manager",
        "Supervisor",
        "Supervisor Name",
        "Reports To",
        "Reporting To",
        "Reporting Head",
        "Reporting Officer",
        "Team Lead",
        "Team Lead Name",
        "TL",
        "TL Name",
        "Lead Name",
    ),
    RosterColumn.BASE_LOCATION.value: (
        "Employee Location",
        "Emp Location",
        "Home Location",
        "Base",
        "Base City",
        "Base Office",
        "Base Site",
        "Base Branch",
        "City",
        "Home City",
        "Posted Location",
        "Posting Location",
        "Primary Location",
    ),
    RosterColumn.OFFICE_LOCATION.value: (
        "Work Location",
        "Location",
        "Office",
        "Office Name",
        "Office City",
        "Office Site",
        "Office Branch",
        "Work Site",
        "Work Office",
        "Workplace",
        "Site",
        "Site Location",
        "Branch",
        "Branch Location",
        "Assigned Office",
        "Seat Location",
        "Attendance Location",
    ),
    RosterColumn.LEADER.value: ("Leader Name", "Business Leader"),
    RosterColumn.DEPARTMENT.value: ("Dept", "Dept Name", "Department Name"),
    RosterColumn.CATEGORY.value: ("Employee Category", "Resource Category"),
    RosterColumn.BUSINESS_UNIT.value: ("Business Unit", "BU Name", "Business Unit Name"),
    RosterColumn.LEVEL.value: ("Employee Level", "Grade", "Band"),
    RosterColumn.REMARKS.value: ("Remark", "Comments", "Notes"),
    **{
        day.value: (
            *DAY_SHORT_NAMES[day],
            *(
                f"{name} {suffix}"
                for name in (day.value, *DAY_SHORT_NAMES[day])
                for suffix in DAY_SUFFIXES
            ),
        )
        for day in DAY_COLUMNS
    },
}
