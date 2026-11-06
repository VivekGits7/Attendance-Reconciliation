from datetime import date, datetime
from typing import Annotated

from fastapi import File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.common.enums import Weekday
from app.common.schemas import BaseResponse, FileIssueData, PaginatedResponse
from app.roster.enums import RosterField

VERSION_ID_EXAMPLE = "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"
EMPLOYEE_EXAMPLE = {
    "employee_code": "10001",
    "employee_name": "Employee One",
    "manager_name": "Manager One",
    "base_location": "Kolkata",
    "office_location": "Kolkata Office",
    "office_days": ["tuesday", "thursday"],
    "leader": "Leader One",
    "department": "Engineering",
    "category": "Delivery",
    "business_unit": "Digital",
    "level": "L3",
    "remarks": "Leave: 3-5 Nov",
    "source_sheet": "Roster",
}


RosterFile = Annotated[UploadFile, File(description="Roster file, xlsx or csv")]
EffectiveFromForm = Annotated[
    date, Form(description="First day this roster applies", examples=["2026-09-01"])
]


class RosterEmployeeData(BaseModel):
    employee_code: str = Field(description="Normalised employee code", examples=["10001"])
    employee_name: str = Field(description="Employee name", examples=["Employee One"])
    manager_name: str | None = Field(description="L1 manager name", examples=["Manager One"])
    base_location: str | None = Field(description="Base location", examples=["Kolkata"])
    office_location: str | None = Field(description="Office location", examples=["Kolkata Office"])
    office_days: list[Weekday] = Field(
        description="Weekdays the employee is expected in office", examples=[["tuesday"]]
    )
    leader: str | None = Field(description="Leader name", examples=["Leader One"])
    department: str | None = Field(description="Department", examples=["Engineering"])
    category: str | None = Field(description="Employee category", examples=["Delivery"])
    business_unit: str | None = Field(description="Business unit", examples=["Digital"])
    level: str | None = Field(description="Level or grade", examples=["L3"])
    remarks: str | None = Field(description="Remark written by HR", examples=["Leave: 3-5 Nov"])
    source_sheet: str | None = Field(description="Sheet this row came from", examples=["Roster"])


class RosterChangeData(BaseModel):
    employee_code: str = Field(description="Normalised employee code", examples=["10001"])
    employee_name: str = Field(description="Employee name", examples=["Employee One"])


class RosterChangedEmployeeData(RosterChangeData):
    fields: list[RosterField] = Field(
        description="Roster fields that changed", examples=[["manager_name", "office_days"]]
    )


class RosterChangesData(BaseModel):
    baseline_version_id: str | None = Field(
        description="Roster version compared against", examples=[VERSION_ID_EXAMPLE]
    )
    added: list[RosterChangeData] = Field(description="Employees new to the roster")
    removed: list[RosterChangeData] = Field(description="Employees dropped from the roster")
    changed: list[RosterChangedEmployeeData] = Field(description="Employees with edits")


class RosterPreviewData(BaseModel):
    file_name: str = Field(description="Uploaded file name", examples=["Roster_2026_Kolkata.xlsx"])
    effective_from: date = Field(description="First day this roster applies")
    can_save: bool = Field(description="Whether the file has rows to save", examples=[True])
    duplicate: bool = Field(
        description="Same file is already saved for this date", examples=[False]
    )
    employee_count: int = Field(description="Valid employees in the file", examples=[156])
    manager_count: int = Field(description="Distinct managers in the file", examples=[43])
    not_scheduled_count: int = Field(description="Employees with no office days", examples=[18])
    error_count: int = Field(description="Rows left out of the roster", examples=[0])
    errors: list[FileIssueData] = Field(description="Why rows were left out, capped per preview")
    warning_count: int = Field(description="Kept rows worth checking", examples=[1])
    warnings: list[FileIssueData] = Field(description="Problems worth checking, capped per preview")
    changes: RosterChangesData = Field(description="Differences from the current roster")
    employees: list[RosterEmployeeData] = Field(description="Parsed employees")


class RosterPreviewResponse(BaseResponse):
    data: RosterPreviewData = Field(description="Roster preview")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Roster preview ready",
                "data": {
                    "file_name": "Roster_2026_Kolkata.xlsx",
                    "effective_from": "2026-09-01",
                    "can_save": True,
                    "duplicate": False,
                    "employee_count": 156,
                    "manager_count": 43,
                    "not_scheduled_count": 18,
                    "error_count": 0,
                    "errors": [],
                    "warning_count": 1,
                    "warnings": [
                        {
                            "row": None,
                            "column": "Manager Name",
                            "message": (
                                "These may be the same manager: Debabrata Ray, Ray Debabrata"
                            ),
                            "sheet": None,
                        }
                    ],
                    "changes": {
                        "baseline_version_id": VERSION_ID_EXAMPLE,
                        "added": [{"employee_code": "10003", "employee_name": "Employee Three"}],
                        "removed": [],
                        "changed": [
                            {
                                "employee_code": "10001",
                                "employee_name": "Employee One",
                                "fields": ["manager_name", "office_days"],
                            }
                        ],
                    },
                    "employees": [EMPLOYEE_EXAMPLE],
                },
            }
        }
    )


class RosterVersionData(BaseModel):
    roster_version_id: str = Field(description="Roster version id", examples=[VERSION_ID_EXAMPLE])
    effective_from: date = Field(description="First day this roster applies")
    file_name: str = Field(description="Source file name", examples=["Roster_2026_Kolkata.xlsx"])
    employee_count: int = Field(description="Employees in this version", examples=[156])
    manager_count: int = Field(description="Distinct managers in this version", examples=[43])
    duplicate: bool = Field(
        description="True when this file was already saved for the date", examples=[False]
    )
    created_at: datetime = Field(description="When the version was saved")


class RosterVersionResponse(BaseResponse):
    data: RosterVersionData = Field(description="Saved roster version")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Roster version saved",
                "data": {
                    "roster_version_id": VERSION_ID_EXAMPLE,
                    "effective_from": "2026-09-01",
                    "file_name": "Roster_2026_Kolkata.xlsx",
                    "employee_count": 156,
                    "manager_count": 43,
                    "duplicate": False,
                    "created_at": "2026-10-08T06:30:00Z",
                },
            }
        }
    )


class RosterVersionListItem(BaseModel):
    roster_version_id: str = Field(description="Roster version id", examples=[VERSION_ID_EXAMPLE])
    effective_from: date = Field(description="First day this roster applies")
    file_name: str = Field(description="Source file name", examples=["Roster_2026_Kolkata.xlsx"])
    employee_count: int = Field(description="Employees in this version", examples=[156])
    manager_count: int = Field(description="Distinct managers in this version", examples=[43])
    in_use_today: bool = Field(description="Whether today's reports use it", examples=[True])
    created_by: str = Field(description="Who saved the version", examples=["tcg hr"])
    created_at: datetime = Field(description="When the version was saved")


class RosterVersionListResponse(PaginatedResponse):
    data: list[RosterVersionListItem] = Field(description="Roster versions")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Roster versions retrieved",
                "data": [
                    {
                        "roster_version_id": VERSION_ID_EXAMPLE,
                        "effective_from": "2026-09-01",
                        "file_name": "Roster_2026_Kolkata.xlsx",
                        "employee_count": 156,
                        "manager_count": 43,
                        "in_use_today": True,
                        "created_by": "tcg hr",
                        "created_at": "2026-10-08T06:30:00Z",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class RosterEmployeesData(BaseModel):
    roster_version_id: str = Field(description="Roster version used", examples=[VERSION_ID_EXAMPLE])
    effective_from: date = Field(description="First day that version applies")
    employees: list[RosterEmployeeData] = Field(description="Employees on this page")


class RosterEmployeeListResponse(PaginatedResponse):
    data: RosterEmployeesData = Field(description="Roster employees")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Roster employees retrieved",
                "data": {
                    "roster_version_id": VERSION_ID_EXAMPLE,
                    "effective_from": "2026-09-01",
                    "employees": [EMPLOYEE_EXAMPLE],
                },
                "total": 156,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class RosterManagerItem(BaseModel):
    manager_name: str = Field(description="L1 manager name", examples=["Manager One"])
    employee_count: int = Field(description="Employees reporting to them", examples=[25])


class RosterManagerListResponse(PaginatedResponse):
    data: list[RosterManagerItem] = Field(description="Managers")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Managers retrieved",
                "data": [{"manager_name": "Manager One", "employee_count": 25}],
                "total": 43,
                "limit": 50,
                "offset": 0,
            }
        }
    )
