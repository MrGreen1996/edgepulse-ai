from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import Trade
from bot.services.sync_listener import run_outbound_sync_listener
from tests.conftest import FakeAsyncRedis, register_sample_user


@pytest.mark.asyncio
async def test_rr_realized_uses_initial_sl_before_balance_fallback(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=901001,
        phone_number="+989120001001",
        username_hint="rr_priority_trader",
    )
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}

    # Account balance = $10,000 -> 1% balance fallback would be $100
    hb = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={"balance": 10000.0, "equity": 10000.0},
    )
    assert hb.status_code == 200

    now = datetime.now(timezone.utc)
    # 0.01 lot trade risking $5 (entry=1.08500, SL=1.08000 -> 50 pips = 0.00500)
    # risk_amount_usd omitted -> must compute rr_realized from exact SL distance
    op = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 11001,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": now.isoformat(),
            "volume_lots": 0.01,
            "actual_entry_price": 1.08500,
            "initial_sl": 1.08000,
            "initial_tp": 1.09500,
        },
    )
    assert op.status_code == 202

    # Exit at 1.09500 (+100 pips -> +2.0R) with $10 net_pnl
    cl = await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 11001,
            "close_time": (now + timedelta(minutes=15)).isoformat(),
            "exit_price": 1.09500,
            "gross_pnl": 10.0,
            "net_pnl": 10.0,
        },
    )
    assert cl.status_code == 202
    assert cl.json()["data"]["rr_realized"] == 2.0

    # When BOTH risk_amount_usd AND initial_sl (0.00000) are absent, fallback 1% ($100) applies -> 10/100 = 0.10
    op2 = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 11002,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": (now + timedelta(minutes=20)).isoformat(),
            "volume_lots": 0.01,
            "actual_entry_price": 1.08500,
            "initial_sl": 0.00000,
            "initial_tp": 0.00000,
        },
    )
    assert op2.status_code == 202

    cl2 = await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 11002,
            "close_time": (now + timedelta(minutes=30)).isoformat(),
            "exit_price": 1.09500,
            "gross_pnl": 10.0,
            "net_pnl": 10.0,
            "final_sl": 0.0,
            "final_tp": 0.0,
        },
    )
    assert cl2.status_code == 202
    assert cl2.json()["data"]["rr_realized"] == 0.1


@pytest.mark.asyncio
async def test_zero_sl_tp_normalized_to_none_and_sl_removal_detected(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=901002,
        phone_number="+989120001002",
        username_hint="zero_sl_trader",
    )
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    now = datetime.now(timezone.utc)

    # Pending with 0.0 SL/TP normalizes to None
    p = await async_client.post(
        "/api/v1/ea/events/pending",
        headers=ea_headers,
        json={
            "broker_ticket": 12001,
            "event_action": "PENDING_PLACED",
            "symbol": "GBPUSD",
            "direction": "BUY",
            "order_type": "BUY_LIMIT",
            "entry_price": 1.26000,
            "sl": 0.0,
            "tp": 0.0,
            "volume_lots": 0.1,
            "event_time": now.isoformat(),
        },
    )
    assert p.status_code == 202
    pending_row = (
        await db_session.execute(select(Trade).where(Trade.broker_ticket == 12001))
    ).scalar_one()
    assert pending_row.initial_sl is None
    assert pending_row.initial_tp is None

    # Open with valid SL, then remove SL via new_sl=0.0 -> normalized None and SL_WIDENED
    op = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 12002,
            "symbol": "GBPUSD",
            "direction": "BUY",
            "open_time": now.isoformat(),
            "volume_lots": 0.1,
            "actual_entry_price": 1.27000,
            "initial_sl": 1.26500,
            "initial_tp": 0.0,
        },
    )
    assert op.status_code == 202
    open_row = (
        await db_session.execute(select(Trade).where(Trade.broker_ticket == 12002))
    ).scalar_one()
    assert open_row.initial_tp is None

    mod = await async_client.post(
        "/api/v1/ea/events/trade-modified",
        headers=ea_headers,
        json={
            "broker_ticket": 12002,
            "event_time": (now + timedelta(minutes=2)).isoformat(),
            "old_sl": 1.26500,
            "new_sl": 0.0,
            "price_at_event": 1.26700,
        },
    )
    assert mod.status_code == 202
    assert mod.json()["data"]["intervention_type"] == "SL_WIDENED"
    await db_session.refresh(open_row)
    assert open_row.final_sl is None


@pytest.mark.asyncio
async def test_prev_trade_outcome_sequence_none_win_loss_be(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=901003,
        phone_number="+989120001003",
        username_hint="prev_outcome_trader",
    )
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    t0 = datetime.now(timezone.utc)

    async def open_and_close(ticket: int, offset_min: int, net_pnl: float) -> str | None:
        op = await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_headers,
            json={
                "broker_ticket": ticket,
                "symbol": "XAUUSD",
                "direction": "BUY",
                "open_time": (t0 + timedelta(minutes=offset_min)).isoformat(),
                "volume_lots": 0.1,
                "actual_entry_price": 2650.0,
                "initial_sl": 2645.0,
            },
        )
        assert op.status_code == 202
        row = (
            await db_session.execute(select(Trade).where(Trade.broker_ticket == ticket))
        ).scalar_one()
        outcome_recorded = row.prev_trade_outcome

        cl = await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_headers,
            json={
                "broker_ticket": ticket,
                "close_time": (t0 + timedelta(minutes=offset_min + 5)).isoformat(),
                "exit_price": 2655.0 if net_pnl > 0 else (2645.0 if net_pnl < 0 else 2650.0),
                "gross_pnl": net_pnl,
                "net_pnl": net_pnl,
            },
        )
        assert cl.status_code == 202
        return outcome_recorded

    assert await open_and_close(13001, 0, 150.0) is None
    assert await open_and_close(13002, 10, -75.0) == "WIN"
    assert await open_and_close(13003, 20, 0.0) == "LOSS"

    op4 = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 13004,
            "symbol": "XAUUSD",
            "direction": "BUY",
            "open_time": (t0 + timedelta(minutes=30)).isoformat(),
            "volume_lots": 0.1,
            "actual_entry_price": 2650.0,
            "initial_sl": 2645.0,
        },
    )
    assert op4.status_code == 202
    t4 = (await db_session.execute(select(Trade).where(Trade.broker_ticket == 13004))).scalar_one()
    assert t4.prev_trade_outcome == "BE"


@pytest.mark.asyncio
async def test_smart_scalper_throttling_counts_opens_only(
    async_client: httpx.AsyncClient,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=901004,
        phone_number="+989120001004",
        username_hint="scalper_throttle_trader",
    )
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    t0 = datetime.now(timezone.utc)

    def _tg_events() -> list[dict]:
        return [
            json.loads(msg)
            for ch, msg in fake_redis.published
            if ch == "telegram:outbound"
        ]

    # 3 full open+close cycles -> counter reaches 3, none should be throttled
    for idx in range(1, 4):
        ticket = 14000 + idx
        await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_headers,
            json={
                "broker_ticket": ticket,
                "symbol": "EURUSD",
                "direction": "BUY",
                "open_time": (t0 + timedelta(minutes=idx)).isoformat(),
                "volume_lots": 0.1,
                "actual_entry_price": 1.0850,
                "initial_sl": 1.0840,
            },
        )
        assert _tg_events()[-1]["payload"]["throttled"] is False

        await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_headers,
            json={
                "broker_ticket": ticket,
                "close_time": (t0 + timedelta(minutes=idx, seconds=30)).isoformat(),
                "exit_price": 1.0860,
                "gross_pnl": 10.0,
                "net_pnl": 10.0,
            },
        )
        assert _tg_events()[-1]["payload"]["throttled"] is False

    # Counter in Redis must be 3 (not 6!)
    assert fake_redis.kv[f"throttle:trades:{reg['user_id']}"] == "3"

    # 4th open triggers throttle
    await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 14004,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": (t0 + timedelta(minutes=5)).isoformat(),
            "volume_lots": 0.1,
            "actual_entry_price": 1.0850,
            "initial_sl": 1.0840,
        },
    )
    assert _tg_events()[-1]["payload"]["throttled"] is True


@pytest.mark.asyncio
async def test_sync_listener_reconnects_and_resubscribes_on_redis_disconnect():
    subscribe_calls = 0
    delivered_after_reconnect = asyncio.Event()

    class FlakyPubSub:
        def __init__(self, conn_num: int) -> None:
            self.conn_num = conn_num
            self.calls = 0

        async def subscribe(self, *channels: str) -> None:
            nonlocal subscribe_calls
            subscribe_calls += 1

        async def get_message(self, ignore_subscribe_messages: bool = True, timeout: float = 1.0):
            self.calls += 1
            if self.conn_num == 1:
                if self.calls == 1:
                    raise RedisConnectionError("Simulated Upstash TLS disconnect")
                return None
            if self.calls == 1:
                return {
                    "data": json.dumps(
                        {
                            "type": "trade.opened",
                            "payload": {
                                "trade_id": "11111111-1111-1111-1111-111111111111",
                                "telegram_id": 777888,
                                "symbol": "EURUSD",
                                "direction": "BUY",
                                "volume_lots": 0.1,
                                "actual_entry_price": 1.085,
                                "throttled": False,
                            },
                        }
                    )
                }
            await asyncio.sleep(0.05)
            return None

        async def unsubscribe(self, *channels: str) -> None:
            return None

        async def aclose(self) -> None:
            return None

    class FlakyRedisClient:
        def __init__(self, conn_num: int) -> None:
            self.conn_num = conn_num
            self.kv: dict[str, str] = {}

        def pubsub(self) -> FlakyPubSub:
            return FlakyPubSub(self.conn_num)

        async def set(self, key: str, value: str, ex: int | None = None) -> bool:
            self.kv[key] = value
            return True

        async def sadd(self, key: str, *vals: str) -> int:
            return len(vals)

        async def expire(self, key: str, ttl: int) -> bool:
            return True

        async def aclose(self) -> None:
            return None

    conn_counter = 0

    def factory(_url: str, decode_responses: bool = True):
        nonlocal conn_counter
        conn_counter += 1
        return FlakyRedisClient(conn_counter)

    async def fake_send_message(**kwargs):
        delivered_after_reconnect.set()
        return SimpleNamespace(message_id=501)

    fake_bot = SimpleNamespace(send_message=AsyncMock(side_effect=fake_send_message))

    task = asyncio.create_task(
        run_outbound_sync_listener(
            fake_bot,
            "rediss://fake",
            redis_factory=factory,
            base_backoff=0.05,
            max_backoff=0.1,
        )
    )
    try:
        await asyncio.wait_for(delivered_after_reconnect.wait(), timeout=2.0)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert conn_counter >= 2
    assert subscribe_calls >= 2
    assert fake_bot.send_message.call_count == 1
