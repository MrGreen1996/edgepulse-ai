from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.ai import get_gemini_service
from app.models.ai_gamification import (
    AiInteractionAndDebrief,
    GamificationProfile,
    GamificationQuestBadge,
    RiskAndPropProfile,
    TraderDnaProfile,
)
from app.models.analytics import EconomicEvent, Playbook
from app.models.ea import EaCommandQueue
from app.models.trading import Trade, TradeIntervention, TradeMedia, TradingAccount
from app.models.user import User
from app.services.cold_start import should_suppress_repetitive_prompts
from app.services.gemini_ai import GeminiService
from app.services.notification_hub import send_fcm_push
from tests.conftest import FakeAsyncRedis, FakeStorageClient, register_sample_user


async def _login_bearer(
    async_client: httpx.AsyncClient,
    reg_data: dict[str, Any],
) -> dict[str, str]:
    resp = await async_client.post(
        "/api/v1/auth/login",
        json={
            "identifier": reg_data["username"],
            "password": reg_data["temporary_password"],
        },
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _gemini_json_response(obj: dict[str, Any], tokens: int = 128) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {
                        "parts": [{"text": json.dumps(obj)}],
                    }
                }
            ],
            "usageMetadata": {"totalTokenCount": tokens},
        },
    )


@pytest.mark.asyncio
async def test_voice_journal_and_vision_audit_end_to_end(
    test_app,
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_storage: FakeStorageClient,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930001, phone_number="+989123300001", username_hint="voicevision"
    )
    headers = await _login_bearer(async_client, reg)
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}

    pb_resp = await async_client.post(
        "/api/v1/playbooks",
        headers=headers,
        json={
            "name": "London Sweep",
            "style_category": "DAY_TRADING",
            "entry_rules": ["Wait for sweep of ASIAN high/low"],
            "checklist_items": [{"id": "c1", "label": "HTF Aligned", "weight": 2}],
        },
    )
    assert pb_resp.status_code in (200, 201), pb_resp.text

    now = datetime.now(timezone.utc)
    op = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 930101,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": now.isoformat(),
            "volume_lots": 0.1,
            "actual_entry_price": 1.0850,
            "initial_sl": 1.0830,
            "initial_tp": 1.0910,
            "risk_percent": 0.8,
        },
    )
    assert op.status_code == 202
    trade_id = op.json()["data"]["trade_id"]

    # Attach chart screenshot into storage
    img_path = f"{reg['user_id']}/{trade_id}/OPEN_ENTRY_M15.png"
    await fake_storage.upload_bytes(img_path, b"\x89PNG\r\n\x1a\nFAKEIMAGEBYTES", content_type="image/png")
    from uuid import UUID

    db_session.add(
        TradeMedia(
            trade_id=UUID(trade_id),
            media_type="OPEN_ENTRY",
            timeframe="M15",
            storage_path=img_path,
        )
    )
    await db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        text_prompt = json.dumps(body)
        if "Transcribe this trader" in text_prompt:
            return _gemini_json_response(
                {
                    "transcript": "ستاپ London Sweep روی یورو دلار با بایاس صعودی و اطمینان ۸۵ درصد",
                    "setup_name": "London Sweep",
                    "htf_bias": "BULLISH",
                    "confidence_pct": 85,
                    "emotion_before": ["DISCIPLINED"],
                    "emotion_during": ["CALM"],
                    "emotion_after": ["SATISFIED"],
                    "sl_reason": "Below Asian low",
                    "tp_reason": "Previous day high",
                    "error_category": "NONE",
                    "error_tags": [],
                    "notes_text": "Clean liquidity sweep entry",
                },
                tokens=210,
            )
        return _gemini_json_response(
            {
                "alignment_score": 92,
                "verdict": "ALIGNED",
                "visual_observations": ["Clean sweep wick below Asia low", "Healthy impulse candle"],
                "rule_violations": [],
                "coaching_note_fa": "ورود کاملاً منطبق بر قوانین پلی‌بوک London Sweep است.",
                "coaching_note_en": "Entry aligns cleanly with London Sweep rules.",
            },
            tokens=305,
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    test_app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
        http_client=mock_http, storage=fake_storage
    )
    try:
        v_resp = await async_client.post(
            "/api/v1/ai/voice-to-journal",
            headers=headers,
            data={"trade_id": trade_id, "channel": "WEB"},
            files={"file": ("note.ogg", b"OggSFakeVoiceBytes123", "audio/ogg")},
        )
        assert v_resp.status_code == 200, v_resp.text
        vd = v_resp.json()["data"]
        assert vd["setup_name"] == "London Sweep"
        assert vd["htf_bias"] == "BULLISH"
        assert vd["voice_storage_path"].startswith(f"{reg['user_id']}/{trade_id}/VOICE_")
        assert any("journal.updated" in ch or "journal.updated" in msg for ch, msg in fake_redis.published)

        vis_resp = await async_client.post(f"/api/v1/ai/vision-audit/{trade_id}", headers=headers)
        assert vis_resp.status_code == 200, vis_resp.text
        vis_d = vis_resp.json()["data"]
        assert vis_d["verdict"] == "ALIGNED"
        assert vis_d["alignment_score"] == 92
        assert vis_d["discipline_score"] is not None

        # Verify AiInteractionAndDebrief telemetry records persisted
        ai_rows = (
            await db_session.execute(
                select(AiInteractionAndDebrief).where(AiInteractionAndDebrief.user_id == UUID(reg["user_id"]))
            )
        ).scalars().all()
        assert {r.interaction_type for r in ai_rows} >= {"VOICE_JOURNAL", "VISION_AUDIT"}
        assert sum(r.tokens_used or 0 for r in ai_rows) == 515

        # Verify Trade detail exposes mentor_comments & ai_vision_audit & voice_transcript
        td = await async_client.get(f"/api/v1/trades/{trade_id}", headers=headers)
        assert td.status_code == 200
        t_json = td.json()["data"]
        assert t_json["journal_entry"]["voice_transcript"].startswith("ستاپ")
        assert t_json["journal_entry"]["ai_vision_audit"]["verdict"] == "ALIGNED"
        assert t_json["mentor_comments"] == []
    finally:
        await mock_http.aclose()


@pytest.mark.asyncio
async def test_flight_check_deterministic_red_guardrails(
    test_app,
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_storage: FakeStorageClient,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930002, phone_number="+989123300002", username_hint="flightcheck"
    )
    headers = await _login_bearer(async_client, reg)
    account_id = reg["account_id"]

    # Always-optimistic Gemini response should NEVER defeat deterministic RED guardrails!
    def green_handler(_request: httpx.Request) -> httpx.Response:
        return _gemini_json_response(
            {
                "verdict": "GREEN",
                "readiness_score": 95,
                "risk_check_ok": True,
                "news_check_ok": True,
                "playbook_check_ok": True,
                "warnings": [],
                "summary_fa": "شرایط مساعد است.",
                "summary_en": "Setup looks clean.",
            }
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(green_handler))
    test_app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
        http_client=mock_http, storage=fake_storage
    )
    try:
        # Configure strict risk limit (max 1.0%) & 10m news restriction
        put_rp = await async_client.put(
            f"/api/v1/risk/profiles/{account_id}",
            headers=headers,
            json={
                "daily_loss_limit_pct": 5.0,
                "max_total_dd_pct": 10.0,
                "max_risk_per_trade_pct": 1.0,
                "dd_calculation_basis": "higher_of_both",
                "news_restriction_mins": 10,
                "enforcement_mode": "HARD_LOCK",
                "cooldown_minutes_default": 30,
            },
        )
        assert put_rp.status_code == 200

        # 1) Normal compliant trade -> GREEN
        ok_fc = await async_client.post(
            "/api/v1/ai/flight-check",
            headers=headers,
            json={"symbol": "EURUSD", "direction": "BUY", "risk_pct": 0.5, "idea_text": "Breakout"},
        )
        assert ok_fc.status_code == 200
        assert ok_fc.json()["data"]["verdict"] == "GREEN"
        assert ok_fc.json()["data"]["playbook_check_ok"] is True
        assert ok_fc.json()["data"]["summary_fa"] == "شرایط مساعد است."

        # 2) Risk limit exceeded -> forced RED
        risk_fc = await async_client.post(
            "/api/v1/ai/flight-check",
            headers=headers,
            json={"symbol": "EURUSD", "direction": "BUY", "risk_pct": 2.5},
        )
        assert risk_fc.status_code == 200
        assert risk_fc.json()["data"]["verdict"] == "RED"
        assert risk_fc.json()["data"]["risk_check_ok"] is False
        assert "RISK_LIMIT_EXCEEDED" in risk_fc.json()["data"]["forced_guardrails"]

        # 3) HIGH news within 5 mins -> forced RED
        db_session.add(
            EconomicEvent(
                event_time=datetime.now(timezone.utc) + timedelta(minutes=5),
                currency="USD",
                impact="HIGH",
                title="US Non-Farm Payrolls",
            )
        )
        await db_session.commit()
        news_fc = await async_client.post(
            "/api/v1/ai/flight-check",
            headers=headers,
            json={"symbol": "EURUSD", "direction": "BUY", "risk_pct": 0.5},
        )
        assert news_fc.status_code == 200
        assert news_fc.json()["data"]["verdict"] == "RED"
        assert news_fc.json()["data"]["news_check_ok"] is False
        assert "HIGH_NEWS_BLACKOUT" in news_fc.json()["data"]["forced_guardrails"]

        # 4) Account Hard Lock active -> forced RED
        cd = await async_client.post(
            f"/api/v1/risk/accounts/{account_id}/cooldown",
            headers=headers,
            json={"duration_minutes": 30, "reason": "TILT_TEST"},
        )
        assert cd.status_code == 200
        lock_fc = await async_client.post(
            "/api/v1/ai/flight-check",
            headers=headers,
            json={"symbol": "GBPUSD", "direction": "SELL", "risk_pct": 0.5},
        )
        assert lock_fc.status_code == 200
        assert lock_fc.json()["data"]["verdict"] == "RED"
        assert "HARD_LOCK_ACTIVE" in lock_fc.json()["data"]["forced_guardrails"]
    finally:
        await mock_http.aclose()


@pytest.mark.asyncio
async def test_edge_chat_user_isolation_and_debrief_quest_creation(
    test_app,
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    fake_storage: FakeStorageClient,
    internal_secret: str,
):
    u1 = await register_sample_user(
        async_client, internal_secret, telegram_id=930003, phone_number="+989123300003", username_hint="edgechat1"
    )
    u2 = await register_sample_user(
        async_client, internal_secret, telegram_id=930004, phone_number="+989123300004", username_hint="edgechat2"
    )
    h1 = await _login_bearer(async_client, u1)
    ea1 = {"X-EA-Token": u1["ea_api_token"]}
    ea2 = {"X-EA-Token": u2["ea_api_token"]}

    now = datetime.now(timezone.utc)
    # User 1 has 1 trade on XAUUSD (+100); User 2 has 1 trade on XAUUSD (+99999)
    for idx, (ea_h, ticket, pnl) in enumerate([(ea1, 9401, 100.0), (ea2, 9402, 99999.0)]):
        await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_h,
            json={
                "broker_ticket": ticket,
                "symbol": "XAUUSD",
                "direction": "BUY",
                "open_time": (now - timedelta(hours=2)).isoformat(),
                "volume_lots": 0.1,
                "actual_entry_price": 2500.0,
                "initial_sl": 2490.0,
                "initial_tp": 2520.0,
                "risk_amount_usd": 50.0,
            },
        )
        await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_h,
            json={
                "broker_ticket": ticket,
                "close_time": (now - timedelta(hours=1)).isoformat(),
                "exit_price": 2520.0,
                "gross_pnl": pnl,
                "net_pnl": pnl,
            },
        )

    call_step = {"n": 0}

    def chat_and_debrief_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        text_dump = json.dumps(body)
        if "Generate an executive" in text_dump:
            return _gemini_json_response(
                {
                    "period_type": "WEEKLY",
                    "biggest_strength_fa": "پایبندی عالی به حد ضرر",
                    "biggest_strength_en": "Strong SL discipline",
                    "biggest_leak_title": "Early fear exits",
                    "biggest_leak_usd": 45.0,
                    "biggest_leak_r": 0.9,
                    "prescription_rules": ["Rule 1: No SL movement", "Rule 2: Respect session hours", "Rule 3: Extra ignored"],
                    "suggested_quest": {
                        "code": "IRON_HANDS_5",
                        "title_fa": "۵ معامله متوالی بدون تغییر SL/TP",
                        "title_en": "5 consecutive trades with zero SL/TP edits",
                        "criteria_type": "NO_SL_TP_MODIFY",
                        "target_count": 5,
                        "xp_reward": 150,
                    },
                }
            )

        # Chat tool-calling 2 rounds
        if call_step["n"] == 0:
            call_step["n"] = 1
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "get_filtered_performance",
                                            "args": {"symbol": "XAUUSD"},
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                    "usageMetadata": {"totalTokenCount": 90},
                },
            )
        # Verify functionResponse payload did NOT leak User 2's $99,999 PnL
        assert "99999" not in text_dump
        return _gemini_json_response(
            {
                "answer_markdown": "Your XAUUSD performance is +$100.00 across 1 trade.",
                "chart_spec": {
                    "type": "bar",
                    "title": "XAUUSD Net PnL",
                    "labels": ["XAUUSD"],
                    "values": [100],
                },
            },
            tokens=110,
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(chat_and_debrief_handler))
    test_app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
        http_client=mock_http, storage=fake_storage
    )
    try:
        chat_res = await async_client.post(
            "/api/v1/ai/chat",
            headers=h1,
            json={"question": "How am I doing on XAUUSD?"},
        )
        assert chat_res.status_code == 200, chat_res.text
        cd = chat_res.json()["data"]
        assert cd["tool_data_used"][0]["tool"] == "get_filtered_performance"
        assert cd["tool_data_used"][0]["result"]["net_pnl_usd"] == 100.0
        assert cd["chart_spec"]["values"] == [100]

        deb_res = await async_client.post(
            "/api/v1/ai/debrief",
            headers=h1,
            json={"period_days": 7},
        )
        assert deb_res.status_code == 200, deb_res.text
        dd = deb_res.json()["data"]
        assert len(dd["prescription_rules"]) == 2
        assert dd["created_quest_id"] is not None

        from uuid import UUID

        q_row = (
            await db_session.execute(
                select(GamificationQuestBadge).where(
                    GamificationQuestBadge.user_id == UUID(u1["user_id"]),
                    GamificationQuestBadge.code == "IRON_HANDS_5",
                )
            )
        ).scalar_one_or_none()
        assert q_row is not None
        assert q_row.status == "ACTIVE"
        assert q_row.progress_target == 5
    finally:
        await mock_http.aclose()


@pytest.mark.asyncio
async def test_cold_start_dna_reality_gap_and_suppression(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930005, phone_number="+989123300005", username_hint="dna_trader"
    )
    headers = await _login_bearer(async_client, reg)
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}

    quiz_resp = await async_client.post(
        "/api/v1/ai/dna/quiz",
        headers=headers,
        json={
            "trading_style": "DAY_TRADING",
            "declared_max_risk_pct": 1.0,
            "q1": 5,
            "q2": 5,
            "q3": 5,
            "q4": 5,
            "q5": 5,
            "q6": 5,
            "q7": 5,
            "q8": 5,
        },
    )
    assert quiz_resp.status_code == 200
    assert quiz_resp.json()["data"]["calibration_stage"] == 0

    now = datetime.now(timezone.utc)
    # Create 2 closed trades that violate declared 1.0% risk (3.5% risk) & widen SL
    for idx in range(2):
        op = await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_headers,
            json={
                "broker_ticket": 9500 + idx,
                "symbol": "EURUSD",
                "direction": "BUY",
                "open_time": (now - timedelta(hours=3 - idx)).isoformat(),
                "volume_lots": 0.5,
                "actual_entry_price": 1.0850,
                "initial_sl": 1.0820,
                "initial_tp": 1.0910,
                "risk_percent": 3.5,
            },
        )
        tid = op.json()["data"]["trade_id"]
        from uuid import UUID

        db_session.add(
            TradeIntervention(
                trade_id=UUID(tid),
                event_time=now - timedelta(hours=2 - idx),
                intervention_type="SL_WIDENED",
                old_sl=Decimal("1.0820"),
                new_sl=Decimal("1.0780"),
            )
        )
        await db_session.commit()
        await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_headers,
            json={
                "broker_ticket": 9500 + idx,
                "close_time": (now - timedelta(hours=1 - idx * 0.5)).isoformat(),
                "exit_price": 1.0790,
                "gross_pnl": -350.0,
                "net_pnl": -350.0,
            },
        )

    gap_resp = await async_client.post("/api/v1/ai/dna/reality-gap", headers=headers)
    assert gap_resp.status_code == 200, gap_resp.text
    gaps = gap_resp.json()["data"]["gaps"]
    metrics = {g["metric"] for g in gaps}
    assert "risk_per_trade" in metrics
    assert "stop_discipline" in metrics

    # Verify stage 3 suppression predicate
    stage2_dna = TraderDnaProfile(calibration_stage=2)
    stage3_dna = TraderDnaProfile(calibration_stage=3)
    assert should_suppress_repetitive_prompts(stage2_dna, discipline_score=95, tilt_score=10) is False
    assert should_suppress_repetitive_prompts(stage3_dna, discipline_score=90, tilt_score=20, has_bad_intervention=False) is True
    assert should_suppress_repetitive_prompts(stage3_dna, discipline_score=65, tilt_score=20, has_bad_intervention=False) is False
    assert should_suppress_repetitive_prompts(stage3_dna, discipline_score=90, tilt_score=60, has_bad_intervention=False) is False


@pytest.mark.asyncio
async def test_process_gamification_badges_and_zero_usd_leaderboard(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930006, phone_number="+989123300006", username_hint="gamify_pro"
    )
    headers = await _login_bearer(async_client, reg)
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    from uuid import UUID

    uid = UUID(reg["user_id"])

    pb_resp = await async_client.post(
        "/api/v1/playbooks",
        headers=headers,
        json={
            "name": "Core A+",
            "checklist_items": [{"id": "rule1", "label": "HTF Trend", "weight": 3}],
        },
    )
    setup_id = pb_resp.json()["data"]["id"]

    now = datetime.now(timezone.utc)
    # 3 consecutive disciplined LOSSES with initial_sl, completed A+ journal, constant lot -> awards IRON_NERVES!
    for i in range(3):
        t_open = now - timedelta(hours=10 - i * 3)
        t_close = t_open + timedelta(minutes=30)
        op = await async_client.post(
            "/api/v1/ea/events/trade-opened",
            headers=ea_headers,
            json={
                "broker_ticket": 9600 + i,
                "symbol": "EURUSD",
                "direction": "BUY",
                "open_time": t_open.isoformat(),
                "volume_lots": 0.1,
                "actual_entry_price": 1.0850,
                "initial_sl": 1.0830,
                "initial_tp": 1.0910,
                "risk_percent": 0.8,
            },
        )
        tid = op.json()["data"]["trade_id"]
        await async_client.patch(
            f"/api/v1/trades/{tid}/journal",
            headers=headers,
            json={
                "setup_id": setup_id,
                "checklist_snapshot": {"rule1": True},
                "htf_bias": "BULLISH",
                "notes_text": "Honored initial SL calmly",
                "completed_via": "WEB",
            },
        )
        cl = await async_client.post(
            "/api/v1/ea/events/trade-closed",
            headers=ea_headers,
            json={
                "broker_ticket": 9600 + i,
                "close_time": t_close.isoformat(),
                "exit_price": 1.0830,
                "gross_pnl": -80.0,
                "net_pnl": -80.0,
            },
        )
        assert cl.status_code == 202

    ov = await async_client.get("/api/v1/gamification/overview", headers=headers)
    assert ov.status_code == 200
    ov_data = ov.json()["data"]
    badge_codes = {b["code"] for b in ov_data["badges"]}
    assert "IRON_NERVES" in badge_codes
    assert ov_data["profile"]["current_discipline_streak"] >= 3
    xp_after_disciplined_losses = ov_data["profile"]["total_xp"]
    assert xp_after_disciplined_losses >= 150

    # Profitable trade (+$500) WITHOUT initial_sl -> penalized -25 XP & streak reset to 0!
    await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 9699,
            "symbol": "XAUUSD",
            "direction": "BUY",
            "open_time": (now - timedelta(minutes=20)).isoformat(),
            "volume_lots": 0.5,
            "actual_entry_price": 2500.0,
            "initial_sl": 0.0,
        },
    )
    await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 9699,
            "close_time": (now - timedelta(minutes=5)).isoformat(),
            "exit_price": 2510.0,
            "gross_pnl": 500.0,
            "net_pnl": 500.0,
        },
    )

    gp = (await db_session.execute(select(GamificationProfile).where(GamificationProfile.user_id == uid))).scalar_one()
    assert gp.current_discipline_streak == 0
    assert gp.total_xp == xp_after_disciplined_losses - 25

    lb_resp = await async_client.get("/api/v1/gamification/leaderboard", headers=headers)
    assert lb_resp.status_code == 200
    lb_text = lb_resp.text.lower()
    assert "balance" not in lb_text
    assert "net_pnl" not in lb_text
    assert "equity" not in lb_text


@pytest.mark.asyncio
async def test_prop_guard_90pct_dd_auto_lock_and_expiry_unlock(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930007, phone_number="+989123300007", username_hint="propguard"
    )
    headers = await _login_bearer(async_client, reg)
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}
    from uuid import UUID

    account_id = UUID(reg["account_id"])

    # Establish $10,000 initial balance
    hb0 = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={"balance": 10000.0, "equity": 10000.0},
    )
    assert hb0.status_code == 200

    # Configure HARD_LOCK enforcement with 5% daily loss limit -> 90% threshold = 4.5% DD ($450)
    await async_client.put(
        f"/api/v1/risk/profiles/{account_id}",
        headers=headers,
        json={
            "daily_loss_limit_pct": 5.0,
            "max_total_dd_pct": 10.0,
            "max_risk_per_trade_pct": 1.0,
            "dd_calculation_basis": "higher_of_both",
            "enforcement_mode": "HARD_LOCK",
            "cooldown_minutes_default": 30,
        },
    )

    # Simulate 4.6% equity drawdown -> heartbeat triggers auto HARD_LOCK_CLOSE_ALL!
    hb1 = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={"balance": 10000.0, "equity": 9540.0, "floating_pnl": -460.0},
    )
    assert hb1.status_code == 200
    hb1_data = hb1.json()["data"]
    assert hb1_data["is_hard_locked"] is True
    assert any(c["command_type"] == "HARD_LOCK_CLOSE_ALL" for c in hb1_data["commands"])

    # Backdate hard_lock_until into past and restore equity -> next heartbeat auto-unlocks with DISABLE_LOCK!
    acc = await db_session.get(TradingAccount, account_id)
    assert acc is not None
    acc.hard_lock_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    hb2 = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers=ea_headers,
        json={"balance": 10000.0, "equity": 10000.0, "floating_pnl": 0.0},
    )
    assert hb2.status_code == 200
    hb2_data = hb2.json()["data"]
    assert hb2_data["is_hard_locked"] is False
    assert any(c["command_type"] == "DISABLE_LOCK" for c in hb2_data["commands"])

    # Real-Time Tilt Detector: Loss followed < 5m later by 2x volume spike -> tilt_meter_score >= 60
    now = datetime.now(timezone.utc)
    await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 9701,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": (now - timedelta(minutes=20)).isoformat(),
            "volume_lots": 0.1,
            "actual_entry_price": 1.0850,
            "initial_sl": 1.0830,
        },
    )
    await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 9701,
            "close_time": (now - timedelta(minutes=10)).isoformat(),
            "exit_price": 1.0830,
            "gross_pnl": -50.0,
            "net_pnl": -50.0,
        },
    )
    await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 9702,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": (now - timedelta(minutes=8)).isoformat(),
            "volume_lots": 0.25,
            "actual_entry_price": 1.0840,
            "initial_sl": 1.0820,
        },
    )
    risk_st = await async_client.get(f"/api/v1/risk/accounts/{account_id}/status", headers=headers)
    assert risk_st.status_code == 200
    rs = risk_st.json()["data"]
    assert rs["tilt_meter_score"] >= 60
    sig_codes = {s["code"] for s in rs["tilt_signals"]}
    assert {"FAST_REENTRY_AFTER_LOSS", "VOLUME_SPIKE_MARTINGALE"} <= sig_codes
    assert all("severity" in s and "detail" in s for s in rs["tilt_signals"])

    # Manual /cooldown & /unlock queue HARD_LOCK_CLOSE_ALL & DISABLE_LOCK
    cd_resp = await async_client.post(
        f"/api/v1/risk/accounts/{account_id}/cooldown",
        headers=headers,
        json={"duration_minutes": 30, "reason": "MANUAL_TEST"},
    )
    assert cd_resp.status_code == 200
    assert cd_resp.json()["data"]["command_type"] == "HARD_LOCK_CLOSE_ALL"

    ul_resp = await async_client.post(
        f"/api/v1/risk/accounts/{account_id}/unlock",
        headers=headers,
    )
    assert ul_resp.status_code == 200
    assert ul_resp.json()["data"]["command_type"] == "DISABLE_LOCK"


@pytest.mark.asyncio
async def test_mentor_portal_redaction_comments_and_verified_cards(
    async_client: httpx.AsyncClient,
    fake_redis: FakeAsyncRedis,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930008, phone_number="+989123300008", username_hint="mentoruser"
    )
    headers = await _login_bearer(async_client, reg)
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}

    now = datetime.now(timezone.utc)
    op = await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 9801,
            "symbol": "GBPUSD",
            "direction": "SELL",
            "open_time": (now - timedelta(hours=1)).isoformat(),
            "volume_lots": 0.2,
            "actual_entry_price": 1.2700,
            "initial_sl": 1.2720,
            "initial_tp": 1.2640,
            "risk_amount_usd": 100.0,
        },
    )
    trade_id = op.json()["data"]["trade_id"]
    await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 9801,
            "close_time": now.isoformat(),
            "exit_price": 1.2640,
            "gross_pnl": 300.0,
            "net_pnl": 300.0,
        },
    )

    sh = await async_client.post(
        "/api/v1/mentor/shares",
        headers=headers,
        json={"scope": "FULL_JOURNAL", "hide_balance": True, "expires_days": 30},
    )
    assert sh.status_code == 201, sh.text
    share_token = sh.json()["data"]["share_token"]
    share_id = sh.json()["data"]["id"]

    # Unauthenticated mentor view MUST hide net_pnl / USD balances
    pub = await async_client.get(f"/api/v1/mentor/public/{share_token}")
    assert pub.status_code == 200, pub.text
    pub_raw = pub.text.lower()
    assert "net_pnl" not in pub_raw
    assert "current_balance" not in pub_raw
    assert pub.json()["data"]["trades"][0]["rr_realized"] == 3.0

    # Mentor posts feedback comment -> triggers notification & appears in trade detail
    cm = await async_client.post(
        f"/api/v1/mentor/public/{share_token}/comments",
        json={
            "mentor_name": "Master Mentor",
            "trade_id": trade_id,
            "comment_text": "Textbook 3R short execution.",
        },
    )
    assert cm.status_code == 201, cm.text
    assert any("mentor.commented" in msg for _, msg in fake_redis.published)

    td = await async_client.get(f"/api/v1/trades/{trade_id}", headers=headers)
    assert td.status_code == 200
    assert td.json()["data"]["mentor_comments"][0]["mentor_name"] == "Master Mentor"

    # Verified Performance Cards (SVG & Pillow PNG)
    svg_resp = await async_client.get("/api/v1/mentor/verified-card?format=svg", headers=headers)
    assert svg_resp.status_code == 200
    assert "<svg" in svg_resp.text
    assert "$" not in svg_resp.text

    png_resp = await async_client.get("/api/v1/mentor/verified-card?format=png", headers=headers)
    assert png_resp.status_code == 200
    assert png_resp.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Revoke link
    rev = await async_client.delete(f"/api/v1/mentor/shares/{share_id}", headers=headers)
    assert rev.status_code == 200
    gone = await async_client.get(f"/api/v1/mentor/public/{share_token}")
    assert gone.status_code == 404


@pytest.mark.asyncio
async def test_telegram_internal_stage3_handlers_fcm_and_rate_limiter(
    test_app,
    async_client: httpx.AsyncClient,
    fake_storage: FakeStorageClient,
    internal_secret: str,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.base import StorageKey
    from aiogram.fsm.storage.memory import MemoryStorage
    from bot.handlers.commands import (
        cmd_ask_edge,
        cmd_daily_checkin,
        cmd_hud,
        cmd_lock,
        cmd_unlock,
        cmd_verified_card,
        handle_chart_photo_flightcheck,
        handle_voice_journal,
    )
    from bot.handlers.journal_callbacks import handle_risk_cooldown_callback

    reg = await register_sample_user(
        async_client, internal_secret, telegram_id=930009, phone_number="+989123300009", username_hint="tgstage3"
    )
    sec_h = {"X-Internal-Secret": internal_secret}
    ea_headers = {"X-EA-Token": reg["ea_api_token"]}

    # Seed one trade so Telegram voice-journal & verified-card have context
    now = datetime.now(timezone.utc)
    await async_client.post(
        "/api/v1/ea/events/trade-opened",
        headers=ea_headers,
        json={
            "broker_ticket": 9901,
            "symbol": "EURUSD",
            "direction": "BUY",
            "open_time": (now - timedelta(minutes=30)).isoformat(),
            "volume_lots": 0.1,
            "actual_entry_price": 1.0850,
            "initial_sl": 1.0830,
            "initial_tp": 1.0910,
            "risk_amount_usd": 50.0,
        },
    )
    await async_client.post(
        "/api/v1/ea/events/trade-closed",
        headers=ea_headers,
        json={
            "broker_ticket": 9901,
            "close_time": (now - timedelta(minutes=10)).isoformat(),
            "exit_price": 1.0910,
            "gross_pnl": 150.0,
            "net_pnl": 150.0,
        },
    )

    # /checkin + /hud + /lock + /card internal bot endpoints
    ci = await async_client.post(
        "/api/v1/internal/telegram/checkin",
        headers=sec_h,
        json={"telegram_id": 930009, "sleep_score": 8, "stress_score": 2, "focus_score": 9, "notes": "Fresh"},
    )
    assert ci.status_code == 200, ci.text
    assert ci.json()["data"]["readiness_index"] >= 80

    lk = await async_client.post(
        "/api/v1/internal/telegram/lock",
        headers=sec_h,
        json={"telegram_id": 930009, "action": "LOCK", "duration_minutes": 45, "reason": "TG_LOCK"},
    )
    assert lk.status_code == 200
    assert len(lk.json()["data"]["accounts_updated"]) == 1

    hud = await async_client.get("/api/v1/internal/telegram/hud/930009", headers=sec_h)
    assert hud.status_code == 200
    assert hud.json()["data"]["is_hard_locked"] is True

    ulk = await async_client.post(
        "/api/v1/internal/telegram/lock",
        headers=sec_h,
        json={"telegram_id": 930009, "action": "UNLOCK"},
    )
    assert ulk.status_code == 200

    card_png = await async_client.get("/api/v1/internal/telegram/verified-card/930009?format=png", headers=sec_h)
    assert card_png.status_code == 200
    assert card_png.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Exercise actual Aiogram 3 Stage 3 handlers (checkin, hud, card, lock, unlock, ask, voice, photo, cooldown)
    def bot_gemini_handler(req: httpx.Request) -> httpx.Response:
        dump = req.content.decode("utf-8")
        if "Transcribe this trader" in dump:
            return _gemini_json_response(
                {
                    "transcript": "ستاپ تمیز یورو دلار با پایبندی به پلن",
                    "htf_bias": "BULLISH",
                    "confidence_pct": 90,
                    "error_category": "NONE",
                    "notes_text": "Clean voice entry",
                }
            )
        if "Pre-Trade 5s Flight Check" in dump:
            return _gemini_json_response(
                {
                    "verdict": "GREEN",
                    "readiness_score": 88,
                    "risk_check_ok": True,
                    "news_check_ok": True,
                    "playbook_check_ok": True,
                    "warnings": [],
                    "summary_fa": "چارت تایید شد.",
                    "summary_en": "Chart check passed.",
                }
            )
        return _gemini_json_response(
            {"answer_markdown": "Edge summary: +3.0R on EURUSD.", "chart_spec": None}
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(bot_gemini_handler))
    test_app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
        http_client=mock_http, storage=fake_storage
    )

    class SpyStage3BotApi:
        async def daily_checkin(self, telegram_id: int, sleep: int, stress: int, focus: int, notes: str | None = None):
            r = await async_client.post(
                "/api/v1/internal/telegram/checkin",
                headers=sec_h,
                json={"telegram_id": telegram_id, "sleep_score": sleep, "stress_score": stress, "focus_score": focus, "notes": notes},
            )
            return r.json()["data"]

        async def get_hud(self, telegram_id: int):
            r = await async_client.get(f"/api/v1/internal/telegram/hud/{telegram_id}", headers=sec_h)
            return r.json()["data"]

        async def get_verified_card_png(self, telegram_id: int):
            r = await async_client.get(f"/api/v1/internal/telegram/verified-card/{telegram_id}?format=png", headers=sec_h)
            return r.content

        async def control_lock(self, telegram_id: int, action: str = "LOCK", duration_minutes: int = 30, reason: str = "TG"):
            r = await async_client.post(
                "/api/v1/internal/telegram/lock",
                headers=sec_h,
                json={"telegram_id": telegram_id, "action": action, "duration_minutes": duration_minutes, "reason": reason},
            )
            return r.json()["data"]

        async def edge_chat(self, telegram_id: int, question: str):
            r = await async_client.post(
                "/api/v1/internal/telegram/edge-chat",
                headers=sec_h,
                json={"telegram_id": telegram_id, "question": question},
            )
            return r.json()["data"]

        async def voice_to_journal(self, telegram_id: int, audio_bytes: bytes, mime_type: str = "audio/ogg", trade_id: str | None = None):
            form = {"telegram_id": str(telegram_id)}
            if trade_id:
                form["trade_id"] = trade_id
            r = await async_client.post(
                "/api/v1/internal/telegram/voice-journal",
                headers=sec_h,
                data=form,
                files={"file": ("voice.ogg", audio_bytes, mime_type)},
            )
            return r.json()["data"]

        async def flight_check(self, telegram_id: int, symbol: str, direction: str, idea_text: str | None = None, image_bytes: bytes | None = None):
            form = {"telegram_id": str(telegram_id), "symbol": symbol, "direction": direction}
            if idea_text:
                form["idea_text"] = idea_text
            files = {"file": ("chart.png", image_bytes, "image/png")} if image_bytes else None
            r = await async_client.post(
                "/api/v1/internal/telegram/flight-check",
                headers=sec_h,
                data=form,
                files=files,
            )
            return r.json()["data"]

    try:
        spy_bot = SpyStage3BotApi()
        mem = MemoryStorage()
        fsm = FSMContext(storage=mem, key=StorageKey(bot_id=1, chat_id=930009, user_id=930009))

        def _msg(**kwargs):
            base = {
                "from_user": SimpleNamespace(id=930009, username="tgstage3"),
                "chat": SimpleNamespace(id=930009),
                "text": None,
                "caption": None,
                "voice": None,
                "photo": None,
                "reply_to_message": None,
                "bot": None,
                "answer": AsyncMock(),
                "answer_photo": AsyncMock(),
            }
            base.update(kwargs)
            return SimpleNamespace(**base)

        m_ci = _msg(text="/checkin 9 2 9 Ready")
        await cmd_daily_checkin(m_ci, state=fsm, api_client=spy_bot)
        assert "Readiness" in m_ci.answer.call_args.kwargs["text"]

        m_hud = _msg(text="/hud")
        await cmd_hud(m_hud, state=fsm, api_client=spy_bot)
        assert "Trader HUD" in m_hud.answer.call_args.kwargs["text"]

        m_card = _msg(text="/card")
        await cmd_verified_card(m_card, state=fsm, api_client=spy_bot)
        assert m_card.answer_photo.call_count == 1

        m_lk = _msg(text="/lock 45")
        await cmd_lock(m_lk, state=fsm, api_client=spy_bot)
        assert "45" in m_lk.answer.call_args.args[0]

        m_ulk = _msg(text="/unlock")
        await cmd_unlock(m_ulk, state=fsm, api_client=spy_bot)
        assert m_ulk.answer.call_count == 1

        m_ask = _msg(text="/ask How is EURUSD?")
        await cmd_ask_edge(m_ask, state=fsm, api_client=spy_bot)
        assert "+3.0R" in m_ask.answer.call_args.kwargs["text"]

        m_voice = _msg(voice=SimpleNamespace(file_id="v1", mime_type="audio/ogg", raw_bytes=b"OggSFake"))
        await handle_voice_journal(m_voice, state=fsm, api_client=spy_bot)
        assert "ویس ژورنال" in m_voice.answer.call_args.kwargs["text"]

        m_photo = _msg(
            caption="/flightcheck EURUSD BUY breakout",
            photo=[SimpleNamespace(file_id="p1", raw_bytes=b"\x89PNG\r\n\x1a\nFAKE")],
        )
        await handle_chart_photo_flightcheck(m_photo, state=fsm, api_client=spy_bot)
        assert "GREEN" in m_photo.answer.call_args.kwargs["text"]

        cb_msg = SimpleNamespace(html_text="Tilt alert", text="Tilt alert", edit_text=AsyncMock())
        cb = SimpleNamespace(
            data="cooldown:30",
            from_user=SimpleNamespace(id=930009),
            message=cb_msg,
            answer=AsyncMock(),
        )
        await handle_risk_cooldown_callback(cb, api_client=spy_bot)
        assert cb.answer.call_count == 1
        assert cb_msg.edit_text.call_count == 1
    finally:
        await mock_http.aclose()

    # FCM push HTTP transport adapter
    fcm_captured: list[dict[str, Any]] = []

    def fcm_handler(req: httpx.Request) -> httpx.Response:
        fcm_captured.append(json.loads(req.content.decode("utf-8")))
        return httpx.Response(200, json={"success": 1, "failure": 0})

    fcm_client = httpx.AsyncClient(transport=httpx.MockTransport(fcm_handler))
    try:
        fcm_res = await send_fcm_push(
            [{"token": "fcm_device_abc123", "platform": "android"}],
            title="EdgePulse Alert",
            body="Hard Lock active",
            data_payload={"event": "risk.hard_locked"},
            http_client=fcm_client,
        )
        assert fcm_res["sent"] == 1
        assert fcm_captured[0]["registration_ids"] == ["fcm_device_abc123"]
    finally:
        await fcm_client.aclose()

    # Sliding-window Redis Rate Limiter (20/min on /auth/login) -> 21st request returns 429 JSON envelope
    test_app.state.enforce_rate_limit_in_test = True
    try:
        for _ in range(20):
            r = await async_client.post(
                "/api/v1/auth/login",
                json={"identifier": reg["username"], "password": "wrong-password-123"},
            )
            assert r.status_code == 401
        blocked = await async_client.post(
            "/api/v1/auth/login",
            json={"identifier": reg["username"], "password": "wrong-password-123"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    finally:
        test_app.state.enforce_rate_limit_in_test = False
