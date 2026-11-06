from pathlib import Path
from typing import Annotated
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    APP_NAME: str = Field(
        default="Attendance Reconciliation API", description="Application display name"
    )
    ENVIRONMENT: str = Field(default="development", description="Runtime environment")
    HOST: str = Field(default="0.0.0.0", description="Server bind host")
    PORT: int = Field(default=8000, description="Server bind port")
    LOG_LEVEL: str = Field(default="INFO", description="Application log level")
    FRONTEND_URL: str = Field(default="http://localhost:5173", description="Frontend URL")

    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"],
        description="Allowed browser origins",
    )

    POSTGRES_DB_HOST: str = Field(default="localhost", description="PostgreSQL host")
    POSTGRES_DB_PORT: int = Field(default=5432, description="PostgreSQL port")
    POSTGRES_DB_NAME: str = Field(default="attendance", description="PostgreSQL database")
    POSTGRES_DB_USER: str = Field(default="postgres", description="PostgreSQL user")
    POSTGRES_DB_PASSWORD: str = Field(default="", description="PostgreSQL password")

    POSTGRES_POOL_MIN_SIZE: int = Field(default=1, ge=1, description="Minimum pool size")
    POSTGRES_POOL_MAX_SIZE: int = Field(default=10, ge=1, description="Maximum pool size")

    JWT_SECRET_KEY: str = Field(default="change-me", description="JWT signing secret")
    JWT_ALGORITHM: str = Field(default="HS256", description="JWT signing algorithm")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=480, ge=1, description="Access token lifetime in minutes"
    )

    REPORT_TIMEZONE: str = Field(
        default="Asia/Kolkata", description="Timezone used for the default reporting week"
    )
    MAX_REPORT_DAYS: int = Field(default=366, ge=1, description="Longest report period in days")
    LOW_COMPLIANCE_PERCENT: float = Field(
        default=80, ge=0, le=100, description="Monthly compliance below this is an exception"
    )
    PDF_RENDER_TIMEOUT_SECONDS: int = Field(
        default=60, ge=5, le=300, description="Longest time allowed to print one PDF report"
    )
    MAX_IMPORT_ROWS: int = Field(
        default=20000, ge=1, description="Most data rows allowed in a roster or punch file"
    )
    MAX_IMPORT_BYTES: int = Field(
        default=10_485_760, ge=1, description="Largest roster or punch file in bytes"
    )
    MAX_IMPORT_ERRORS: int = Field(
        default=100, ge=1, description="Most row errors returned by an import preview"
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def database_url(self) -> str:
        password = quote_plus(self.POSTGRES_DB_PASSWORD)
        return (
            f"postgresql://{self.POSTGRES_DB_USER}:{password}@{self.POSTGRES_DB_HOST}:"
            f"{self.POSTGRES_DB_PORT}/{self.POSTGRES_DB_NAME}"
        )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT.lower() == "development"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
