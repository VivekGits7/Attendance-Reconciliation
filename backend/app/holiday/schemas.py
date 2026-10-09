from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.common.schemas import BaseResponse, PaginatedResponse

HOLIDAY_ID_EXAMPLE = "5a8b9c0d-1e2f-4a3b-8c4d-5e6f7a8b9c0d"


class HolidayCreateRequest(BaseModel):
    holiday_date: date = Field(description="Date of the holiday", examples=["2026-10-20"])
    description: str = Field(
        min_length=1, max_length=200, description="Holiday name", examples=["Office holiday"]
    )

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Description cannot be empty")
        return value

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"holiday_date": "2026-10-20", "description": "Office holiday"}
        }
    )


class HolidayData(BaseModel):
    holiday_id: str = Field(description="Holiday id", examples=[HOLIDAY_ID_EXAMPLE])
    holiday_date: date = Field(description="Date of the holiday", examples=["2026-10-20"])
    description: str = Field(description="Holiday name", examples=["Office holiday"])
    created_at: datetime = Field(description="When the holiday was added")


class HolidayResponse(BaseResponse):
    data: HolidayData = Field(description="Holiday")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Holiday added",
                "data": {
                    "holiday_id": HOLIDAY_ID_EXAMPLE,
                    "holiday_date": "2026-10-20",
                    "description": "Office holiday",
                    "created_at": "2026-10-08T06:40:00Z",
                },
            }
        }
    )


class HolidayListResponse(PaginatedResponse):
    data: list[HolidayData] = Field(description="Holidays")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Holidays retrieved",
                "data": [
                    {
                        "holiday_id": HOLIDAY_ID_EXAMPLE,
                        "holiday_date": "2026-10-20",
                        "description": "Office holiday",
                        "created_at": "2026-10-08T06:40:00Z",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )
