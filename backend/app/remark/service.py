import uuid
from datetime import date

import asyncpg

from app.auth import User
from app.common.audit import record_event
from app.common.enums import UNASSIGNED_MANAGER, AuditAction, AuditEntity, SortOrder
from app.common.query import is_descending
from app.database import transaction
from app.error import ConflictException, NotFoundException
from app.remark.enums import RemarkCategory, RemarkSortBy
from app.remark.model import RemarkKeyword, RemarkOverride, RosterRemark
from app.remark.schemas import (
    RemarkItem,
    RemarkKeywordCreateRequest,
    RemarkKeywordData,
    RemarkKeywordUpdateRequest,
    RemarkOverrideRequest,
)
from app.remark.utils import KeywordRule, OverrideRule, classify_remark

DUPLICATE_KEYWORD = "That keyword already exists"


def keyword_data(keyword: RemarkKeyword) -> RemarkKeywordData:
    return RemarkKeywordData(
        remark_keyword_id=str(keyword.remark_keyword_id),
        keyword=str(keyword.keyword),
        category=RemarkCategory(str(keyword.category)),
        updated_at=keyword.updated_at,  # type: ignore[arg-type]
    )


def override_rule(override: RemarkOverride) -> OverrideRule:
    dates = override.excused_dates
    return OverrideRule(
        remark_text=str(override.remark_text),
        category=RemarkCategory(str(override.category)),
        excused_dates=None if dates is None else tuple(dates),  # type: ignore[arg-type]
    )


async def keyword_rules() -> list[KeywordRule]:
    return [
        KeywordRule(str(keyword.keyword), RemarkCategory(str(keyword.category)))
        for keyword in await RemarkKeyword.list_all()
    ]


async def overrides_for_months(months: list[date]) -> dict[tuple[date, str], OverrideRule]:
    overrides: dict[tuple[date, str], OverrideRule] = {}
    for month in months:
        for override in await RemarkOverride.for_month(month):
            overrides[(month, str(override.employee_code))] = override_rule(override)
    return overrides


async def list_keywords() -> list[RemarkKeywordData]:
    return [keyword_data(keyword) for keyword in await RemarkKeyword.list_all()]


async def create_keyword(user: User, request: RemarkKeywordCreateRequest) -> RemarkKeywordData:
    actor = uuid.UUID(str(user.user_id))
    async with transaction() as connection:
        keyword = await RemarkKeyword.create(connection, request.keyword, request.category)
        if keyword is None:
            raise ConflictException(DUPLICATE_KEYWORD)
        await record_event(
            AuditAction.REMARK_KEYWORD_CREATED,
            AuditEntity.REMARK,
            actor,
            entity_id=keyword.remark_keyword_id,  # type: ignore[arg-type]
            details={"keyword": request.keyword, "category": request.category.value},
            connection=connection,
        )
    return keyword_data(keyword)


async def update_keyword(
    user: User, remark_keyword_id: uuid.UUID, request: RemarkKeywordUpdateRequest
) -> RemarkKeywordData:
    actor = uuid.UUID(str(user.user_id))
    existing = await RemarkKeyword.find_by_id(remark_keyword_id)
    if existing is None:
        raise NotFoundException("Keyword not found")
    keyword_text = request.keyword or str(existing.keyword)
    category = request.category or RemarkCategory(str(existing.category))
    try:
        async with transaction() as connection:
            updated = await existing.update(connection, keyword_text, category)
            if updated is None:
                raise NotFoundException("Keyword not found")
            await record_event(
                AuditAction.REMARK_KEYWORD_UPDATED,
                AuditEntity.REMARK,
                actor,
                entity_id=remark_keyword_id,
                details={
                    "keyword": keyword_text,
                    "category": category.value,
                    "previous_keyword": existing.keyword,
                    "previous_category": existing.category,
                },
                connection=connection,
            )
    except asyncpg.UniqueViolationError as error:
        raise ConflictException(DUPLICATE_KEYWORD) from error
    return keyword_data(updated)


async def delete_keyword(user: User, remark_keyword_id: uuid.UUID) -> None:
    actor = uuid.UUID(str(user.user_id))
    existing = await RemarkKeyword.find_by_id(remark_keyword_id)
    if existing is None:
        raise NotFoundException("Keyword not found")
    async with transaction() as connection:
        if not await existing.delete(connection):
            raise NotFoundException("Keyword not found")
        await record_event(
            AuditAction.REMARK_KEYWORD_DELETED,
            AuditEntity.REMARK,
            actor,
            entity_id=remark_keyword_id,
            details={"keyword": existing.keyword, "category": existing.category},
            connection=connection,
        )


def remark_item(
    row: asyncpg.Record,
    rules: list[KeywordRule],
    roster_month: date,
    override: OverrideRule | None,
) -> RemarkItem:
    result = classify_remark(row["remarks"], rules, roster_month, override)
    return RemarkItem(
        employee_code=row["employee_code"],
        employee_name=row["employee_name"],
        manager_name=row["manager_name"] or UNASSIGNED_MANAGER,
        remark=row["remarks"],
        category=result.category,
        keyword=result.keyword,
        excused_dates=sorted(result.excused_dates),
        needs_review=result.review_reason is not None,
        review_reason=result.review_reason,
        overridden=result.overridden,
    )


async def list_remarks(
    roster_month: date,
    needs_review: bool | None,
    category: RemarkCategory | None,
    search: str | None,
    limit: int,
    offset: int,
    manager_name: str | None = None,
    sort_by: RemarkSortBy = RemarkSortBy.EMPLOYEE_CODE,
    sort_order: SortOrder = SortOrder.A_TO_Z,
) -> tuple[list[RemarkItem], int]:
    month = roster_month.replace(day=1)
    rules = await keyword_rules()
    overrides = await overrides_for_months([month])
    items = [
        remark_item(row, rules, month, overrides.get((month, row["employee_code"])))
        for row in await RosterRemark.for_month(month)
    ]
    if needs_review is not None:
        items = [item for item in items if item.needs_review == needs_review]
    if category is not None:
        items = [item for item in items if item.category == category]
    if manager_name and manager_name.strip():
        manager = manager_name.strip().casefold()
        items = [item for item in items if item.manager_name.casefold() == manager]
    if search and search.strip():
        needle = search.strip().casefold()
        items = [
            item
            for item in items
            if needle in item.employee_code.casefold()
            or needle in item.employee_name.casefold()
            or needle in item.remark.casefold()
        ]
    # Remarks are classified in Python, so they are sorted here; the code keeps ties stable.
    items.sort(key=lambda item: item.employee_code)
    items.sort(key=lambda item: sort_value(item, sort_by), reverse=is_descending(sort_order))
    return items[offset : offset + limit], len(items)


def sort_value(item: RemarkItem, sort_by: RemarkSortBy) -> str | int:
    if sort_by == RemarkSortBy.EXCUSED_DAYS:
        return len(item.excused_dates)
    return str(getattr(item, sort_by.value)).casefold()


async def save_override(user: User, request: RemarkOverrideRequest) -> RemarkItem:
    actor = uuid.UUID(str(user.user_id))
    rows = await RosterRemark.for_month(request.roster_month, request.employee_code)
    if not rows:
        raise NotFoundException("This employee has no remark in that month's roster")
    row = rows[0]
    async with transaction() as connection:
        override = await RemarkOverride.save(
            connection,
            request.roster_month,
            request.employee_code,
            row["remarks"],
            request.category,
            request.excused_dates,
            actor,
        )
        await record_event(
            AuditAction.REMARK_OVERRIDE_SAVED,
            AuditEntity.REMARK,
            actor,
            entity_id=override.remark_override_id,  # type: ignore[arg-type]
            employee_code=request.employee_code,
            details={
                "roster_month": request.roster_month,
                "remark": row["remarks"],
                "category": request.category.value,
                "excused_dates": request.excused_dates,
            },
            connection=connection,
        )
    return remark_item(row, await keyword_rules(), request.roster_month, override_rule(override))
