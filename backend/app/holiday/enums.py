from enum import Enum


class HolidaySortBy(str, Enum):
    HOLIDAY_DATE = "holiday_date"
    CREATED_AT = "created_at"
