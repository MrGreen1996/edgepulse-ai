from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ReplyKeyboardMarkup, ReplyKeyboardRemove
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import TradingAccount
from app.models.user import User
from bot.handlers.journal_callbacks import handle_quick_journal_callback
from bot.handlers.onboarding import (
    cmd_start,
    handle_contact_share,
    handle_invalid_onboarding_input,
)
from bot.services.sync_listener import handle_outbound_event
from bot.states import OnboardingStates
from tests.conftest import FakeAsyncRedis, register_sample_user


class SpyApiClient:
    """Routes Telegram bot onboarding calls directly into the FastAPI test app."""

    def __init__(self, async_client: httpx.AsyncClient, internal_secret: str) -> None:
        self.async_client = async_client
        self.internal_secret = internal_secret

    async def get_user_status(self, telegram_id: int) -> dict:
        resp = await self.async_client.get(
            f"/api/v1/internal/telegram/user/{telegram_id}/status",
            headers={"X-Internal-Secret": self.internal_secret},
        )
        return resp.json()["data"]

    async def register_contact(
        self,
        telegram_id: int,
        contact_user_id: int,
        phone_number: str,
        full_name: str | None,
        telegram_username: str | None,
    ) -> dict:
        resp = await self.async_client.post(
            "/api/v1/internal/telegram/register-contact",
            headers={"X-Internal-Secret": self.internal_secret},
            json={
                "telegram_id": telegram_id,
                "contact_user_id": contact_user_id,
                "phone_number": phone_number,
                "full_name": full_name,
                "telegram_username": telegram_username,
                "locale": "fa",
            },
        )
        data = resp.json()
        if resp.status_code >= 400 or not data.get("success"):
            raise RuntimeError(data["error"]["message"])
        return data["data"]

    async def patch_trade_journal(
        self,
        telegram_id: int,
        trade_id: str,
        patch_payload: dict,
    ) -> dict:
        resp = await self.async_client.patch(
            f"/api/v1/trades/{trade_id}/journal",
            headers={
                "X-Internal-Secret": self.internal_secret,
                "X-Telegram-Id": str(telegram_id),
            },
            json={**patch_payload, "completed_via": "TELEGRAM"},
        )
        data = resp.json()
        if resp.status_code >= 400 or not data.get("success"):
            raise RuntimeError(data["error"]["message"])
        return data["data"]


def _make_fsm_context(storage: MemoryStorage, user_id: int) -> FSMContext:
    return FSMContext(
        storage=storage,
        key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id),
    )


def _make_fake_message(
    user_id: int,
    text: str | None = None,
    contact: dict | None = None,
):
    contact_ns = SimpleNamespace(**contact) if contact is not None else None
    msg = SimpleNamespace(
        from_user=SimpleNamespace(
            id=user_id,
            full_name="Test Trader",
            username="tg_test_trader",
        ),
        chat=SimpleNamespace(id=user_id),
        text=text,
        contact=contact_ns,
        answer=AsyncMock(),
    )
    return msg


@pytest.mark.asyncio
async def test_telegram_onboarding_rejects_manual_text_and_spoofed_contact_and_accepts_own_contact(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    storage = MemoryStorage()
    api_client = SpyApiClient(async_client, internal_secret)
    tg_user_id = 333444555
    state = _make_fsm_context(storage, tg_user_id)

    # 1. /start enters awaiting_contact and shows ONLY Share Contact keyboard
    start_msg = _make_fake_message(user_id=tg_user_id, text="/start")
    await cmd_start(start_msg, state=state, api_client=api_client)
    assert await state.get_state() == OnboardingStates.awaiting_contact.state
    start_markup = start_msg.answer.call_args.kwargs["reply_markup"]
    assert isinstance(start_markup, ReplyKeyboardMarkup)
    assert start_markup.keyboard[0][0].request_contact is True

    # 2. Manual typed phone text in awaiting_contact -> REJECTED, no user created
    typed_msg = _make_fake_message(user_id=tg_user_id, text="+989121234567")
    await handle_invalid_onboarding_input(typed_msg)
    assert "ورود دستی شماره غیرفعال است" in typed_msg.answer.call_args.kwargs["text"]
    assert isinstance(typed_msg.answer.call_args.kwargs["reply_markup"], ReplyKeyboardMarkup)
    assert (await db_session.execute(select(func.count(User.id)))).scalar() == 0

    # 3. Spoofed forwarded contact (contact.user_id != from_user.id) -> REJECTED, no user created
    spoof_msg = _make_fake_message(
        user_id=tg_user_id,
        contact={"phone_number": "+989129990000", "user_id": 999888777},
    )
    await handle_contact_share(spoof_msg, state=state, api_client=api_client)
    assert "خطای امنیتی" in spoof_msg.answer.call_args.kwargs["text"]
    assert await state.get_state() == OnboardingStates.awaiting_contact.state
    assert (await db_session.execute(select(func.count(User.id)))).scalar() == 0

    # 4. Genuine shared contact (contact.user_id == from_user.id) -> ACCEPTED
    valid_msg = _make_fake_message(
        user_id=tg_user_id,
        contact={"phone_number": "+989121234567", "user_id": tg_user_id},
    )
    await handle_contact_share(valid_msg, state=state, api_client=api_client)
    assert await state.get_state() is None
    assert valid_msg.answer.call_count == 2
    assert isinstance(valid_msg.answer.call_args_list[0].kwargs["reply_markup"], ReplyKeyboardRemove)
    welcome_html = valid_msg.answer.call_args_list[1].kwargs["text"]
    assert "ep_live_" in welcome_html

    # Verify DB persistence
    user_count = (await db_session.execute(select(func.count(User.id)))).scalar()
    acct_count = (await db_session.execute(select(func.count(TradingAccount.id)))).scalar()
    assert user_count == 1
    assert acct_count == 1


@pytest.mark.asyncio
async def test_backend_internal_endpoint_rejects_spoofed_contact_user_id(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    resp = await async_client.post(
        "/api/v1/internal/telegram/register-contact",
        headers={"X-Internal-Secret": internal_secret},
        json={
            "telegram_id": 111222333,
            "contact_user_id": 444555666,
            "phone_number": "+989121234567",
        },
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "CONTACT_SPOOF_DETECTED"


@pytest.mark.asyncio
async def test_telegram_bidirectional_sync_and_callback_update(
    async_client: httpx.AsyncClient,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    from datetime import datetime, timezone
    from uuid import UUID

    tg_id = 123987456
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=tg_id,
        phone_number="+989128887766",
        username_hint="bidir_trader",
    )
    open_resp = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers={"X-EA-Token": reg["ea_api_token"]},
        json={
            "broker_ticket": 8801,
            "symbol": "GBPUSD",
            "direction": "BUY",
            "open_time": datetime.now(timezone.utc).isoformat(),
            "volume_lots": 0.3,
            "actual_entry_price": 1.2700,
            "initial_sl": 1.2670,
            "initial_tp": 1.2790,
        },
    )
    trade_id = open_resp.json()["data"]["trade_id"]

    fake_bot = SimpleNamespace(
        send_message=AsyncMock(return_value=SimpleNamespace(message_id=901)),
        edit_message_text=AsyncMock(),
    )

    # 1. Bot sends interactive card on trade.opened
    await handle_outbound_event(
        fake_bot,
        fake_redis,
        {
            "type": "trade.opened",
            "payload": {
                "trade_id": trade_id,
                "telegram_id": tg_id,
                "symbol": "GBPUSD",
                "direction": "BUY",
                "volume_lots": 0.3,
                "actual_entry_price": 1.27,
                "throttled": False,
            },
        },
    )
    assert fake_bot.send_message.call_count == 1

    # 2. Inline callback updates journal via backend with completed_via="TELEGRAM"
    api_client = SpyApiClient(async_client, internal_secret)
    cb = SimpleNamespace(
        data=f"jr:{UUID(trade_id).hex}:h:BULLISH",
        from_user=SimpleNamespace(id=tg_id),
        message=SimpleNamespace(
            text="Card",
            html_text="Card",
            reply_markup=None,
            edit_text=AsyncMock(),
        ),
        answer=AsyncMock(),
    )
    await handle_quick_journal_callback(cb, api_client=api_client)
    cb.answer.assert_called_once()
    assert "ثبت و با وب سینک شد" in cb.answer.call_args.args[0]

    # 3. Web update triggers edit_message_text to mark prompt completed on Telegram
    await handle_outbound_event(
        fake_bot,
        fake_redis,
        {
            "type": "journal.updated",
            "payload": {
                "trade_id": trade_id,
                "completed_via": "WEB",
            },
        },
    )
    fake_bot.edit_message_text.assert_called_once()
    assert "✅ ثبت شد از طریق پنل وب" in fake_bot.edit_message_text.call_args.kwargs["text"]
