from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.redis import RedisManager
from app.models.trading import Trade, TradeJournalEntry, TradingAccount
from app.services.connection_status import is_ea_connected
from app.services.gamification import compute_trade_discipline_score
from bot.config import BotSettings
from bot.handlers.journal_callbacks import cancel_custom_exit_reason, handle_custom_exit_reason, handle_quick_journal_callback
from bot.keyboards.journal import quick_journal_keyboard
from bot.services.api_client import BackendApiClient, BackendRetryTransport
from bot.services.sync_listener import run_outbound_sync_listener
from bot.states import JournalStates
from tests.conftest import FakeAsyncRedis, register_sample_user

ROOT = Path(__file__).resolve().parents[2]
TRADE_TIME = datetime(2026, 6, 1, 10, tzinfo=timezone.utc)
CUSTOM_REASON = "ترس از برگشت قیمت قبل از خبر"


async def _session(client, secret):
    registration = await register_sample_user(client, secret)
    response = await client.post("/api/v1/auth/login", json={"identifier": registration["username"], "password": registration["temporary_password"]})
    assert response.status_code == 200, response.text
    return registration, response.json()["data"]["access_token"]


async def _open(client, registration, ticket=9_007_199_254_740_993):
    response = await client.post("/api/v1/ea/events/trade-opened", headers={"X-EA-Token": registration["ea_api_token"]}, json={
        "broker_ticket": str(ticket), "symbol": "EURUSD", "direction": "BUY", "entry_tf": "M5",
        "open_time": TRADE_TIME.isoformat(), "volume_lots": "0.1", "actual_entry_price": "1.0850",
        "initial_sl": "1.0840", "initial_tp": "1.0880",
    })
    assert response.status_code == 202, response.text
    return response.json()["data"]["trade_id"]


@pytest.mark.parametrize("payload,expected_status", [
    ({"exit_reason": "NOT_FOLLOWING_PLAN"}, 200),
    ({"exit_reason": "CUSTOM", "exit_reason_custom": f"  {CUSTOM_REASON}  "}, 200),
    ({"exit_reason": "CUSTOM"}, 422),
    ({"exit_reason": "CUSTOM", "exit_reason_custom": "  \t\n "}, 422),
    ({"exit_reason": "CUSTOM", "exit_reason_custom": "a" * 281}, 422),
    ({"exit_reason": "CUSTOM", "exit_reason_custom": " a "}, 200),
    ({"exit_reason": "CUSTOM", "exit_reason_custom": 123}, 422),
    ({"exit_reason": "CUSTOM", "exit_reason_custom": "a" * 280}, 200),
    ({"exit_reason": "STOP_LOSS", "exit_reason_custom": "discard" * 50}, 200),
])
async def test_exit_reason_validation_persistence_and_detail(async_client, db_session, fake_redis, internal_secret, payload, expected_status):
    registration, token = await _session(async_client, internal_secret)
    trade_id = await _open(async_client, registration)
    headers = {"Authorization": f"Bearer {token}"}
    response = await async_client.patch(f"/api/v1/trades/{trade_id}/journal", headers=headers, json=payload)
    assert response.status_code == expected_status, response.text
    if expected_status == 422:
        assert not [json.loads(raw) for _, raw in fake_redis.published if json.loads(raw)["type"] == "journal.updated"]
        return
    journal = response.json()["data"]
    assert journal["exit_reason"] == payload["exit_reason"]
    assert journal["exit_reason_custom"] == (payload["exit_reason_custom"].strip() if payload["exit_reason"] == "CUSTOM" else None)
    detail = (await async_client.get(f"/api/v1/trades/{trade_id}", headers=headers)).json()["data"]
    assert detail["journal_entry"]["exit_reason"] == payload["exit_reason"]
    row = (await db_session.execute(select(TradeJournalEntry).where(TradeJournalEntry.trade_id == UUID(trade_id)))).scalar_one()
    assert row.exit_reason == payload["exit_reason"]
    assert row.is_completed is True
    events = [json.loads(raw) for channel, raw in fake_redis.published if channel == f"user:{registration['user_id']}:events"]
    assert events[-1]["type"] == "journal.updated"
    assert events[-1]["payload"]["exit_reason_custom"] == row.exit_reason_custom


async def test_switching_custom_reason_clears_text_and_preserves_partial_journal(async_client, internal_secret):
    registration, token = await _session(async_client, internal_secret)
    trade_id = await _open(async_client, registration)
    headers = {"Authorization": f"Bearer {token}"}
    url = f"/api/v1/trades/{trade_id}/journal"
    for payload in [
        {"exit_reason": "CUSTOM", "exit_reason_custom": CUSTOM_REASON, "notes_text": "keep notes", "sl_reason": "structure"},
        {"confidence_pct": 82},
        {"exit_reason": "NOT_FOLLOWING_PLAN"},
    ]:
        response = await async_client.patch(url, headers=headers, json=payload)
        assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["exit_reason_custom"] is None
    assert data["notes_text"] == "keep notes"
    assert data["sl_reason"] == "structure"
    assert data["confidence_pct"] == 82
    assert data["completed_via"] == "WEB"


async def test_custom_text_only_patch_is_validated_before_changing_saved_journal(async_client, db_session, internal_secret):
    registration, token = await _session(async_client, internal_secret)
    trade_id = await _open(async_client, registration)
    headers = {"Authorization": f"Bearer {token}"}
    url = f"/api/v1/trades/{trade_id}/journal"
    response = await async_client.patch(url, headers=headers, json={"exit_reason": "CUSTOM", "exit_reason_custom": CUSTOM_REASON})
    assert response.status_code == 200
    for value in [None, "  \t\n"]:
        response = await async_client.patch(url, headers=headers, json={"exit_reason_custom": value})
        assert response.status_code == 422
        saved = (await db_session.execute(select(TradeJournalEntry).where(TradeJournalEntry.trade_id == UUID(trade_id)))).scalar_one()
        assert saved.exit_reason_custom == CUSTOM_REASON
    response = await async_client.patch(url, headers=headers, json={"exit_reason_custom": "  revised reason  "})
    assert response.json()["data"]["exit_reason_custom"] == "revised reason"


def test_plan_nonadherence_reduces_only_plan_component():
    trade = Trade(direction="BUY", initial_sl=Decimal("1.08"), actual_entry_price=Decimal("1.085"), risk_percent=Decimal("0.5"), open_time=TRADE_TIME)
    journal = TradeJournalEntry(is_completed=True, setup_grade="A+", emotion_before=[], emotion_during=[])
    before = compute_trade_discipline_score(trade, journal, [], None, 10000, None)
    journal.exit_reason = "NOT_FOLLOWING_PLAN"
    after = compute_trade_discipline_score(trade, journal, [], None, 10000, None)
    assert before["discipline_score"] - after["discipline_score"] == 25


async def test_telegram_inline_and_typed_custom_reason_reach_backend_and_pubsub(async_client, test_app, db_session, fake_redis, internal_secret, monkeypatch):
    registration, _ = await _session(async_client, internal_secret)
    trade_id = await _open(async_client, registration)
    settings = get_settings()
    api = BackendApiClient(BotSettings(API_BASE_URL="http://testserver/api/v1", TELEGRAM_BOT_TOKEN=settings.TELEGRAM_BOT_TOKEN, EA_TOKEN_PEPPER=settings.EA_TOKEN_PEPPER))
    monkeypatch.setattr("bot.services.api_client.backend_http_client", lambda _timeout: httpx.AsyncClient(transport=httpx.ASGITransport(app=test_app)))
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=555000111, user_id=555000111))
    source_message = SimpleNamespace(chat=SimpleNamespace(id=555000111), message_id=7, text="Trade closed", html_text="Trade closed", reply_markup=None, edit_text=AsyncMock(), answer=AsyncMock())
    callback = SimpleNamespace(data=f"jr:{UUID(trade_id).hex}:x:NOT_FOLLOWING_PLAN", from_user=SimpleNamespace(id=555000111), message=source_message, answer=AsyncMock())
    await handle_quick_journal_callback(callback, api, state)
    row = (await db_session.execute(select(TradeJournalEntry).where(TradeJournalEntry.trade_id == UUID(trade_id)))).scalar_one()
    assert row.exit_reason == "NOT_FOLLOWING_PLAN"
    assert row.completed_via == "TELEGRAM"
    callback.data = f"jr:{UUID(trade_id).hex}:x:CUSTOM"
    await handle_quick_journal_callback(callback, api, state)
    assert await state.get_state() == JournalStates.awaiting_custom_exit_reason.state
    message = SimpleNamespace(text="  ", from_user=SimpleNamespace(id=555000111), answer=AsyncMock())
    await handle_custom_exit_reason(message, state, api)
    assert await state.get_state() is not None
    message.text = f"  {CUSTOM_REASON}  "
    await handle_custom_exit_reason(message, state, api)
    assert await state.get_state() is None
    await db_session.refresh(row)
    assert (row.exit_reason, row.exit_reason_custom) == ("CUSTOM", CUSTOM_REASON)
    events = [json.loads(raw) for channel, raw in fake_redis.published if channel == f"user:{registration['user_id']}:events" and json.loads(raw)["type"] == "journal.updated"]
    assert len(events) == 2
    assert events[-1]["payload"]["completed_via"] == "TELEGRAM"
    assert events[-1]["payload"]["exit_reason_custom"] == CUSTOM_REASON
    await state.set_state(JournalStates.awaiting_custom_exit_reason)
    await cancel_custom_exit_reason(callback, state)
    assert await state.get_state() is None
    for row_buttons in quick_journal_keyboard(trade_id).inline_keyboard:
        for button in row_buttons:
            assert len(button.callback_data.encode("utf-8")) <= 64


def _history_trade(ticket):
    return {"broker_ticket": str(ticket), "symbol": "EURUSD", "direction": "BUY", "open_time": (TRADE_TIME - timedelta(days=60)).isoformat(),
        "close_time": TRADE_TIME.isoformat(), "volume_lots": "0.1", "actual_entry_price": "1.085", "exit_price": "1.088", "gross_pnl": "30", "net_pnl": "28", "commission": "-2"}


async def test_overlapping_history_and_duplicate_tickets_preserve_journal(async_client, db_session, internal_secret):
    registration, token = await _session(async_client, internal_secret)
    headers = {"X-EA-Token": registration["ea_api_token"]}
    first = _history_trade(9007199254740993)
    second = _history_trade(9007199254740994)
    for rows in [[first, first], [first, second], [first, second]]:
        response = await async_client.post("/api/v1/ea/history-import", headers=headers, json={"trades": rows})
        assert response.status_code == 202, response.text
        if rows == [first, first]:
            trade = (await db_session.execute(select(Trade).where(Trade.broker_ticket == int(first["broker_ticket"])))).scalar_one()
            patch = await async_client.patch(f"/api/v1/trades/{trade.id}/journal", headers={"Authorization": f"Bearer {token}"}, json={"notes_text": "preserve manual notes", "exit_reason": "CUSTOM", "exit_reason_custom": CUSTOM_REASON})
            assert patch.status_code == 200, patch.text
    assert (await db_session.execute(select(func.count()).select_from(Trade))).scalar_one() == 2
    assert (await db_session.execute(select(func.count()).select_from(TradeJournalEntry))).scalar_one() == 2
    journal = (await db_session.execute(select(TradeJournalEntry).where(TradeJournalEntry.trade_id == trade.id))).scalar_one()
    assert journal.notes_text == "preserve manual notes"
    assert journal.exit_reason_custom == CUSTOM_REASON
    assert trade.open_time.replace(tzinfo=timezone.utc) < TRADE_TIME - timedelta(days=30)


async def test_single_history_batch_with_duplicate_ticket_is_idempotent(async_client, db_session, internal_secret):
    registration, _ = await _session(async_client, internal_secret)
    row = _history_trade(9007199254740998)
    response = await async_client.post("/api/v1/ea/history-import", headers={"X-EA-Token": registration["ea_api_token"]}, json={"trades": [row, row]})
    assert response.status_code == 202, response.text
    assert (await db_session.execute(select(func.count()).select_from(Trade))).scalar_one() == 1
    assert (await db_session.execute(select(func.count()).select_from(TradeJournalEntry))).scalar_one() == 1


class _SocketClient:
    """Authenticated in-process ASGI WebSocket client sharing the test event loop."""
    def __init__(self, app, token):
        self.app, self.token = app, token
        self.incoming, self.outgoing = asyncio.Queue(), asyncio.Queue()

    async def __aenter__(self):
        scope = {"type": "websocket", "asgi": {"version": "3.0", "spec_version": "2.4"}, "scheme": "ws", "path": "/ws/v1/stream", "raw_path": b"/ws/v1/stream", "query_string": f"token={self.token}".encode(), "root_path": "", "headers": [], "client": ("127.0.0.1", 12345), "server": ("testserver", 80), "subprotocols": [], "state": {}}
        self.task = asyncio.create_task(self.app(scope, self.incoming.get, self.outgoing.put))
        await self.incoming.put({"type": "websocket.connect"})
        return self

    async def frame(self, expected_type):
        for _ in range(15):
            frame = await asyncio.wait_for(self.outgoing.get(), timeout=3)
            if frame["type"] == "websocket.close":
                raise AssertionError(frame)
            if frame["type"] != "websocket.send":
                continue
            event = json.loads(frame["text"])
            assert isinstance(event["payload"], dict)
            assert datetime.fromisoformat(event["timestamp"]).tzinfo is not None
            if event["type"] == expected_type:
                return event
        raise AssertionError(f"Missing event: {expected_type}")

    async def __aexit__(self, *_args):
        await self.incoming.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(self.task, timeout=3)


@asynccontextmanager
async def _stream_broker(fake_redis, monkeypatch):
    queues = []
    class Subscription:
        async def subscribe(self, *channels):
            self.channels = channels
            self.queue = asyncio.Queue()
            queues.append(self)
        async def get_message(self, **_kwargs):
            try:
                return await asyncio.wait_for(self.queue.get(), timeout=0.05)
            except TimeoutError:
                return None
        async def unsubscribe(self, *_channels):
            self.channels = ()
        async def aclose(self):
            return None
    original_publish = fake_redis.publish
    async def publish(channel, raw):
        result = await original_publish(channel, raw)
        for subscription in queues:
            if channel in subscription.channels:
                await subscription.queue.put({"data": raw})
        return result
    monkeypatch.setattr(fake_redis, "pubsub", Subscription)
    monkeypatch.setattr(fake_redis, "publish", publish)
    yield


async def test_authenticated_websocket_receives_telegram_ea_heartbeat_and_media(async_client, test_app, db_session, fake_redis, internal_secret, monkeypatch):
    registration, token = await _session(async_client, internal_secret)
    @asynccontextmanager
    async def session_context():
        yield db_session
    monkeypatch.setattr("app.api.v1.ws.AsyncSessionLocal", session_context)
    ea_headers = {"X-EA-Token": registration["ea_api_token"]}
    bot_headers = {"X-Internal-Secret": internal_secret, "X-Telegram-Id": "555000111"}
    async with _stream_broker(fake_redis, monkeypatch), _SocketClient(test_app, token) as stream:
        await stream.frame("connected")
        await stream.incoming.put({"type": "websocket.receive", "text": json.dumps({"type": "ping"})})
        await stream.frame("pong")
        # One malformed Redis event must not terminate this WebSocket.
        await fake_redis.publish(f"user:{registration['user_id']}:events", "{broken")
        trade_id = await _open(async_client, registration)
        assert (await stream.frame("trade.opened"))["payload"]["trade_id"] == trade_id
        response = await async_client.patch(f"/api/v1/trades/{trade_id}/journal", headers=bot_headers, json={"exit_reason": "CUSTOM", "exit_reason_custom": CUSTOM_REASON, "completed_via": "TELEGRAM"})
        assert response.status_code == 200, response.text
        event = await stream.frame("journal.updated")
        assert event["payload"]["exit_reason_custom"] == CUSTOM_REASON
        response = await async_client.post("/api/v1/internal/telegram/ghost-trades", headers=bot_headers, json={"telegram_id": 555000111, "symbol": "EURUSD", "direction": "BUY", "planned_entry": 1.085, "planned_sl": 1.084, "planned_tp": 1.088})
        assert response.status_code == 201, response.text
        await stream.frame("ghost.created")
        response = await async_client.post("/api/v1/internal/telegram/checkin", headers=bot_headers, json={"telegram_id": 555000111, "sleep_score": 8, "stress_score": 2, "focus_score": 8})
        assert response.status_code == 200, response.text
        await stream.frame("readiness.updated")
        response = await async_client.post("/api/v1/internal/telegram/lock", headers=bot_headers, json={"telegram_id": 555000111, "action": "LOCK", "duration_minutes": 30, "reason": "TEST_MANUAL_LOCK"})
        assert response.status_code == 200, response.text
        assert (await stream.frame("risk.hard_locked"))["payload"]["account_id"] == registration["account_id"]
        response = await async_client.post("/api/v1/ea/heartbeat", headers=ea_headers, json={"balance": "10000", "equity": "10001"})
        assert response.status_code == 200, response.text
        assert (await stream.frame("ea.heartbeat"))["payload"]["is_ea_connected"] is True
        response = await async_client.post("/api/v1/ea/events/trade-closed", headers=ea_headers, json={"broker_ticket": "9007199254740993", "close_time": (TRADE_TIME + timedelta(minutes=20)).isoformat(), "exit_price": "1.088", "gross_pnl": "30", "net_pnl": "28"})
        assert response.status_code == 202, response.text
        await stream.frame("trade.closed")
        response = await async_client.post("/api/v1/ea/media/upload", headers=ea_headers, data={"broker_ticket": "9007199254740993", "media_type": "EA_CLOSE_ENTRY_TF", "timeframe": "M5"}, files={"file": ("chart.png", b"\x89PNG\r\n\x1a\n", "image/png")})
        assert response.status_code == 202, response.text
        await stream.frame("trade.media_added")


async def test_heartbeat_throttle_transitions_and_25_second_status(async_client, db_session, fake_redis, internal_secret):
    registration, token = await _session(async_client, internal_secret)
    ea_headers = {"X-EA-Token": registration["ea_api_token"]}
    for balance in ["10000", "10000", "10001"]:
        response = await async_client.post("/api/v1/ea/heartbeat", headers=ea_headers, json={"balance": balance, "equity": balance})
        assert response.status_code == 200, response.text
    frames = [json.loads(raw) for _, raw in fake_redis.published if json.loads(raw)["type"] == "ea.heartbeat"]
    assert len(frames) == 2
    account = await db_session.get(TradingAccount, UUID(registration["account_id"]))
    assert account.current_balance == Decimal("10001")
    assert is_ea_connected(account.last_heartbeat_at)
    account.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=26)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {token}"}
    accounts = (await async_client.get("/api/v1/accounts", headers=headers)).json()["data"]
    assert accounts[0]["is_ea_connected"] is False
    summary = (await async_client.get("/api/v1/dashboard/summary", headers=headers)).json()["data"]
    assert summary["is_ea_connected"] is False
    assert summary["connected_accounts_count"] == 0
    assert summary["last_heartbeat_at"] is not None


async def test_redis_event_serializer_supports_uuid_decimal_datetime_and_unicode(fake_redis):
    manager = RedisManager()
    manager.set_client_for_testing(fake_redis)
    await manager.publish_user_event("1", "journal.updated", {"id": uuid4(), "amount": Decimal("1.25"), "time": TRADE_TIME, "reason": CUSTOM_REASON})
    channel, raw = fake_redis.published[-1]
    assert channel == "user:1:events"
    event = json.loads(raw)
    assert event["type"] == "journal.updated"
    assert event["timestamp"] == event["ts"]
    assert event["payload"]["reason"] == CUSTOM_REASON


async def test_listener_survives_malformed_messages_then_reconnects(monkeypatch):
    delivered = asyncio.Event()
    connection_count = 0
    options = []
    class Subscription:
        def __init__(self, connection):
            self.connection, self.calls = connection, 0
        async def subscribe(self, *_args):
            return None
        async def get_message(self, **_kwargs):
            self.calls += 1
            if self.connection == 1:
                if self.calls == 1: return {"data": "{invalid"}
                if self.calls == 2: return {"data": "[]"}
                raise RedisConnectionError("transient disconnect")
            if self.calls == 1: return {"data": json.dumps({"type": "risk.hard_locked", "payload": {"telegram_id": 55}})}
            await asyncio.sleep(0.01)
            return None
        async def unsubscribe(self, *_args): return None
        async def aclose(self): return None
    class Connection:
        def __init__(self, number): self.number = number
        def pubsub(self): return Subscription(self.number)
        async def aclose(self): return None
    def factory(_url, **kwargs):
        nonlocal connection_count
        options.append(kwargs)
        connection_count += 1
        return Connection(connection_count)
    async def send(**_kwargs):
        delivered.set()
    task = asyncio.create_task(run_outbound_sync_listener(SimpleNamespace(send_message=send), "rediss://test", redis_factory=factory, base_backoff=0.001, max_backoff=0.01))
    try:
        await asyncio.wait_for(delivered.wait(), timeout=2)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
    assert connection_count == 2


async def test_bot_retry_transport_retries_safe_503_but_does_not_duplicate_post(monkeypatch):
    calls = []
    async def transport(_self, request):
        calls.append(request.method)
        return httpx.Response(503 if len(calls) == 1 else 200)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", transport)
    retry = BackendRetryTransport()
    response = await retry.handle_async_request(httpx.Request("PATCH", "http://127.0.0.1:8020/api/v1/trades/id/journal"))
    assert response.status_code == 200
    assert calls == ["PATCH", "PATCH"]
    calls.clear()
    response = await retry.handle_async_request(httpx.Request("POST", "http://127.0.0.1:8020/api/v1/internal/telegram/ghost-trades"))
    assert response.status_code == 503
    assert calls == ["POST"]
    await retry.aclose()


async def test_bot_retry_transport_retries_uncertain_network_failure_only_for_safe_methods(monkeypatch):
    calls = []
    async def transport(_self, request):
        calls.append(request.method)
        if len(calls) == 1:
            raise httpx.ReadTimeout("transient response timeout", request=request)
        return httpx.Response(200)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", transport)
    retry = BackendRetryTransport()
    try:
        assert (await retry.handle_async_request(httpx.Request("PATCH", "http://testserver/journal"))).status_code == 200
        assert calls == ["PATCH", "PATCH"]
        calls.clear()
        with pytest.raises(httpx.ReadTimeout):
            await retry.handle_async_request(httpx.Request("POST", "http://testserver/ghost-trades"))
        assert calls == ["POST"]
    finally:
        await retry.aclose()


async def test_websocket_invalid_jwt_exposes_refresh_close_code(test_app):
    async with _SocketClient(test_app, "invalid.jwt.token") as stream:
        accepted = await asyncio.wait_for(stream.outgoing.get(), timeout=2)
        closed = await asyncio.wait_for(stream.outgoing.get(), timeout=2)
        assert accepted["type"] == "websocket.accept"
        assert closed["type"] == "websocket.close"
        assert closed["code"] == 4001


async def test_websocket_redis_drop_uses_transient_reconnect_code(async_client, test_app, db_session, fake_redis, internal_secret, monkeypatch):
    _, token = await _session(async_client, internal_secret)
    @asynccontextmanager
    async def session_context():
        yield db_session
    monkeypatch.setattr("app.api.v1.ws.AsyncSessionLocal", session_context)
    class FailingSubscription:
        async def subscribe(self, *_args):
            return None
        async def get_message(self, **_kwargs):
            raise RedisConnectionError("temporary connection drop")
        async def unsubscribe(self, *_args):
            return None
        async def aclose(self):
            return None
    monkeypatch.setattr(fake_redis, "pubsub", FailingSubscription)
    async with _SocketClient(test_app, token) as stream:
        await stream.frame("connected")
        closed = await asyncio.wait_for(stream.outgoing.get(), timeout=2)
        assert closed["type"] == "websocket.close"
        assert closed["code"] == 1012


async def test_realtime_trade_updates_ignore_disabled_web_notification_preference(async_client, db_session, fake_redis, internal_secret):
    from app.models.user import NotificationPreference
    registration, _ = await _session(async_client, internal_secret)
    prefs = (await db_session.execute(select(NotificationPreference).where(NotificationPreference.user_id == UUID(registration["user_id"])))).scalar_one()
    prefs.trade_qna_channels = ["TELEGRAM"]
    await db_session.commit()
    trade_id = await _open(async_client, registration)
    frames = [json.loads(raw) for channel, raw in fake_redis.published if channel == f"user:{registration['user_id']}:events"]
    assert any(frame["type"] == "trade.opened" and frame["payload"]["trade_id"] == trade_id for frame in frames)


@pytest.mark.parametrize("relative", ["MQL4/Experts/EdgePulse_Bridge.mq4", "MQL5/Experts/EdgePulse_Bridge.mq5", "Include/EdgePulse_Common.mqh"])
def test_mql_features_ticket_safety_and_balanced_delimiters(relative):
    source = (ROOT / "metatrader" / relative).read_text(encoding="utf-8")
    if relative.endswith((".mq4", ".mq5")):
        for feature in ["UseCustomHistoryDateRange", "HistoryImportStartDate", "HistoryImportEndDate", "HistoryImportDays", "Trade_Screenshot_Timeframe", "EP_ResolveHistoryDateRange", "EP_ResolveTradeScreenshotTF"]:
            assert feature in source, feature
        assert 'OrderCloseTime() < rangeStart || OrderCloseTime() > rangeEnd' in source if relative.endswith(".mq4") else 'HistorySelect(0, rangeEnd)' in source
        if relative.endswith(".mq5"):
            assert source.count("MathAbs(positions[k].signedVolume)") == 2
            for feature in ["DEAL_POSITION_ID", "DEAL_ENTRY_IN", "DEAL_ENTRY_OUT", "DEAL_ENTRY_INOUT", "DEAL_ENTRY_OUT_BY"]:
                assert feature in source
    else:
        for feature in ["0.20", "CHART_VISIBLE_BARS", "CHART_AUTOSCROLL", "EP_ShiftChartForTradeContext", "EP_BrokerTimeToUtc", "EP_ExtractCommandChunks", "EP_WaitForScreenshotChart", "ChartClose(bgChart)"]:
            assert feature in source, feature
        assert "ChartSetInteger(chartId, CHART_AUTOSCROLL, originalAutoscroll)" in source
    stripped = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', "", source)
    assert not re.search(r"\(int\)\s*(?:\([^)]*\)\s*)?(?:\w*[Tt]icket\w*|\w*[Pp]osId\w*|HistoryDealGetInteger\([^;]*DEAL_POSITION_ID)", stripped)
    stack = []
    pairs = {"}": "{", ")": "(", "]": "["}
    for character in stripped:
        if character in "{([": stack.append(character)
        elif character in "})]":
            assert stack and stack.pop() == pairs[character], f"Unbalanced delimiter in {relative}"
    assert stack == []


def test_screenshot_shift_math_keeps_entry_visible_and_reveals_more_history():
    for visible in [30, 60, 100, 200]:
        extra = max(5, round(visible * 0.20))
        after = max(5, round(visible * 0.30))
        for entry in [0, 5, 20, 5000]:
            baseline = max(0, entry - after)
            right = min(entry, max(0, entry - after + extra))
            assert right <= entry <= right + visible - 1
            if entry >= after:
                assert (right + visible - 1 - entry) - (baseline + visible - 1 - entry) == extra


def _mql_function(source: str, name: str) -> str:
    masked = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', lambda match: " " * len(match.group()), source)
    signature = re.search(rf"\b{re.escape(name)}\s*\([^)]*\)\s*\{{", masked)
    assert signature is not None, name
    depth = 1
    for index in range(signature.end(), len(masked)):
        depth += (masked[index] == "{") - (masked[index] == "}")
        if depth == 0:
            return source[signature.start():index + 1]
    raise AssertionError(f"Unclosed MQL function: {name}")


def test_mql5_only_timeframes_are_strictly_guarded_for_mql4():
    source = (ROOT / "metatrader/Include/EdgePulse_Common.mqh").read_text(encoding="utf-8")
    constants = {f"PERIOD_{suffix}" for suffix in ("M2", "M3", "M4", "M6", "M10", "M12", "M20", "H2", "H3", "H6", "H8", "H12")}
    guards: list[bool] = []
    references = dict.fromkeys(constants, 0)
    for line_number, line in enumerate(source.splitlines(), 1):
        directive = re.match(r"\s*#(ifdef|ifndef|if|else|elif|endif)\b\s*(.*)", line)
        if directive:
            kind, condition = directive.groups()
            if kind in {"ifdef", "ifndef", "if"}:
                guards.append(kind == "ifdef" and condition.strip() == "__MQL5__")
            elif kind in {"else", "elif"}:
                assert guards, line_number
                guards[-1] = False
            else:
                assert guards, line_number
                guards.pop()
        for reference in re.findall(r"\bPERIOD_[A-Z0-9]+\b", line):
            if reference in constants:
                assert any(guards), f"Unguarded MT5 enum {reference} at line {line_number}"
                references[reference] += 1
    assert not guards
    assert all(count == 2 for count in references.values()), references


def test_screenshot_phase_navigation_and_latest_bar_readiness():
    source = (ROOT / "metatrader/Include/EdgePulse_Common.mqh").read_text(encoding="utf-8")
    capture = _mql_function(source, "EP_CaptureAnnotatedShot")
    shift = _mql_function(source, "EP_ShiftChartForTradeContext")
    readiness = _mql_function(source, "EP_WaitForScreenshotChart")
    assert "EP_NavigateChartToTrade(" not in capture
    assert capture.count("EP_ShiftChartForTradeContext(") == 1
    assert "openBrokerTime, closeBrokerTime, phaseLabel" in capture
    assert re.search(r'if\(phaseLabel == "POST_EXIT" \|\| openBrokerTime <= 0\)\s*\{\s*rightEdgeShift = 0;\s*\}\s*else', shift)
    assert shift.index("else") < shift.index("iBarShift(")
    assert not re.search(r"iBarShift\([^,]+,[^,]+,\s*0\s*,", shift)
    for required in (
        "iBarShift(symbol, tf, openBrokerTime, false)",
        'phaseLabel == "CLOSE" && closeBrokerTime > openBrokerTime',
        "iBarShift(symbol, tf, closeBrokerTime, false)",
        "tradeSpan + extraBackBars + rightPad >= visibleBars",
        "ChartSetInteger(chartId, CHART_SCALE, 2)",
        "openBarIdx - closeBarIdx", "closeBarIdx - rightPad",
        "MathMin(closeBarIdx, rightEdgeShift)", "visibleBars * 0.20",
        "ChartNavigate(chartId, CHART_END, -rightEdgeShift)",
        "ChartSetInteger(chartId, CHART_AUTOSCROLL, originalAutoscroll)",
    ):
        assert required in shift, required
    assert shift.count("visibleBars * 0.20") == 2
    assert shift.count("visibleBars * 0.10") == 2
    assert shift.count("Sleep(150)") == 1
    assert "(anchorBrokerTime > 0) ? anchorBrokerTime : TimeCurrent()" in readiness
    assert "CopyRates(symbol, tf, warmAnchor, 150, warmRates)" in readiness


@pytest.mark.parametrize("platform", ["MQL4", "MQL5"])
@pytest.mark.parametrize("command", ["CAPTURE_TRADE_SCREENSHOT", "FETCH_POST_EXIT_BARS"])
def test_server_screenshots_prefer_explicit_timeframe_then_trade_timeframe(platform, command):
    extension = "mq4" if platform == "MQL4" else "mq5"
    source = (ROOT / f"metatrader/{platform}/Experts/EdgePulse_Bridge.{extension}").read_text(encoding="utf-8")
    handler = _mql_function(source, "ProcessServerCommands")
    branch = handler.split(f'else if(cmdType == "{command}")', 1)[1].split("else if(cmdType", 1)[0]
    assert "ENUM_TIMEFRAMES tf = EP_StringToTimeframe(tfStr);" in branch
    assert "ENUM_TIMEFRAMES shotTf = (Trade_Screenshot_Timeframe != PERIOD_CURRENT) ? Trade_Screenshot_Timeframe : tf;" in branch
    assert "ticket, sym, shotTf" in branch
    assert "EP_ResolveTradeScreenshotTF(Trade_Screenshot_Timeframe)" not in branch
    if command == "FETCH_POST_EXIT_BARS":
        assert "EP_BuildCandlesJson(sym, tf, barsCount)" in branch


@pytest.mark.parametrize("age_seconds,expected", [(-6, False), (-5, True), (-1, True), (0, True), (25, True), (26, False)])
def test_ea_connection_status_tolerates_small_clock_skew(age_seconds, expected):
    now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
    heartbeat = now - timedelta(seconds=age_seconds)
    assert is_ea_connected(heartbeat, now) is expected
    assert is_ea_connected(heartbeat.replace(tzinfo=None), now) is expected
    assert is_ea_connected(None, now) is False
