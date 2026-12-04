import datetime as dt
import re
import uuid
from typing import Annotated, Any

from fastapi import File, UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.common.enums import SortOrder, Weekday
from app.common.schemas import BaseResponse, FileIssueData, PaginatedResponse
from app.remark import RemarkCategory, RemarkReviewReason
from app.report.enums import (
    ActionStatus,
    DayStatus,
    ExceptionType,
    ExportFormat,
    ExportView,
    Finding,
    ReportEmployeeSortBy,
    TrendView,
)

REPORT_ID_EXAMPLE = "2d4f6a8c-0e1f-4a2b-9c3d-4e5f6a7b8c9d"
# Screen state keys: period filters, employee table filters, and the Week or Month trend toggle.
VIEW_KEY_PATTERN = re.compile(r"(period|employees)\.[a-z_]{1,40}|trend")
VIEW_MAX_KEYS = 40
VIEW_VALUE_MAX_LENGTH = 500
VIEW_EXAMPLE: dict[str, Any] = {
    "period.leader": "Leader D",
    "employees.finding": "rostered_absent",
    "employees.action_status": "open",
    "employees.sort_by": "missed_days",
    "employees.sort_order": "z_to_a",
    "trend": "monthly",
}

ActionFiles = Annotated[
    list[UploadFile], File(description="Filled manager packs, one or more xlsx or csv files")
]


class ReportPeriodData(BaseModel):
    date_from: dt.date = Field(description="Period start", examples=["2026-09-01"])
    date_to: dt.date = Field(description="Period end", examples=["2026-09-07"])
    report_id: str | None = Field(description="Saved report id, null for live", examples=[None])
    label: str | None = Field(description="Saved report label", examples=[None])


class ExceptionCountsData(BaseModel):
    rostered_absent: int = Field(description="People with a missed rostered day", examples=[131])
    unrostered_presence: int = Field(description="People who swiped off roster", examples=[80])
    low_compliance: int = Field(description="People below the threshold", examples=[114])
    repeat: int = Field(description="People with repeat absence", examples=[104])
    roster_gap: int = Field(
        description="On the roster with no swipes, plus swipes with no roster row", examples=[163]
    )
    remark_review: int = Field(description="Remarks HR needs to check", examples=[0])


class ReportSummaryData(BaseModel):
    compliance: float | None = Field(description="Overall compliance percent", examples=[36.2])
    expected_days: int = Field(description="Expected office days", examples=[69])
    present_days: int = Field(description="Expected days with a punch", examples=[25])
    absent_days: int = Field(description="Expected days without a punch", examples=[44])
    excused_days: int = Field(description="Rostered days excused by a remark", examples=[6])
    extra_days: int = Field(description="Unrostered weekdays with a punch", examples=[12])
    employees: int = Field(description="Employees in the report", examples=[173])
    ranked_employees: int = Field(description="Employees with expected days", examples=[155])
    needs_attention: int = Field(description="Employees with missed days", examples=[44])
    absent_all_days: int = Field(description="Employees absent every expected day", examples=[30])
    not_scheduled: int = Field(description="Employees with no expected days", examples=[18])
    reviewed: int = Field(description="Employees marked reviewed, saved reports only", examples=[0])
    exceptions: int = Field(description="Exception tags across these employees", examples=[96])
    open_items: int = Field(description="Employees still waiting for an action", examples=[44])
    exception_counts: ExceptionCountsData = Field(description="People per exception type")


class RankedEmployeeData(BaseModel):
    rank: int = Field(description="Competition rank", examples=[1])
    employee_code: str = Field(description="Employee code", examples=["10001"])
    employee_name: str = Field(description="Employee name", examples=["Employee One"])
    manager_name: str = Field(description="L1 manager", examples=["Manager One"])
    recorded_days: int = Field(description="Expected days with a punch", examples=[1])
    scheduled_days: int = Field(description="Expected office days", examples=[1])
    compliance: float = Field(description="Compliance percent", examples=[100.0])


class TrendPointData(BaseModel):
    week_start: dt.date = Field(description="Week start, clipped to the period")
    week_end: dt.date = Field(description="Week end, clipped to the period")
    expected_days: int = Field(description="Expected office days that week", examples=[60])
    present_days: int = Field(description="Expected days with a punch", examples=[22])
    compliance: float | None = Field(description="Compliance percent that week", examples=[36.7])


class HolidayNoteData(BaseModel):
    holiday_date: dt.date = Field(description="Holiday date", examples=["2026-10-02"])
    description: str = Field(description="Holiday name", examples=["Office holiday"])


class ReportNotesData(BaseModel):
    holidays: list[HolidayNoteData] = Field(description="Holidays skipped in this period")
    unmatched_codes: int = Field(description="Punch codes not in the report", examples=[131])
    roster_without_punches: int = Field(
        description="Report employees with no punch in the period", examples=[44]
    )


class DashboardData(BaseModel):
    period: ReportPeriodData = Field(description="Report period")
    summary: ReportSummaryData = Field(description="Summary cards")
    top: list[RankedEmployeeData] = Field(description="Top 5 by compliance")
    bottom: list[RankedEmployeeData] = Field(description="Bottom 5 by compliance")
    weekly_trend: list[TrendPointData] = Field(description="Compliance per week")
    notes: ReportNotesData = Field(description="Data notes")


DASHBOARD_EXAMPLE = {
    "period": {
        "date_from": "2026-09-01",
        "date_to": "2026-09-07",
        "report_id": None,
        "label": None,
    },
    "summary": {
        "compliance": 36.2,
        "expected_days": 69,
        "present_days": 25,
        "absent_days": 44,
        "excused_days": 6,
        "extra_days": 12,
        "employees": 173,
        "ranked_employees": 155,
        "needs_attention": 44,
        "absent_all_days": 30,
        "not_scheduled": 18,
        "reviewed": 0,
        "exceptions": 96,
        "open_items": 44,
        "exception_counts": {
            "rostered_absent": 44,
            "unrostered_presence": 8,
            "low_compliance": 30,
            "repeat": 10,
            "roster_gap": 135,
            "remark_review": 0,
        },
    },
    "top": [
        {
            "rank": 1,
            "employee_code": "10001",
            "employee_name": "Employee One",
            "manager_name": "Manager One",
            "recorded_days": 1,
            "scheduled_days": 1,
            "compliance": 100.0,
        }
    ],
    "bottom": [
        {
            "rank": 26,
            "employee_code": "10002",
            "employee_name": "Employee Two",
            "manager_name": "Manager Two",
            "recorded_days": 0,
            "scheduled_days": 1,
            "compliance": 0.0,
        }
    ],
    "weekly_trend": [
        {
            "week_start": "2026-09-01",
            "week_end": "2026-09-06",
            "expected_days": 60,
            "present_days": 22,
            "compliance": 36.7,
        }
    ],
    "notes": {"holidays": [], "unmatched_codes": 131, "roster_without_punches": 44},
}


class DashboardResponse(BaseResponse):
    data: DashboardData = Field(description="Dashboard data")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"success": True, "message": "Dashboard ready", "data": DASHBOARD_EXAMPLE}
        }
    )


class ReviewData(BaseModel):
    reviewed: bool = Field(description="Whether HR reviewed this employee", examples=[False])
    note: str = Field(description="HR review note", examples=[""])
    reviewed_at: dt.datetime | None = Field(description="Last review change", examples=[None])


class ReportEmployeeItem(BaseModel):
    employee_code: str = Field(description="Employee code", examples=["10002"])
    employee_name: str = Field(description="Employee name", examples=["Employee Two"])
    manager_name: str = Field(description="L1 manager", examples=["Manager Two"])
    scheduled_days: int = Field(description="Expected office days", examples=[1])
    recorded_days: int = Field(description="Expected days with a punch", examples=[0])
    missed_days: int = Field(description="Expected days without a punch", examples=[1])
    compliance: float | None = Field(description="Compliance percent", examples=[0.0])
    finding: Finding = Field(description="Attendance finding", examples=["absent_all_days"])
    missed_dates: list[dt.date] = Field(description="Dates without a punch")
    review: ReviewData | None = Field(description="HR review, null on live reports")
    exceptions: list[ExceptionType] = Field(
        description="Exception tags", examples=[["rostered_absent", "low_compliance"]]
    )
    on_roster: bool = Field(description="False for swipes with no roster row", examples=[True])
    swipe_days: int = Field(description="Days with a swipe in the period", examples=[0])
    excused_days: int = Field(description="Rostered days excused by a remark", examples=[0])
    unrostered_dates: list[dt.date] = Field(
        description="Swipes on days not rostered", examples=[[]]
    )
    leader: str | None = Field(description="Leader", examples=["Leader One"])
    department: str | None = Field(description="Department", examples=["Engineering"])
    category: str | None = Field(description="Employee category", examples=["Delivery"])
    business_unit: str | None = Field(description="Business unit", examples=["Digital"])
    level: str | None = Field(description="Level or grade", examples=["L3"])
    office_location: str | None = Field(description="Office", examples=["Kolkata Office"])
    remark: str | None = Field(description="Remark written by HR", examples=["Leave"])
    remark_category: RemarkCategory | None = Field(
        description="How the remark was read", examples=["leave"]
    )
    remark_keyword: str | None = Field(description="Keyword that matched", examples=["leave"])
    review_reason: RemarkReviewReason | None = Field(
        description="Why HR needs to check the remark", examples=["undated_leave"]
    )
    action_taken: str | None = Field(description="Action from the manager", examples=[None])
    action_remarks: str | None = Field(description="Remarks from the manager", examples=[None])
    needs_action: bool = Field(description="Whether this is still an open item", examples=[True])


class ReportEmployeeListResponse(PaginatedResponse):
    data: list[ReportEmployeeItem] = Field(description="Employee attendance rows")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Employee attendance retrieved",
                "data": [
                    {
                        "employee_code": "10002",
                        "employee_name": "Employee Two",
                        "manager_name": "Manager Two",
                        "scheduled_days": 1,
                        "recorded_days": 0,
                        "missed_days": 1,
                        "compliance": 0.0,
                        "finding": "absent_all_days",
                        "missed_dates": ["2026-09-02"],
                        "review": {"reviewed": False, "note": "", "reviewed_at": None},
                        "exceptions": ["rostered_absent", "low_compliance", "remark_review"],
                        "on_roster": True,
                        "swipe_days": 0,
                        "excused_days": 0,
                        "unrostered_dates": [],
                        "leader": "Leader One",
                        "department": "Engineering",
                        "category": "Delivery",
                        "business_unit": "Digital",
                        "level": "L3",
                        "office_location": "Kolkata Office",
                        "remark": "Leave",
                        "remark_category": "leave",
                        "remark_keyword": "leave",
                        "review_reason": "undated_leave",
                        "action_taken": None,
                        "action_remarks": None,
                        "needs_action": True,
                    }
                ],
                "total": 173,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class DayExcuseData(BaseModel):
    category: RemarkCategory = Field(description="Why the day is excused", examples=["leave"])
    keyword: str | None = Field(description="Keyword that matched", examples=["leave"])
    remark: str = Field(description="Remark written by HR", examples=["Leave: 3-5 Nov"])
    overridden: bool = Field(description="Whether HR decided this by hand", examples=[False])


class DayItem(BaseModel):
    date: dt.date = Field(description="Calendar date", examples=["2026-09-01"])
    weekday: Weekday = Field(description="Day of the week", examples=["tuesday"])
    status: DayStatus = Field(description="Attendance status that day", examples=["present"])
    first_punch: dt.datetime | None = Field(description="First punch time")
    last_punch: dt.datetime | None = Field(description="Last punch time")
    holiday: str | None = Field(description="Holiday name when it is a holiday", examples=[None])
    excuse: DayExcuseData | None = Field(description="Why this day is excused", examples=[None])


class EmployeeDaysData(BaseModel):
    employee_code: str = Field(description="Employee code", examples=["10001"])
    employee_name: str = Field(description="Employee name", examples=["Employee One"])
    manager_name: str = Field(description="L1 manager", examples=["Manager One"])
    scheduled_days: int = Field(description="Expected office days", examples=[2])
    recorded_days: int = Field(description="Expected days with a punch", examples=[1])
    compliance: float | None = Field(description="Compliance percent", examples=[50.0])
    days: list[DayItem] = Field(description="Every date in the period")


class EmployeeDaysResponse(BaseResponse):
    data: EmployeeDaysData = Field(description="Day by day attendance")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Daily attendance retrieved",
                "data": {
                    "employee_code": "10001",
                    "employee_name": "Employee One",
                    "manager_name": "Manager One",
                    "scheduled_days": 2,
                    "recorded_days": 1,
                    "compliance": 50.0,
                    "days": [
                        {
                            "date": "2026-09-01",
                            "weekday": "tuesday",
                            "status": "present",
                            "first_punch": "2026-09-01T09:12:05",
                            "last_punch": "2026-09-01T18:30:44",
                            "holiday": None,
                            "excuse": None,
                        },
                        {
                            "date": "2026-09-03",
                            "weekday": "thursday",
                            "status": "absent",
                            "first_punch": None,
                            "last_punch": None,
                            "holiday": None,
                            "excuse": None,
                        },
                    ],
                },
            }
        }
    )


class MonthlyTrendPointData(BaseModel):
    month: dt.date = Field(description="First day of the month", examples=["2026-09-01"])
    expected_days: int = Field(description="Expected office days", examples=[1345])
    present_days: int = Field(description="Expected days with a punch", examples=[607])
    compliance: float | None = Field(description="Compliance percent", examples=[45.1])
    change: float | None = Field(description="Points up or down on last month", examples=[-2.4])


class MonthlyTrendResponse(BaseResponse):
    data: list[MonthlyTrendPointData] = Field(description="Compliance per month, oldest first")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Monthly trend ready",
                "data": [
                    {
                        "month": "2026-09-01",
                        "expected_days": 1345,
                        "present_days": 607,
                        "compliance": 45.1,
                        "change": -2.4,
                    }
                ],
            }
        }
    )


class ReportFilterOptionsData(BaseModel):
    manager_name: list[str] = Field(description="Managers", examples=[["Manager One"]])
    leader: list[str] = Field(description="Leaders", examples=[["Unassigned"]])
    department: list[str] = Field(description="Departments", examples=[["Engineering"]])
    category: list[str] = Field(description="Categories", examples=[["Delivery"]])
    business_unit: list[str] = Field(description="Business units", examples=[["Digital"]])
    level: list[str] = Field(description="Levels", examples=[["L3"]])
    office_location: list[str] = Field(description="Offices", examples=[["Kolkata Office"]])


class ReportFilterOptionsResponse(BaseResponse):
    data: ReportFilterOptionsData = Field(description="Values the filter bar can offer")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Filter options ready",
                "data": {
                    "manager_name": ["Manager One", "Unassigned"],
                    "leader": ["Unassigned"],
                    "department": ["Engineering"],
                    "category": ["Delivery"],
                    "business_unit": ["Digital"],
                    "level": ["L3"],
                    "office_location": ["Kolkata Office"],
                },
            }
        }
    )


class DataErrorItem(BaseModel):
    file_name: str = Field(description="Roster file", examples=["Roster_2026.xlsx"])
    effective_from: dt.date = Field(description="First day that roster applies")
    sheet: str | None = Field(description="Workbook sheet", examples=["Roster"])
    row: int | None = Field(description="Spreadsheet row number", examples=[12])
    column: str | None = Field(description="Column with the problem", examples=["Remarks"])
    message: str = Field(
        description="What was found", examples=["This person has no office days and no remark"]
    )


class DataErrorListResponse(PaginatedResponse):
    data: list[DataErrorItem] = Field(description="Problems found when rosters were uploaded")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Data errors retrieved",
                "data": [
                    {
                        "file_name": "Roster_2026.xlsx",
                        "effective_from": "2026-09-01",
                        "sheet": "Roster",
                        "row": 12,
                        "column": "Remarks",
                        "message": "This person has no office days and no remark",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class ActionImportData(BaseModel):
    updated: int = Field(description="Employees whose action was saved", examples=[12])
    blank_rows: int = Field(description="Rows left blank by the manager", examples=[3])
    error_count: int = Field(description="Rows that could not be used", examples=[1])
    errors: list[FileIssueData] = Field(description="Why rows were not used, capped")


class ActionImportResponse(BaseResponse):
    data: ActionImportData = Field(description="Import result")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Actions saved",
                "data": {
                    "updated": 12,
                    "blank_rows": 3,
                    "error_count": 1,
                    "errors": [
                        {
                            "row": None,
                            "column": "Employee code",
                            "message": "pack.xlsx: Employee code 999 is not in this report",
                            "sheet": None,
                        }
                    ],
                },
            }
        }
    )


class ManagerComplianceItem(BaseModel):
    rank: int | None = Field(description="Competition rank, null with no expected days")
    manager_name: str = Field(description="L1 manager", examples=["Manager One"])
    employees: int = Field(description="Employees under this manager", examples=[25])
    expected_days: int = Field(description="Expected office days", examples=[40])
    present_days: int = Field(description="Expected days with a punch", examples=[30])
    absent_days: int = Field(description="Expected days without a punch", examples=[10])
    compliance: float | None = Field(description="Compliance percent", examples=[75.0])
    needs_attention: int = Field(description="Employees with missed days", examples=[6])


class ManagerComplianceListResponse(PaginatedResponse):
    data: list[ManagerComplianceItem] = Field(description="Manager compliance rows")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Manager compliance retrieved",
                "data": [
                    {
                        "rank": 1,
                        "manager_name": "Manager One",
                        "employees": 25,
                        "expected_days": 40,
                        "present_days": 30,
                        "absent_days": 10,
                        "compliance": 75.0,
                        "needs_attention": 6,
                    }
                ],
                "total": 43,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class SaveReportRequest(BaseModel):
    date_from: dt.date = Field(description="Period start", examples=["2026-09-01"])
    date_to: dt.date = Field(description="Period end", examples=["2026-09-07"])
    label: str | None = Field(
        default=None, max_length=200, description="Report name", examples=["Week 36"]
    )
    view: dict[str, str] = Field(
        default_factory=dict,
        description="Filters, search, sort and trend view, restored when the report opens",
        examples=[VIEW_EXAMPLE],
    )

    @field_validator("label")
    @classmethod
    def clean_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None

    @field_validator("view")
    @classmethod
    def check_view(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > VIEW_MAX_KEYS:
            raise ValueError(f"The view can hold at most {VIEW_MAX_KEYS} settings")
        for key, setting in value.items():
            if not VIEW_KEY_PATTERN.fullmatch(key):
                raise ValueError(f"{key} is not a screen setting")
            if len(setting) > VIEW_VALUE_MAX_LENGTH:
                raise ValueError(f"The {key} setting is too long")
        return value

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "date_from": "2026-09-01",
                "date_to": "2026-09-07",
                "label": "Week 36",
                "view": VIEW_EXAMPLE,
            }
        }
    )


class SavedReportData(BaseModel):
    report_id: str = Field(description="Saved report id", examples=[REPORT_ID_EXAMPLE])
    label: str = Field(description="Report name", examples=["Week 36"])
    date_from: dt.date = Field(description="Period start", examples=["2026-09-01"])
    date_to: dt.date = Field(description="Period end", examples=["2026-09-07"])
    employees: int = Field(description="Employees in the report", examples=[173])
    expected_days: int = Field(description="Expected office days", examples=[69])
    present_days: int = Field(description="Expected days with a punch", examples=[25])
    compliance: float | None = Field(description="Overall compliance percent", examples=[36.2])
    created_at: dt.datetime = Field(description="When the report was saved")
    view: dict[str, str] = Field(
        description="Screen settings saved with the report, empty for older reports",
        examples=[VIEW_EXAMPLE],
    )


SAVED_REPORT_EXAMPLE = {
    "report_id": REPORT_ID_EXAMPLE,
    "label": "Week 36",
    "date_from": "2026-09-01",
    "date_to": "2026-09-07",
    "employees": 173,
    "expected_days": 69,
    "present_days": 25,
    "compliance": 36.2,
    "created_at": "2026-10-08T06:45:00Z",
    "view": VIEW_EXAMPLE,
}


class SavedReportResponse(BaseResponse):
    data: SavedReportData = Field(description="Saved report")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Report saved for review",
                "data": SAVED_REPORT_EXAMPLE,
            }
        }
    )


class SavedReportListItem(SavedReportData):
    reviewed: int = Field(description="Employees marked reviewed", examples=[0])
    needs_attention: int = Field(description="Employees with missed days", examples=[44])
    created_by: str = Field(description="Who saved the report", examples=["tcg hr"])


class SavedReportListResponse(PaginatedResponse):
    data: list[SavedReportListItem] = Field(description="Saved reports")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Saved reports retrieved",
                "data": [
                    {
                        **SAVED_REPORT_EXAMPLE,
                        "reviewed": 0,
                        "needs_attention": 44,
                        "created_by": "tcg hr",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class ReviewUpdateRequest(BaseModel):
    reviewed: bool = Field(description="Mark reviewed or undo", examples=[True])
    note: str | None = Field(
        default=None,
        max_length=2000,
        description="HR note, keeps the old note when left out",
        examples=["Client site visit, confirmed by manager"],
    )

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"reviewed": True, "note": "Client site visit, confirmed by manager"}
        }
    )


class ReviewUpdateData(BaseModel):
    employee_code: str = Field(description="Employee code", examples=["10002"])
    reviewed: bool = Field(description="Whether HR reviewed this employee", examples=[True])
    note: str = Field(description="HR review note", examples=["Client site visit"])
    reviewed_by: str | None = Field(description="Who changed the review", examples=["tcg hr"])
    reviewed_at: dt.datetime | None = Field(description="When the review changed")


class ReviewUpdateResponse(BaseResponse):
    data: ReviewUpdateData = Field(description="Updated review")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Review updated",
                "data": {
                    "employee_code": "10002",
                    "reviewed": True,
                    "note": "Client site visit, confirmed by manager",
                    "reviewed_by": "tcg hr",
                    "reviewed_at": "2026-10-08T06:50:00Z",
                },
            }
        }
    )


class ExportRequest(BaseModel):
    date_from: dt.date | None = Field(
        default=None, description="Period start for a live report", examples=["2026-09-01"]
    )
    date_to: dt.date | None = Field(
        default=None, description="Period end for a live report", examples=["2026-09-07"]
    )
    report_id: uuid.UUID | None = Field(
        default=None, description="Saved report to export instead", examples=[None]
    )
    manager_name: str | None = Field(
        default=None,
        max_length=200,
        description="One manager's team only",
        examples=["Manager One"],
    )
    needs_attention_only: bool = Field(
        default=False, description="Only employees with missed days", examples=[False]
    )
    search: str | None = Field(
        default=None,
        max_length=200,
        description="Only employees whose name or code contains this text",
        examples=["Sen"],
    )
    finding: Finding | None = Field(
        default=None, description="Only employees with this finding", examples=["some_missed"]
    )
    reviewed: bool | None = Field(
        default=None, description="Saved reports only, reviewed or not reviewed", examples=[None]
    )
    leader: str | None = Field(
        default=None, max_length=200, description="One leader only", examples=[None]
    )
    department: str | None = Field(
        default=None, max_length=200, description="One department only", examples=[None]
    )
    category: str | None = Field(
        default=None, max_length=200, description="One category only", examples=[None]
    )
    business_unit: str | None = Field(
        default=None, max_length=200, description="One business unit only", examples=[None]
    )
    level: str | None = Field(
        default=None, max_length=200, description="One level only", examples=[None]
    )
    office_location: str | None = Field(
        default=None, max_length=120, description="One office only", examples=[None]
    )
    exception_type: ExceptionType | None = Field(
        default=None, description="Only employees with this exception", examples=[None]
    )
    has_exceptions: bool | None = Field(
        default=None, description="Only employees with or without exceptions", examples=[None]
    )
    action_status: ActionStatus | None = Field(
        default=None, description="Only open or done items", examples=[None]
    )
    view: ExportView = Field(
        default=ExportView.FULL,
        description="Full report or the leader summary",
        examples=["full"],
    )
    trend_view: TrendView = Field(
        default=TrendView.WEEKLY,
        description="Week or month trend, as chosen on screen",
        examples=["weekly"],
    )
    sort_by: ReportEmployeeSortBy = Field(
        default=ReportEmployeeSortBy.EMPLOYEE_NAME,
        description="Employee list sort column",
        examples=["employee_name"],
    )
    sort_order: SortOrder = Field(
        default=SortOrder.A_TO_Z, description="Employee list sort direction", examples=["a_to_z"]
    )
    format: ExportFormat = Field(
        default=ExportFormat.PDF, description="File format", examples=["pdf"]
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "date_from": "2026-09-01",
                "date_to": "2026-09-07",
                "report_id": None,
                "manager_name": "Manager One",
                "needs_attention_only": False,
                "search": "Sen",
                "finding": "some_missed",
                "reviewed": None,
                "leader": None,
                "department": None,
                "category": None,
                "business_unit": None,
                "level": None,
                "office_location": None,
                "exception_type": None,
                "has_exceptions": None,
                "action_status": None,
                "view": "full",
                "sort_by": "employee_name",
                "sort_order": "a_to_z",
                "format": "pdf",
            }
        }
    )
