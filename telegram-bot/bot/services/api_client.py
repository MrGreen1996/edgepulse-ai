from __future__ import annotations

import asyncio
from typing import Any

import httpx

from bot.config import BotSettings, get_bot_settings


class BackendRetryTransport(httpx.AsyncHTTPTransport):
    """Bounded retries; never replay a non-idempotent request after uncertain delivery."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        safe_replay = request.method in {"GET", "HEAD", "PUT", "PATCH"}
        for attempt in range(3):
            try:
                response = await super().handle_async_request(request)
                if response.status_code not in {502, 503, 504} or not safe_replay or attempt == 2:
                    return response
                await response.aclose()
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt == 2:
                    raise
            except (httpx.ReadError, httpx.ReadTimeout, httpx.WriteError, httpx.WriteTimeout, httpx.RemoteProtocolError, httpx.PoolTimeout):
                if not safe_replay or attempt == 2:
                    raise
            await asyncio.sleep(0.2 * (2 ** attempt))
        raise RuntimeError("Backend retry budget exhausted")


def backend_http_client(timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=3.0, pool=3.0), transport=BackendRetryTransport(), trust_env=False)


class BackendApiClient:
    """Async HTTP client communicating with the FastAPI core."""

    def __init__(self, settings: BotSettings | None = None) -> None:
        self.settings = settings or get_bot_settings()

    def _headers(self, telegram_id: int | None = None, json_content: bool = True) -> dict[str, str]:
        headers = {
            "X-Internal-Secret": self.settings.internal_secret,
        }
        if json_content:
            headers["Content-Type"] = "application/json"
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
        async with backend_http_client(15.0) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Backend error {resp.status_code}"))
            return data["data"]

    async def get_user_status(self, telegram_id: int) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/user/{telegram_id}/status"
        async with backend_http_client(10.0) as client:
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
        async with backend_http_client(10.0) as client:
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
        async with backend_http_client(10.0) as client:
            resp = await client.post(url, json=body, headers=self._headers())
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Ghost trade error {resp.status_code}"))
            return data["data"]

    async def voice_to_journal(
        self,
        telegram_id: int,
        audio_bytes: bytes,
        mime_type: str = "audio/ogg",
        trade_id: str | None = None,
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/voice-journal"
        form_data = {"telegram_id": str(telegram_id)}
        if trade_id:
            form_data["trade_id"] = trade_id
        async with backend_http_client(25.0) as client:
            resp = await client.post(
                url,
                data=form_data,
                files={"file": ("voice.ogg", audio_bytes, mime_type)},
                headers=self._headers(json_content=False),
            )
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Voice journal error {resp.status_code}"))
            return data["data"]

    async def flight_check(
        self,
        telegram_id: int,
        symbol: str,
        direction: str,
        idea_text: str | None = None,
        image_bytes: bytes | None = None,
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/flight-check"
        form_data = {
            "telegram_id": str(telegram_id),
            "symbol": symbol,
            "direction": direction,
        }
        if idea_text:
            form_data["idea_text"] = idea_text
        files = {"file": ("chart.png", image_bytes, "image/png")} if image_bytes else None
        async with backend_http_client(25.0) as client:
            resp = await client.post(
                url,
                data=form_data,
                files=files,
                headers=self._headers(json_content=False),
            )
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Flight check error {resp.status_code}"))
            return data["data"]

    async def edge_chat(self, telegram_id: int, question: str) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/edge-chat"
        async with backend_http_client(30.0) as client:
            resp = await client.post(
                url,
                json={"telegram_id": telegram_id, "question": question},
                headers=self._headers(),
            )
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Edge chat error {resp.status_code}"))
            return data["data"]

    async def daily_checkin(
        self,
        telegram_id: int,
        sleep_score: int,
        stress_score: int,
        focus_score: int,
        notes: str | None = None,
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/checkin"
        async with backend_http_client(10.0) as client:
            resp = await client.post(
                url,
                json={
                    "telegram_id": telegram_id,
                    "sleep_score": sleep_score,
                    "stress_score": stress_score,
                    "focus_score": focus_score,
                    "notes": notes,
                },
                headers=self._headers(),
            )
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Check-in error {resp.status_code}"))
            return data["data"]

    async def get_hud(self, telegram_id: int) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/hud/{telegram_id}"
        async with backend_http_client(10.0) as client:
            resp = await client.get(url, headers=self._headers())
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"HUD error {resp.status_code}"))
            return data["data"]

    async def control_lock(
        self,
        telegram_id: int,
        action: str = "LOCK",
        duration_minutes: int = 30,
        reason: str = "TELEGRAM_COMMAND",
    ) -> dict[str, Any]:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/lock"
        async with backend_http_client(10.0) as client:
            resp = await client.post(
                url,
                json={
                    "telegram_id": telegram_id,
                    "action": action,
                    "duration_minutes": duration_minutes,
                    "reason": reason,
                },
                headers=self._headers(),
            )
            data = resp.json()
            if resp.status_code >= 400 or not data.get("success"):
                err = data.get("error") or {}
                raise RuntimeError(err.get("message", f"Lock control error {resp.status_code}"))
            return data["data"]

    async def get_verified_card_png(self, telegram_id: int) -> bytes:
        url = f"{self.settings.internal_api_base_url}/internal/telegram/verified-card/{telegram_id}?format=png"
        async with backend_http_client(15.0) as client:
            resp = await client.get(url, headers=self._headers(json_content=False))
            if resp.status_code >= 400:
                try:
                    err = resp.json().get("error") or {}
                    msg = err.get("message", f"Verified card error {resp.status_code}")
                except Exception:
                    msg = f"Verified card error {resp.status_code}"
                raise RuntimeError(msg)
            return resp.content
