from enum import Enum


class RemarkCategory(str, Enum):
    LEAVE = "leave"
    REMOTE = "remote"
    ONSITE = "onsite"
    NOTICE_PERIOD = "notice_period"
    OTHER = "other"
    FLAG_ONLY = "flag_only"
    NOT_EXCUSED = "not_excused"


class RemarkSortBy(str, Enum):
    EMPLOYEE_CODE = "employee_code"
    EMPLOYEE_NAME = "employee_name"
    MANAGER_NAME = "manager_name"
    EXCUSED_DAYS = "excused_days"


class RemarkReviewReason(str, Enum):
    UNRECOGNIZED = "unrecognized"
    FLAG_ONLY = "flag_only"
    UNDATED_LEAVE = "undated_leave"
    UNREADABLE_DATES = "unreadable_dates"
