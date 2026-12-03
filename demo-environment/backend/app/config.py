"""NOVA STORE configuration loaded strictly from demo-environment/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEMO_ROOT = Path(__file__).resolve().parents[2]


class NovaSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_DEMO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nova_app_env: str = Field(default="development", alias="NOVA_APP_ENV")
    nova_database_url: str = Field(
        default="postgresql+psycopg://obsidian_user:obsidian_dev_pass@127.0.0.1:5433/nova_store",
        alias="NOVA_DATABASE_URL",
    )
    nova_backend_port: int = Field(default=8000, alias="NOVA_BACKEND_PORT")
    nova_integration_port: int = Field(default=8001, alias="NOVA_INTEGRATION_PORT")
    nova_frontend_port: int = Field(default=5174, alias="NOVA_FRONTEND_PORT")

    monitoring_token: str = Field(
        default="nova_mon_local_dev_token",
        alias="NOVA_INTEGRATION_MONITORING_TOKEN",
    )
    recovery_token: str = Field(
        default="nova_rec_local_dev_token",
        alias="NOVA_INTEGRATION_RECOVERY_TOKEN",
    )
    simulator_token: str = Field(
        default="nova_sim_local_dev_token",
        alias="NOVA_SIMULATOR_TOKEN",
    )

    obsidian_api_base_url: str = Field(
        default="http://127.0.0.1:5000/api/v1",
        alias="OBSIDIAN_API_BASE_URL",
    )
    obsidian_ingest_key: Optional[str] = Field(
        default=None,
        alias="OBSIDIAN_INGEST_KEY",
    )


@lru_cache(maxsize=1)
def get_nova_settings() -> NovaSettings:
    return NovaSettings()
