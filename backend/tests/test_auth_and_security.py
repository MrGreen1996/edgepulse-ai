from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password, hash_token, verify_password
from app.models.user import AuthToken, User
from tests.conftest import register_sample_user


def _build_telegram_init_data(bot_token: str, telegram_id: int, auth_date: int | None = None) -> str:
    ts = auth_date or int(datetime.now(timezone.utc).timestamp())
    user_json = json.dumps({"id": telegram_id, "first_name": "Ali", "username": "alitrader"})
    params = {
        "auth_date": str(ts),
        "query_id": "AAEAAAE",
        "user": user_json,
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    params["hash"] = sig
    return urlencode(params)


@pytest.mark.asyncio
async def test_argon2id_password_hashing():
    pw_hash = hash_password("EdgePulse!2026")
    assert pw_hash.startswith("$argon2id$")
    assert verify_password("EdgePulse!2026", pw_hash) is True
    assert verify_password("WrongPassword", pw_hash) is False


@pytest.mark.asyncio
async def test_login_and_refresh_token_rotation_and_reuse_detection(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    reg = await register_sample_user(async_client, internal_secret)

    # Login by username
    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["username"], "password": reg["temporary_password"]},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["success"] is True
    refresh_1 = body["data"]["refresh_token"]

    # Login by phone number
    phone_login = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["phone_number"], "password": reg["temporary_password"]},
    )
    assert phone_login.status_code == 200

    # Refresh token rotation succeeds once
    ref_resp = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_1},
    )
    assert ref_resp.status_code == 200
    refresh_2 = ref_resp.json()["data"]["refresh_token"]
    assert refresh_2 != refresh_1

    # Reusing already-rotated refresh_1 triggers reuse detection and revokes refresh_2
    reused_resp = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_1},
    )
    assert reused_resp.status_code == 401
    assert reused_resp.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    revoked_resp = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_2},
    )
    assert revoked_resp.status_code == 401


@pytest.mark.asyncio
async def test_magic_login_single_use_and_expiry(
    async_client: httpx.AsyncClient,
    db_session: AsyncSession,
    internal_secret: str,
):
    reg = await register_sample_user(async_client, internal_secret, telegram_id=777111222, phone_number="+989129998877")
    magic_token = reg["magic_login_url"].split("token=")[1]

    # Valid single-use magic login
    r1 = await async_client.post("/api/v1/auth/magic-login", json={"token": magic_token})
    assert r1.status_code == 200
    assert r1.json()["data"]["access_token"]

    # Second attempt rejected
    r2 = await async_client.post("/api/v1/auth/magic-login", json={"token": magic_token})
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "MAGIC_TOKEN_USED"

    # Expired magic link rejected
    settings = get_settings()
    user = (await db_session.execute(select(User).where(User.telegram_id == 777111222))).scalar_one()
    expired_raw = "expired_magic_token_value_123456"
    db_session.add(
        AuthToken(
            user_id=user.id,
            token_type="magic_login",
            token_hash=hash_token(expired_raw, settings.JWT_SECRET_KEY),
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
    )
    await db_session.commit()

    r3 = await async_client.post("/api/v1/auth/magic-login", json={"token": expired_raw})
    assert r3.status_code == 401
    assert r3.json()["error"]["code"] == "MAGIC_TOKEN_EXPIRED"


@pytest.mark.asyncio
async def test_telegram_miniapp_hmac_validation(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    tg_id = 888222333
    await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=tg_id,
        phone_number="+989123334455",
        username_hint="miniapp_trader",
    )
    bot_token = get_settings().TELEGRAM_BOT_TOKEN
    valid_init = _build_telegram_init_data(bot_token, tg_id)

    ok_resp = await async_client.post(
        "/api/v1/auth/telegram-miniapp",
        json={"init_data": valid_init},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["data"]["user"]["telegram_id"] == tg_id

    # Tampered signature rejected
    tampered = valid_init.replace(str(tg_id), "999999999")
    bad_resp = await async_client.post(
        "/api/v1/auth/telegram-miniapp",
        json={"init_data": tampered},
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error"]["code"] == "INVALID_TELEGRAM_INIT_DATA"


@pytest.mark.asyncio
async def test_ea_api_token_authentication(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=666333444,
        phone_number="+989125556677",
        username_hint="ea_auth_user",
    )
    ea_token = reg["ea_api_token"]
    assert ea_token.startswith("ep_live_")
    assert len(ea_token) == len("ep_live_") + 64

    ok = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers={"X-EA-Token": ea_token},
        json={"balance": 10000.0, "equity": 10025.0},
    )
    assert ok.status_code == 200

    bad = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers={"X-EA-Token": "ep_live_" + ("0" * 64)},
        json={"balance": 10000.0, "equity": 10025.0},
    )
    assert bad.status_code == 401


@pytest.mark.asyncio
async def test_accounts_token_rotation_notifications_and_change_password(
    async_client: httpx.AsyncClient,
    internal_secret: str,
):
    reg = await register_sample_user(
        async_client,
        internal_secret,
        telegram_id=666777888,
        phone_number="+989127778899",
        username_hint="acct_ops_user",
    )
    login = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["username"], "password": reg["temporary_password"]},
    )
    jwt_token = login.json()["data"]["access_token"]
    refresh_token = login.json()["data"]["refresh_token"]
    headers = {"Authorization": f"Bearer {jwt_token}"}

    # Rotate EA token and verify old token stops working while new token works
    accts = await async_client.get("/api/v1/accounts", headers=headers)
    assert accts.status_code == 200
    acct_id = accts.json()["data"][0]["id"]

    rot = await async_client.post(f"/api/v1/accounts/{acct_id}/rotate-token", headers=headers)
    assert rot.status_code == 200
    new_ea_token = rot.json()["data"]["ea_api_token"]
    assert new_ea_token != reg["ea_api_token"]

    old_hb = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers={"X-EA-Token": reg["ea_api_token"]},
        json={"balance": 1000, "equity": 1000},
    )
    assert old_hb.status_code == 401

    new_hb = await async_client.post(
        "/api/v1/ea/heartbeat",
        headers={"X-EA-Token": new_ea_token},
        json={"balance": 1000, "equity": 1000},
    )
    assert new_hb.status_code == 200

    # Notification preferences + FCM device registration
    pref_patch = await async_client.patch(
        "/api/v1/notifications/preferences",
        headers=headers,
        json={"scalper_throttle_enabled": True, "risk_alerts_channels": ["TELEGRAM", "FCM"]},
    )
    assert pref_patch.status_code == 200
    assert pref_patch.json()["data"]["risk_alerts_channels"] == ["TELEGRAM", "FCM"]

    fcm = await async_client.post(
        "/api/v1/notifications/devices",
        headers=headers,
        json={"device_token": "fcm_android_device_token_1234567890", "platform": "android"},
    )
    assert fcm.status_code == 200
    assert fcm.json()["data"]["registered_devices_count"] == 1

    # Change password revokes refresh token and allows login with new password
    cp = await async_client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": reg["temporary_password"], "new_password": "NewStrong!2026"},
    )
    assert cp.status_code == 200

    ref_after = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert ref_after.status_code == 401

    new_login = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": reg["username"], "password": "NewStrong!2026"},
    )
    assert new_login.status_code == 200
