from __future__ import annotations

import hashlib
import hmac
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"


def normalize_redis_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("redis://"):
        parsed = urlparse(cleaned)
        if parsed.hostname and "upstash.io" in parsed.hostname.lower():
            return "rediss://" + cleaned[len("redis://"):]
    return cleaned


class BotSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_DOMAIN: str = "https://journal.samogroup.company"
    BACKEND_PORT: int = 8020
    API_BASE_URL: str = ""
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = "Edge_Pulse_AI_bot"
    EA_TOKEN_PEPPER: str = "dev-only-ea-pepper-change-me-in-production-64chars"

    @property
    def redis_tls_url(self) -> str:
        return normalize_redis_url(self.REDIS_URL)

    @property
    def internal_api_base_url(self) -> str:
        base = self.API_BASE_URL.strip().rstrip("/")
        if base:
            return base if base.endswith("/api/v1") else f"{base}/api/v1"
        return f"http://127.0.0.1:{self.BACKEND_PORT}/api/v1"

    @property
    def miniapp_url(self) -> str:
        return f"{self.APP_DOMAIN.rstrip('/')}/miniapp"

    @property
    def internal_secret(self) -> str:
        msg = f"edgepulse-internal-tg:{self.TELEGRAM_BOT_TOKEN}".encode("utf-8")
        return hmac.new(
            self.EA_TOKEN_PEPPER.encode("utf-8"),
            msg,
            hashlib.sha256,
        ).hexdigest()


@lru_cache
def get_bot_settings() -> BotSettings:
    return BotSettings()
