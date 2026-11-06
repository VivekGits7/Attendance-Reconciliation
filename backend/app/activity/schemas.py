from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.common.enums import AuditAction, AuditEntity
from app.common.schemas import PaginatedResponse


class ActivityDetails(BaseModel):
    file_name: str | None = Field(
        default=None, description="File involved", examples=["Access_Card_Data.xlsx"]
    )
    effective_from: date | None = Field(default=None, description="Roster effective date")
    employee_count: int | None = Field(default=None, description="Employees saved", examples=[156])
    added: int | None = Field(default=None, description="Punch days saved", examples=[1889])
    updated: int | None = Field(default=None, description="Punch days updated", examples=[0])
    skipped: int | None = Field(default=None, description="Identical days skipped", examples=[0])
    conflicts: int | None = Field(
        default=None, description="Conflicting days found", examples=[None]
    )
    date_from: date | None = Field(default=None, description="Period or file start")
    date_to: date | None = Field(default=None, description="Period or file end")
    holiday_date: date | None = Field(default=None, description="Holiday date")
    description: str | None = Field(default=None, description="Holiday name", examples=[None])
    label: str | None = Field(default=None, description="Saved report label", examples=[None])
    reviewed: bool | None = Field(default=None, description="New review state", examples=[None])
    previous_reviewed: bool | None = Field(
        default=None, description="Review state before the change", examples=[None]
    )
    note: str | None = Field(default=None, description="Review note", examples=[None])
    format: str | None = Field(default=None, description="Export format", examples=[None])
    manager_name: str | None = Field(default=None, description="Export manager", examples=[None])
    view: str | None = Field(default=None, description="Export view", examples=[None])
    keyword: str | None = Field(default=None, description="Remark keyword", examples=[None])
    previous_keyword: str | None = Field(
        default=None, description="Remark keyword before the change", examples=[None]
    )
    category: str | None = Field(default=None, description="Remark category", examples=[None])
    previous_category: str | None = Field(
        default=None, description="Remark category before the change", examples=[None]
    )
    remark: str | None = Field(default=None, description="Remark decided on", examples=[None])
    roster_month: date | None = Field(default=None, description="Roster month of the remark")
    excused_dates: list[date] | None = Field(
        default=None, description="Days HR excused, empty means whole month", examples=[None]
    )
    managers: int | None = Field(default=None, description="Manager packs built", examples=[None])
    files: int | None = Field(default=None, description="Filled packs uploaded", examples=[None])


class ActivityItem(BaseModel):
    audit_event_id: str = Field(
        description="Event id", examples=["8e9f0a1b-2c3d-4e5f-8a6b-7c8d9e0f1a2b"]
    )
    action: AuditAction = Field(description="What happened", examples=["punch_import_completed"])
    entity_type: AuditEntity = Field(description="Kind of record", examples=["punch_import"])
    entity_id: str | None = Field(
        description="Record id", examples=["1c6d0f9e-5b1a-4c55-9a43-6c1f1e2d7b10"]
    )
    employee_code: str | None = Field(description="Employee involved", examples=[None])
    actor: str | None = Field(description="Who did it", examples=["tcg hr"])
    details: ActivityDetails = Field(description="Event details")
    created_at: datetime = Field(description="When it happened")


class ActivityListResponse(PaginatedResponse):
    data: list[ActivityItem] = Field(description="Activity events")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Activity retrieved",
                "data": [
                    {
                        "audit_event_id": "8e9f0a1b-2c3d-4e5f-8a6b-7c8d9e0f1a2b",
                        "action": "punch_import_completed",
                        "entity_type": "punch_import",
                        "entity_id": "1c6d0f9e-5b1a-4c55-9a43-6c1f1e2d7b10",
                        "employee_code": None,
                        "actor": "tcg hr",
                        "details": {
                            "file_name": "Access_Card_Data.xlsx",
                            "added": 1889,
                            "updated": 0,
                            "skipped": 0,
                            "date_from": "2026-09-01",
                            "date_to": "2026-09-25",
                        },
                        "created_at": "2026-10-08T06:35:00Z",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )
