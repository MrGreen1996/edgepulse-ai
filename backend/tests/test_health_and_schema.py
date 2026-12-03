from __future__ import annotations

import httpx
import pytest

from app.models import Base


EXPECTED_27_TABLES = {
    "users",
    "auth_tokens",
    "trading_accounts",
    "trades",
    "trade_journal_entries",
    "trade_interventions",
    "trade_media",
    "trade_candles",
    "post_exit_analyses",
    "pending_near_misses",
    "ghost_trades",
    "playbooks",
    "daily_readiness",
    "trader_dna_profiles",
    "risk_and_prop_profiles",
    "gamification_profiles",
    "gamification_quests_badges",
    "ai_interactions_and_debriefs",
    "economic_events",
    "ea_command_queue",
    "notification_preferences",
    "mentor_shares_and_comments",
    "subscription_plans",
    "user_subscriptions",
    "admin_broadcasts",
    "user_notifications",
    "admin_audit_logs",
}


def test_all_22_tables_registered_in_sqlalchemy_metadata():
    registered = set(Base.metadata.tables.keys())
    assert EXPECTED_27_TABLES.issubset(registered)
    assert len(registered) == 27


@pytest.mark.asyncio
async def test_health_endpoint_contract(async_client: httpx.AsyncClient):
    resp = await async_client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["error"] is None
    assert body["data"]["status"] == "healthy"
    assert body["data"]["database"] == "ok"
    assert body["data"]["redis"] == "ok"
    assert body["data"]["storage"] == "configured"
