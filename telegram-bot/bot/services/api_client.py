from __future__ import annotations

from typing import Any

import httpx

from bot.config import BotSettings, get_bot_settings


class BackendApiClient:
    """Async HTTP client communicating with the FastAPI core."""

    def __init__(self, settings: BotSettings | None = None) -> None:
        self.settings = settings or get_bot_settings()

    def _headers(self, telegram_id: int | None = None) -> dict[str, str]:
        headers = {
            "X-Internal-Secret": self.settings.internal_secret,
            "Content-Type": "application/json",
        }
        if telegram_id is not None:
            headers["X-Telegram-Id"] = str(telegram_id)
        return headers

    async def register_contact(
        self,
        telegram_id: int,
        contact_user_id: int,
        phone_number: str,
        full_name: str | None,
        telegram_username: str | None,
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/register-contact"
        payload = {
            "telegram_id": telegram_id,
            "contact_user_id": contact_user_id,
            "phone_number": phone_number,
            "full_name": full_name,
            "telegram_username": telegram_username,
            "locale": "fa",
        }
        async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Backend error {resp.status_code}"))
            return data["data"]

    async def get_user_status(self, telegram_id: int) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/user/{telegram_id}/status"
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            resp = await client.get(url, headers=self._headers())
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                return {"registered": False}
            return data["data"]

    async def patch_trade_journal(
        self,
        telegram_id: int,
        trade_id: str,
        patch_payload: dict[str, Any],
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/trades/{trade_id}/journal"
        body = {**patch_payload, "completed_via": "TELEGRAM"}
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            resp = await client.patch(
                url,
                json=body,
                headers=self._headers(telegram_id=telegram_id),
            )
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Journal update error {resp.status_code}"))
            return data["data"]

    async def create_ghost_trade(
        self,
        telegram_id: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/ghost-trades"
        body = {"telegram_id": telegram_id, **payload}
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            resp = await client.post(url, json=body, headers=self._headers())
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Ghost trade error {resp.status_code}"))
            return data["data"]
