from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from tests.conftest import FakeAsyncRedis, register_sample_user


@pytest.mark.asyncio
async def test_ea_full_lifecycle_ingestion_and_bidirectional_journal_sync(
    async_client: httpx.AsyncClient,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=444555666,
        phone_number="+989124445566",
        username_hint="quant_e2e",
    )
    ea_token = reg["ea_api_token"]
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["username"], "password": reg["temporary_password"]},
    )
    jwt_token = login_resp.json()["data"]["access_token"]
    auth_headers = {"Authorization": f"Bearer {jwt_token}"}
    ea_headers = {"X-EA-Token": ea_token}

    # 1. Heartbeat updates account metadata & metrics
    hb = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={
            "broker_name": "ICMarkets",
            "account_number": "1045992",
            "platform": "MT5",
            "currency": "USD",
            "balance": 10000.0,
            "equity": 10000.0,
        },
    )
    assert hb.status_code == 200
    assert hb.json()["data"]["daily_hp_remaining_pct"] == 100.0

    # 2. Pending order placed & cancelled with near-miss tracking
    now = datetime.now(timezone.utc)
    p1 = await async_client.post(
        "/api/v1/ea/events/pending",
        headers=ea_headers,
        json={
            "broker_ticket": 9001,
            "event_action": "PENDING_PLACED",
            "symbol": "EURUSD",
            "direction": "BUY",
            "order_type": "BUY_LIMIT",
            "entry_price": 1.08000,
            "sl": 1.07800,
            "tp": 1.08600,
            "volume_lots": 0.50,
            "atr_entry": 0.0020,
            "event_time": now.isoformat(),
        },
    )
    assert p1.status_code == 202

    p2 = await async_client.post(
        "/api/v1/ea/events/pending",
        headers=ea_headers,
        json={
            "broker_ticket": 9001,
            "event_action": "PENDING_CANCELLED",
            "symbol": "EURUSD",
            "direction": "BUY",
            "order_type": "BUY_LIMIT",
            "entry_price": 1.08000,
            "closest_market_price": 1.08015,
            "spread_at_event": 1.2,
            "atr_entry": 0.0020,
            "volume_lots": 0.50,
            "event_time": (now + timedelta(minutes=5)).isoformat(),
        },
    )
    assert p2.status_code == 202
    assert p2.json()["data"]["status"] == "CANCELLED"

    # 3. Trade opened (with pre-entry candles -> HTTP 202)
    t_open = now + timedelta(minutes=10)
    candles = [
        {
            "timeframe": "M15",
            "bar_time": (t_open - timedelta(minutes=15 * (i + 1))).isoformat(),
            "open": 1.0840,
            "high": 1.0855,
            "low": 1.0835,
            "close": 1.0850,
            "tick_volume": 120 + i,
        }
        for i in range(5)
    ]
    open_resp = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 7001,
            "symbol": "EURUSD",
            "direction": "BUY",
            "order_type": "MARKET",
            "entry_tf": "M15",
            "analysis_tf": "H1",
            "open_time": t_open.isoformat(),
            "volume_lots": 1.0,
            "actual_entry_price": 1.08500,
            "initial_sl": 1.08300,
            "initial_tp": 1.09100,
            "risk_amount_usd": 200.0,
            "atr_entry": 0.0020,
            "pre_entry_candles": candles,
        },
    )
    assert open_resp.status_code == 202
    trade_id = open_resp.json()["data"]["trade_id"]
    assert open_resp.json()["data"]["candles_received"] == 5

    # 4. Trade modified: SL widened & Early BE classification
    mod_widen = await async_client.post(
        "/api/v1/ea/events/trade-modified",
        headers=ea_headers,
        json={
            "broker_ticket": 7001,
            "event_time": (t_open + timedelta(minutes=2)).isoformat(),
            "old_sl": 1.08300,
            "new_sl": 1.08200,
            "price_at_event": 1.08350,
        },
    )
    assert mod_widen.status_code == 202
    assert mod_widen.json()["data"]["intervention_type"] == "SL_WIDENED"

    mod_be = await async_client.post(
        "/api/v1/ea/events/trade-modified",
        headers=ea_headers,
        json={
            "broker_ticket": 7001,
            "event_time": (t_open + timedelta(minutes=8)).isoformat(),
            "old_sl": 1.08200,
            "new_sl": 1.08500,
            "price_at_event": 1.08700,
        },
    )
    assert mod_be.status_code == 202
    assert mod_be.json()["data"]["intervention_type"] == "EARLY_BE"

    # 5. Media upload (PNG screenshot)
    upload_resp = await async_client.post(
        "/api/v1/ea/media/upload",
        headers=ea_headers,
        data={
            "broker_ticket": "7001",
            "media_type": "EA_OPEN_ENTRY_TF",
            "timeframe": "M15",
        },
        files={"file": ("entry.png", b"\x89PNG\r\n\x1a\nFAKEPNGDATA", "image/png")},
    )
    assert upload_resp.status_code == 202
    assert "EA_OPEN_ENTRY_TF" in upload_resp.json()["data"]["storage_path"]

    # 6. Trade closed (verifies 3-level R:R + tick MFE/MAE)
    t_close = t_open + timedelta(minutes=30)
    close_resp = await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 7001,
            "close_time": t_close.isoformat(),
            "exit_price": 1.08900,
            "gross_pnl": 410.0,
            "net_pnl": 400.0,
            "commission": -7.0,
            "swap": -3.0,
            "mfe_pips": 50.0,
            "mae_pips": 10.0,
            "mfe_price_distance": 0.00500,
            "mae_price_distance": 0.00100,
            "in_trade_candles": [
                {
                    "timeframe": "M15",
                    "bar_time": (t_open + timedelta(minutes=15)).isoformat(),
                    "open": 1.0850,
                    "high": 1.0900,
                    "low": 1.0840,
                    "close": 1.0890,
                    "tick_volume": 200,
                }
            ],
        },
    )
    assert close_resp.status_code == 202
    close_data = close_resp.json()["data"]
    assert close_data["rr_realized"] == 2.0
    assert close_data["rr_max_potential"] == 2.5

    # 7. Patch journal from WEB -> verifies htf_aligned + Redis Pub/Sub event
    fake_redis.published.clear()
    patch_resp = await async_client.patch(
        f"/api/v1/trades/{trade_id}/journal",
        headers=auth_headers,
        json={
            "htf_bias": "BULLISH",
            "confidence_pct": 85,
            "emotion_before": ["CALM"],
            "notes_text": "Clean London session break",
            "completed_via": "WEB",
        },
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["htf_aligned"] is True
    assert patch_resp.json()["data"]["is_completed"] is True

    published_channels = [ch for ch, _ in fake_redis.published]
    assert f"user:{reg['user_id']}:events" in published_channels
    assert "telegram:outbound" in published_channels
    tg_msg = json.loads([msg for ch, msg in fake_redis.published if ch == "telegram:outbound"][-1])
    assert tg_msg["type"] == "journal.updated"
    assert tg_msg["payload"]["completed_via"] == "WEB"

    # 8. Detail endpoint includes interventions, signed URL, and candle counts
    detail_resp = await async_client.get(f"/api/v1/trades/{trade_id}", headers=auth_headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()["data"]
    assert len(detail["interventions"]) == 2
    assert len(detail["media"]) == 1
    assert detail["media"][0]["signed_url"].startswith("https://")
    assert detail["candle_counts"]["PRE_ENTRY"] == 5
    assert detail["candle_counts"]["IN_TRADE"] == 1

    # 9. Idempotent history import (same payload twice -> insert then update)
    hist_payload = {
        "trades": [
            {
                "broker_ticket": 5001,
                "symbol": "XAUUSD",
                "direction": "SELL",
                "open_time": (now - timedelta(days=2)).isoformat(),
                "close_time": (now - timedelta(days=2) + timedelta(hours=1)).isoformat(),
                "volume_lots": 0.2,
                "actual_entry_price": 2650.0,
                "exit_price": 2640.0,
                "initial_sl": 2655.0,
                "initial_tp": 2640.0,
                "gross_pnl": 200.0,
                "net_pnl": 198.0,
            }
        ]
    }
    h1 = await async_client.post("/api/v1/ea/history-import", headers=ea_headers, json=hist_payload)
    assert h1.status_code == 202
    assert h1.json()["data"]["imported_count"] == 1
    h2 = await async_client.post("/api/v1/ea/history-import", headers=ea_headers, json=hist_payload)
    assert h2.status_code == 202
    assert h2.json()["data"]["imported_count"] == 0
    assert h2.json()["data"]["updated_count"] == 1

    # 10. Dashboard summary computes real DB KPIs
    dash = await async_client.get("/api/v1/dashboard/summary", headers=auth_headers)
    assert dash.status_code == 200
    kpi = dash.json()["data"]
    assert kpi["closed_trades"] == 2
    assert kpi["win_rate_pct"] == 100.0
    assert kpi["total_net_pnl"] == 598.0

    # 11. Cursor pagination & Delta Sync (updated_since)
    page1 = await async_client.get("/api/v1/trades?limit=1", headers=auth_headers)
    assert page1.status_code == 200
    assert len(page1.json()["data"]) == 1
    assert page1.json()["meta"]["has_more"] is True
    next_cursor = page1.json()["meta"]["next_cursor"]

    page2 = await async_client.get(
        f"/api/v1/trades?limit=1&cursor={next_cursor}",
        headers=auth_headers,
    )
    assert page2.status_code == 200
    assert len(page2.json()["data"]) == 1
    assert page2.json()["data"][0]["id"] != page1.json()["data"][0]["id"]

    delta = await async_client.get(
        "/api/v1/trades",
        params={"updated_since": (now - timedelta(hours=1)).isoformat()},
        headers=auth_headers,
    )
    assert delta.status_code == 200
    assert delta.json()["meta"]["delta_sync"] is True
    assert len(delta.json()["data"]) >= 2
