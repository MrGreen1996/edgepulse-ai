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


@ws_router.websocket("/ws/v1/stream")
async def websocket_stream(
    websocket: WebSocket,
    token: str = Query(...),
):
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

    await websocket.accept()
    await websocket.send_json(
        {
            "type": "connected",
            "user_id": str(user_id),
            "ts": datetime.now(timezone.utc).isoformat(),
        }
    )

    channel = f"user:{user_id}:events"
    pubsub = redis_manager.client.pubsub()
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

    async def reader_loop() -> None:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                msg = {"type": raw}
            if msg.get("type") == "ping":
                await websocket.send_json(
                    {
                        "type": "pong",
                        "ts": datetime.now(timezone.utc).isoformat(),
                    }
                )

    async def pubsub_loop() -> None:
        try:
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message.get("data"):
                    data = message["data"]
                    if isinstance(data, bytes):
                        data = data.decode("utf-8")
                    await websocket.send_text(str(data))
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
    try:
        done, pending = await asyncio.wait(
            [reader_task, pubsub_task],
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
        for task in (reader_task, pubsub_task):
            if not task.done():
                task.cancel()
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
        except Exception:
            pass
