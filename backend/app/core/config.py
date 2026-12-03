from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"


def normalize_redis_url(url: str) -> str:
    """Ensure Upstash Redis URLs always use TLS (rediss://)."""
    cleaned = url.strip()
    if cleaned.startswith("redis://"):
        parsed = urlparse(cleaned)
        if parsed.hostname and "upstash.io" in parsed.hostname.lower():
            return "rediss://" + cleaned[len("redis://"):]
    return cleaned


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_ENV: str = "development"
    APP_DOMAIN: str = "https://journal.samogroup.company"
    API_BASE_URL: str = "https://journal.samogroup.company/api/v1"
    WS_BASE_URL: str = "wss://journal.samogroup.company/ws/v1"
    BACKEND_PORT: int = 8020
    FRONTEND_PORT: int = 3020

    JWT_SECRET_KEY: str = Field(default="dev-only-jwt-secret-change-me-in-production-64chars")
    EA_TOKEN_PEPPER: str = Field(default="dev-only-ea-pepper-change-me-in-production-64chars")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/edgepulse"
    DATABASE_URL_SYNC: str = "postgresql://postgres:postgres@127.0.0.1:5432/edgepulse"

    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "edgepulse-media"

    REDIS_URL: str = "redis://127.0.0.1:6379/0"

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = "Edge_Pulse_AI_bot"
    ADMIN_TELEGRAM_ID: str = ""

    GEMINI_API_KEY: str = ""
    GEMINI_FLASH_MODEL: str = "gemini-2.5-flash"
    GEMINI_PRO_MODEL: str = "gemini-2.5-pro"

    FCM_SERVER_KEY: str = ""
    FCM_PROJECT_ID: str = ""
    RATE_LIMIT_ENABLED: bool = True

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    MAGIC_LOGIN_EXPIRE_MINUTES: int = 10
    SIGNED_URL_TTL_SECONDS: int = 3600

    @property
    def redis_tls_url(self) -> str:
        return normalize_redis_url(self.REDIS_URL)

    @property
    def cors_origins(self) -> list[str]:
        origins = {
            self.APP_DOMAIN.rstrip("/"),
            "https://journal.samogroup.company",
            "http://localhost:3020",
            "http://127.0.0.1:3020",
            "https://web.telegram.org",
        }
        return sorted(origins)


@lru_cache
def get_settings() -> Settings:
    return Settings()
