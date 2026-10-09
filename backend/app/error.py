import uuid
from typing import Any

import asyncpg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logger import get_logger

logger = get_logger(__name__)


class AppException(Exception):
    def __init__(
        self,
        status_code: int = 500,
        detail: str = "Internal server error",
        error_code: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.detail = detail
        self.error_code = error_code
        self.headers = headers
        super().__init__(detail)


class BadRequestException(AppException):
    def __init__(self, detail: str = "Bad request", error_code: str = "BAD_REQUEST") -> None:
        super().__init__(400, detail, error_code)


class UnauthorizedException(AppException):
    def __init__(self, detail: str = "Unauthorized", error_code: str = "UNAUTHORIZED") -> None:
        super().__init__(401, detail, error_code, {"WWW-Authenticate": "Bearer"})


class ForbiddenException(AppException):
    def __init__(self, detail: str = "Forbidden", error_code: str = "FORBIDDEN") -> None:
        super().__init__(403, detail, error_code)


class NotFoundException(AppException):
    def __init__(self, detail: str = "Resource not found", error_code: str = "NOT_FOUND") -> None:
        super().__init__(404, detail, error_code)


class ConflictException(AppException):
    def __init__(
        self, detail: str = "Resource already exists", error_code: str = "CONFLICT"
    ) -> None:
        super().__init__(409, detail, error_code)


class PayloadTooLargeException(AppException):
    def __init__(
        self, detail: str = "File is too large", error_code: str = "PAYLOAD_TOO_LARGE"
    ) -> None:
        super().__init__(413, detail, error_code)


class ValidationException(AppException):
    def __init__(
        self, detail: str = "Validation failed", error_code: str = "VALIDATION_ERROR"
    ) -> None:
        super().__init__(422, detail, error_code)


class DatabaseException(AppException):
    def __init__(
        self, detail: str = "Database operation failed", error_code: str = "DATABASE_ERROR"
    ) -> None:
        super().__init__(500, detail, error_code)


class ExternalServiceException(AppException):
    def __init__(
        self, detail: str = "External service failed", error_code: str = "EXTERNAL_SERVICE_ERROR"
    ) -> None:
        super().__init__(502, detail, error_code)


class ServiceUnavailableException(AppException):
    def __init__(
        self, detail: str = "Service unavailable", error_code: str = "SERVICE_UNAVAILABLE"
    ) -> None:
        super().__init__(503, detail, error_code)


def validate_uuid(*values: tuple[str, str]) -> None:
    for value, parameter_name in values:
        try:
            uuid.UUID(value)
        except (ValueError, AttributeError, TypeError) as error:
            raise BadRequestException(
                f"Invalid {parameter_name} format. Expected a valid UUID."
            ) from error


STATUS_MESSAGES = {
    400: "BAD REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT FOUND",
    409: "CONFLICT",
    413: "PAYLOAD TOO LARGE",
    422: "UNPROCESSABLE ENTITY",
    429: "TOO MANY REQUESTS",
    500: "INTERNAL SERVER ERROR",
    502: "BAD GATEWAY",
    503: "SERVICE UNAVAILABLE",
}


def create_error_response(
    status_code: int,
    detail: str,
    error_code: str | None = None,
    errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "success": False,
        "error": {
            "status_code": status_code,
            "status_message": STATUS_MESSAGES.get(status_code, "ERROR"),
            "message": detail,
        },
    }
    if error_code:
        body["error"]["code"] = error_code
    if errors:
        body["error"]["details"] = errors
    return body


def get_user_friendly_message(error: Exception) -> str:
    if isinstance(error, AppException):
        return error.detail
    return "Something went wrong. Please try again later."


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    level = logger.error if exc.status_code >= 500 else logger.warning
    level("Application error at %s: %s", request.url.path, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=create_error_response(exc.status_code, exc.detail, exc.error_code),
        headers=exc.headers,
    )


async def http_exception_handler(
    request: Request, exc: HTTPException | StarletteHTTPException
) -> JSONResponse:
    level = logger.error if exc.status_code >= 500 else logger.warning
    level("HTTP error at %s: %s", request.url.path, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=create_error_response(exc.status_code, str(exc.detail)),
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(location) for location in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    logger.warning("Validation error at %s", request.url.path)
    return JSONResponse(
        status_code=422,
        content=create_error_response(
            422,
            "Please check your input and try again.",
            "VALIDATION_ERROR",
            details,
        ),
    )


async def asyncpg_exception_handler(request: Request, exc: asyncpg.PostgresError) -> JSONResponse:
    logger.error("Database error at %s: %s", request.url.path, exc)
    if isinstance(exc, asyncpg.UniqueViolationError):
        return JSONResponse(
            status_code=409,
            content=create_error_response(409, "Resource already exists", "CONFLICT"),
        )
    if isinstance(exc, asyncpg.ForeignKeyViolationError):
        return JSONResponse(
            status_code=400,
            content=create_error_response(400, "Related resource not found", "FOREIGN_KEY_ERROR"),
        )
    return JSONResponse(
        status_code=500,
        content=create_error_response(500, "Database operation failed", "DATABASE_ERROR"),
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled error at %s: %s", request.url.path, exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content=create_error_response(500, "Something went wrong", "INTERNAL_ERROR"),
    )


async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    logger.warning("Rate limit exceeded at %s", request.url.path)
    return JSONResponse(
        status_code=429,
        content=create_error_response(
            429, "Rate limit exceeded. Please try again later.", "RATE_LIMITED"
        ),
    )


def setup_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(RateLimitExceeded, rate_limit_exception_handler)
    app.add_exception_handler(asyncpg.PostgresError, asyncpg_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)
