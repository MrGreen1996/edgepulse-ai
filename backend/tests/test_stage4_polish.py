from __future__ import annotations

import importlib.util
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import RedisManager
from app.models.admin import AdminAuditLog, SubscriptionPlan, UserNotification, UserSubscription
from app.models.analytics import EconomicEvent
from app.models.ea import EaCommandQueue
from app.models.trading import Trade, TradeCandle, TradingAccount
from app.models.user import User
from app.core.responses import AppError
from app.services.admin_broadcast import AdminBroadcastService
from app.services.notification_hub import NotificationDispatcher
from app.services.quant_engine import evaluate_post_exit_bars
from app.services.subscription import (
    check_account_limit,
    check_ai_quota_and_increment,
    get_active_user_subscription,
)
from app.workers import arq_worker
from bot.services.sync_listener import handle_outbound_event
from tests.conftest import FakeAsyncRedis, register_sample_user


class _SharedSessionCtx:
    """Async context manager yielding an open test AsyncSession without closing it."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


async def _login(async_client: httpx.AsyncClient, reg_data: dict[str, Any]) -> dict[str, Any]:
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={
            "identifier": reg_data["username"],
            "password": reg_data["temporary_password"],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


@pytest.mark.asyncio
async def test_historical_full_replay_and_request_screenshot(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=945001,
        phone_number="+989124500001",
        username_hint="hist_replay_u",
    )
    login_data = await _login(async_client, reg)
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    t0 = datetime(2026, 3, 10, 10, 0, tzinfo=timezone.utc)

    pre_bars = [
        {
            "timeframe": "M5",
            "bar_time": (t0 - timedelta(minutes=15 - i * 5)).isoformat(),
            "open": "1.08400",
            "high": "1.08460",
            "low": "1.08370",
            "close": "1.08430",
            "tick_volume": 120 + i,
        }
        for i in range(3)
    ]
    in_bars = [
        {
            "timeframe": "M5",
            "bar_time": (t0 + timedelta(minutes=i * 5)).isoformat(),
            "open": "1.08500",
            "high": "1.08720" if i == 2 else "1.08610",
            "low": "1.08460",
            "close": "1.08680",
            "tick_volume": 180 + i,
        }
        for i in range(4)
    ]
    post_bars = [
        {
            "timeframe": "M5",
            "bar_time": (t0 + timedelta(minutes=25 + i * 5)).isoformat(),
            "open": "1.08800",
            "high": "1.08910",
            "low": "1.08760",
            "close": "1.08870",
            "tick_volume": 150 + i,
        }
        for i in range(2)
    ]

    imp_resp = await async_client.post(
        "/api/v1/ea/history-import",
        headers=ea_headers,
        json={
            "trades": [
                {
                    "broker_ticket": 8884101,
                    "symbol": "EURUSD",
                    "direction": "BUY",
                    "order_type": "MARKET",
                    "entry_tf": "M5",
                    "open_time": t0.isoformat(),
                    "close_time": (t0 + timedelta(minutes=20)).isoformat(),
                    "volume_lots": "0.25",
                    "actual_entry_price": "1.08500",
                    "exit_price": "1.08800",
                    "initial_sl": "1.08300",
                    "initial_tp": "1.08900",
                    "commission": "-1.50",
                    "swap": "0.00",
                    "gross_pnl": "75.00",
                    "net_pnl": "73.50",
                    "mfe_pips": "30.0",
                    "mae_pips": "4.0",
                    "atr_entry": "0.00120",
                    "pre_entry_bars": pre_bars,
                    "in_trade_bars": in_bars,
                    "post_exit_bars": post_bars,
                }
            ]
        },
    )
    assert imp_resp.status_code == 202, imp_resp.text

    trade = (
        await db_session.execute(select(Trade).where(Trade.broker_ticket == 8884101))
    ).scalar_one()
    assert trade.entry_tf == "M5"
    assert trade.is_imported_history is True

    candles = (
        await db_session.execute(
            select(TradeCandle)
            .where(TradeCandle.trade_id == trade.id)
            .order_by(TradeCandle.bar_time.asc())
        )
    ).scalars().all()
    phases = {c.bar_phase for c in candles}
    assert phases == {"PRE_ENTRY", "IN_TRADE", "POST_EXIT"}
    assert len(candles) == 9

    replay_resp = await async_client.get(f"/api/v1/trades/{trade.id}/replay", headers=headers)
    assert replay_resp.status_code == 200, replay_resp.text
    replay_data = replay_resp.json()["data"]
    assert replay_data["trade"]["entry_tf"] == "M5"
    assert len(replay_data["candles"]) == 9
    assert [c["bar_phase"] for c in replay_data["candles"]] == [
        "PRE_ENTRY",
        "PRE_ENTRY",
        "PRE_ENTRY",
        "IN_TRADE",
        "IN_TRADE",
        "IN_TRADE",
        "IN_TRADE",
        "POST_EXIT",
        "POST_EXIT",
    ]
    marker_types = {m["type"] for m in replay_data["markers"]}
    assert {"ENTRY", "EXIT"} <= marker_types

    shot_resp = await async_client.post(
        f"/api/v1/trades/{trade.id}/request-screenshot",
        headers=headers,
    )
    assert shot_resp.status_code == 202, shot_resp.text
    shot_data = shot_resp.json()["data"]
    assert shot_data["command_type"] == "CAPTURE_TRADE_SCREENSHOT"
    assert shot_data["status"] == "PENDING"

    cmd = await db_session.get(EaCommandQueue, uuid.UUID(shot_data["command_id"]))
    assert cmd is not None
    assert cmd.command_type == "CAPTURE_TRADE_SCREENSHOT"
    assert cmd.payload["broker_ticket"] == 8884101
    assert cmd.payload["symbol"] == "EURUSD"
    assert cmd.payload["entry_tf"] == "M5"
    assert cmd.payload["net_pnl"] == pytest.approx(73.5)
    assert any("command.queued" in msg for _, msg in fake_redis.published)


@pytest.mark.asyncio
async def test_pre_news_proactive_alert_job_inbox_ws_telegram_and_dedup(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
    monkeypatch: pytest.MonkeyPatch,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=945101,
        phone_number="+989124500101",
        username_hint="news_alert_u",
    )
    login_data = await _login(async_client, reg)
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    user_id = uuid.UUID(reg["user_id"])

    now = datetime.now(timezone.utc)
    ev = EconomicEvent(
        id=uuid.uuid4(),
        event_time=now + timedelta(minutes=20),
        currency="USD",
        impact="HIGH",
        title="US Core CPI m/m",
        forecast="0.3%",
        previous="0.2%",
        source="forexfactory",
    )
    db_session.add(ev)
    await db_session.commit()

    monkeypatch.setattr(
        arq_worker,
        "AsyncSessionLocal",
        lambda: _SharedSessionCtx(db_session),
    )
    test_rm = RedisManager(get_settings())
    test_rm.set_client_for_testing(fake_redis)

    res1 = await arq_worker.dispatch_pre_news_alerts_job({"redis_manager": test_rm})
    assert res1["events_matched"] == 1
    assert res1["alerts_sent"] >= 1

    # Verify UserNotification row created & visible via Inbox API
    inbox_resp = await async_client.get("/api/v1/notifications/inbox", headers=headers)
    assert inbox_resp.status_code == 200
    items = inbox_resp.json()["data"]["items"]
    assert any(it["category"] == "NEWS" and "US Core CPI m/m" in it["body_text"] for it in items)

    # Verify WS news.upcoming & notification.new AND Telegram outbound
    ws_chan = f"user:{user_id}:events"
    ws_types = [json.loads(msg)["type"] for ch, msg in fake_redis.published if ch == ws_chan]
    assert "news.upcoming" in ws_types
    assert "notification.new" in ws_types

    tg_envelopes = [
        json.loads(msg)
        for ch, msg in fake_redis.published
        if ch == "telegram:outbound" and json.loads(msg).get("type") == "news.upcoming"
    ]
    assert len(tg_envelopes) >= 1

    mock_bot = AsyncMock()
    await handle_outbound_event(mock_bot, fake_redis, tg_envelopes[-1])
    mock_bot.send_message.assert_awaited()
    sent_text = mock_bot.send_message.call_args.kwargs["text"]
    assert "هشدار خبر اقتصادی مهم" in sent_text
    assert "US Core CPI m/m" in sent_text

    # Run job a 2nd time -> Redis 24h dedup prevents duplicate alerts
    count_before = len(items)
    res2 = await arq_worker.dispatch_pre_news_alerts_job({"redis_manager": test_rm})
    assert res2["alerts_sent"] == 0

    inbox_resp2 = await async_client.get("/api/v1/notifications/inbox", headers=headers)
    assert len(inbox_resp2.json()["data"]["items"]) == count_before


@pytest.mark.asyncio
async def test_notification_dispatcher_system_inbox_persistence_and_bilingual_quant(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=945202,
        phone_number="+989124500202",
        username_hint="inbox_persist_u",
    )
    login_data = await _login(async_client, reg)
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    uid = uuid.UUID(reg["user_id"])

    test_rm = RedisManager(get_settings())
    test_rm.set_client_for_testing(fake_redis)
    dispatcher = NotificationDispatcher(test_rm)

    await dispatcher.dispatch_risk_event(
        db=db_session,
        user_id=uid,
        event_type="risk.alert",
        payload={"daily_dd_pct": 4.1, "daily_hp_remaining_pct": 18.0},
    )
    await dispatcher.dispatch_risk_event(
        db=db_session,
        user_id=uid,
        event_type="mentor.commented",
        payload={"symbol": "XAUUSD", "mentor_name": "Coach Sara", "comment_text": "Solid discipline."},
    )

    inbox_resp = await async_client.get("/api/v1/notifications/inbox", headers=headers)
    assert inbox_resp.status_code == 200
    items = inbox_resp.json()["data"]["items"]
    categories = {it["category"] for it in items}
    assert {"RISK", "MENTOR"} <= categories

    # Verify bilingual post-exit evaluation strings
    t0 = datetime(2026, 3, 11, 12, 0, tzinfo=timezone.utc)
    pe_eval = evaluate_post_exit_bars(
        direction="BUY",
        status="CLOSED_BY_SL",
        actual_entry_price=1.0800,
        initial_sl=1.0780,
        initial_tp=1.0840,
        exit_price=1.0780,
        atr_entry=0.0010,
        post_exit_bars=[
            {"bar_time": t0 + timedelta(minutes=5), "high": 1.0845, "low": 1.0775},
        ],
        close_time=t0,
    )
    assert pe_eval["hit_tp_after_sl"] is True
    assert "ai_micro_report_fa" in pe_eval and "شکار حد ضرر" in pe_eval["ai_micro_report_fa"]
    assert "ai_micro_report_en" in pe_eval and "Stop Hunt Detected" in pe_eval["ai_micro_report_en"]


@pytest.mark.asyncio
async def test_admin_quota_bypass_audiences_and_patch_user(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    admin_reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=945301,
        phone_number="+989124500301",
        username_hint="admin_bypass_u",
    )
    admin_user = await db_session.get(User, uuid.UUID(admin_reg["user_id"]))
    assert admin_user is not None
    admin_user.role = "admin"
    await db_session.commit()

    # Force FREE plan exhausted & 3 accounts created -> admin still bypasses limits cleanly
    sub, _plan = await get_active_user_subscription(db_session, admin_user.id)
    sub.ai_requests_used_this_month = 999
    for idx in range(3):
        db_session.add(
            TradingAccount(
                user_id=admin_user.id,
                broker_name=f"Broker{idx}",
                account_number=f"9900{idx}",
                platform="MT5",
                ea_api_token_hash=f"hash_{admin_user.id}_{idx}",
                ea_api_token_prefix=f"adm{idx}",
                last_heartbeat_at=datetime.now(timezone.utc),
            )
        )
    await db_session.commit()

    # Admin bypasses both checks cleanly
    await check_ai_quota_and_increment(db_session, admin_user.id, amount=5)
    await check_account_limit(db_session, admin_user.id)

    # Regular FREE trader IS blocked once exhausted
    trader_reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=945302,
        phone_number="+989124500302",
        username_hint="free_trader_u",
    )
    trader_uid = uuid.UUID(trader_reg["user_id"])
    tr_sub, _ = await get_active_user_subscription(db_session, trader_uid)
    tr_sub.ai_requests_used_this_month = 15
    await db_session.commit()
    with pytest.raises(AppError) as quota_exc:
        await check_ai_quota_and_increment(db_session, trader_uid, amount=1)
    assert quota_exc.value.code == "AI_QUOTA_EXCEEDED"

    # Seed blocked trader + EA-connected trader for extended broadcast audiences
    blocked_reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=945303,
        phone_number="+989124500303",
        username_hint="blocked_aud_u",
    )
    blocked_user = await db_session.get(User, uuid.UUID(blocked_reg["user_id"]))
    assert blocked_user is not None
    blocked_user.is_active = False

    ea_acct = (
        await db_session.execute(
            select(TradingAccount).where(TradingAccount.user_id == trader_uid)
        )
    ).scalar_one()
    ea_acct.last_heartbeat_at = datetime.now(timezone.utc)
    await db_session.commit()

    svc = AdminBroadcastService()
    active_recipients = await svc.resolve_recipients(db_session, "ACTIVE_ONLY")
    active_ids = {u.id for u in active_recipients}
    assert trader_uid in active_ids
    assert blocked_user.id not in active_ids

    ea_recipients = await svc.resolve_recipients(db_session, "EA_CONNECTED")
    ea_ids = {u.id for u in ea_recipients}
    assert trader_uid in ea_ids
    assert admin_user.id in ea_ids
    assert blocked_user.id not in ea_ids

    # Admin login + PATCH /api/v1/admin/users/{id} + broadcast endpoint with ACTIVE_ONLY & EA_CONNECTED
    admin_login = await _login(async_client, admin_reg)
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    patch_resp = await async_client.patch(
        f"/api/v1/admin/users/{trader_uid}",
        headers=admin_headers,
        json={
            "full_name": "Edited Pro Trader",
            "locale": "en",
            "timezone": "Asia/Tehran",
            "role": "trader",
        },
    )
    assert patch_resp.status_code == 200, patch_resp.text
    pdata = patch_resp.json()["data"]
    assert pdata["full_name"] == "Edited Pro Trader"
    assert pdata["locale"] == "en"
    assert pdata["timezone"] == "Asia/Tehran"

    bc_resp = await async_client.post(
        "/api/v1/admin/broadcasts",
        headers=admin_headers,
        json={
            "audience_type": "EA_CONNECTED",
            "media_type": "TEXT",
            "title": "EA Connected Notice",
            "body_text": "Update Bridge EA to v1.10.",
            "channels": ["IN_APP"],
        },
    )
    assert bc_resp.status_code in (200, 201), bc_resp.text
    assert bc_resp.json()["data"]["audience_type"] == "EA_CONNECTED"
    assert bc_resp.json()["data"]["total_recipients"] == 2


def test_export_stage_audit_smoke_all_stages():
    script_path = Path(__file__).resolve().parents[2] / "infra" / "scripts" / "export_stage_audit.py"
    spec = importlib.util.spec_from_file_location("export_stage_audit", script_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    logs = {"git_status": "clean", "git_diff": "0 files"}
    for st, sub in ((1, "stage_1"), (2, "stage_2"), (3, "stage_3"), (4, "stage_4"), (4, "stage_4_polish")):
        report = mod.build_stage_report(st, sub, logs, "deadbeef")
        assert isinstance(report, str) and len(report) > 100
        assert "deadbeef" in report
