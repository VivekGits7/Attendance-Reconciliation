import re
from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from app.common.dates import iter_dates
from app.remark.enums import RemarkCategory, RemarkReviewReason

MONTH_NAME = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
MONTH_ABBREVIATIONS = (
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)
MONTH_NUMBERS = {name: number for number, name in enumerate(MONTH_ABBREVIATIONS, start=1)}
ISO_DATE_RE = re.compile(r"\b(?P<year>\d{4})-(?P<month>\d{1,2})-(?P<day>\d{1,2})\b")
DAY_FIRST_DATE_RE = re.compile(r"\b(?P<day>\d{1,2})[/.-](?P<month>\d{1,2})[/.-](?P<year>\d{2,4})\b")
ORDINAL = r"(?:st|nd|rd|th)"
OPTIONAL_YEAR = r"(?:[\s,]+(?P<year>\d{4}))?"
# A plain number is a day only when it is not a count or a clock time, like 8 days or 5:30.
PLAIN_DAY = (
    rf"(?P<day>\d{{1,2}}){ORDINAL}?\b(?![:.]\d)"
    r"(?!\s*(?:days?|weeks?|months?|hours?|hrs?|am|pm|times?)\b)"
)
DATE_FORMS = [
    r"(?P<day>\d{1,2})/(?P<month>\d{1,2})",
    rf"(?P<day>\d{{1,2}}){ORDINAL}?(?:\s+of)?[\s-]*(?P<name>{MONTH_NAME})\b{OPTIONAL_YEAR}",
    rf"(?P<name>{MONTH_NAME})\s+(?P<day>\d{{1,2}}){ORDINAL}?\b{OPTIONAL_YEAR}",
    PLAIN_DAY,
]
PARSED_FORMS = [re.compile(form) for form in DATE_FORMS]


def unnamed(pattern: str) -> str:
    return re.sub(r"\?P<\w+>", "?:", pattern)


DATE_TOKEN = rf"(?<![\w/.])(?:{'|'.join(unnamed(form) for form in DATE_FORMS)})"
DATED_TOKEN = rf"(?<![\w/.])(?:{'|'.join(unnamed(form) for form in DATE_FORMS[:-1])})"
RANGE_RE = re.compile(
    rf"(?P<start>{DATE_TOKEN})\s*(?:-|–|—|to\b|till\b|until\b|upto\b|up\s+to\b)\s*"
    rf"(?P<end>{DATE_TOKEN})"
)
LIST_RE = re.compile(
    rf"(?P<days>(?:\b\d{{1,2}}{ORDINAL}?\s*(?:,|&|and\b)\s*)+)"
    rf"(?P<last>\d{{1,2}}{ORDINAL}?(?:\s+of)?[\s-]*(?:{MONTH_NAME})\b(?:[\s,]+\d{{4}})?)"
)
UNTIL_RE = re.compile(rf"\b(?:till|until|upto|up\s+to)\s+(?P<end>{DATE_TOKEN})")
FROM_RE = re.compile(rf"\b(?:from|since|starting)\s+(?P<start>{DATE_TOKEN})")
SINGLE_RE = re.compile(rf"{DATED_TOKEN}|(?<![\w/.])\d{{1,2}}{ORDINAL}\b")
LONGEST_RANGE_DAYS = 366


@dataclass(frozen=True)
class KeywordRule:
    keyword: str
    category: RemarkCategory


@dataclass(frozen=True)
class OverrideRule:
    remark_text: str
    category: RemarkCategory
    excused_dates: tuple[date, ...] | None


@dataclass(frozen=True)
class RemarkResult:
    category: RemarkCategory | None
    keyword: str | None
    excused_dates: frozenset[date]
    review_reason: RemarkReviewReason | None = None
    overridden: bool = False


def month_days(month: date) -> set[date]:
    return set(iter_dates(month.replace(day=1), month_end(month)))


def month_end(month: date) -> date:
    return month.replace(day=monthrange(month.year, month.month)[1])


def nearest_year(month: date, month_number: int, day: int) -> date:
    candidate = date(month.year, month_number, day)
    if (candidate - month).days > 183:
        return date(month.year - 1, month_number, day)
    if (month - candidate).days > 183:
        return date(month.year + 1, month_number, day)
    return candidate


def token_date(token: str, month: date) -> tuple[date, bool]:
    """Return the date and whether the token named its own month."""
    for form in PARSED_FORMS:
        match = form.fullmatch(token.strip())
        if match is None:
            continue
        parts = match.groupdict()
        day = int(parts["day"])
        if parts.get("name"):
            month_number = MONTH_NUMBERS[parts["name"][:3]]
        elif parts.get("month"):
            month_number = int(parts["month"])
        else:
            return month.replace(day=day), False
        if parts.get("year"):
            return date(int(parts["year"]), month_number, day), True
        return nearest_year(month, month_number, day), True
    raise ValueError(f"Unreadable date: {token}")


def spell_full_date(match: re.Match[str]) -> str:
    year = int(match["year"])
    day = date(year + 2000 if year < 100 else year, int(match["month"]), int(match["day"]))
    return f"{day.day} {MONTH_ABBREVIATIONS[day.month - 1]} {day.year}"


def range_dates(start_token: str, end_token: str, month: date) -> set[date]:
    end, end_named = token_date(end_token, month)
    start, start_named = token_date(start_token, end.replace(day=1) if end_named else month)
    # Nov 3-5 names its month only on the first date, so the second date borrows it.
    if start_named and not end_named:
        end = token_date(end_token, start.replace(day=1))[0]
    if start > end or (end - start).days > LONGEST_RANGE_DAYS:
        raise ValueError(f"Unreadable date range: {start_token} to {end_token}")
    return set(iter_dates(start, end))


def parse_remark_dates(text: str, month: date) -> set[date] | None:
    """Return the dates a remark names, or None when it names no dates."""
    month = month.replace(day=1)
    # Spelling full dates out first stops 03-11-2026 being read as the range 3 to 11.
    remaining = DAY_FIRST_DATE_RE.sub(
        spell_full_date, ISO_DATE_RE.sub(spell_full_date, text.casefold())
    )
    days: set[date] = set()
    found = False

    def on_range(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        days.update(range_dates(match["start"], match["end"], month))
        return " "

    def on_list(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        last = token_date(match["last"], month)[0]
        for day in re.findall(r"\d{1,2}", match["days"]):
            days.add(last.replace(day=int(day)))
        days.add(last)
        return " "

    def on_until(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        days.update(iter_dates(month, token_date(match["end"], month)[0]))
        return " "

    def on_from(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        days.update(iter_dates(token_date(match["start"], month)[0], month_end(month)))
        return " "

    def on_single(match: re.Match[str]) -> str:
        nonlocal found
        found = True
        days.add(token_date(match[0], month)[0])
        return " "

    for pattern, handler in (
        (RANGE_RE, on_range),
        (LIST_RE, on_list),
        (UNTIL_RE, on_until),
        (FROM_RE, on_from),
        (SINGLE_RE, on_single),
    ):
        remaining = pattern.sub(handler, remaining)
    return days if found else None


def normalize_remark(text: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", re.sub(r"[.']", "", text.casefold())).split())


def matched_rules(text: str, rules: Iterable[KeywordRule]) -> list[KeywordRule]:
    padded = f" {normalize_remark(text)} "
    found: list[tuple[int, int, KeywordRule]] = []
    for rule in rules:
        keyword = normalize_remark(rule.keyword)
        # The spaces make this a whole word match, so off never matches office.
        position = padded.find(f" {keyword} ")
        if keyword and position >= 0:
            found.append((position, -len(keyword), rule))
    return [item[2] for item in sorted(found, key=lambda item: item[:2])]


def classify_remark(
    text: str,
    rules: Iterable[KeywordRule],
    month: date,
    override: OverrideRule | None = None,
) -> RemarkResult:
    month = month.replace(day=1)
    # An override only holds for the remark HR saw, so a changed remark is read again.
    if override is not None and override.remark_text == text:
        if override.category == RemarkCategory.NOT_EXCUSED:
            dates: set[date] = set()
        elif override.excused_dates is None:
            dates = month_days(month)
        else:
            dates = set(override.excused_dates)
        return RemarkResult(override.category, None, frozenset(dates), overridden=True)

    matches = matched_rules(text, rules)
    if not matches:
        return RemarkResult(None, None, frozenset(), RemarkReviewReason.UNRECOGNIZED)
    for rule in matches:
        if rule.category == RemarkCategory.FLAG_ONLY:
            return RemarkResult(
                rule.category, rule.keyword, frozenset(), RemarkReviewReason.FLAG_ONLY
            )

    first = matches[0]
    try:
        named_dates = parse_remark_dates(text, month)
    except ValueError:
        return RemarkResult(
            first.category, first.keyword, frozenset(), RemarkReviewReason.UNREADABLE_DATES
        )
    if named_dates is not None:
        return RemarkResult(first.category, first.keyword, frozenset(named_dates))
    if all(rule.category == RemarkCategory.LEAVE for rule in matches):
        return RemarkResult(
            first.category, first.keyword, frozenset(), RemarkReviewReason.UNDATED_LEAVE
        )
    return RemarkResult(first.category, first.keyword, frozenset(month_days(month)))
