from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = Field(
        default="development",
        validation_alias="APP_ENV",
    )
    port: int = Field(default=5000, ge=1, le=65535, validation_alias="PORT")
    frontend_origin: str = Field(
        default="http://localhost:5173",
        min_length=1,
        validation_alias="FRONTEND_ORIGIN",
    )
    database_url: Optional[str] = Field(default=None, validation_alias="DATABASE_URL")

    ai_provider: Optional[str] = Field(default=None, validation_alias="AI_PROVIDER")
    ai_model: Optional[str] = Field(default=None, validation_alias="AI_MODEL")
    gemini_api_key: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    openai_api_key: Optional[str] = Field(default=None, validation_alias="OPENAI_API_KEY")

    target_system_url: Optional[str] = Field(default=None, validation_alias="TARGET_SYSTEM_URL")
    target_system_api_token: Optional[str] = Field(
        default=None,
        validation_alias="TARGET_SYSTEM_API_TOKEN",
    )
    session_cookie_name: str = Field(default="obsidian_session", validation_alias="SESSION_COOKIE_NAME")
    session_ttl_hours: int = Field(default=12, ge=1, le=168, validation_alias="SESSION_TTL_HOURS")
    session_cookie_secure: bool = Field(default=False, validation_alias="SESSION_COOKIE_SECURE")
    login_rate_limit_attempts: int = Field(default=10, ge=1, le=100, validation_alias="LOGIN_RATE_LIMIT_ATTEMPTS")
    login_rate_limit_window_seconds: int = Field(
        default=60,
        ge=10,
        le=3600,
        validation_alias="LOGIN_RATE_LIMIT_WINDOW_SECONDS",
    )

    @field_validator(
        "database_url",
        "ai_provider",
        "ai_model",
        "gemini_api_key",
        "openai_api_key",
        "target_system_url",
        "target_system_api_token",
        mode="before",
    )
    @classmethod
    def empty_string_to_none(cls, value: Optional[str]) -> Optional[str]:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not (
            value.startswith("postgresql://")
            or value.startswith("postgres://")
            or value.startswith("postgresql+psycopg://")
        ):
            raise ValueError("DATABASE_URL must be a valid PostgreSQL connection string")
        return value

    def sqlalchemy_database_url(self) -> Optional[str]:
        if not self.database_url:
            return None
        if self.database_url.startswith("postgresql+psycopg://"):
            return self.database_url
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        return self.database_url

    def get_ai_configuration_status(self) -> dict[str, Optional[str]]:
        provider = self.ai_provider.lower() if self.ai_provider else None
        has_gemini = bool(self.gemini_api_key)
        has_openai = bool(self.openai_api_key)

        is_configured = (
            (provider == "gemini" and has_gemini)
            or (provider == "openai" and has_openai)
            or (provider is None and (has_gemini or has_openai))
        )
        return {
            "status": "configured" if is_configured else "unconfigured",
            "provider": provider,
            "model": self.ai_model,
        }

    def get_target_system_configuration_status(self) -> dict[str, object]:
        configured = bool(self.target_system_url)
        return {
            "status": "not_connected" if configured else "unconfigured",
            "configured": configured,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
