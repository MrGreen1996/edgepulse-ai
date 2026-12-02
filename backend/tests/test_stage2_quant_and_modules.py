from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import EconomicEvent, Playbook
from app.models.ea import EaCommandQueue
from app.models.trading import GhostTrade, PendingNearMiss, PostExitAnalysis, Trade
from app.services.economic_calendar import (
    compute_news_vs_normal_stats,
    evaluate_trade_news_proximity,
    extract_symbol_currencies,
    sync_economic_calendar,
)
from app.services.quant_engine import (
    analyze_pre_entry_candles,
    compute_backtest_stats,
    compute_mfe_mae_analytics,
    compute_r_gap_diagnostics,
    compute_regime_breakdown,
    compute_three_level_r,
    evaluate_pending_near_miss,
    evaluate_post_exit_bars,
)
from app.services.what_if_engine import simulate_what_if
from app.workers import arq_worker
from bot.handlers.commands import cmd_ghost_trade
from tests.conftest import FakeAsyncRedis, register_sample_user


def _build_candle_series(
    start_time: datetime,
    count: int = 100,
    slope: float = 0.0004,
    oscillate: bool = False,
) -> list[dict]:
    bars = []
    price = 1.0800
    for i in range(count):
        bar_dt = start_time + timedelta(minutes=15 * i)
        if oscillate:
            step = 0.0005 if i % 2 == 0 else -0.0005
            o = price
            c = price + step * 0.5
            h = max(o, c) + 0.0004
            l = min(o, c) - 0.0004
            price = c
        else:
            o = price
            c = price + slope
            h = max(o, c) + 0.00025
            l = min(o, c) - 0.00010
            price = c
        bars.append(
            {
                "timeframe": "M15",
                "bar_time": bar_dt.isoformat(),
                "open": round(o, 5),
                "high": round(h, 5),
                "low": round(l, 5),
                "close": round(c, 5),
                "tick_volume": 100 + i,
            }
        )
    return bars


async def _register_and_login(
    async_client: httpx.AsyncClient,
    internal_secret: str,
    telegram_id: int,
    phone: str,
    username_hint: str,
) -> dict:
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=telegram_id,
        phone_number=phone,
        username_hint=username_hint,
    )
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["username"], "password": reg["temporary_password"]},
    )
    assert login_resp.status_code == 200
    jwt_token = login_resp.json()["data"]["access_token"]
    return {
        **reg,
        "auth_headers": {"Authorization": f"Bearer {jwt_token}"},
        "ea_headers": {"X-EA-Token": reg["ea_api_token"]},
    }


def test_pure_python_quant_engine_exact_metrics():
    base = datetime(2026, 5, 4, 8, 0, tzinfo=timezone.utc)
    trades = [
        {
            "id": "t1",
            "symbol": "EURUSD",
            "direction": "BUY",
            "status": "CLOSED",
            "session": "LONDON",
            "open_time": base,
            "close_time": base + timedelta(minutes=20),
            "net_pnl": 200.0,
            "rr_planned": 2.0,
            "rr_realized": 2.0,
            "rr_max_potential": 3.2,
            "mfe_r": 3.2,
            "mae_r": 0.25,
            "holding_seconds": 1200,
            "stop_to_atr_ratio": 0.8,
            "market_regime": {"regime": "TRENDING_UP", "adx_14": 31.0},
        },
        {
            "id": "t2",
            "symbol": "EURUSD",
            "direction": "SELL",
            "status": "CLOSED",
            "session": "OVERLAP",
            "open_time": base + timedelta(hours=4),
            "close_time": base + timedelta(hours=5, minutes=30),
            "net_pnl": -100.0,
            "rr_planned": 4.0,
            "rr_realized": -1.0,
            "rr_max_potential": 0.3,
            "mfe_r": 0.3,
            "mae_r": 1.0,
            "holding_seconds": 5400,
            "stop_to_atr_ratio": 0.4,
            "market_regime": {"regime": "RANGING", "adx_14": 14.0},
        },
        {
            "id": "t3",
            "symbol": "XAUUSD",
            "direction": "BUY",
            "status": "CLOSED",
            "session": "LONDON",
            "open_time": base + timedelta(days=1),
            "close_time": base + timedelta(days=1, minutes=30),
            "net_pnl": 300.0,
            "rr_planned": 3.0,
            "rr_realized": 3.0,
            "rr_max_potential": 3.4,
            "mfe_r": 3.4,
            "mae_r": 0.45,
            "holding_seconds": 1800,
            "stop_to_atr_ratio": 1.1,
            "market_regime": {"regime": "TRENDING_UP", "adx_14": 29.0},
        },
        {
            "id": "t4",
            "symbol": "GBPUSD",
            "direction": "BUY",
            "status": "CLOSED",
            "session": "NY",
            "open_time": base + timedelta(days=1, hours=9),
            "close_time": base + timedelta(days=1, hours=10, minutes=15),
            "net_pnl": -100.0,
            "rr_planned": 2.0,
            "rr_realized": -1.0,
            "rr_max_potential": 0.5,
            "mfe_r": 0.5,
            "mae_r": 1.0,
            "holding_seconds": 4500,
            "stop_to_atr_ratio": 0.9,
            "market_regime": {"regime": "RANGING", "adx_14": 16.0},
        },
    ]

    three_r = compute_three_level_r(
        direction="BUY",
        actual_entry_price=1.0850,
        initial_sl=1.0830,
        initial_tp=1.0910,
        exit_price=1.0870,
        net_pnl=100.0,
        initial_risk_usd=100.0,
        mfe_price_distance=0.0060,
        mae_price_distance=0.0005,
    )
    assert three_r["rr_planned"] == 3.0
    assert three_r["rr_realized"] == 1.0
    assert three_r["rr_max_potential"] == 3.0
    assert three_r["early_exit_fear"] is True
    assert compute_r_gap_diagnostics(trades[1])["greed_flag"] is True

    stats = compute_backtest_stats(trades, starting_balance=10000.0)
    assert stats["total_trades"] == 4
    assert stats["win_rate_pct"] == 50.0
    assert stats["expectancy_r"] == 0.75
    assert stats["profit_factor"] == 2.5
    assert stats["total_r"] == 3.0
    assert stats["net_pnl_usd"] == 300.0
    assert stats["max_win_streak"] == 1
    assert stats["max_loss_streak"] == 1
    assert stats["choked_stop_count"] == 1
    assert stats["disposition_ratio"] > 1.5
    assert stats["disposition_bias_flag"] is True
    assert stats["sharpe_ratio"] is not None
    assert stats["sortino_ratio"] is not None
    assert stats["sqn"] is not None
    assert len(stats["equity_curve"]) == 4

    mfe_mae = compute_mfe_mae_analytics(trades)
    assert mfe_mae["winner_count"] == 2
    assert mfe_mae["optimal_sl_80th_r"] == pytest.approx(0.41, abs=1e-4)
    assert mfe_mae["optimal_tp_75th_r"] == pytest.approx(3.35, abs=1e-4)

    # Test regime detection on 100 trending bars vs 100 ranging bars
    up_bars = _build_candle_series(base - timedelta(days=2), count=100, slope=0.0005, oscillate=False)
    trend_eval = analyze_pre_entry_candles(
        candles=up_bars,
        entry_price=up_bars[-1]["close"],
        initial_sl=up_bars[-1]["close"] - 0.0001,
        open_time=base,
    )
    assert trend_eval["market_regime"]["regime"] == "TRENDING_UP"
    assert trend_eval["market_regime"]["adx_14"] >= 25.0
    assert trend_eval["choked_stop"] is True
    assert trend_eval["market_regime"]["key_levels"]["pdh"] is not None

    range_bars = _build_candle_series(base - timedelta(days=2), count=100, slope=0.0, oscillate=True)
    range_eval = analyze_pre_entry_candles(
        candles=range_bars,
        entry_price=range_bars[-1]["close"],
        initial_sl=range_bars[-1]["close"] - 0.0020,
        open_time=base,
    )
    assert range_eval["market_regime"]["regime"] == "RANGING"
    assert range_eval["market_regime"]["adx_14"] < 20.0

    regimes = compute_regime_breakdown(trades)
    assert {r["regime"] for r in regimes} == {"TRENDING_UP", "RANGING"}


@pytest.mark.asyncio
async def test_economic_calendar_sync_idempotency_and_news_proximity(db_session: AsyncSession):
    assert extract_symbol_currencies("EURUSD.pro") == {"EUR", "USD"}
    assert extract_symbol_currencies("XAUUSDm") == {"USD"}
    assert extract_symbol_currencies("NAS100") == {"USD"}
    assert extract_symbol_currencies("DAX40") == {"EUR"}

    event_dt = datetime(2026, 6, 3, 12, 30, tzinfo=timezone.utc)
    feed_payload = [
        {
            "title": "CPI m/m",
            "country": "USD",
            "date": event_dt.isoformat(),
            "impact": "High",
            "forecast": "0.3%",
            "previous": "0.2%",
            "actual": "",
        },
        {
            "title": "Retail Sales m/m",
            "country": "EUR",
            "date": (event_dt + timedelta(hours=3)).isoformat(),
            "impact": "Medium",
            "forecast": "0.1%",
            "previous": "0.0%",
            "actual": "",
        },
        {
            "title": "Minor Bond Auction",
            "country": "USD",
            "date": event_dt.isoformat(),
            "impact": "Low",
            "forecast": "",
            "previous": "",
            "actual": "",
        },
    ]

    state = {"actual": ""}

    def _handler(request: httpx.Request) -> httpx.Response:
        if "thisweek" in str(request.url):
            patched = [dict(x) for x in feed_payload]
            patched[0]["actual"] = state["actual"]
            return httpx.Response(200, json=patched)
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as mock_client:
        res1 = await sync_economic_calendar(db_session, client=mock_client)
        assert res1["synced_count"] == 2
        assert res1["skipped_low_impact"] == 1

        state["actual"] = "0.4%"
        res2 = await sync_economic_calendar(db_session, client=mock_client)
        assert res2["synced_count"] == 2

    await db_session.commit()
    total_rows = int((await db_session.execute(select(func.count(EconomicEvent.id)))).scalar() or 0)
    assert total_rows == 2

    cpi = (
        await db_session.execute(select(EconomicEvent).where(EconomicEvent.title == "CPI m/m"))
    ).scalar_one()
    assert cpi.actual == "0.4%"

    prox = await evaluate_trade_news_proximity(
        db=db_session,
        symbol="EURUSD",
        open_time=event_dt - timedelta(minutes=12),
    )
    assert prox["is_news_trade"] is True
    assert prox["nearest_event_title"] == "CPI m/m"
    assert prox["minutes_from_open"] == 12.0

    news_vs = compute_news_vs_normal_stats(
        [
            {"status": "CLOSED", "net_pnl": -100, "rr_realized": -1.0, "news_proximity": {"is_news_trade": True}},
            {"status": "CLOSED", "net_pnl": 200, "rr_realized": 2.0, "news_proximity": {"is_news_trade": False}},
        ]
    )
    assert news_vs["news_days"]["total_trades"] == 1
    assert news_vs["normal_days"]["total_trades"] == 1
    assert news_vs["delta_win_rate_pct"] == -100.0


@pytest.mark.asyncio
async def test_dual_window_post_exit_scheduling_stop_hunt_and_near_miss(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
    monkeypatch: pytest.MonkeyPatch,
):
    ctx = await _register_and_login(async_client, internal_secret, 666111001, "+989126661101", "stage2_pe")
    ea_headers = ctx["ea_headers"]
    auth_headers = ctx["auth_headers"]

    now = datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc)

    # 1. Near-miss pending order cancellation
    p_cancel = await async_client.post(
        "/api/v1/ea/events/pending",
        headers=ea_headers,
        json={
            "broker_ticket": 88001,
            "event_action": "PENDING_CANCELLED",
            "symbol": "EURUSD",
            "direction": "BUY",
            "order_type": "BUY_LIMIT",
            "entry_price": 1.08000,
            "sl": 1.07800,
            "tp": 1.08600,
            "closest_market_price": 1.08015,
            "spread_at_event": 1.0,
            "atr_entry": 0.0020,
            "volume_lots": 0.5,
            "event_time": now.isoformat(),
        },
    )
    assert p_cancel.status_code == 202
    nm_row = (await db_session.execute(select(PendingNearMiss))).scalar_one()
    assert float(nm_row.distance_to_atr_ratio) == pytest.approx(0.075, abs=1e-4)
    assert nm_row.tag in {"ENTRY_PRECISION_MISS", "SPREAD_MISS"}

    # Verify standalone spread near-miss formula too
    spread_nm = evaluate_pending_near_miss(
        direction="BUY",
        requested_entry=1.08000,
        planned_sl=1.07800,
        planned_tp=1.08400,
        closest_market_price=1.08012,
        spread_at_closest=1.0,
        atr_at_event=0.0005,
        pip_size=0.0001,
    )
    assert spread_nm["is_near_miss"] is True
    assert spread_nm["hypothetical_rr"] == pytest.approx(2.0, abs=1e-4)

    # 2. Trade opened & closed by SL -> schedules FIXED_30M (1800s) and ADAPTIVE_BARS (25 * 900s = 22500s)
    t_open = now + timedelta(minutes=15)
    pre_bars = _build_candle_series(t_open - timedelta(minutes=15 * 40), count=40, slope=0.0004)
    open_resp = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 88002,
            "symbol": "EURUSD",
            "direction": "BUY",
            "order_type": "MARKET",
            "entry_tf": "M15",
            "analysis_tf": "H1",
            "open_time": t_open.isoformat(),
            "volume_lots": 1.0,
            "actual_entry_price": 1.09600,
            "initial_sl": 1.09400,
            "initial_tp": 1.10000,
            "risk_amount_usd": 200.0,
            "pre_entry_candles": pre_bars,
        },
    )
    assert open_resp.status_code == 202
    trade_id = open_resp.json()["data"]["trade_id"]

    fake_redis.enqueued_jobs.clear()
    t_close = t_open + timedelta(minutes=20)
    close_resp = await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 88002,
            "close_time": t_close.isoformat(),
            "exit_price": 1.09400,
            "gross_pnl": -200.0,
            "net_pnl": -200.0,
            "close_reason": "SL",
            "in_trade_candles": [],
        },
    )
    assert close_resp.status_code == 202

    pe_jobs = [j for j in fake_redis.enqueued_jobs if j[0] == "request_post_exit_bars"]
    assert len(pe_jobs) == 2
    by_window = {j[1][1]: j[2]["_defer_by"] for j in pe_jobs}
    assert by_window["FIXED_30M"] == timedelta(seconds=1800)
    assert by_window["ADAPTIVE_BARS"] == timedelta(seconds=22500)

    # 3. Execute ARQ worker task against test session & deliver command via EA heartbeat
    class _SessionCM:
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(arq_worker, "AsyncSessionLocal", lambda: _SessionCM())
    queued = await arq_worker.request_post_exit_bars({}, trade_id, "FIXED_30M")
    assert queued["status"] == "queued"

    hb = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={"balance": 9800.0, "equity": 9800.0, "platform": "MT5", "account_number": "2026"},
    )
    assert hb.status_code == 200
    cmds = hb.json()["data"]["commands"]
    assert any(c["command_type"] == "FETCH_POST_EXIT_BARS" for c in cmds)
    cmd_id = [c["id"] for c in cmds if c["command_type"] == "FETCH_POST_EXIT_BARS"][0]

    # 4. Submit post-exit bars hitting initial TP -> Stop Hunt detected & idempotent upsert verified
    post_bars = [
        {
            "timeframe": "M15",
            "bar_time": (t_close + timedelta(minutes=15 * (i + 1))).isoformat(),
            "open": 1.0942 + i * 0.0020,
            "high": 1.0965 + i * 0.0025,
            "low": 1.0938,
            "close": 1.0960 + i * 0.0020,
            "tick_volume": 150,
        }
        for i in range(4)
    ]
    pe_resp = await async_client.post(
        "/api/v1/ea/events/post-exit-bars",
        headers=ea_headers,
        json={
            "broker_ticket": 88002,
            "window_type": "FIXED_30M",
            "command_id": cmd_id,
            "bars": post_bars,
        },
    )
    assert pe_resp.status_code == 202
    pe_data = pe_resp.json()["data"]
    assert pe_data["hit_tp_after_sl"] is True
    assert pe_data["bars_evaluated"] == 4
    assert pe_data["max_favorable_after_exit_r"] > 2.0

    # Resend same window to ensure unique constraint upsert has zero duplicate crash
    pe_resp_2 = await async_client.post(
        "/api/v1/ea/events/post-exit-bars",
        headers=ea_headers,
        json={"broker_ticket": 88002, "window_type": "FIXED_30M", "bars": post_bars},
    )
    assert pe_resp_2.status_code == 202
    pe_count = int((await db_session.execute(select(func.count(PostExitAnalysis.id)))).scalar() or 0)
    assert pe_count == 1

    cmd_row = await db_session.get(EaCommandQueue, uuid.UUID(cmd_id))
    assert cmd_row.status == "ACKED"

    # Quant post-exit + near-miss endpoint returns both cohorts
    q_pe = await async_client.get("/api/v1/quant/post-exit-and-near-miss", headers=auth_headers)
    assert q_pe.status_code == 200
    assert q_pe.json()["data"]["stop_hunt_summary"]["stop_hunts_detected"] == 1
    assert q_pe.json()["data"]["near_miss_summary"]["total_near_misses"] == 1


@pytest.mark.asyncio
async def test_what_if_counterfactual_scenarios(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    base = datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)
    # 1. Pure engine scenarios check
    sample_trades = [
        # Manually closed early (+0.5R), while in-trade candle touched TP (+2.0R) without hitting SL!
        {
            "id": "w1",
            "symbol": "EURUSD",
            "direction": "BUY",
            "status": "CLOSED",
            "session": "LONDON",
            "open_time": base,
            "close_time": base + timedelta(minutes=30),
            "volume_lots": 1.0,
            "actual_entry_price": 1.0800,
            "initial_sl": 1.0780,
            "initial_tp": 1.0840,
            "risk_amount_usd": 100.0,
            "rr_planned": 2.0,
            "rr_realized": 0.5,
            "net_pnl": 50.0,
            "candles": [
                {"bar_phase": "IN_TRADE", "bar_time": base + timedelta(minutes=15), "high": 1.0845, "low": 1.0790},
            ],
        },
        # Loss trade in ASIA session
        {
            "id": "w2",
            "symbol": "US30",
            "direction": "BUY",
            "status": "CLOSED",
            "session": "ASIA",
            "open_time": base + timedelta(hours=14),
            "close_time": base + timedelta(hours=15),
            "volume_lots": 1.0,
            "actual_entry_price": 40000.0,
            "initial_sl": 39900.0,
            "initial_tp": 40200.0,
            "risk_amount_usd": 100.0,
            "rr_planned": 2.0,
            "rr_realized": -1.0,
            "net_pnl": -100.0,
            "candles": [],
        },
        # Revenge trade entered 2 minutes after w2 loss!
        {
            "id": "w3",
            "symbol": "US30",
            "direction": "BUY",
            "status": "CLOSED",
            "session": "ASIA",
            "open_time": base + timedelta(hours=15, minutes=2),
            "close_time": base + timedelta(hours=15, minutes=20),
            "volume_lots": 2.5,
            "actual_entry_price": 40000.0,
            "initial_sl": 39900.0,
            "initial_tp": 40200.0,
            "risk_amount_usd": 200.0,
            "rr_planned": 2.0,
            "rr_realized": -1.0,
            "net_pnl": -200.0,
            "news_proximity": {"is_news_trade": True},
            "candles": [],
        },
    ]

    saf = simulate_what_if(sample_trades, {"set_and_forget": True})
    assert saf["modified_trade_count"] == 1
    assert saf["simulated_stats"]["total_r"] == 0.0  # +2.0 - 1.0 - 1.0
    assert saf["delta"]["net_pnl_usd"] == 150.0  # 50 -> 200

    no_tilt = simulate_what_if(sample_trades, {"exclude_revenge_tilt": True})
    assert no_tilt["excluded_trade_count"] == 1
    assert no_tilt["delta"]["net_pnl_usd"] == 200.0

    no_asia_news = simulate_what_if(
        sample_trades,
        {"exclude_sessions": ["ASIA"], "exclude_symbols": ["US30"], "exclude_news_trades": True},
    )
    assert no_asia_news["excluded_trade_count"] == 2
    assert no_asia_news["simulated_stats"]["win_rate_pct"] == 100.0

    fixed = simulate_what_if(
        [
            {"id": "f1", "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED", "open_time": base, "close_time": base + timedelta(minutes=10), "rr_realized": 1.0, "net_pnl": 50.0},
            {"id": "f2", "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED", "open_time": base + timedelta(minutes=20), "close_time": base + timedelta(minutes=30), "rr_realized": 1.0, "net_pnl": 50.0},
        ],
        {"fixed_risk_pct": 1.0},
        starting_balance=10000.0,
    )
    # Compounding 1%: 10000 + 100 = 10100; 10100 + 101 = 10201 => +201 USD
    assert fixed["simulated_stats"]["net_pnl_usd"] == 201.0

    # 2. HTTP endpoint test
    ctx = await _register_and_login(async_client, internal_secret, 666111002, "+989126661102", "stage2_wi")
    resp = await async_client.post(
        "/api/v1/quant/what-if",
        headers=ctx["auth_headers"],
        json={"set_and_forget": True, "exclude_revenge_tilt": True, "fixed_risk_pct": 1.0},
    )
    assert resp.status_code == 200
    assert "real_curve" in resp.json()["data"]
    assert "simulated_curve" in resp.json()["data"]


@pytest.mark.asyncio
async def test_playbook_crud_dynamic_checklist_autograding_and_replay(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    ctx = await _register_and_login(async_client, internal_secret, 666111003, "+989126661103", "stage2_pb")
    auth_headers = ctx["auth_headers"]
    ea_headers = ctx["ea_headers"]

    # Create Playbook with total weight 5 (2 + 2 + 1)
    pb_resp = await async_client.post(
        "/api/v1/playbooks",
        headers=auth_headers,
        json={
            "name": "London Sweep Reversal",
            "style_category": "SMC",
            "description": "Liquidity sweep at Asian High/Low",
            "checklist_items": [
                {"id": "htf", "label": "HTF Structure Aligned", "weight": 2.0},
                {"id": "sweep", "label": "Liquidity Swept", "weight": 2.0},
                {"id": "fvg", "label": "FVG Trigger", "weight": 1.0},
            ],
            "preferred_sessions": ["LONDON", "OVERLAP"],
            "preferred_symbols": ["EURUSD"],
        },
    )
    assert pb_resp.status_code == 201
    pb_id = pb_resp.json()["data"]["id"]

    # Open & Close two trades to link + replay
    now = datetime(2026, 6, 12, 8, 30, tzinfo=timezone.utc)
    bars = _build_candle_series(now - timedelta(minutes=15 * 10), count=10, slope=0.0002)
    t1_open = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 99001,
            "symbol": "EURUSD",
            "direction": "BUY",
            "entry_tf": "M15",
            "open_time": now.isoformat(),
            "volume_lots": 1.0,
            "actual_entry_price": 1.0820,
            "initial_sl": 1.0800,
            "initial_tp": 1.0880,
            "risk_amount_usd": 200.0,
            "pre_entry_candles": bars,
        },
    )
    trade_id = t1_open.json()["data"]["trade_id"]
    await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 99001,
            "close_time": (now + timedelta(minutes=30)).isoformat(),
            "exit_price": 1.0880,
            "gross_pnl": 600.0,
            "net_pnl": 600.0,
            "in_trade_candles": [
                {
                    "timeframe": "M15",
                    "bar_time": (now + timedelta(minutes=15)).isoformat(),
                    "open": 1.0820,
                    "high": 1.0885,
                    "low": 1.0815,
                    "close": 1.0880,
                    "tick_volume": 300,
                }
            ],
        },
    )

    # Checklist weight auto-grading verification:
    # 5/5 (100%) -> A+, 4/5 (80%) -> A, 3/5 (60%) -> B, 1/5 (20%) -> C
    for snap, expected_grade in (
        ({"htf": True, "sweep": True, "fvg": False}, "A"),
        ({"htf": True, "sweep": False, "fvg": True}, "B"),
        ({"htf": False, "sweep": False, "fvg": True}, "C"),
        ({"htf": True, "sweep": True, "fvg": True}, "A+"),
    ):
        patch = await async_client.patch(
            f"/api/v1/trades/{trade_id}/journal",
            headers=auth_headers,
            json={"setup_id": pb_id, "checklist_snapshot": snap, "completed_via": "WEB"},
        )
        assert patch.status_code == 200
        assert patch.json()["data"]["setup_grade"] == expected_grade

    stats_resp = await async_client.get(f"/api/v1/playbooks/{pb_id}/stats", headers=auth_headers)
    assert stats_resp.status_code == 200
    pb_stats = stats_resp.json()["data"]
    assert pb_stats["closed_trades"] == 1
    assert pb_stats["win_rate_pct"] == 100.0
    assert pb_stats["best_session"] == "LONDON"
    assert pb_stats["best_symbol"] == "EURUSD"

    # Trade Replay verification (strictly ascending unique timestamps)
    replay_resp = await async_client.get(f"/api/v1/trades/{trade_id}/replay", headers=auth_headers)
    assert replay_resp.status_code == 200
    replay = replay_resp.json()["data"]
    unix_times = [c["time_unix"] for c in replay["candles"]]
    assert len(unix_times) == 11
    assert unix_times == sorted(unix_times)
    assert len(set(unix_times)) == len(unix_times)
    assert any(m["type"] == "ENTRY" for m in replay["markers"])
    assert any(m["type"] == "EXIT" for m in replay["markers"])

    # Soft delete Playbook
    del_resp = await async_client.delete(f"/api/v1/playbooks/{pb_id}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["is_active"] is False
    list_active = await async_client.get("/api/v1/playbooks", headers=auth_headers)
    assert list_active.json()["data"]["total"] == 0


@pytest.mark.asyncio
async def test_ghost_trades_api_and_telegram_ghost_command(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    ctx = await _register_and_login(async_client, internal_secret, 666111004, "+989126661104", "stage2_gh")
    auth_headers = ctx["auth_headers"]

    # 1. REST Create + Resolve
    cr = await async_client.post(
        "/api/v1/ghost-trades",
        headers=auth_headers,
        json={
            "symbol": "EURUSD",
            "direction": "BUY",
            "planned_entry": 1.0800,
            "planned_sl": 1.0780,
            "planned_tp": 1.0860,
            "emotion_tag": "FEAR",
            "hesitation_reason": "Waited for confirmation candle",
        },
    )
    assert cr.status_code == 201
    ghost_id = cr.json()["data"]["id"]
    assert cr.json()["data"]["planned_rr"] == 3.0

    rs = await async_client.post(
        f"/api/v1/ghost-trades/{ghost_id}/resolve",
        headers=auth_headers,
        json={"status": "WON", "risk_usd_override": 100.0},
    )
    assert rs.status_code == 200
    assert rs.json()["data"]["hypothetical_r"] == 3.0
    assert rs.json()["data"]["cost_of_hesitation_usd"] == 300.0

    # 2. Telegram /ghost command routed into internal backend endpoint
    class _SpyGhostClient:
        async def create_ghost_trade(self, telegram_id: int, payload: dict) -> dict:
            resp = await async_client.post(
                "/api/v1/internal/telegram/ghost-trades",
                headers={"X-Internal-Secret": internal_secret},
                json={"telegram_id": telegram_id, **payload},
            )
            assert resp.status_code == 201, resp.text
            return resp.json()["data"]

    storage = MemoryStorage()
    fsm = FSMContext(storage=storage, key=StorageKey(bot_id=1, chat_id=666111004, user_id=666111004))

    answers: list[str] = []

    async def _fake_answer(text: str, **_kwargs):
        answers.append(text)

    bad_msg = SimpleNamespace(
        from_user=SimpleNamespace(id=666111004),
        text="/ghost EURUSD",
        answer=_fake_answer,
    )
    await cmd_ghost_trade(bad_msg, fsm, api_client=_SpyGhostClient())
    assert len(answers) == 1 and "/ghost SYMBOL" in answers[0]

    ok_msg = SimpleNamespace(
        from_user=SimpleNamespace(id=666111004),
        text="/ghost XAUUSD SELL 2650.0 2655.0 2635.0 HESITATION Paused before NY open",
        answer=_fake_answer,
    )
    await cmd_ghost_trade(ok_msg, fsm, api_client=_SpyGhostClient())
    assert "3.0R" in answers[-1]

    all_ghosts = (await db_session.execute(select(GhostTrade))).scalars().all()
    assert len(all_ghosts) == 2
    assert any(g.symbol == "XAUUSD" and g.direction == "SELL" for g in all_ghosts)


def test_rls_migration_covers_all_23_tables():
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path

    mig_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0002_rls_and_stage2_hardening.py"
    )
    spec = spec_from_file_location("mig_0002", str(mig_path))
    assert spec and spec.loader
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert len(mod.ALL_PUBLIC_TABLES) == 23
    assert "alembic_version" in mod.ALL_PUBLIC_TABLES
    assert mod.down_revision == "0001_initial_schema"


@pytest.mark.asyncio
async def test_post_exit_ignores_pre_exit_candles_before_close_time(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    close_dt = datetime(2026, 6, 20, 12, 0, tzinfo=timezone.utc)
    # Pre-exit bar hit TP (1.0900), while only post-exit bar stayed below TP (1.0845)
    pure_eval = evaluate_post_exit_bars(
        direction="BUY",
        status="CLOSED_BY_SL",
        actual_entry_price=1.0850,
        initial_sl=1.0830,
        initial_tp=1.0900,
        exit_price=1.0830,
        atr_entry=0.0020,
        close_time=close_dt,
        post_exit_bars=[
            {"bar_time": (close_dt - timedelta(minutes=15)).isoformat(), "high": 1.0920, "low": 1.0840},
            {"bar_time": (close_dt + timedelta(minutes=15)).isoformat(), "high": 1.0845, "low": 1.0828},
        ],
    )
    assert pure_eval["bars_evaluated"] == 1
    assert pure_eval["hit_tp_after_sl"] is False

    ctx = await _register_and_login(async_client, internal_secret, 666111099, "+989126661199", "stage21_pe")
    open_dt = close_dt - timedelta(minutes=30)
    op = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ctx["ea_headers"],
        json={
            "broker_ticket": 99101,
            "symbol": "EURUSD",
            "direction": "BUY",
            "entry_tf": "M15",
            "open_time": open_dt.isoformat(),
            "volume_lots": 1.0,
            "actual_entry_price": 1.0850,
            "initial_sl": 1.0830,
            "initial_tp": 1.0900,
            "risk_amount_usd": 200.0,
            "pre_entry_candles": [],
        },
    )
    assert op.status_code == 202

    cl = await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ctx["ea_headers"],
        json={
            "broker_ticket": 99101,
            "close_time": close_dt.isoformat(),
            "exit_price": 1.0830,
            "gross_pnl": -200.0,
            "net_pnl": -200.0,
            "close_reason": "SL",
            "in_trade_candles": [],
        },
    )
    assert cl.status_code == 202

    # Send mixed pre-exit TP spike bar + quiet post-exit bar -> API must discard pre-exit bar completely
    pe = await async_client.post(
        "/api/v1/ea/events/post-exit-bars",
        headers=ctx["ea_headers"],
        json={
            "broker_ticket": 99101,
            "window_type": "FIXED_30M",
            "bars": [
                {
                    "timeframe": "M15",
                    "bar_time": (close_dt - timedelta(minutes=15)).isoformat(),
                    "open": 1.0850,
                    "high": 1.0925,
                    "low": 1.0825,
                    "close": 1.0835,
                    "tick_volume": 100,
                },
                {
                    "timeframe": "M15",
                    "bar_time": (close_dt + timedelta(minutes=15)).isoformat(),
                    "open": 1.0830,
                    "high": 1.0842,
                    "low": 1.0826,
                    "close": 1.0838,
                    "tick_volume": 120,
                },
            ],
        },
    )
    assert pe.status_code == 202
    pe_data = pe.json()["data"]
    assert pe_data["candles_received"] == 1
    assert pe_data["bars_evaluated"] == 1
    assert pe_data["hit_tp_after_sl"] is False


@pytest.mark.asyncio
async def test_ghost_trade_delete_ownership_isolation(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    owner = await _register_and_login(async_client, internal_secret, 666111081, "+989126661181", "stage21_gh1")
    other = await _register_and_login(async_client, internal_secret, 666111082, "+989126661182", "stage21_gh2")

    cr = await async_client.post(
        "/api/v1/ghost-trades",
        headers=owner["auth_headers"],
        json={
            "symbol": "EURUSD",
            "direction": "BUY",
            "planned_entry": 1.0810,
            "planned_sl": 1.0790,
            "planned_tp": 1.0850,
            "emotion_tag": "FEAR",
        },
    )
    assert cr.status_code == 201
    ghost_id = cr.json()["data"]["id"]

    denied = await async_client.delete(
        f"/api/v1/ghost-trades/{ghost_id}",
        headers=other["auth_headers"],
    )
    assert denied.status_code == 404

    ok = await async_client.delete(
        f"/api/v1/ghost-trades/{ghost_id}",
        headers=owner["auth_headers"],
    )
    assert ok.status_code == 200
    assert ok.json()["data"] == {"id": ghost_id, "deleted": True}

    after = await async_client.get("/api/v1/ghost-trades", headers=owner["auth_headers"])
    assert after.status_code == 200
    assert after.json()["data"]["summary"]["total_count"] == 0
