import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.common.schemas import BaseResponse

PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).+$")


def validate_password(value: str) -> str:
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 bytes")
    if not PASSWORD_PATTERN.match(value):
        raise ValueError("Password needs uppercase, lowercase, and number characters")
    return value


class UserData(BaseModel):
    user_id: str = Field(description="User UUID", examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"])
    full_name: str = Field(description="User display name", examples=["tcg hr"])
    email: EmailStr = Field(description="User email", examples=["tcg.hr@example.com"])
    is_active: bool = Field(description="Whether login is allowed", examples=[True])
    created_at: str = Field(
        description="Account creation time", examples=["2026-10-08T12:00:00+00:00"]
    )
    updated_at: str = Field(
        description="Last account update time", examples=["2026-10-08T12:00:00+00:00"]
    )


class AuthResponse(BaseResponse):
    access_token: str = Field(
        description="JWT bearer token", examples=["eyJhbGciOiJIUzI1NiJ9.example"]
    )
    token_type: str = Field(
        default="bearer", description="Authentication scheme", examples=["bearer"]
    )
    user: UserData = Field(description="Authenticated user")
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Login successful",
                "access_token": "eyJhbGciOiJIUzI1NiJ9.example",
                "token_type": "bearer",
                "user": {
                    "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "full_name": "tcg hr",
                    "email": "tcg.hr@example.com",
                    "is_active": True,
                    "created_at": "2026-10-08T12:00:00+00:00",
                    "updated_at": "2026-10-08T12:00:00+00:00",
                },
            }
        }
    )


class MessageResponse(BaseResponse):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"success": True, "message": "Request completed successfully"}
        }
    )
