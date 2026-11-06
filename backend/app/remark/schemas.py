from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.common.schemas import BaseResponse, PaginatedResponse
from app.remark.enums import RemarkCategory, RemarkReviewReason
from app.remark.utils import normalize_remark

KEYWORD_ID_EXAMPLE = "7c1e2f30-4a5b-4c6d-8e7f-9a0b1c2d3e4f"
KEYWORD_EXAMPLE = {
    "remark_keyword_id": KEYWORD_ID_EXAMPLE,
    "keyword": "WFH",
    "category": "remote",
    "updated_at": "2026-11-05T06:40:00Z",
}
REMARK_EXAMPLE = {
    "employee_code": "10001",
    "employee_name": "Employee One",
    "manager_name": "Manager One",
    "remark": "Leave: 3-5 Nov",
    "category": "leave",
    "keyword": "leave",
    "excused_dates": ["2026-11-03", "2026-11-04", "2026-11-05"],
    "needs_review": False,
    "review_reason": None,
    "overridden": False,
}


def clean_keyword(value: str) -> str:
    value = " ".join(value.split())
    if not normalize_remark(value):
        raise ValueError("Keyword needs at least one letter or number")
    return value


def keyword_category(value: RemarkCategory) -> RemarkCategory:
    if value == RemarkCategory.NOT_EXCUSED:
        raise ValueError("not_excused is only for overrides")
    return value


class RemarkKeywordCreateRequest(BaseModel):
    keyword: str = Field(
        min_length=1, max_length=100, description="Word or phrase to look for", examples=["WFH"]
    )
    category: RemarkCategory = Field(description="What the keyword means", examples=["remote"])

    _clean_keyword = field_validator("keyword")(clean_keyword)
    _check_category = field_validator("category")(keyword_category)

    model_config = ConfigDict(
        json_schema_extra={"example": {"keyword": "WFH", "category": "remote"}}
    )


class RemarkKeywordUpdateRequest(BaseModel):
    keyword: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="New word or phrase",
        examples=["Work from home"],
    )
    category: RemarkCategory | None = Field(
        default=None, description="New meaning", examples=["remote"]
    )

    @field_validator("keyword")
    @classmethod
    def check_keyword(cls, value: str | None) -> str | None:
        return None if value is None else clean_keyword(value)

    @field_validator("category")
    @classmethod
    def check_category(cls, value: RemarkCategory | None) -> RemarkCategory | None:
        return None if value is None else keyword_category(value)

    @model_validator(mode="after")
    def needs_a_change(self) -> "RemarkKeywordUpdateRequest":
        if self.keyword is None and self.category is None:
            raise ValueError("Send a keyword or a category to change")
        return self

    model_config = ConfigDict(json_schema_extra={"example": {"category": "remote"}})


class RemarkKeywordData(BaseModel):
    remark_keyword_id: str = Field(description="Keyword id", examples=[KEYWORD_ID_EXAMPLE])
    keyword: str = Field(description="Word or phrase looked for", examples=["WFH"])
    category: RemarkCategory = Field(description="What the keyword means", examples=["remote"])
    updated_at: datetime = Field(description="When the keyword last changed")


class RemarkKeywordResponse(BaseResponse):
    data: RemarkKeywordData = Field(description="Keyword")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"success": True, "message": "Keyword added", "data": KEYWORD_EXAMPLE}
        }
    )


class RemarkKeywordListResponse(BaseResponse):
    data: list[RemarkKeywordData] = Field(description="All keywords")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"success": True, "message": "Keywords retrieved", "data": [KEYWORD_EXAMPLE]}
        }
    )


class RemarkItem(BaseModel):
    employee_code: str = Field(description="Employee code", examples=["10001"])
    employee_name: str = Field(description="Employee name", examples=["Employee One"])
    manager_name: str = Field(description="Manager or Unassigned", examples=["Manager One"])
    remark: str = Field(description="Remark written by HR", examples=["Leave: 3-5 Nov"])
    category: RemarkCategory | None = Field(description="How it was read", examples=["leave"])
    keyword: str | None = Field(description="Keyword that matched", examples=["leave"])
    excused_dates: list[date] = Field(
        description="Days this remark excuses", examples=[["2026-11-03"]]
    )
    needs_review: bool = Field(description="Whether HR needs to check it", examples=[False])
    review_reason: RemarkReviewReason | None = Field(
        description="Why HR needs to check it", examples=[None]
    )
    overridden: bool = Field(description="Whether HR set this by hand", examples=[False])


class RemarkListResponse(PaginatedResponse):
    data: list[RemarkItem] = Field(description="Remarks and how each was read")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Remarks retrieved",
                "data": [REMARK_EXAMPLE],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )


class RemarkOverrideRequest(BaseModel):
    roster_month: date = Field(description="Any day in the roster month", examples=["2026-11-01"])
    employee_code: str = Field(
        min_length=1, max_length=100, description="Employee code", examples=["10001"]
    )
    category: RemarkCategory = Field(description="What HR decided", examples=["leave"])
    excused_dates: list[date] | None = Field(
        default=None,
        min_length=1,
        max_length=31,
        description="Days to excuse, leave out to excuse the whole month",
        examples=[["2026-11-03"]],
    )

    @field_validator("roster_month")
    @classmethod
    def first_of_month(cls, value: date) -> date:
        return value.replace(day=1)

    @field_validator("employee_code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        value = value.strip().upper()
        if not value:
            raise ValueError("Employee code cannot be empty")
        return value

    @model_validator(mode="after")
    def check_decision(self) -> "RemarkOverrideRequest":
        if self.category == RemarkCategory.FLAG_ONLY:
            raise ValueError("Pick a category, or not_excused to excuse nothing")
        if self.category == RemarkCategory.NOT_EXCUSED and self.excused_dates:
            raise ValueError("not_excused cannot have excused dates")
        for day in self.excused_dates or []:
            if day.replace(day=1) != self.roster_month:
                raise ValueError("Excused dates must be inside the roster month")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "roster_month": "2026-11-01",
                "employee_code": "10001",
                "category": "leave",
                "excused_dates": ["2026-11-03"],
            }
        }
    )


class RemarkItemResponse(BaseResponse):
    data: RemarkItem = Field(description="The remark after the override")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Remark updated",
                "data": {
                    **REMARK_EXAMPLE,
                    "keyword": None,
                    "excused_dates": ["2026-11-03"],
                    "overridden": True,
                },
            }
        }
    )
