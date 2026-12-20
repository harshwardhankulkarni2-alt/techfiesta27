from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_name: str = "POORNA API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "change-me-to-a-long-random-string"
    access_token_expire_minutes: int = 480
    frontend_url: str = "http://localhost:5173"

    # Database
    database_url: str = "postgresql+psycopg://poorna:poorna@db:5432/poorna"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("postgres://"):
                return "postgresql+psycopg://" + raw[len("postgres://") :]
            if raw.startswith("postgresql://"):
                return "postgresql+psycopg://" + raw[len("postgresql://") :]
            return raw
        return value

    @field_validator("frontend_url", mode="before")
    @classmethod
    def _normalize_frontend_url(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value

    # AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    ai_mode: Literal["live", "cache", "mock"] = "mock"
    ai_timeout_seconds: int = 25
    ai_auto_fallback: bool = True

    # Files
    upload_dir: str = "/data/uploads"
    ai_cache_dir: str = "/data/ai_cache"
    max_upload_mb: int = 25

    # Invites / email
    invite_expiry_days: int = 7
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "poorna@example.edu"


@lru_cache
def get_settings() -> Settings:
    cfg = Settings()
    if cfg.app_env.lower() == "production" and cfg.secret_key in {
        "",
        "change-me-to-a-long-random-string",
    }:
        raise RuntimeError("SECRET_KEY must be set to a strong random value in production.")
    return cfg


settings = get_settings()
