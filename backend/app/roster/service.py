import json
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from fastapi import UploadFile

from app.auth import User
from app.common.audit import record_event
from app.common.dates import local_today
from app.common.enums import AuditAction, AuditEntity, SortOrder, Weekday
from app.common.schemas import FileIssueData
from app.common.spreadsheet import (
    FileIssue,
    UploadedSheet,
    file_sha256,
    read_sheets,
    read_upload,
    rows_workbook,
    stored_upload,
)
from app.config import settings
from app.database import transaction
from app.error import BadRequestException, DatabaseException, NotFoundException
from app.roster.enums import RosterEmployeeSortBy, RosterManagerSortBy, RosterVersionSortBy
from app.roster.model import RosterEmployee, RosterVersion
from app.roster.schemas import (
    RosterChangeData,
    RosterChangedEmployeeData,
    RosterChangesData,
    RosterEmployeeData,
    RosterEmployeesData,
    RosterManagerItem,
    RosterPreviewData,
    RosterVersionData,
    RosterVersionListItem,
)
from app.roster.utils import (
    ROSTER_TEMPLATE,
    ParsedRoster,
    RosterRow,
    RosterSnapshot,
    UploadIssue,
    manager_count,
    parse_roster,
    plan_changes,
    upload_row,
)


@dataclass
class LoadedRoster:
    file_name: str
    file_hash: str
    data: bytes
    parsed: ParsedRoster


def employee_data(row: RosterRow) -> RosterEmployeeData:
    return RosterEmployeeData(
        employee_code=row.employee_code,
        employee_name=row.employee_name,
        manager_name=row.manager_name,
        base_location=row.base_location,
        office_location=row.office_location,
        office_days=row.office_days,
        leader=row.leader,
        department=row.department,
        category=row.category,
        business_unit=row.business_unit,
        level=row.level,
        remarks=row.remarks,
        source_sheet=row.source_sheet,
    )


def user_uuid(user: User) -> uuid.UUID:
    return uuid.UUID(str(user.user_id))


async def load_roster_file(file: UploadFile) -> LoadedRoster:
    uploaded = await read_upload(file, settings.MAX_IMPORT_BYTES)
    parsed = parse_roster(
        read_sheets(uploaded.data, uploaded.content_type),
        settings.MAX_IMPORT_ROWS,
        settings.MAX_IMPORT_ERRORS,
    )
    return LoadedRoster(
        file_name=uploaded.file_name,
        file_hash=file_sha256(uploaded.data),
        data=uploaded.data,
        parsed=parsed,
    )


async def preview_roster(file: UploadFile, effective_from: date) -> RosterPreviewData:
    loaded = await load_roster_file(file)
    employees = loaded.parsed.employees
    duplicate = await RosterVersion.find_by_file(effective_from, loaded.file_hash)
    baseline = await RosterVersion.find_effective_on(effective_from)
    baseline_rows = (
        await RosterEmployee.for_version(baseline.roster_version_id)  # type: ignore[arg-type]
        if baseline
        else []
    )
    changes = plan_changes(baseline_rows, employees)
    return RosterPreviewData(
        file_name=loaded.file_name,
        effective_from=effective_from,
        can_save=bool(employees),
        duplicate=duplicate is not None,
        employee_count=len(employees),
        manager_count=manager_count(employees),
        not_scheduled_count=sum(1 for row in employees if not any(row.weekdays)),
        error_count=loaded.parsed.error_count,
        errors=[FileIssueData(**vars(issue)) for issue in loaded.parsed.errors],
        warning_count=loaded.parsed.warning_count,
        warnings=[FileIssueData(**vars(issue)) for issue in loaded.parsed.warnings],
        changes=RosterChangesData(
            baseline_version_id=str(baseline.roster_version_id) if baseline else None,
            added=[
                RosterChangeData(employee_code=row.employee_code, employee_name=row.employee_name)
                for row in changes.added
            ],
            removed=[
                RosterChangeData(employee_code=row.employee_code, employee_name=row.employee_name)
                for row in changes.removed
            ],
            changed=[
                RosterChangedEmployeeData(
                    employee_code=row.employee_code,
                    employee_name=row.employee_name,
                    fields=fields,
                )
                for row, fields in changes.changed
            ],
        ),
        employees=[employee_data(row) for row in employees],
    )


def version_data(version: RosterVersion, duplicate: bool) -> RosterVersionData:
    return RosterVersionData(
        roster_version_id=str(version.roster_version_id),
        effective_from=version.effective_from,  # type: ignore[arg-type]
        file_name=str(version.file_name),
        employee_count=int(str(version.employee_count)),
        manager_count=int(str(version.manager_count)),
        duplicate=duplicate,
        created_at=version.created_at,  # type: ignore[arg-type]
    )


async def save_roster(
    user: User, file: UploadFile, effective_from: date
) -> tuple[RosterVersionData, bool]:
    loaded = await load_roster_file(file)
    employees = loaded.parsed.employees
    if not employees:
        raise BadRequestException("This roster has no usable rows. Fix the rows in the preview")
    actor = user_uuid(user)
    async with transaction() as connection:
        version = await RosterVersion.create(
            connection,
            effective_from,
            loaded.file_name,
            loaded.file_hash,
            len(employees),
            manager_count(employees),
            [*loaded.parsed.errors, *loaded.parsed.warnings],
            actor,
        )
        if version is None:
            await record_event(
                AuditAction.ROSTER_DUPLICATE_SKIPPED,
                AuditEntity.ROSTER_VERSION,
                actor,
                details={"file_name": loaded.file_name, "effective_from": effective_from},
                connection=connection,
            )
        else:
            await RosterEmployee.bulk_create(
                connection,
                version.roster_version_id,  # type: ignore[arg-type]
                employees,
            )
            await RosterVersion.save_file(
                connection,
                version.roster_version_id,  # type: ignore[arg-type]
                loaded.data,
            )
            await record_event(
                AuditAction.ROSTER_VERSION_CREATED,
                AuditEntity.ROSTER_VERSION,
                actor,
                entity_id=version.roster_version_id,  # type: ignore[arg-type]
                details={
                    "file_name": loaded.file_name,
                    "effective_from": effective_from,
                    "employee_count": len(employees),
                },
                connection=connection,
            )
    if version is not None:
        return version_data(version, duplicate=False), True
    existing = await RosterVersion.find_by_file(effective_from, loaded.file_hash)
    if existing is None:
        raise DatabaseException("Could not load the saved roster version")
    return version_data(existing, duplicate=True), False


async def version_file(roster_version_id: uuid.UUID) -> UploadedSheet:
    version = await RosterVersion.find_by_id(roster_version_id)
    if version is None:
        raise NotFoundException("Roster version not found")
    file_name = str(version.file_name)
    content = await RosterVersion.file_content(roster_version_id)
    if content is not None:
        return stored_upload(file_name, content)
    rows = await RosterEmployee.for_version(roster_version_id)
    return rows_workbook(ROSTER_TEMPLATE, file_name, [upload_row(row) for row in rows])


async def list_versions(
    date_from: date | None,
    date_to: date | None,
    search: str | None,
    sort_by: RosterVersionSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[RosterVersionListItem], int]:
    versions, total = await RosterVersion.search(
        date_from, date_to, search, sort_by, sort_order, limit, offset
    )
    current = await RosterVersion.find_effective_on(local_today())
    current_id = current.roster_version_id if current else None
    items = [
        RosterVersionListItem(
            roster_version_id=str(version.roster_version_id),
            effective_from=version.effective_from,  # type: ignore[arg-type]
            file_name=str(version.file_name),
            employee_count=int(str(version.employee_count)),
            manager_count=int(str(version.manager_count)),
            in_use_today=version.roster_version_id == current_id,
            created_by=str(version.created_by_name),
            created_at=version.created_at,  # type: ignore[arg-type]
        )
        for version in versions
    ]
    return items, total


async def resolve_version(as_of: date | None, roster_version_id: uuid.UUID | None) -> RosterVersion:
    if roster_version_id:
        version = await RosterVersion.find_by_id(roster_version_id)
        if not version:
            raise NotFoundException("Roster version not found")
        return version
    day = as_of or local_today()
    version = await RosterVersion.find_effective_on(day)
    if not version:
        raise NotFoundException(f"No roster is effective on {day.isoformat()}")
    return version


async def list_employees(
    as_of: date | None,
    roster_version_id: uuid.UUID | None,
    search: str | None,
    manager_name: str | None,
    office_day: Weekday | None,
    not_scheduled: bool | None,
    sort_by: RosterEmployeeSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[RosterEmployeesData, int]:
    version = await resolve_version(as_of, roster_version_id)
    rows, total = await RosterEmployee.search(
        version.roster_version_id,  # type: ignore[arg-type]
        search,
        manager_name,
        office_day,
        not_scheduled,
        sort_by,
        sort_order,
        limit,
        offset,
    )
    data = RosterEmployeesData(
        roster_version_id=str(version.roster_version_id),
        effective_from=version.effective_from,  # type: ignore[arg-type]
        employees=[employee_data(row) for row in rows],
    )
    return data, total


async def list_managers(
    as_of: date | None,
    date_from: date | None,
    date_to: date | None,
    search: str | None,
    sort_by: RosterManagerSortBy,
    sort_order: SortOrder,
    limit: int,
    offset: int,
) -> tuple[list[RosterManagerItem], int]:
    if (date_from is None) != (date_to is None):
        raise BadRequestException("Send both date_from and date_to, or neither")
    if date_from and date_to:
        if date_from > date_to:
            raise BadRequestException("date_from must be on or before date_to")
        versions = await RosterVersion.for_period(date_from, date_to)
    else:
        version = await RosterVersion.find_effective_on(as_of or local_today())
        versions = [version] if version else []
    if not versions:
        return [], 0
    managers, total = await RosterEmployee.managers(
        [version.roster_version_id for version in versions],  # type: ignore[misc]
        search,
        sort_by,
        sort_order,
        limit,
        offset,
    )
    return [
        RosterManagerItem(manager_name=name, employee_count=count) for name, count in managers
    ], total


async def upload_issues_between(date_from: date, date_to: date) -> list[UploadIssue]:
    issues: list[UploadIssue] = []
    for version in await RosterVersion.for_period(date_from, date_to):
        raw: Any = version.upload_issues
        for item in json.loads(raw) if isinstance(raw, str) else raw or []:
            issues.append(
                UploadIssue(
                    effective_from=version.effective_from,  # type: ignore[arg-type]
                    file_name=str(version.file_name),
                    issue=FileIssue(**item),
                )
            )
    return issues


async def roster_history(date_from: date, date_to: date) -> list[RosterSnapshot]:
    versions = await RosterVersion.for_period(date_from, date_to)
    return await RosterEmployee.snapshots(versions)
