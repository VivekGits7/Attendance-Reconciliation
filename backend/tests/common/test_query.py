from datetime import date

import pytest

from app.common.dates import iter_dates, last_complete_month, last_complete_week
from app.common.enums import SortOrder
from app.common.query import (
    SqlFilter,
    created_order,
    directional_order,
    is_descending,
    search_pattern,
)


def test_sql_filter_numbers_parameters_in_order() -> None:
    filters = SqlFilter()

    filters.add("a = {}", 1)
    filters.add("(b ILIKE {0} OR c ILIKE {0})", "%x%")
    placeholder = filters.param(10)

    assert filters.where() == "WHERE a = $1 AND (b ILIKE $2 OR c ILIKE $2)"
    assert placeholder == "$3"
    assert filters.args == [1, "%x%", 10]


def test_sql_filter_without_conditions_has_no_where() -> None:
    assert SqlFilter().where() == ""


@pytest.mark.parametrize(
    "sort_order,expected",
    [
        (SortOrder.LATEST, "t.created_at DESC, t.id"),
        (SortOrder.OLDEST, "t.created_at ASC, t.id"),
        (SortOrder.A_TO_Z, "t.name ASC NULLS LAST, t.id"),
        (SortOrder.Z_TO_A, "t.name DESC NULLS LAST, t.id"),
    ],
    ids=["latest", "oldest", "a_to_z", "z_to_a"],
)
def test_created_order_maps_every_sort_order(sort_order: SortOrder, expected: str) -> None:
    assert created_order("t.name", sort_order, "t.created_at", "t.id") == expected


def test_directional_order_treats_latest_as_descending() -> None:
    assert directional_order("name", SortOrder.LATEST, "id") == "name DESC NULLS LAST, id"
    assert directional_order("name", SortOrder.OLDEST, "id") == "name ASC NULLS LAST, id"
    assert is_descending(SortOrder.Z_TO_A)
    assert not is_descending(SortOrder.A_TO_Z)


def test_search_pattern_escapes_like_wildcards() -> None:
    assert search_pattern(" 50%_off\\ ") == "%50\\%\\_off\\\\%"
    assert search_pattern("   ") is None
    assert search_pattern(None) is None


@pytest.mark.parametrize(
    "today,expected",
    [
        (date(2026, 10, 9), (date(2026, 9, 28), date(2026, 10, 4))),
        (date(2026, 10, 5), (date(2026, 9, 28), date(2026, 10, 4))),
        (date(2026, 10, 11), (date(2026, 9, 28), date(2026, 10, 4))),
    ],
    ids=["friday", "monday", "sunday"],
)
def test_last_complete_week_is_previous_monday_to_sunday(
    today: date, expected: tuple[date, date]
) -> None:
    assert last_complete_week(today) == expected


@pytest.mark.parametrize(
    "today,expected",
    [
        (date(2026, 11, 5), (date(2026, 10, 1), date(2026, 10, 31))),
        (date(2026, 3, 1), (date(2026, 2, 1), date(2026, 2, 28))),
        (date(2027, 1, 31), (date(2026, 12, 1), date(2026, 12, 31))),
    ],
    ids=["mid_month", "first_day_and_february", "across_new_year"],
)
def test_last_complete_month(today: date, expected: tuple[date, date]) -> None:
    assert last_complete_month(today) == expected


def test_iter_dates_is_inclusive() -> None:
    assert list(iter_dates(date(2026, 9, 1), date(2026, 9, 3))) == [
        date(2026, 9, 1),
        date(2026, 9, 2),
        date(2026, 9, 3),
    ]
