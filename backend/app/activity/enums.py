from enum import Enum


class ActivitySortBy(str, Enum):
    CREATED_AT = "created_at"
    ACTION = "action"
