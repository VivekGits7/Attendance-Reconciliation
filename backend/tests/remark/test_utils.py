from datetime import date

import pytest

from app.remark.enums import RemarkCategory, RemarkReviewReason
from app.remark.utils import (
    KeywordRule,
    OverrideRule,
    classify_remark,
    matched_rules,
    normalize_remark,
    parse_remark_dates,
)

NOV = date(2026, 11, 1)
RULES = [
    *(
        KeywordRule(word, RemarkCategory.LEAVE)
        for word in ("leave", "PL", "CL", "SL", "vacation", "off")
    ),
    *(
        KeywordRule(word, RemarkCategory.REMOTE)
        for word in ("remote", "WFH", "work from home", "working from", "outside Kolkata")
    ),
    *(
        KeywordRule(word, RemarkCategory.ONSITE)
        for word in ("onsite", "on site", "deployed", "client site")
    ),
    *(
        KeywordRule(word, RemarkCategory.NOTICE_PERIOD)
        for word in ("notice period", "SNP", "serving notice", "last working day")
    ),
    *(
        KeywordRule(word, RemarkCategory.OTHER)
        for word in ("US timezone", "sabbatical", "maternity", "long leave")
    ),
    *(
        KeywordRule(word, RemarkCategory.FLAG_ONLY)
        for word in (
            "in office",
            "from office",
            "days per month",
            "will get approval",
            "approval from",
        )
    ),
]


def nov(*days: int) -> set[date]:
    return {date(2026, 11, day) for day in days}


class TestParseDates:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("3 Nov", nov(3)),
            ("3rd November", nov(3)),
            ("3 Nov 2026", nov(3)),
            ("Nov 3", nov(3)),
            ("Leave on 3-Nov", nov(3)),
            ("3-5 Nov", nov(3, 4, 5)),
            ("3 to 5 Nov", nov(3, 4, 5)),
            ("3–5 Nov", nov(3, 4, 5)),
            ("Nov 3-5", nov(3, 4, 5)),
            ("Leave 3-5", nov(3, 4, 5)),
            ("03/11/2026", nov(3)),
            ("03-11-2026", nov(3)),
            ("03.11.26", nov(3)),
            ("2026-11-03", nov(3)),
            ("03/11", nov(3)),
            ("03/11/2026 to 05/11/2026", nov(3, 4, 5)),
            ("till 10th", nov(*range(1, 11))),
            ("until 10 Nov", nov(*range(1, 11))),
            ("from 15 Nov", nov(*range(15, 31))),
            ("from 15th", nov(*range(15, 31))),
            ("from 3 till 5 Nov", nov(3, 4, 5)),
            ("from 3 Nov to 5 Nov", nov(3, 4, 5)),
            ("3, 5 & 7 Nov", nov(3, 5, 7)),
            ("3 and 5 Nov", nov(3, 5)),
            ("3 Nov, 5 Nov", nov(3, 5)),
            ("on 10th", nov(10)),
            ("LEAVE: 3 NOV", nov(3)),
        ],
    )
    def test_reads_common_patterns(self, text: str, expected: set[date]) -> None:
        assert parse_remark_dates(text, NOV) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "Remote: Bangalore",
            "in office 8 days per month",
            "8 to 10 days",
            "L3 grade",
            "leaves at 5:30",
            "after 8 pm",
            "US timezone",
            "Leave in November",
            "budget 2026",
        ],
    )
    def test_text_without_dates_returns_none(self, text: str) -> None:
        assert parse_remark_dates(text, NOV) is None

    def test_dates_in_another_month_are_kept_as_named(self) -> None:
        assert parse_remark_dates("Leave: 3 Dec", NOV) == {date(2026, 12, 3)}

    def test_range_can_start_in_the_month_before(self) -> None:
        dates = parse_remark_dates("28 Oct to 2 Nov", NOV)

        assert dates is not None
        assert min(dates) == date(2026, 10, 28)
        assert max(dates) == date(2026, 11, 2)
        assert len(dates) == 6

    def test_year_is_chosen_across_new_year(self) -> None:
        january = parse_remark_dates("28 Dec to 3 Jan", date(2027, 1, 1))
        december = parse_remark_dates("till 2 Jan", date(2026, 12, 1))

        assert january is not None
        assert min(january) == date(2026, 12, 28)
        assert max(january) == date(2027, 1, 3)
        assert december is not None
        assert min(december) == date(2026, 12, 1)
        assert max(december) == date(2027, 1, 2)

    def test_explicit_year_is_respected(self) -> None:
        assert parse_remark_dates("3 Nov 2025", NOV) == {date(2025, 11, 3)}

    def test_open_ended_dates_outside_the_month_excuse_nothing(self) -> None:
        assert parse_remark_dates("till 10 Oct", NOV) == set()
        assert parse_remark_dates("from 15 Dec", NOV) == set()

    @pytest.mark.parametrize(
        "text",
        ["31 Nov", "5 to 3 Nov", "32/11/2026", "03/13/2026", "1 Jan 2020 to 1 Jan 2030"],
    )
    def test_impossible_dates_raise(self, text: str) -> None:
        with pytest.raises(ValueError):
            parse_remark_dates(text, NOV)


class TestKeywordMatching:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("Work-from-home", "work from home"),
            ("U.S. Timezone!", "us timezone"),
            ("  Leave :  3-5 Nov ", "leave 3 5 nov"),
            ("Manager's OK", "managers ok"),
        ],
    )
    def test_normalize_ignores_case_and_punctuation(self, text: str, expected: str) -> None:
        assert normalize_remark(text) == expected

    @pytest.mark.parametrize(
        "text",
        ["in office", "the office", "offsite", "Cleave", "plan", "client", "clear"],
    )
    def test_short_keywords_match_whole_words_only(self, text: str) -> None:
        short = [rule for rule in RULES if rule.keyword in ("off", "leave", "PL", "CL", "SL")]

        assert matched_rules(text, short) == []

    def test_earliest_match_comes_first(self) -> None:
        matches = matched_rules("Remote then leave", RULES)

        assert [rule.keyword for rule in matches] == ["remote", "leave"]


class TestClassifyRemark:
    @pytest.mark.parametrize(
        "text,category,keyword,days",
        [
            ("Leave: 3-5 Nov", RemarkCategory.LEAVE, "leave", nov(3, 4, 5)),
            ("PL 3 Nov", RemarkCategory.LEAVE, "PL", nov(3)),
            ("day off on 10th", RemarkCategory.LEAVE, "off", nov(10)),
            ("WFH till 10th", RemarkCategory.REMOTE, "WFH", nov(*range(1, 11))),
            ("Serving notice from 15 Nov", RemarkCategory.NOTICE_PERIOD, "serving notice", None),
        ],
    )
    def test_dated_remarks_excuse_only_those_dates(
        self, text: str, category: RemarkCategory, keyword: str, days: set[date] | None
    ) -> None:
        result = classify_remark(text, RULES, NOV)

        assert result.category == category
        assert result.keyword == keyword
        assert result.excused_dates == (nov(*range(15, 31)) if days is None else days)
        assert result.review_reason is None

    @pytest.mark.parametrize(
        "text,category",
        [
            ("Remote: Bangalore", RemarkCategory.REMOTE),
            ("work-from-home", RemarkCategory.REMOTE),
            ("Working from Pune", RemarkCategory.REMOTE),
            ("Outside Kolkata", RemarkCategory.REMOTE),
            ("Onsite: HPL client", RemarkCategory.ONSITE),
            ("SNP", RemarkCategory.NOTICE_PERIOD),
            ("Last working day pending", RemarkCategory.NOTICE_PERIOD),
            ("U.S. timezone", RemarkCategory.OTHER),
            ("Maternity leave", RemarkCategory.OTHER),
            ("Long leave", RemarkCategory.OTHER),
        ],
    )
    def test_undated_non_leave_remarks_excuse_the_whole_month(
        self, text: str, category: RemarkCategory
    ) -> None:
        result = classify_remark(text, RULES, NOV)

        assert result.category == category
        assert result.excused_dates == nov(*range(1, 31))
        assert result.review_reason is None

    @pytest.mark.parametrize("text", ["Leave", "On leave", "PL", "vacation", "day off"])
    def test_undated_leave_goes_to_review(self, text: str) -> None:
        result = classify_remark(text, RULES, NOV)

        assert result.category == RemarkCategory.LEAVE
        assert result.excused_dates == frozenset()
        assert result.review_reason == RemarkReviewReason.UNDATED_LEAVE

    def test_mixed_undated_leave_and_remote_applies_the_exemption_and_shows_the_first(self) -> None:
        result = classify_remark("Leave, then remote", RULES, NOV)

        assert result.category == RemarkCategory.LEAVE
        assert result.excused_dates == nov(*range(1, 31))
        assert result.review_reason is None

    @pytest.mark.parametrize(
        "text",
        [
            "in office 8 days per month",
            "will get approval from Rahul",
            "Remote, in office 8 days per month",
            "Working from office",
            "Leave: 3 Nov, approval from Rahul",
        ],
    )
    def test_flag_only_beats_any_exemption(self, text: str) -> None:
        result = classify_remark(text, RULES, NOV)

        assert result.category == RemarkCategory.FLAG_ONLY
        assert result.excused_dates == frozenset()
        assert result.review_reason == RemarkReviewReason.FLAG_ONLY

    @pytest.mark.parametrize("text", ["Asked Rahul", "See email", "the office", "plan B"])
    def test_unrecognised_remarks_excuse_nothing(self, text: str) -> None:
        result = classify_remark(text, RULES, NOV)

        assert result.category is None
        assert result.excused_dates == frozenset()
        assert result.review_reason == RemarkReviewReason.UNRECOGNIZED

    def test_impossible_dates_go_to_review_instead_of_the_whole_month(self) -> None:
        result = classify_remark("Remote till 3 to 1 Nov", RULES, NOV)

        assert result.excused_dates == frozenset()
        assert result.review_reason == RemarkReviewReason.UNREADABLE_DATES

    def test_month_can_be_any_day_of_that_month(self) -> None:
        result = classify_remark("Remote", RULES, date(2026, 11, 17))

        assert result.excused_dates == nov(*range(1, 31))

    def test_no_keywords_means_everything_goes_to_review(self) -> None:
        assert classify_remark("Remote", [], NOV).review_reason == RemarkReviewReason.UNRECOGNIZED


class TestOverride:
    def test_override_can_excuse_named_dates(self) -> None:
        override = OverrideRule("Leave", RemarkCategory.LEAVE, (date(2026, 11, 3),))

        result = classify_remark("Leave", RULES, NOV, override)

        assert result.overridden is True
        assert result.excused_dates == nov(3)
        assert result.review_reason is None

    def test_override_without_dates_excuses_the_whole_month(self) -> None:
        override = OverrideRule("Asked Rahul", RemarkCategory.OTHER, None)

        result = classify_remark("Asked Rahul", RULES, NOV, override)

        assert result.category == RemarkCategory.OTHER
        assert result.excused_dates == nov(*range(1, 31))

    def test_override_can_reject_an_exemption(self) -> None:
        override = OverrideRule("Remote: Bangalore", RemarkCategory.NOT_EXCUSED, None)

        result = classify_remark("Remote: Bangalore", RULES, NOV, override)

        assert result.category == RemarkCategory.NOT_EXCUSED
        assert result.excused_dates == frozenset()
        assert result.review_reason is None

    def test_a_changed_remark_is_read_again(self) -> None:
        override = OverrideRule("Leave", RemarkCategory.LEAVE, (date(2026, 11, 3),))

        result = classify_remark("Remote", RULES, NOV, override)

        assert result.overridden is False
        assert result.category == RemarkCategory.REMOTE
