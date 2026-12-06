from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.db import AsyncSessionLocal
from app.core.redis import redis_manager
from app.core.security import decode_access_token
from app.models.user import User

logger = logging.getLogger(__name__)
ws_router = APIRouter(tags=["WebSocket"])
KEEPALIVE_SECONDS = 25


@ws_router.websocket("/ws/v1/stream")
async def websocket_stream(
    websocket: WebSocket,
    token: str = Query(...),
):
    # A completed handshake lets browsers observe 4001 and refresh expired JWTs.
    await websocket.accept()
    settings = get_settings()
    try:
        payload = decode_access_token(token, settings)
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        await websocket.close(code=4001, reason="Invalid or expired token")
        return

    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
        if user is None or not user.is_active:
            await websocket.close(code=4003, reason="User inactive or missing")
            return

    channel = f"user:{user_id}:events"
    pubsub = redis_manager.client.pubsub()
    send_lock = asyncio.Lock()

    async def send_frame(event_type: str, data: dict) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        async with send_lock:
            await websocket.send_json({"type": event_type, "payload": data, "timestamp": timestamp, "ts": timestamp})

    try:
        await pubsub.subscribe(channel)
    except (RedisError, ConnectionError, OSError) as exc:
        logger.warning("WebSocket Redis subscribe error for %s: %s", user_id, exc)
        try:
            await pubsub.aclose()
        except Exception:
            pass
        await websocket.close(code=1012, reason="Event stream temporarily unavailable")
        return

    # Announce readiness only after subscription; callers can now mutate safely.
    await send_frame("connected", {"user_id": str(user_id)})

    async def reader_loop() -> None:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                msg = {"type": raw}
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await send_frame("pong", {})

    async def keepalive_loop() -> None:
        while True:
            await asyncio.sleep(KEEPALIVE_SECONDS)
            await send_frame("ping", {})
            if payload.get("exp", 0) <= datetime.now(timezone.utc).timestamp():
                await websocket.close(code=4001, reason="Access token expired")
                return

    async def pubsub_loop() -> None:
        try:
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message.get("data"):
                    data = message["data"]
                    try:
                        frame = json.loads(data)
                        if not isinstance(frame, dict) or not isinstance(frame.get("type"), str) or not isinstance(frame.get("payload"), dict):
                            continue
                        timestamp = frame.get("timestamp") or frame.get("ts") or datetime.now(timezone.utc).isoformat()
                        frame["timestamp"] = timestamp
                        async with send_lock:
                            await websocket.send_json(frame)
                    except (ValueError, TypeError, UnicodeError):
                        logger.warning("Skipped malformed user event for %s", user_id)
                else:
                    await asyncio.sleep(0.05)
        except (RedisError, ConnectionError, OSError) as exc:
            logger.warning("WebSocket Redis Pub/Sub disconnected for %s: %s", user_id, exc)
            try:
                await websocket.close(code=1012, reason="Stream reconnecting")
            except Exception:
                pass

    reader_task = asyncio.create_task(reader_loop())
    pubsub_task = asyncio.create_task(pubsub_loop())
    keepalive_task = asyncio.create_task(keepalive_loop())
    tasks = (reader_task, pubsub_task, keepalive_task)
    try:
        done, pending = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, WebSocketDisconnect):
                logger.debug("WebSocket stream loop ended: %s", exc)
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
        except Exception:
            pass
