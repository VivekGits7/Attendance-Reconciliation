from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BaseResponse(BaseModel):
    success: bool = Field(description="Whether the request succeeded", examples=[True])
    message: str = Field(description="Result message", examples=["Request completed successfully"])


class PaginatedResponse(BaseResponse):
    total: int = Field(description="Rows matching the filters", examples=[42])
    limit: int = Field(description="Rows per page", examples=[50])
    offset: int = Field(description="Rows skipped", examples=[0])


class FileIssueData(BaseModel):
    row: int | None = Field(description="Spreadsheet row number", examples=[12])
    column: str | None = Field(description="Column with the problem", examples=["Tuesday"])
    message: str = Field(description="What needs fixing", examples=["Use Yes or leave blank"])
    sheet: str | None = Field(description="Workbook sheet with the problem", examples=["Roster"])


class ErrorDetail(BaseModel):
    field: str = Field(description="Path to the invalid field", examples=["body.email"])
    message: str = Field(description="Validation error message", examples=["Invalid email"])
    type: str = Field(description="Validation error type", examples=["value_error"])


class ErrorBody(BaseModel):
    status_code: int = Field(description="HTTP status code", examples=[400])
    status_message: str = Field(description="HTTP status text", examples=["BAD REQUEST"])
    message: str = Field(description="User friendly error message", examples=["Invalid request"])
    code: str | None = Field(
        default=None, description="Machine readable error code", examples=["BAD_REQUEST"]
    )
    details: list[ErrorDetail] | None = Field(default=None, description="Field validation errors")


class ErrorResponse(BaseModel):
    success: bool = Field(
        default=False, description="Whether the request succeeded", examples=[False]
    )
    error: ErrorBody = Field(description="Error information")


def _error_example(
    status_code: int, status_message: str, message: str, code: str
) -> dict[str, Any]:
    return {
        "example": {
            "success": False,
            "error": {
                "status_code": status_code,
                "status_message": status_message,
                "message": message,
                "code": code,
            },
        }
    }


class BadRequestResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(400, "BAD REQUEST", "Invalid request", "BAD_REQUEST")
    )


class UnauthorizedResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(
            401, "UNAUTHORIZED", "Please log in to continue", "UNAUTHORIZED"
        )
    )


class ForbiddenResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(403, "FORBIDDEN", "Access denied", "FORBIDDEN")
    )


class NotFoundResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(404, "NOT FOUND", "Resource not found", "NOT_FOUND")
    )


class ConflictResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(409, "CONFLICT", "Resource already exists", "CONFLICT")
    )


class PayloadTooLargeResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(
            413,
            "PAYLOAD TOO LARGE",
            "The file is larger than the import limit",
            "PAYLOAD_TOO_LARGE",
        )
    )


class ValidationErrorResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": False,
                "error": {
                    "status_code": 422,
                    "status_message": "UNPROCESSABLE ENTITY",
                    "message": "Please check your input and try again",
                    "code": "VALIDATION_ERROR",
                    "details": [
                        {
                            "field": "body.email",
                            "message": "value is not a valid email address",
                            "type": "value_error",
                        }
                    ],
                },
            }
        }
    )


class RateLimitResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(
            429, "TOO MANY REQUESTS", "Rate limit exceeded", "RATE_LIMITED"
        )
    )


class InternalServerErrorResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(
            500, "INTERNAL SERVER ERROR", "Something went wrong", "INTERNAL_ERROR"
        )
    )


class BadGatewayResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(
            502, "BAD GATEWAY", "External service failed", "EXTERNAL_SERVICE_ERROR"
        )
    )


class ServiceUnavailableResponse(ErrorResponse):
    model_config = ConfigDict(
        json_schema_extra=_error_example(
            503, "SERVICE UNAVAILABLE", "Service is unavailable", "SERVICE_UNAVAILABLE"
        )
    )


COMMON_ERROR_RESPONSES = {
    401: {"model": UnauthorizedResponse, "description": "Authentication failed"},
    422: {"model": ValidationErrorResponse, "description": "Request validation failed"},
    429: {"model": RateLimitResponse, "description": "Rate limit exceeded"},
    500: {"model": InternalServerErrorResponse, "description": "Unexpected server error"},
}


class RootData(BaseModel):
    app_name: str = Field(
        description="Application name", examples=["Attendance Reconciliation API"]
    )
    version: str = Field(description="Application version", examples=["0.1.0"])


class RootResponse(BaseResponse):
    data: RootData = Field(description="Application information")
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "API is running",
                "data": {"app_name": "Attendance Reconciliation API", "version": "0.1.0"},
            }
        }
    )


class HealthData(BaseModel):
    status: str = Field(description="Overall service status", examples=["healthy"])
    database: str = Field(description="Database connection status", examples=["connected"])


class HealthResponse(BaseResponse):
    data: HealthData = Field(description="Service health information")
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Service is healthy",
                "data": {"status": "healthy", "database": "connected"},
            }
        }
    )
