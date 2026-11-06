from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware

from app.activity import activity_router
from app.auth import auth_router
from app.auth.model import RevokedToken
from app.common import (
    HealthData,
    HealthResponse,
    InternalServerErrorResponse,
    RateLimitResponse,
    RootData,
    RootResponse,
    ServiceUnavailableResponse,
)
from app.config import settings
from app.database import check_database_health, close_db_pool, create_db_pool
from app.error import ServiceUnavailableException, setup_error_handlers
from app.holiday import holiday_router
from app.limiter import limiter
from app.logger import get_logger, setup_logging
from app.middleware import RequestLoggingMiddleware, SecurityHeadersMiddleware
from app.punch import punch_router
from app.remark import remark_router
from app.report import report_router
from app.report.utils import PDF_PRINTER
from app.roster import roster_router

setup_logging()
logger = get_logger(__name__)

HEALTH_ERROR_RESPONSES = {
    429: {"model": RateLimitResponse, "description": "Rate limit exceeded"},
    500: {"model": InternalServerErrorResponse, "description": "Unexpected server error"},
    503: {"model": ServiceUnavailableResponse, "description": "Database is unavailable"},
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_db_pool()
    await RevokedToken.cleanup_expired()
    logger.info("Database pool created")
    yield
    await PDF_PRINTER.close()
    await close_db_pool()
    logger.info("Database pool closed")


app = FastAPI(
    title=settings.APP_NAME,
    description="Roster, access card, holiday and compliance reporting API for HR",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)
app.state.limiter = limiter
setup_error_handlers(app)

app.add_middleware(SlowAPIMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials="*" not in settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(auth_router)
app.include_router(roster_router)
app.include_router(punch_router)
app.include_router(holiday_router)
app.include_router(remark_router)
app.include_router(report_router)
app.include_router(activity_router)


@app.get(
    "/",
    response_model=RootResponse,
    tags=["Health"],
    summary="Get API information",
    responses={
        **HEALTH_ERROR_RESPONSES,
        200: {"model": RootResponse, "description": "API information returned"},
    },
)
@limiter.limit("30/minute")
async def root(request: Request) -> RootResponse:
    """
    Return the API name and version.
    """
    return RootResponse(
        success=True,
        message="API is running",
        data=RootData(app_name=settings.APP_NAME, version="0.1.0"),
    )


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Check service health",
    responses={
        **HEALTH_ERROR_RESPONSES,
        200: {"model": HealthResponse, "description": "Service is healthy"},
    },
)
@limiter.limit("60/minute")
async def health_check(request: Request) -> HealthResponse:
    """
    Check the API and PostgreSQL connection.
    """
    if not await check_database_health():
        raise ServiceUnavailableException("Database health check failed")
    return HealthResponse(
        success=True,
        message="Service is healthy",
        data=HealthData(status="healthy", database="connected"),
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.is_development,
    )
