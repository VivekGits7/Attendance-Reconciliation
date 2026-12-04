import uuid
from dataclasses import dataclass
from datetime import date, datetime

from fastapi import UploadFile

from app.auth import User
from app.common.audit import record_event
from app.common.enums import AuditAction, AuditEntity, SortOrder
from app.common.schemas import FileIssueData
from app.common.spreadsheet import (
    UploadedSheet,
    file_sha256,
    read_rows,
    read_upload,
    rows_workbook,
    stored_upload,
)
from app.config import settings
from app.database import transaction
from app.error import BadRequestException, NotFoundException
from app.punch.enums import PunchImportSortBy, PunchSortBy, UnmatchedSortBy
from app.punch.model import Punch, PunchImport
from app.punch.schemas import (
    PunchConflictData,
    PunchImportData,
    PunchImportListItem,
    PunchItem,
    PunchPreviewData,
    RosterWithoutSwipesItem,
    UnmatchedItem,
    UnmatchedPreviewItem,
)
from app.punch.utils import PUNCH_TEMPLATE, ParsedPunches, parse_punches, plan_import

PUNCH_IMPORT_LOCK_KEY = 8142031


@dataclass
class LoadedPunches:
    file_name: str
    file_hash: str
    data: bytes
    parsed: ParsedPunches


def user_uuid(user: User) -> uuid.UUID:
    return uuid.UUID(str(user.user_id))


async def ensure_roster_exists() -> None:
    if not await Punch.roster_exists():
        raise BadRequestException("Save a roster before uploading access card data")


async def load_punch_file(file: UploadFile) -> LoadedPunches:
    uploaded = await read_upload(file, settings.MAX_IMPORT_BYTES)
    parsed = parse_punches(
        read_rows(uploaded.data, uploaded.content_type),
        settings.MAX_IMPORT_ROWS,
        settings.MAX_IMPORT_ERRORS,
    )
    return LoadedPunches(
        file_name=uploaded.file_name,
        file_hash=file_sha256(uploaded.data),
        data=uploaded.data,
        parsed=parsed,
    )


async def preview_punches(file: UploadFile) -> PunchPreviewData:
    await ensure_roster_exists()
    loaded = await load_punch_file(file)
    parsed = loaded.parsed
    duplicate = await PunchImport.find_by_hash(loaded.file_hash)
    plan = plan_import(await Punch.saved_times(parsed.records), parsed.records)
    off_roster = await Punch.off_roster_days(parsed.records)
    unmatched_days: dict[str, int] = {}
    for code, _ in off_roster:
        unmatched_days[code] = unmatched_days.get(code, 0) + 1
    return PunchPreviewData(
        file_name=loaded.file_name,
        can_import=(
            parsed.error_count == 0
            and (duplicate is None or bool(plan.to_add) or bool(plan.to_update))
        ),
        duplicate_file=duplicate is not None,
        source_rows=parsed.source_rows,
        records=len(parsed.records),
        merged_rows=parsed.merged_rows,
        date_from=parsed.date_from,
        date_to=parsed.date_to,
        to_add=len(plan.to_add),
        to_update=len(plan.to_update),
        to_skip=plan.skipped,
        weekend_rows=sum(1 for record in parsed.records if record.attendance_date.weekday() >= 5),
        single_punch_days=sum(1 for record in parsed.records if record.single_punch),
        error_count=parsed.error_count,
        errors=[FileIssueData(**vars(issue)) for issue in parsed.errors],
        conflicts=[PunchConflictData(**vars(conflict)) for conflict in plan.conflicts],
        unmatched=[
            UnmatchedPreviewItem(
                employee_code=code, card_name=parsed.card_names.get(code), days=days
            )
            for code, days in sorted(unmatched_days.items())
        ],
        roster_without_swipes=[
            RosterWithoutSwipesItem(
                employee_code=row["employee_code"], employee_name=row["employee_name"]
            )
            for row in await Punch.roster_without_punches(parsed.records)
        ],
    )


async def import_punches(user: User, file: UploadFile) -> tuple[PunchImportData, bool]:
    await ensure_roster_exists()
    loaded = await load_punch_file(file)
    parsed = loaded.parsed
    if parsed.error_count:
        raise BadRequestException("Fix the file errors shown in the preview before importing")
    actor = user_uuid(user)
    date_from = parsed.date_from
    date_to = parsed.date_to
    if date_from is None or date_to is None:
        raise BadRequestException("The access card file has no valid records")
    async with transaction() as connection:
        await connection.execute("SELECT pg_advisory_xact_lock($1)", PUNCH_IMPORT_LOCK_KEY)
        duplicate = await PunchImport.find_by_hash(loaded.file_hash, connection)
        plan = plan_import(await Punch.saved_times(parsed.records, connection), parsed.records)
        if duplicate is not None and not plan.to_add and not plan.to_update:
            await record_event(
                AuditAction.PUNCH_FILE_DUPLICATE_SKIPPED,
                AuditEntity.PUNCH_IMPORT,
                actor,
                entity_id=duplicate.punch_import_id,  # type: ignore[arg-type]
                details={"file_name": loaded.file_name},
                connection=connection,
            )
            result = import_data(duplicate, True, 0, plan.skipped)
        else:
            punch_import = duplicate
            if punch_import is None:
                punch_import = await PunchImport.create(
                    connection,
                    loaded.file_name,
                    loaded.file_hash,
                    parsed.source_rows,
                    len(plan.to_add),
                    plan.skipped,
                    date_from,
                    date_to,
                    actor,
                )
                await PunchImport.save_file(
                    connection,
                    punch_import.punch_import_id,  # type: ignore[arg-type]
                    loaded.data,
                )
            added = await Punch.bulk_create(
                connection,
                punch_import.punch_import_id,  # type: ignore[arg-type]
                plan.to_add,
            )
            updated = await Punch.bulk_update(
                connection,
                punch_import.punch_import_id,  # type: ignore[arg-type]
                plan.to_update,
            )
            await record_event(
                AuditAction.PUNCH_IMPORT_COMPLETED,
                AuditEntity.PUNCH_IMPORT,
                actor,
                entity_id=punch_import.punch_import_id,  # type: ignore[arg-type]
                details={
                    "file_name": loaded.file_name,
                    "added": added,
                    "updated": updated,
                    "skipped": plan.skipped,
                    "date_from": date_from,
                    "date_to": date_to,
                    "restored": duplicate is not None,
                },
                connection=connection,
            )
            result = import_data(punch_import, duplicate is not None, added, plan.skipped, updated)
    return result, duplicate is None


async def import_file(punch_import_id: uuid.UUID) -> UploadedSheet:
    punch_import = await PunchImport.find_by_id(punch_import_id)
    if punch_import is None:
        raise NotFoundException("Swipe upload not found")
    file_name = str(punch_import.file_name)
    content = await PunchImport.file_content(punch_import_id)
    if content is not None:
        return stored_upload(file_name, content)
    rows = await Punch.upload_rows(punch_import_id)
    return rows_workbook(PUNCH_TEMPLATE, file_name, rows)


def import_data(
    punch_import: PunchImport, duplicate: bool, added: int, skipped: int, updated: int = 0
) -> PunchImportData:
    return PunchImportData(
        punch_import_id=str(punch_import.punch_import_id),
        file_name=str(punch_import.file_name),
        duplicate=duplicate,
        added=added,
        updated=updated,
        skipped=skipped,
        date_from=punch_import.date_from,  # type: ignore[arg-type]
        date_to=punch_import.date_to,  # type: ignore[arg-type]
        created_at=punch_import.created_at,  # type: ignore[arg-type]
    )


async def list_imports(
    date_from: date | None,
    date_to: date | None,
    search: str | None,
    sort_by: PunchImportSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[PunchImportListItem], int]:
    imports, total = await PunchImport.search(
        date_from, date_to, search, sort_by, sort_order, limit, offset
    )
    return [
        PunchImportListItem(
            punch_import_id=str(item.punch_import_id),
            file_name=str(item.file_name),
            source_rows=int(str(item.source_rows)),
            added=int(str(item.added_count)),
            skipped=int(str(item.skipped_count)),
            date_from=item.date_from,  # type: ignore[arg-type]
            date_to=item.date_to,  # type: ignore[arg-type]
            created_by=str(item.created_by_name),
            created_at=item.created_at,  # type: ignore[arg-type]
        )
        for item in imports
    ], total


def ensure_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise BadRequestException("date_from must be on or before date_to")


async def list_punches(
    employee_code: str | None,
    date_from: date | None,
    date_to: date | None,
    punch_import_id: uuid.UUID | None,
    unmatched_only: bool,
    search: str | None,
    sort_by: PunchSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[PunchItem], int]:
    ensure_range(date_from, date_to)
    rows, total = await Punch.search(
        employee_code,
        date_from,
        date_to,
        punch_import_id,
        unmatched_only,
        search,
        sort_by,
        sort_order,
        limit,
        offset,
    )
    return [
        PunchItem(
            punch_id=str(row["punch_id"]),
            employee_code=row["employee_code"],
            attendance_date=row["attendance_date"],
            first_punch=row["first_punch"],
            last_punch=row["last_punch"],
            punch_import_id=str(row["punch_import_id"]),
        )
        for row in rows
    ], total


async def list_unmatched(
    date_from: date,
    date_to: date,
    search: str | None,
    sort_by: UnmatchedSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[UnmatchedItem], int]:
    ensure_range(date_from, date_to)
    rows, total = await Punch.unmatched_summary(
        date_from, date_to, search, sort_by, sort_order, limit, offset
    )
    return [
        UnmatchedItem(
            employee_code=row["employee_code"],
            card_name=row["card_name"],
            days=int(row["days"]),
            first_date=row["first_date"],
            last_date=row["last_date"],
        )
        for row in rows
    ], total


async def punch_days_between(date_from: date, date_to: date) -> set[tuple[str, date]]:
    return await Punch.days_between(date_from, date_to)


async def card_names_between(date_from: date, date_to: date) -> dict[str, str]:
    return await Punch.card_names_between(date_from, date_to)


async def punch_times_between(
    date_from: date, date_to: date
) -> dict[str, dict[date, tuple[datetime | None, datetime | None]]]:
    return await Punch.times_between(date_from, date_to)


async def punch_times_for(
    employee_code: str, date_from: date, date_to: date
) -> dict[date, tuple[datetime | None, datetime | None]]:
    return await Punch.times_for(employee_code, date_from, date_to)
