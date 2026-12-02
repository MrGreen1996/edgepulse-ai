from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings


def build_async_engine(settings: Settings | None = None) -> AsyncEngine:
    cfg = settings or get_settings()
    url = cfg.DATABASE_URL
    kwargs: dict[str, Any] = {
        "pool_pre_ping": True,
        "echo": False,
    }
    if url.startswith("postgresql+asyncpg://"):
        # Supavisor / Supabase Session Pooler compatibility
        kwargs["connect_args"] = {
            "statement_cache_size": 0,
            "ssl": "require",
        }
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        kwargs["pool_recycle"] = 1800
    return create_async_engine(url, **kwargs)


engine = build_async_engine()
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
