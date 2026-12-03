from __future__ import annotations

import json
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.admin import get_admin_broadcast_service
from app.api.v1.ai import get_gemini_service
from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.models.admin import (
    AdminAuditLog,
    AdminBroadcast,
    SubscriptionPlan,
    UserNotification,
    UserSubscription,
)
from app.models.ea import EaCommandQueue
from app.models.trading import PostExitAnalysis, Trade, TradingAccount
from app.models.user import AuthToken, MentorShareAndComment, User
from app.services.admin_broadcast import AdminBroadcastService
from app.services.gemini_ai import GeminiService
from bot.services.sync_listener import handle_outbound_event
from tests.conftest import FakeAsyncRedis, FakeStorageClient, register_sample_user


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
async def test_stage4_bug_remediations_and_mentor_comment_preservation(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=940001,
        phone_number="+989124400001",
        username_hint="remediate_u1",
    )
    login_data = await _login(async_client, reg)
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    now = datetime.now(timezone.utc)

    # Verify X-Frame-Options removed while keeping nosniff & Referrer-Policy
    health_resp = await async_client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert "x-frame-options" not in {k.lower() for k in health_resp.headers.keys()}
    assert health_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert "Referrer-Policy" in health_resp.headers

    # Open + close a live trade and create mentor link + comment, then revoke share link
    assert (
        await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_headers,
            json={
                "broker_ticket": 941001,
                "symbol": "EURUSD",
                "direction": "BUY",
                "order_type": "MARKET",
                "open_time": (now - timedelta(hours=1)).isoformat(),
                "volume_lots": "0.10",
                "actual_entry_price": "1.08000",
                "initial_sl": "1.07800",
                "initial_tp": "1.08400",
            },
        )
    ).status_code == 202
    assert (
        await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_headers,
            json={
                "broker_ticket": 941001,
                "close_time": now.isoformat(),
                "exit_price": "1.08400",
                "gross_pnl": "200.00",
                "net_pnl": "200.00",
            },
        )
    ).status_code == 202

    trade_id = (await async_client.get("/api/v1/trades", headers=headers)).json()["data"][0]["id"]
    share_resp = await async_client.post(
        "/api/v1/mentor/shares",
        headers=headers,
        json={"scope": "FULL_JOURNAL", "hide_balance": True, "expires_days": 14},
    )
    assert share_resp.status_code == 201, share_resp.text
    share_id = share_resp.json()["data"]["id"]
    share_token = share_resp.json()["data"]["share_token"]

    comment_resp = await async_client.post(
        f"/api/v1/mentor/public/{share_token}/comments",
        json={
            "mentor_name": "Master Mentor",
            "trade_id": trade_id,
            "comment_text": "Excellent patience holding to 2R.",
        },
    )
    assert comment_resp.status_code == 201, comment_resp.text

    # Revoke root share link -> public portal returns 404, historical comment stays on trade!
    rev_resp = await async_client.delete(f"/api/v1/mentor/shares/{share_id}", headers=headers)
    assert rev_resp.status_code == 200
    pub_after = await async_client.get(f"/api/v1/mentor/public/{share_token}")
    assert pub_after.status_code == 404

    detail_after = await async_client.get(f"/api/v1/trades/{trade_id}", headers=headers)
    assert detail_after.status_code == 200
    comments = detail_after.json()["data"]["mentor_comments"]
    assert len(comments) == 1
    assert comments[0]["comment_text"] == "Excellent patience holding to 2R."

    # Verify SlidingWindowRateLimiter prunes stale keys above 500 entries
    limiter = SlidingWindowRateLimiter()
    for idx in range(520):
        limiter._memory_windows[f"stale:{idx}"] = deque([0.0])
    allowed, _rem, _retry = await limiter.check_and_consume("fresh:user", max_requests=5, window_seconds=1)
    assert allowed is True
    assert len(limiter._memory_windows) < 50

    # Blocked user check across Auth & EA endpoints -> HTTP 403 ACCOUNT_BLOCKED
    user_row = await db_session.get(User, uuid.UUID(reg["user_id"]))
    assert user_row is not None
    user_row.is_active = False
    user_row.blocked_reason = "Violation test"
    await db_session.commit()

    assert (await async_client.get("/api/v1/auth/me", headers=headers)).json()["error"]["code"] == "ACCOUNT_BLOCKED"
    blocked_login = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["username"], "password": reg["temporary_password"]},
    )
    assert blocked_login.status_code == 403
    assert blocked_login.json()["error"]["code"] == "ACCOUNT_BLOCKED"

    blocked_refresh = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_data["refresh_token"]},
    )
    assert blocked_refresh.status_code == 403
    assert blocked_refresh.json()["error"]["code"] == "ACCOUNT_BLOCKED"

    blocked_ea = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={
            "broker_name": "IC",
            "account_number": "999",
            "platform": "MT5",
            "currency": "USD",
            "balance": 1000,
            "equity": 1000,
        },
    )
    assert blocked_ea.status_code == 403
    assert blocked_ea.json()["error"]["code"] == "ACCOUNT_BLOCKED"


@pytest.mark.asyncio
async def test_admin_security_auto_promotion_and_user_management(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("ADMIN_TELEGRAM_ID", "949999")
    get_settings.cache_clear()
    try:
        trader = await register_sample_user(
            async_client,
            internal_secret,
            telegram_id=940010,
            phone_number="+989124400010",
            username_hint="plain_trader",
        )
        admin_reg = await register_sample_user(
            async_client,
            internal_secret,
            telegram_id=949999,
            phone_number="+989124499999",
            username_hint="root_admin",
        )

        # Unauthenticated & non-admin blocked strictly
        assert (await async_client.get("/api/v1/admin/overview")).status_code == 401
        trader_login = await _login(async_client, trader)
        trader_hdrs = {"Authorization": f"Bearer {trader_login['access_token']}"}
        deny = await async_client.get("/api/v1/admin/overview", headers=trader_hdrs)
        assert deny.status_code == 403
        assert deny.json()["error"]["code"] == "ADMIN_REQUIRED"

        # Auto-promoted admin succeeds across full admin control suite
        admin_login = await _login(async_client, admin_reg)
        assert admin_login["user"]["role"] == "admin"
        admin_hdrs = {"Authorization": f"Bearer {admin_login['access_token']}"}

        ov = await async_client.get("/api/v1/admin/overview", headers=admin_hdrs)
        assert ov.status_code == 200
        assert ov.json()["data"]["total_users"] >= 2

        ulist = await async_client.get("/api/v1/admin/users?q=plain_trader", headers=admin_hdrs)
        assert ulist.status_code == 200
        assert len(ulist.json()["data"]["items"]) == 1

        # Create custom plan, assign subscription, block/unblock user, export CSV, delete user
        plan_resp = await async_client.post(
            "/api/v1/admin/plans",
            headers=admin_hdrs,
            json={
                "code": "CAP1",
                "name_fa": "آزمایشی",
                "name_en": "Cap One",
                "monthly_ai_requests": 1,
                "max_trading_accounts": 2,
                "price_usd": "9.00",
            },
        )
        assert plan_resp.status_code == 201, plan_resp.text

        sub_resp = await async_client.post(
            f"/api/v1/admin/users/{trader['user_id']}/subscription",
            headers=admin_hdrs,
            json={"plan_code": "CAP1", "expires_days": 30, "reset_quota": True},
        )
        assert sub_resp.status_code == 200

        blk = await async_client.post(
            f"/api/v1/admin/users/{trader['user_id']}/block",
            headers=admin_hdrs,
            json={"reason": "Manual audit pause"},
        )
        assert blk.status_code == 200
        assert (await async_client.get("/api/v1/auth/me", headers=trader_hdrs)).status_code == 403

        unblk = await async_client.post(f"/api/v1/admin/users/{trader['user_id']}/unblock", headers=admin_hdrs)
        assert unblk.status_code == 200

        csv_users = await async_client.get("/api/v1/admin/exports/users.csv", headers=admin_hdrs)
        assert csv_users.status_code == 200
        assert "plain_trader" in csv_users.text

        csv_trades = await async_client.get("/api/v1/admin/exports/trades.csv", headers=admin_hdrs)
        assert csv_trades.status_code == 200
        assert "analytics_weight" in csv_trades.text

        dele = await async_client.delete(f"/api/v1/admin/users/{trader['user_id']}", headers=admin_hdrs)
        assert dele.status_code == 200

        logs = await async_client.get("/api/v1/admin/audit-logs", headers=admin_hdrs)
        actions = {row["action"] for row in logs.json()["data"]["items"]}
        assert {"PLAN_CREATED", "SUBSCRIPTION_ASSIGNED", "USER_BLOCKED", "USER_UNBLOCKED", "USER_DELETED"} <= actions
    finally:
        monkeypatch.delenv("ADMIN_TELEGRAM_ID", raising=False)
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_subscription_quota_enforcement_and_account_limit(
    test_app,
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_storage: FakeStorageClient,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=940020,
        phone_number="+989124400020",
        username_hint="quota_trader",
    )
    login_data = await _login(async_client, reg)
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}

    # Registered user already has 1 TradingAccount -> FREE plan (max_trading_accounts=1) blocks a 2nd account
    acc2 = await async_client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "broker_name": "Pepperstone",
            "account_number": "222333",
            "platform": "MT5",
            "currency": "USD",
            "account_type": "personal",
            "initial_balance": 1000,
        },
    )
    assert acc2.status_code == 403
    assert acc2.json()["error"]["code"] == "PLAN_ACCOUNT_LIMIT_REACHED"

    # Tighten user's subscription plan to 1 monthly AI request
    free_plan = (await db_session.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == "FREE"))).scalar_one()
    free_plan.monthly_ai_requests = 1
    await db_session.commit()

    def gemini_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "Edge summary ready."}]}}],
                "usageMetadata": {"totalTokenCount": 42},
            },
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler))
    test_app.dependency_overrides[get_gemini_service] = lambda: GeminiService(http_client=mock_http, storage=fake_storage)
    try:
        r1 = await async_client.post("/api/v1/ai/chat", headers=headers, json={"question": "How is EURUSD?"})
        assert r1.status_code == 200, r1.text

        r2 = await async_client.post("/api/v1/ai/chat", headers=headers, json={"question": "Second query"})
        assert r2.status_code == 429, r2.text
        assert r2.json()["error"]["code"] == "AI_QUOTA_EXCEEDED"
    finally:
        test_app.dependency_overrides.pop(get_gemini_service, None)
        await mock_http.aclose()


@pytest.mark.asyncio
async def test_enriched_history_import_consent_and_weighted_quant(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=940030,
        phone_number="+989124400030",
        username_hint="hist_trader",
    )
    login_data = await _login(async_client, reg)
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    account_id = reg["account_id"]

    # Step 1-4 onboarding quiz + Step 5 consent queues IMPORT_ENRICHED_HISTORY & completes onboarding
    assert (
        await async_client.post(
            "/api/v1/ai/dna/quiz",
            headers=headers,
            json={"trading_style": "DAY_TRADING", "declared_max_risk_pct": 1.0},
        )
    ).status_code == 200

    consent_resp = await async_client.post(
        "/api/v1/ai/onboarding/history-consent",
        headers=headers,
        json={"consent": "ACCEPTED"},
    )
    assert consent_resp.status_code == 200, consent_resp.text
    c_data = consent_resp.json()["data"]
    assert c_data["onboarding_completed"] is True
    assert len(c_data["queued_commands"]) == 1

    # Duplicate manual trigger deduplicates cleanly
    trig = await async_client.post(f"/api/v1/accounts/{account_id}/trigger-history-sync", headers=headers)
    assert trig.status_code == 202
    assert trig.json()["data"]["already_queued"] is True

    # Live trade (+2R win, weight=1.0)
    now = datetime.now(timezone.utc)
    assert (
        await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_headers,
            json={
                "broker_ticket": 950001,
                "symbol": "XAUUSD",
                "direction": "BUY",
                "order_type": "MARKET",
                "open_time": (now - timedelta(hours=2)).isoformat(),
                "volume_lots": "0.10",
                "actual_entry_price": "2600.00",
                "initial_sl": "2590.00",
                "initial_tp": "2620.00",
            },
        )
    ).status_code == 202
    assert (
        await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_headers,
            json={
                "broker_ticket": 950001,
                "close_time": (now - timedelta(hours=1)).isoformat(),
                "exit_price": "2620.00",
                "gross_pnl": "200.00",
                "net_pnl": "200.00",
            },
        )
    ).status_code == 202

    # Enriched historical trade (-1R loss, weight=0.35) + re-sync live ticket (must NEVER overwrite LIVE_EA!)
    hist_open = now - timedelta(days=3)
    hist_close = hist_open + timedelta(hours=1)
    pre_bars = [
        {
            "timeframe": "M15",
            "bar_time": (hist_open - timedelta(minutes=15 * (18 - k))).isoformat(),
            "open": str(2595 + k * 0.2),
            "high": str(2596 + k * 0.2),
            "low": str(2594 + k * 0.2),
            "close": str(2595.5 + k * 0.2),
            "tick_volume": 100,
        }
        for k in range(18)
    ]
    post_bars = [
        {
            "timeframe": "M15",
            "bar_time": (hist_close + timedelta(minutes=15 * (k + 1))).isoformat(),
            "open": str(2590 + k * 3.5),
            "high": str(2592 + k * 3.5),
            "low": str(2589.5 + k * 3.5),
            "close": str(2591.5 + k * 3.5),
            "tick_volume": 120,
        }
        for k in range(10)
    ]

    hist_resp = await async_client.post(
        "/api/v1/ea/history-import",
        headers=ea_headers,
        json={
            "trades": [
                {
                    "broker_ticket": 950001,  # existing live trade protection check
                    "symbol": "XAUUSD",
                    "direction": "BUY",
                    "order_type": "MARKET",
                    "open_time": (now - timedelta(hours=2)).isoformat(),
                    "close_time": (now - timedelta(hours=1)).isoformat(),
                    "volume_lots": "0.10",
                    "actual_entry_price": "2600.00",
                    "exit_price": "2620.00",
                    "initial_sl": "2590.00",
                    "initial_tp": "2620.00",
                    "gross_pnl": "200.00",
                    "net_pnl": "200.00",
                },
                {
                    "broker_ticket": 850002,
                    "symbol": "XAUUSD",
                    "direction": "BUY",
                    "order_type": "MARKET",
                    "open_time": hist_open.isoformat(),
                    "close_time": hist_close.isoformat(),
                    "volume_lots": "0.10",
                    "actual_entry_price": "2600.00",
                    "exit_price": "2590.00",
                    "initial_sl": "2590.00",
                    "initial_tp": "2620.00",
                    "gross_pnl": "-100.00",
                    "net_pnl": "-100.00",
                    "mfe_pips": "50.0",
                    "mae_pips": "100.0",
                    "mfe_price_distance": "5.0",
                    "mae_price_distance": "10.0",
                    "atr_entry": "4.0",
                    "pre_entry_bars": pre_bars,
                    "post_exit_bars": post_bars,
                },
            ]
        },
    )
    assert hist_resp.status_code == 202, hist_resp.text
    assert hist_resp.json()["data"]["enriched_count"] >= 1
    assert hist_resp.json()["data"]["post_exit_evaluated_count"] == 1

    live_tr = (await db_session.execute(select(Trade).where(Trade.broker_ticket == 950001))).scalar_one()
    hist_tr = (await db_session.execute(select(Trade).where(Trade.broker_ticket == 850002))).scalar_one()
    assert live_tr.data_source == "LIVE_EA"
    assert float(live_tr.analytics_weight) == pytest.approx(1.0)
    assert hist_tr.data_source == "MT_HISTORY_ENRICHED"
    assert hist_tr.mfe_precision == "BAR_OHLC"
    assert float(hist_tr.analytics_weight) == pytest.approx(0.35)
    assert isinstance(hist_tr.market_regime, dict)

    pe_row = (
        await db_session.execute(
            select(PostExitAnalysis).where(
                PostExitAnalysis.trade_id == hist_tr.id,
                PostExitAnalysis.window_type == "HISTORY_OHLC",
            )
        )
    ).scalar_one_or_none()
    assert pe_row is not None
    assert pe_row.hit_tp_after_sl is True

    # Verify Weighted Quant math: 1.0 live win / (1.0 + 0.35) = 74.07%
    w_dash = await async_client.get("/api/v1/dashboard/summary?source_scope=WEIGHTED", headers=headers)
    l_dash = await async_client.get("/api/v1/dashboard/summary?source_scope=LIVE_ONLY", headers=headers)
    h_dash = await async_client.get("/api/v1/dashboard/summary?source_scope=HISTORY_ONLY", headers=headers)
    u_dash = await async_client.get("/api/v1/dashboard/summary?source_scope=ALL_UNWEIGHTED", headers=headers)

    assert w_dash.json()["data"]["win_rate_pct"] == pytest.approx(74.07, abs=0.05)
    assert l_dash.json()["data"]["win_rate_pct"] == pytest.approx(100.0)
    assert h_dash.json()["data"]["win_rate_pct"] == pytest.approx(0.0)
    assert u_dash.json()["data"]["win_rate_pct"] == pytest.approx(50.0)

    q_w = await async_client.get("/api/v1/quant/overview?source_scope=WEIGHTED", headers=headers)
    assert q_w.json()["data"]["backtest"]["win_rate_pct"] == pytest.approx(74.07, abs=0.05)

    wi = await async_client.post(
        "/api/v1/quant/what-if",
        headers=headers,
        json={"source_scope": "LIVE_ONLY", "set_and_forget": False},
    )
    assert wi.status_code == 200
    assert wi.json()["data"]["real_stats"]["total_trades"] == 1


@pytest.mark.asyncio
async def test_multichannel_broadcast_inbox_and_mobile_bootstrap(
    test_app,
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_storage: FakeStorageClient,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    admin_reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=949001,
        phone_number="+989124490001",
        username_hint="bc_admin",
    )
    admin_user = await db_session.get(User, uuid.UUID(admin_reg["user_id"]))
    assert admin_user is not None
    admin_user.role = "admin"
    await db_session.commit()

    trader = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=949002,
        phone_number="+989124490002",
        username_hint="bc_trader",
    )
    admin_hdrs = {"Authorization": f"Bearer {(await _login(async_client, admin_reg))['access_token']}"}
    trader_hdrs = {"Authorization": f"Bearer {(await _login(async_client, trader))['access_token']}"}

    tg_requests: list[tuple[str, bytes]] = []

    def tg_handler(request: httpx.Request) -> httpx.Response:
        tg_requests.append((str(request.url), request.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    mock_tg = httpx.AsyncClient(transport=httpx.MockTransport(tg_handler))
    test_app.dependency_overrides[get_admin_broadcast_service] = lambda: AdminBroadcastService(
        storage=fake_storage,
        http_client=mock_tg,
    )
    try:
        b1 = await async_client.post(
            "/api/v1/admin/broadcasts",
            headers=admin_hdrs,
            json={
                "audience_type": "USER",
                "target_user_id": trader["user_id"],
                "media_type": "TEXT",
                "title": "System Upgrade",
                "body_text": "Stage 4 Live!",
                "channels": ["IN_APP", "TELEGRAM"],
            },
        )
        assert b1.status_code == 201, b1.text
        assert b1.json()["data"]["telegram_sent_count"] == 1
        assert any("sendMessage" in url for url, _ in tg_requests)

        b2 = await async_client.post(
            "/api/v1/admin/broadcasts",
            headers=admin_hdrs,
            data={
                "audience_type": "USER",
                "target_user_id": trader["user_id"],
                "media_type": "PHOTO",
                "title": "Chart Release",
                "body_text": "Look at new features",
                "channels": '["IN_APP","TELEGRAM"]',
            },
            files={"file": ("banner.png", b"\x89PNG\r\n\x1a\nFakeImg", "image/png")},
        )
        assert b2.status_code == 201, b2.text
        assert any("sendPhoto" in url for url, _ in tg_requests)
    finally:
        test_app.dependency_overrides.pop(get_admin_broadcast_service, None)
        await mock_tg.aclose()

    # Check user Inbox, read, read-all, FCM register/unregister, Tour complete & Android Bootstrap
    inbox = await async_client.get("/api/v1/notifications/inbox", headers=trader_hdrs)
    assert inbox.status_code == 200
    assert inbox.json()["data"]["unread_count"] == 2
    first_id = inbox.json()["data"]["items"][0]["id"]

    assert (await async_client.post(f"/api/v1/notifications/inbox/{first_id}/read", headers=trader_hdrs)).status_code == 200
    assert (await async_client.post("/api/v1/notifications/inbox/read-all", headers=trader_hdrs)).status_code == 200
    inbox_after = await async_client.get("/api/v1/notifications/inbox", headers=trader_hdrs)
    assert inbox_after.json()["data"]["unread_count"] == 0

    assert (
        await async_client.post(
            "/api/v1/notifications/devices",
            headers=trader_hdrs,
            json={"device_token": "fcm-android-tok-001"},
        )
    ).status_code == 200
    unreg = await async_client.delete("/api/v1/notifications/devices/fcm-android-tok-001", headers=trader_hdrs)
    assert unreg.status_code == 200
    assert unreg.json()["data"]["unregistered"] is True

    tour_resp = await async_client.post("/api/v1/auth/tour-completed", headers=trader_hdrs)
    assert tour_resp.status_code == 200
    assert tour_resp.json()["data"]["tour_completed"] is True

    boot = await async_client.get("/api/v1/mobile/bootstrap", headers=trader_hdrs)
    assert boot.status_code == 200
    b_data = boot.json()["data"]
    assert b_data["user"]["tour_completed"] is True
    assert b_data["ws_stream_url"] == "/ws/v1/stream"
    assert b_data["latest_android_version"] == "1.0.0"

    # Also test Telegram sync_listener multi-media broadcast handling across all 5 media types
    fake_bot = AsyncMock()
    for mtype, method_name in [
        ("TEXT", "send_message"),
        ("PHOTO", "send_photo"),
        ("VIDEO", "send_video"),
        ("VOICE", "send_voice"),
        ("DOCUMENT", "send_document"),
    ]:
        await handle_outbound_event(
            fake_bot,
            fake_redis,  # type: ignore[arg-type]
            {
                "type": "admin.broadcast",
                "payload": {
                    "telegram_id": 949002,
                    "media_type": mtype,
                    "title": "Test",
                    "body_text": "Hello",
                    "media_url": "https://example.com/media.bin" if mtype != "TEXT" else None,
                    "media_filename": "doc.pdf",
                },
            },
        )
        assert getattr(fake_bot, method_name).await_count >= 1


def test_migration_0003_rls_and_27_tables():
    mig_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0003_enterprise_admin_onboarding_history.py"
    )
    txt = mig_path.read_text(encoding="utf-8")
    for tbl in (
        "subscription_plans",
        "user_subscriptions",
        "admin_broadcasts",
        "user_notifications",
        "admin_audit_logs",
    ):
        assert tbl in txt
    assert "ENABLE ROW LEVEL SECURITY" in txt
    assert "REVOKE ALL ON TABLE public" in txt
