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


class AuditEntity(str, Enum):
    ROSTER_VERSION = "roster_version"
    PUNCH_IMPORT = "punch_import"
    HOLIDAY = "holiday"
    REPORT = "report"


WEEKDAYS = tuple(Weekday)
OFFICE_WEEKDAYS = WEEKDAYS[:5]
UNASSIGNED_MANAGER = "Unassigned"
