from datetime import date, datetime
from typing import Annotated

from fastapi import File, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.common.schemas import BaseResponse, FileIssueData, PaginatedResponse

IMPORT_ID_EXAMPLE = "1c6d0f9e-5b1a-4c55-9a43-6c1f1e2d7b10"

PunchFile = Annotated[UploadFile, File(description="Access card file, xlsx or csv")]


class PunchConflictData(BaseModel):
    employee_code: str = Field(description="Employee code", examples=["10001"])
    attendance_date: date = Field(description="Attendance date", examples=["2026-09-03"])
    saved_first: datetime | None = Field(description="First punch already saved")
    saved_last: datetime | None = Field(description="Last punch already saved")
    incoming_first: datetime | None = Field(description="First punch in the new file")
    incoming_last: datetime | None = Field(description="Last punch in the new file")


class UnmatchedPreviewItem(BaseModel):
    employee_code: str = Field(description="Code missing from the roster", examples=["70002"])
    card_name: str | None = Field(description="Name on the card file", examples=["Security Staff"])
    days: int = Field(description="Days with punches", examples=[25])


class RosterWithoutSwipesItem(BaseModel):
    employee_code: str = Field(description="Code on the roster", examples=["10004"])
    employee_name: str = Field(description="Name on the roster", examples=["Employee Four"])


class PunchPreviewData(BaseModel):
    file_name: str = Field(description="Uploaded file name", examples=["Access_Card_Data.xlsx"])
    can_import: bool = Field(
        description="Whether new or changed days can be saved", examples=[True]
    )
    duplicate_file: bool = Field(
        description="This exact file was imported before", examples=[False]
    )
    source_rows: int = Field(description="Data rows in the file", examples=[1889])
    records: int = Field(description="Employee days after merging", examples=[1889])
    merged_rows: int = Field(description="Rows folded into another row", examples=[0])
    date_from: date | None = Field(description="Earliest attendance date", examples=["2026-09-01"])
    date_to: date | None = Field(description="Latest attendance date", examples=["2026-09-25"])
    to_add: int = Field(description="Employee days missing from saved punches", examples=[1889])
    to_update: int = Field(description="Saved employee days with changed punch times", examples=[0])
    to_skip: int = Field(description="Identical days already saved", examples=[0])
    weekend_rows: int = Field(
        description="Saturday or Sunday days, ignored in reports", examples=[46]
    )
    single_punch_days: int = Field(description="Days with one punch, still present", examples=[42])
    error_count: int = Field(description="Total blocking errors found", examples=[0])
    errors: list[FileIssueData] = Field(description="Blocking problems, capped per preview")
    conflicts: list[PunchConflictData] = Field(
        description="Before and after times for pending updates"
    )
    unmatched: list[UnmatchedPreviewItem] = Field(description="Codes not on the roster")
    roster_without_swipes: list[RosterWithoutSwipesItem] = Field(
        description="Rostered employees with no swipe in this file"
    )


class PunchPreviewResponse(BaseResponse):
    data: PunchPreviewData = Field(description="Import preview")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Import preview ready",
                "data": {
                    "file_name": "Access_Card_Data.xlsx",
                    "can_import": True,
                    "duplicate_file": False,
                    "source_rows": 1889,
                    "records": 1889,
                    "merged_rows": 0,
                    "date_from": "2026-09-01",
                    "date_to": "2026-09-25",
                    "to_add": 1889,
                    "to_update": 0,
                    "to_skip": 0,
                    "weekend_rows": 46,
                    "single_punch_days": 42,
                    "error_count": 0,
                    "errors": [],
                    "conflicts": [],
                    "unmatched": [
                        {"employee_code": "70002", "card_name": "Security Staff", "days": 25}
                    ],
                    "roster_without_swipes": [
                        {"employee_code": "10004", "employee_name": "Employee Four"}
                    ],
                },
            }
        }
    )


class PunchImportData(BaseModel):
    punch_import_id: str = Field(description="Import id", examples=[IMPORT_ID_EXAMPLE])
    file_name: str = Field(description="Imported file name", examples=["Access_Card_Data.xlsx"])
    duplicate: bool = Field(description="True when the file was imported before", examples=[False])
    added: int = Field(
        description="Employee days saved or restored in this request", examples=[1889]
    )
    updated: int = Field(description="Existing employee days updated in this request", examples=[0])
    skipped: int = Field(description="Identical days skipped", examples=[0])
    date_from: date = Field(description="Earliest attendance date", examples=["2026-09-01"])
    date_to: date = Field(description="Latest attendance date", examples=["2026-09-25"])
    created_at: datetime = Field(description="When the import ran")


class PunchImportResponse(BaseResponse):
    data: PunchImportData = Field(description="Import result")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "1889 new records saved, 0 identical records skipped",
                "data": {
                    "punch_import_id": IMPORT_ID_EXAMPLE,
                    "file_name": "Access_Card_Data.xlsx",
                    "duplicate": False,
                    "added": 1889,
                    "updated": 0,
                    "skipped": 0,
                    "date_from": "2026-09-01",
                    "date_to": "2026-09-25",
                    "created_at": "2026-10-08T06:35:00Z",
                },
            }
        }
    )


class PunchImportListItem(BaseModel):
    punch_import_id: str = Field(description="Import id", examples=[IMPORT_ID_EXAMPLE])
    file_name: str = Field(description="Imported file name", examples=["Access_Card_Data.xlsx"])
    source_rows: int = Field(description="Data rows in the file", examples=[1889])
    added: int = Field(description="Employee days saved", examples=[1889])
    skipped: int = Field(description="Identical days skipped", examples=[0])
    date_from: date = Field(description="Earliest attendance date", examples=["2026-09-01"])
    date_to: date = Field(description="Latest attendance date", examples=["2026-09-25"])
    created_by: str = Field(description="Who ran the import", examples=["tcg hr"])
    created_at: datetime = Field(description="When the import ran")


class PunchImportListResponse(PaginatedResponse):
    data: list[PunchImportListItem] = Field(description="Imports")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Imports retrieved",
                "data": [
                    {
                        "punch_import_id": IMPORT_ID_EXAMPLE,
                        "file_name": "Access_Card_Data.xlsx",
                        "source_rows": 1889,
                        "added": 1889,
                        "skipped": 0,
                        "date_from": "2026-09-01",
                        "date_to": "2026-09-25",
                        "created_by": "tcg hr",
                        "created_at": "2026-10-08T06:35:00Z",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class PunchItem(BaseModel):
    punch_id: str = Field(description="Punch id", examples=["7f3e2a10-8c4b-4b8e-9d55-0a1b2c3d4e5f"])
    employee_code: str = Field(description="Employee code", examples=["10001"])
    attendance_date: date = Field(description="Attendance date", examples=["2026-09-03"])
    first_punch: datetime | None = Field(description="First punch time")
    last_punch: datetime | None = Field(description="Last punch time")
    punch_import_id: str = Field(description="Import that saved it", examples=[IMPORT_ID_EXAMPLE])


class PunchListResponse(PaginatedResponse):
    data: list[PunchItem] = Field(description="Punch records")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Punches retrieved",
                "data": [
                    {
                        "punch_id": "7f3e2a10-8c4b-4b8e-9d55-0a1b2c3d4e5f",
                        "employee_code": "10001",
                        "attendance_date": "2026-09-03",
                        "first_punch": "2026-09-03T09:10:00",
                        "last_punch": "2026-09-03T18:02:00",
                        "punch_import_id": IMPORT_ID_EXAMPLE,
                    }
                ],
                "total": 1889,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class UnmatchedItem(BaseModel):
    employee_code: str = Field(description="Code missing from the roster", examples=["70002"])
    card_name: str | None = Field(description="Name on the card file", examples=["Security Staff"])
    days: int = Field(description="Days with punches in the period", examples=[25])
    first_date: date = Field(description="First punch date", examples=["2026-09-01"])
    last_date: date = Field(description="Last punch date", examples=["2026-09-25"])


class UnmatchedListResponse(PaginatedResponse):
    data: list[UnmatchedItem] = Field(description="Unmatched codes")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Unmatched codes retrieved",
                "data": [
                    {
                        "employee_code": "70002",
                        "days": 25,
                        "first_date": "2026-09-01",
                        "last_date": "2026-09-25",
                    }
                ],
                "total": 131,
                "limit": 50,
                "offset": 0,
            }
        }
    )
