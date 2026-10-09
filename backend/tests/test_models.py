import uuid
from datetime import date

import asyncpg
import httpx
import pytest
from pydantic import ValidationError

from app.auth.model import User
from app.auth.schemas import validate_password
from app.holiday.model import Holiday
from app.punch.model import Punch, PunchImport
from app.report.schemas import SaveReportRequest
from app.roster.model import RosterEmployee, RosterVersion
from tests.factories import save_roster, seed_week


async def test_roster_and_punch_models_serialise(
    client: httpx.AsyncClient, auth_headers: dict
) -> None:
    seeded = await seed_week(client, auth_headers)
    version = await RosterVersion.find_by_id(uuid.UUID(seeded["roster"]["roster_version_id"]))
    punch_import = await PunchImport.find_by_hash("0" * 64)
    imports, _ = await PunchImport.search(None, None, None, *_import_sort())

    assert version is not None
    assert "file_hash" in version.to_dict()
    assert "file_hash" not in version.to_public_dict()
    assert punch_import is None
    assert "file_hash" not in imports[0].to_public_dict()
    assert imports[0].to_dict()["source_rows"] == 9


def _import_sort():
    from app.common.enums import SortOrder
    from app.punch.enums import PunchImportSortBy

    return PunchImportSortBy.CREATED_AT, SortOrder.LATEST, 10, 0


async def test_holiday_model_serialises(client: httpx.AsyncClient, auth_headers: dict) -> None:
    created = await client.post(
        "/api/holidays",
        json={"holiday_date": "2026-10-20", "description": "Office holiday"},
        headers=auth_headers,
    )
    holiday = await Holiday.find_by_id(uuid.UUID(created.json()["data"]["holiday_id"]))

    assert holiday is not None
    assert holiday.to_dict()["holiday_date"] == date(2026, 10, 20)
    assert "created_by" not in holiday.to_public_dict()


async def test_empty_inputs_short_circuit(db_conn: asyncpg.Connection) -> None:
    assert await Punch.saved_times([]) == {}
    assert await Punch.bulk_create(db_conn, uuid.uuid4(), []) == 0
    assert await Punch.bulk_update(db_conn, uuid.uuid4(), []) == 0
    assert await Punch.off_roster_days([]) == set()
    assert await RosterEmployee.snapshots([]) == []


async def test_user_model_helpers(hr_user: User, db_conn: asyncpg.Connection) -> None:
    hr_user.full_name = "Renamed Admin"

    assert await hr_user.save() is True
    stored = await User.find_by_email("tcg.hr@example.com")
    assert stored is not None
    assert stored.full_name == "Renamed Admin"
    assert stored.to_dict()["email"] == "tcg.hr@example.com"
    assert "password_hash" not in stored.to_public_dict()
    assert await stored.delete() is True
    assert await User.find_by_email("tcg.hr@example.com") is None


async def test_roster_version_lookup_misses(client: httpx.AsyncClient, auth_headers: dict) -> None:
    await save_roster(client, auth_headers)

    assert await RosterVersion.find_by_id(uuid.uuid4()) is None
    assert await RosterVersion.find_effective_on(date(2020, 1, 1)) is None


def test_schema_validators() -> None:
    assert SaveReportRequest(date_from="2026-09-07", date_to="2026-09-13", label=None).label is None
    assert (
        SaveReportRequest(date_from="2026-09-07", date_to="2026-09-13", label="   ").label is None
    )
    with pytest.raises(ValidationError):
        SaveReportRequest(date_from="not-a-date", date_to="2026-09-13", label=None)


def test_password_rules() -> None:
    assert validate_password("SecurePass123") == "SecurePass123"
    with pytest.raises(ValueError):
        validate_password("nouppercase1")
    with pytest.raises(ValueError):
        validate_password("A1" + "a" * 80)
