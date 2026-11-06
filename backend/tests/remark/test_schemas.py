from datetime import date

import pytest
from pydantic import ValidationError

from app.remark.enums import RemarkCategory
from app.remark.schemas import (
    RemarkKeywordCreateRequest,
    RemarkKeywordUpdateRequest,
    RemarkOverrideRequest,
)


class TestKeywordRequests:
    def test_keyword_spaces_are_cleaned(self) -> None:
        request = RemarkKeywordCreateRequest(keyword="  client   site ", category="onsite")

        assert request.keyword == "client site"

    @pytest.mark.parametrize(
        "keyword,category",
        [("!!!", "leave"), ("   ", "leave"), ("HPL", "not_excused"), ("HPL", "nonsense")],
    )
    def test_invalid_keywords_are_rejected(self, keyword: str, category: str) -> None:
        with pytest.raises(ValidationError):
            RemarkKeywordCreateRequest(keyword=keyword, category=category)

    def test_update_needs_a_change(self) -> None:
        with pytest.raises(ValidationError):
            RemarkKeywordUpdateRequest()

    def test_update_accepts_either_field(self) -> None:
        assert RemarkKeywordUpdateRequest(keyword=" HPL ").keyword == "HPL"
        assert RemarkKeywordUpdateRequest(category="other").category == RemarkCategory.OTHER

    def test_update_rejects_not_excused(self) -> None:
        with pytest.raises(ValidationError):
            RemarkKeywordUpdateRequest(category="not_excused")


class TestOverrideRequest:
    def test_month_and_code_are_normalised(self) -> None:
        request = RemarkOverrideRequest(
            roster_month="2026-11-20", employee_code=" ab1 ", category="leave"
        )

        assert request.roster_month == date(2026, 11, 1)
        assert request.employee_code == "AB1"
        assert request.excused_dates is None

    @pytest.mark.parametrize(
        "changes",
        [
            {"category": "flag_only"},
            {"category": "not_excused", "excused_dates": ["2026-11-03"]},
            {"category": "leave", "excused_dates": ["2026-12-03"]},
            {"category": "leave", "excused_dates": []},
            {"category": "leave", "employee_code": "   "},
        ],
    )
    def test_invalid_decisions_are_rejected(self, changes: dict) -> None:
        body = {"roster_month": "2026-11-01", "employee_code": "1", **changes}

        with pytest.raises(ValidationError):
            RemarkOverrideRequest(**body)
