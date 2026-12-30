from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}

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

    llm_enabled: bool = Field(default=False, validation_alias="LLM_ENABLED")
    llm_provider: Optional[str] = Field(default=None, validation_alias="LLM_PROVIDER")
    llm_model: Optional[str] = Field(default=None, validation_alias="LLM_MODEL")
    llm_api_key: Optional[str] = Field(default=None, validation_alias="LLM_API_KEY")
    llm_base_url: Optional[str] = Field(default=None, validation_alias="LLM_BASE_URL")
    llm_timeout_seconds: int = Field(
        default=30,
        ge=5,
        le=300,
        validation_alias=AliasChoices("LLM_TIMEOUT_SECONDS", "LLM_TIMEOUT"),
    )
    llm_max_retries: int = Field(default=2, ge=0, le=5, validation_alias="LLM_MAX_RETRIES")
    llm_max_concurrent_requests: int = Field(default=2, ge=1, le=10, validation_alias="LLM_MAX_CONCURRENT_REQUESTS")
    llm_num_ctx: Optional[int] = Field(default=None, ge=512, le=131072, validation_alias="LLM_NUM_CTX")
    llm_num_predict: Optional[int] = Field(default=None, ge=128, le=32768, validation_alias="LLM_NUM_PREDICT")
    llm_think: Optional[bool] = Field(default=None, validation_alias="LLM_THINK")
    investigation_enabled: bool = Field(default=True, validation_alias="INVESTIGATION_ENABLED")
    investigation_cooldown_seconds: int = Field(
        default=120, ge=10, le=3600, validation_alias="INVESTIGATION_COOLDOWN_SECONDS"
    )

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
    dev_access_enabled: bool = Field(default=False, validation_alias="DEV_ACCESS_ENABLED")
    dev_admin_email: str = Field(default="dev-admin@obsidian.local", validation_alias="DEV_ADMIN_EMAIL")
    dev_client_email: str = Field(default="dev-client@obsidian.local", validation_alias="DEV_CLIENT_EMAIL")
    dev_org_key: str = Field(default="dev-sandbox-org", validation_alias="DEV_ORG_KEY")

    monitoring_enabled: bool = Field(default=True, validation_alias="MONITORING_ENABLED")
    monitoring_interval_seconds: int = Field(default=10, ge=5, le=300, validation_alias="MONITORING_INTERVAL_SECONDS")
    monitoring_http_timeout_seconds: int = Field(
        default=3, ge=1, le=30, validation_alias="MONITORING_HTTP_TIMEOUT_SECONDS"
    )
    monitoring_max_concurrent_checks: int = Field(
        default=5, ge=1, le=20, validation_alias="MONITORING_MAX_CONCURRENT_CHECKS"
    )
    monitoring_retention_days: int = Field(default=7, ge=1, le=90, validation_alias="MONITORING_RETENTION_DAYS")
    monitoring_allowed_hosts: str = Field(
        default="localhost,127.0.0.1,::1",
        validation_alias="MONITORING_ALLOWED_HOSTS",
    )
    verification_stabilization_seconds: int = Field(
        default=10, ge=0, le=300, validation_alias="VERIFICATION_STABILIZATION_SECONDS"
    )
    telemetry_ingest_secret: Optional[str] = Field(default=None, validation_alias="TELEMETRY_INGEST_SECRET")
    integration_encryption_key: Optional[str] = Field(default=None, validation_alias="INTEGRATION_ENCRYPTION_KEY")

    smtp_enabled: bool = Field(default=False, validation_alias="SMTP_ENABLED")
    smtp_host: Optional[str] = Field(default=None, validation_alias="SMTP_HOST")
    smtp_port: int = Field(default=587, ge=1, le=65535, validation_alias="SMTP_PORT")
    smtp_username: Optional[str] = Field(default=None, validation_alias="SMTP_USERNAME")
    smtp_password: Optional[str] = Field(default=None, validation_alias="SMTP_PASSWORD")
    smtp_from_email: Optional[str] = Field(default=None, validation_alias="SMTP_FROM_EMAIL")
    smtp_use_tls: bool = Field(default=True, validation_alias="SMTP_USE_TLS")

    @model_validator(mode="after")
    def validate_dev_access_policy(self) -> "Settings":
        if self.app_env == "production" and self.dev_access_enabled:
            raise ValueError("DEV_ACCESS_ENABLED cannot be enabled when APP_ENV=production")
        return self

    @field_validator(
        "database_url",
        "ai_provider",
        "ai_model",
        "gemini_api_key",
        "openai_api_key",
        "llm_provider",
        "llm_model",
        "llm_api_key",
        "llm_base_url",
        "target_system_url",
        "target_system_api_token",
        "telemetry_ingest_secret",
        "integration_encryption_key",
        "smtp_host",
        "smtp_username",
        "smtp_password",
        "smtp_from_email",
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

    def resolve_llm_config(self) -> tuple[bool, Optional[str], Optional[str], Optional[str]]:
        provider = (self.llm_provider or self.ai_provider or "").strip().lower() or None
        model = self.llm_model or self.ai_model
        api_key = self.llm_api_key
        local_providers = {"ollama", "openai_compatible", "qwen_local", "local_openai"}

        if not api_key and provider not in local_providers:
            if provider == "gemini":
                api_key = self.gemini_api_key
            elif provider == "openai":
                api_key = self.openai_api_key
            else:
                if self.gemini_api_key:
                    provider = provider or "gemini"
                    api_key = self.gemini_api_key
                elif self.openai_api_key:
                    provider = provider or "openai"
                    api_key = self.openai_api_key
        if not model and provider == "gemini":
            model = "gemini-2.5-flash"
        elif not model and provider == "openai":
            model = "gpt-4o-mini"
        elif not model and provider in {"ollama", "qwen_local"}:
            model = "qwen3:8b"

        has_credentials = bool(api_key) or (provider in local_providers)
        enabled = bool(self.llm_enabled and provider and model and has_credentials)
        return enabled, provider, model, api_key

    def resolve_llm_base_url(self, provider: Optional[str] = None) -> Optional[str]:
        if self.llm_base_url:
            return self.llm_base_url.rstrip("/")
        resolved_provider = (provider or self.llm_provider or self.ai_provider or "").strip().lower()
        if resolved_provider in {"ollama", "qwen_local"}:
            return "http://127.0.0.1:11434"
        if resolved_provider == "openai":
            return "https://api.openai.com/v1"
        return None

    def get_ai_configuration_status(self) -> dict[str, Optional[str]]:
        enabled, provider, model, api_key = self.resolve_llm_config()
        is_local = provider in {"ollama", "openai_compatible", "qwen_local", "local_openai"}
        has_credentials = bool(api_key) or is_local
        if enabled:
            status = "configured"
        elif provider and model and has_credentials and not self.llm_enabled:
            status = "disabled"
        else:
            status = "unconfigured"
        return {
            "status": status,
            "provider": provider,
            "model": model,
        }

    def get_allowed_monitoring_hosts(self) -> set[str]:
        return {h.strip().lower() for h in self.monitoring_allowed_hosts.split(",") if h.strip()}

    def is_dev_access_active(self) -> bool:
        """Activate development auth bypass only when APP_ENV=development and DEV_ACCESS_ENABLED=true."""
        return self.app_env == "development" and self.dev_access_enabled

    def get_email_configuration_status(self) -> dict[str, object]:
        configured = bool(self.smtp_enabled and self.smtp_host and self.smtp_from_email)
        return {
            "status": "configured" if configured else "unconfigured",
            "configured": configured,
            "smtp_host": self.smtp_host if configured else None,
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
