from __future__ import annotations

import builtins
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Force isolated test configuration before importing app modules
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["DATABASE_URL_SYNC"] = "sqlite:///:memory:"
os.environ["REDIS_URL"] = "redis://127.0.0.1:6379/0"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-edgepulse-unit-tests-64chars"
os.environ["EA_TOKEN_PEPPER"] = "test-ea-token-pepper-for-edgepulse-unit-tests-64chars"
os.environ["TELEGRAM_BOT_TOKEN"] = "123456789:TEST_TELEGRAM_BOT_TOKEN_FOR_HMAC"
os.environ["SUPABASE_URL"] = "https://example.supabase.co"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
os.environ["SUPABASE_STORAGE_BUCKET"] = "edgepulse-media"

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
BOT_DIR = REPO_ROOT / "telegram-bot"
for p in (str(BACKEND_DIR), str(BOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.config import get_settings
from app.core.db import get_db
from app.core.redis import RedisManager, redis_manager
from app.core.security import derive_internal_bot_secret
from app.main import create_app
from app.models import Base
from app.api.deps import get_redis
from app.api.v1.ea import get_storage as ea_get_storage
from app.api.v1.trades import get_storage as trades_get_storage

get_settings.cache_clear()


class FakePubSub:
    def __init__(self) -> None:
        self.channels: builtins.set[str] = set()

    async def subscribe(self, *channels: str) -> None:
        self.channels.update(channels)

    async def unsubscribe(self, *channels: str) -> None:
        for ch in channels:
            self.channels.discard(ch)

    async def get_message(self, ignore_subscribe_messages: bool = True, timeout: float = 1.0) -> None:
        return None

    async def aclose(self) -> None:
        self.channels.clear()


class FakeAsyncRedis:
    """In-memory deterministic Redis double for isolated test execution."""

    def __init__(self) -> None:
        self.kv: dict[str, str] = {}
        self.sets: dict[str, builtins.set[str]] = defaultdict(set)
        self.published: list[tuple[str, str]] = []
        self.enqueued_jobs: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> str | None:
        return self.kv.get(key)

    async def set(self, key: str, value: Any, ex: int | None = None) -> bool:
        self.kv[key] = str(value)
        return True

    async def incr(self, key: str) -> int:
        val = int(self.kv.get(key, "0")) + 1
        self.kv[key] = str(val)
        return val

    async def expire(self, key: str, seconds: int) -> bool:
        return True

    async def sadd(self, key: str, *values: str) -> int:
        before = len(self.sets[key])
        self.sets[key].update(values)
        return len(self.sets[key]) - before

    async def smembers(self, key: str) -> builtins.set[str]:
        return set(self.sets.get(key, set()))

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        return 1

    def pubsub(self) -> FakePubSub:
        return FakePubSub()

    async def aclose(self) -> None:
        return None


class FakeStorageClient:
    is_configured = True

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def upload_bytes(
        self,
        object_path: str,
        data: bytes,
        content_type: str = "image/png",
        upsert: bool = True,
    ) -> dict[str, Any]:
        self.objects[object_path] = data
        return {"Key": f"edgepulse-media/{object_path}"}

    async def create_signed_url(
        self,
        object_path: str,
        expires_in: int | None = None,
    ) -> str | None:
        return f"https://example.supabase.co/storage/v1/object/sign/edgepulse-media/{object_path}?token=signed"

    async def delete_object(self, object_path: str) -> bool:
        self.objects.pop(object_path, None)
        return True

    async def download_bytes(self, object_path: str) -> bytes | None:
        return self.objects.get(object_path)


@pytest.fixture
async def db_session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def fake_redis() -> FakeAsyncRedis:
    return FakeAsyncRedis()


@pytest.fixture
def fake_storage() -> FakeStorageClient:
    return FakeStorageClient()


@pytest.fixture
async def test_app(db_session: AsyncSession, fake_redis: FakeAsyncRedis, fake_storage: FakeStorageClient):
    app = create_app()
    test_redis_mgr = RedisManager(get_settings())
    test_redis_mgr.set_client_for_testing(fake_redis)
    redis_manager.set_client_for_testing(fake_redis)

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = lambda: test_redis_mgr
    app.dependency_overrides[ea_get_storage] = lambda: fake_storage
    app.dependency_overrides[trades_get_storage] = lambda: fake_storage

    yield app
    app.dependency_overrides.clear()


@pytest.fixture
async def async_client(test_app):
    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.fixture
def internal_secret() -> str:
    cfg = get_settings()
    return derive_internal_bot_secret(cfg.TELEGRAM_BOT_TOKEN, cfg.EA_TOKEN_PEPPER)


async def register_sample_user(
    async_client: httpx.AsyncClient,
    internal_secret: str,
    telegram_id: int = 555000111,
    phone_number: str = "+989121112233",
    username_hint: str = "alitrader",
) -> dict[str, Any]:
    resp = await async_client.post(
        "/api/v1/internal/telegram/register-contact",
        headers={"X-Internal-Secret": internal_secret},
        json={
            "telegram_id": telegram_id,
            "contact_user_id": telegram_id,
            "phone_number": phone_number,
            "full_name": "Ali Trader",
            "telegram_username": username_hint,
            "locale": "fa",
        },
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["data"]
