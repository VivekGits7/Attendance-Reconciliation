import uuid
from datetime import date

from app.auth import User
from app.common.audit import record_event
from app.common.enums import AuditAction, AuditEntity, SortOrder
from app.database import transaction
from app.error import BadRequestException, ConflictException, NotFoundException
from app.holiday.enums import HolidaySortBy
from app.holiday.model import Holiday
from app.holiday.schemas import HolidayCreateRequest, HolidayData


def holiday_data(holiday: Holiday) -> HolidayData:
    return HolidayData.model_validate(holiday.to_public_dict())


async def list_holidays(
    year: int | None,
    date_from: date | None,
    date_to: date | None,
    search: str | None,
    sort_by: HolidaySortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[HolidayData], int]:
    if date_from and date_to and date_from > date_to:
        raise BadRequestException("date_from must be on or before date_to")
    holidays, total = await Holiday.search(
        year, date_from, date_to, search, sort_by, sort_order, limit, offset
    )
    return [holiday_data(holiday) for holiday in holidays], total


async def create_holiday(user: User, request: HolidayCreateRequest) -> HolidayData:
    actor = uuid.UUID(str(user.user_id))
    async with transaction() as connection:
        holiday = await Holiday.create(connection, request.holiday_date, request.description, actor)
        if holiday is None:
            raise ConflictException(
                "A holiday already exists on that date. Remove it first to change its name"
            )
        await record_event(
            AuditAction.HOLIDAY_CREATED,
            AuditEntity.HOLIDAY,
            actor,
            entity_id=holiday.holiday_id,  # type: ignore[arg-type]
            details={"holiday_date": request.holiday_date, "description": request.description},
            connection=connection,
        )
    return holiday_data(holiday)


async def delete_holiday(user: User, holiday_id: uuid.UUID) -> None:
    actor = uuid.UUID(str(user.user_id))
    holiday = await Holiday.find_by_id(holiday_id)
    if holiday is None:
        raise NotFoundException("Holiday not found")
    async with transaction() as connection:
        if not await holiday.delete(connection):
            raise NotFoundException("Holiday not found")
        await record_event(
            AuditAction.HOLIDAY_DELETED,
            AuditEntity.HOLIDAY,
            actor,
            entity_id=holiday_id,
            details={"holiday_date": holiday.holiday_date, "description": holiday.description},
            connection=connection,
        )


async def holidays_between(date_from: date, date_to: date) -> list[tuple[date, str]]:
    return [
        (holiday.holiday_date, str(holiday.description))  # type: ignore[misc]
        for holiday in await Holiday.between(date_from, date_to)
    ]
