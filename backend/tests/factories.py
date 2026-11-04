import csv
import io
from datetime import date, datetime, time
from typing import Any

import httpx
from openpyxl import Workbook

from app.common.spreadsheet import CSV_CONTENT_TYPE, XLSX_CONTENT_TYPE

ROSTER_HEADERS = [
    "Emp Code",
    "Name",
    "Manager Name",
    "Base Location",
    "Office Location",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
]
PUNCH_HEADERS = ["EmployeeCode", "EmployeeName", "Cardno", "AttDate", "FirstPunch", "EndPunch"]
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday")

WEEK_START = date(2026, 9, 7)
WEEK_END = date(2026, 9, 13)
MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY = (
    date(2026, 9, day) for day in range(7, 14)
)


def roster_row(
    code: object,
    name: str,
    manager: str | None = "Manager One",
    days: tuple[str, ...] = DAY_NAMES,
    base: str = "Kolkata",
    office: str = "Kolkata Office",
) -> list[object]:
    return [
        code,
        name,
        manager,
        base,
        office,
        *("Yes" if day in days else None for day in DAY_NAMES),
    ]


def punch_row(
    code: object,
    day: date,
    first: str | None = "09:00:00",
    last: str | None = "18:00:00",
    name: str = "Card Holder",
) -> list[object]:
    return [
        code,
        name,
        4273886,
        datetime.combine(day, time()),
        datetime.combine(day, time.fromisoformat(first)) if first else None,
        datetime.combine(day, time.fromisoformat(last)) if last else None,
    ]


# openpyxl stamps the save time into the file, so equal rows must reuse their bytes to hash alike.
_XLSX_CACHE: dict[str, bytes] = {}


def xlsx_bytes(rows: list[list[object]], title_rows: int = 0) -> bytes:
    key = repr((rows, title_rows))
    if key not in _XLSX_CACHE:
        _XLSX_CACHE[key] = build_xlsx(rows, title_rows)
    return _XLSX_CACHE[key]


def build_xlsx(rows: list[list[object]], title_rows: int) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for index in range(title_rows):
        sheet.append([f"Report title line {index + 1}"])
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def csv_bytes(rows: list[list[object]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return buffer.getvalue().encode("utf-8")


def roster_file(rows: list[list[object]]) -> bytes:
    return xlsx_bytes([ROSTER_HEADERS, *rows])


def punch_file(rows: list[list[object]]) -> bytes:
    return xlsx_bytes([PUNCH_HEADERS, *rows])


def sheet(
    data: bytes, file_name: str = "upload.xlsx", content_type: str = XLSX_CONTENT_TYPE
) -> dict[str, tuple[str, bytes, str]]:
    return {"file": (file_name, data, content_type)}


def default_roster() -> list[list[object]]:
    return [
        roster_row(10001, "Employee One", "Manager One", ("monday", "wednesday")),
        roster_row(10002, "Employee Two", "Manager One", ("tuesday", "thursday")),
        roster_row(10003, "Employee Three", "Manager Two"),
        roster_row(10004, "Employee Four", "Manager Two", ()),
        roster_row(10005, "Employee Five", None, ("friday",)),
    ]


def default_punches() -> list[list[object]]:
    return [
        punch_row(10001, MONDAY, "09:05:00", "18:10:00"),
        punch_row(10001, SATURDAY, "10:00:00", "12:00:00"),
        punch_row(10002, TUESDAY),
        punch_row(10002, THURSDAY, "09:30:00", "09:30:00"),
        punch_row(10004, MONDAY),
        punch_row(10005, FRIDAY, "08:55:00", None),
        *(punch_row(70002, day, name="Security Staff") for day in (MONDAY, TUESDAY, SUNDAY)),
    ]


async def save_roster(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    rows: list[list[object]] | None = None,
    effective_from: date = date(2026, 9, 1),
    file_name: str = "roster.xlsx",
) -> httpx.Response:
    return await client.post(
        "/api/roster/versions",
        data={"effective_from": effective_from.isoformat()},
        files=sheet(roster_file(rows if rows is not None else default_roster()), file_name),
        headers=headers,
    )


async def import_punches(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    rows: list[list[object]] | None = None,
    file_name: str = "punches.xlsx",
) -> httpx.Response:
    return await client.post(
        "/api/punches/imports",
        files=sheet(punch_file(rows if rows is not None else default_punches()), file_name),
        headers=headers,
    )


async def seed_week(client: httpx.AsyncClient, headers: dict[str, str]) -> dict[str, Any]:
    roster = await save_roster(client, headers)
    assert roster.status_code == 201, roster.text
    punches = await import_punches(client, headers)
    assert punches.status_code == 201, punches.text
    return {"roster": roster.json()["data"], "punches": punches.json()["data"]}


def week_params(**extra: object) -> dict[str, object]:
    return {"date_from": WEEK_START.isoformat(), "date_to": WEEK_END.isoformat(), **extra}


CSV_TYPE = CSV_CONTENT_TYPE
XLSX_TYPE = XLSX_CONTENT_TYPE


def csv_sections(data: bytes) -> dict[str, list[list[str]]]:
    sections: dict[str, list[list[str]]] = {}
    current: list[list[str]] = []
    starts_section = True
    for row in csv.reader(io.StringIO(data.decode("utf-8-sig"))):
        if not row:
            starts_section = True
        elif starts_section:
            current = sections.setdefault(row[0], [])
            starts_section = False
        else:
            current.append(row)
    return sections
