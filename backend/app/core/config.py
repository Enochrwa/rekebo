"""Application settings (12-factor). Values come from environment / backend/.env."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["local", "test", "staging", "production"] = "local"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://rekebo_app:rekebo_dev_only@localhost:5432/rekebo"
    migrator_database_url: str = (
        "postgresql+asyncpg://rekebo_migrator:rekebo_dev_only@localhost:5432/rekebo"
    )
    redis_url: str = "redis://localhost:6379/0"

    # Client compatibility (ADR-0015): clients below these versions must update.
    min_supported_web_version: str = "0.0.0"
    min_supported_mobile_version: str = "0.0.0"
    maintenance_message: str | None = None

    cors_allow_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
