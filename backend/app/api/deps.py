from __future__ import annotations

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.redis import RedisManager, redis_manager
from app.core.responses import AppError
from app.core.security import (
    decode_access_token,
    hash_ea_token,
    verify_internal_bot_secret,
)
from app.models.trading import TradingAccount
from app.models.user import User


def get_redis() -> RedisManager:
    return redis_manager


def _raise_if_blocked(user: User) -> None:
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_BLOCKED",
            message=user.blocked_reason or "User account is blocked by an administrator",
            status_code=status.HTTP_403_FORBIDDEN,
        )


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError(
            code="UNAUTHORIZED",
            message="Missing or invalid Bearer token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token, settings)
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Access token is invalid or expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise AppError(
            code="USER_INACTIVE",
            message="User account does not exist",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    _raise_if_blocked(user)
    return user


async def require_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != "admin":
        raise AppError(
            code="ADMIN_REQUIRED",
            message="Administrator privileges required",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return current_user


async def get_current_ea_account(
    x_ea_token: Annotated[str | None, Header(alias="X-EA-Token")] = None,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TradingAccount:
    if not x_ea_token:
        raise AppError(
            code="MISSING_EA_TOKEN",
            message="X-EA-Token header is required",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    token_hash = hash_ea_token(x_ea_token.strip(), settings.EA_TOKEN_PEPPER)
    stmt = (
        select(TradingAccount, User)
        .join(User, TradingAccount.user_id == User.id)
        .where(TradingAccount.ea_api_token_hash == token_hash)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise AppError(
            code="INVALID_EA_TOKEN",
            message="EA API token is invalid",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    account, owner = row
    _raise_if_blocked(owner)
    return account


async def verify_bot_internal_access(
    x_internal_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
    settings: Settings = Depends(get_settings),
) -> None:
    if not verify_internal_bot_secret(x_internal_secret, settings):
        raise AppError(
            code="FORBIDDEN_INTERNAL",
            message="Invalid internal service signature",
            status_code=status.HTTP_403_FORBIDDEN,
        )


async def get_journal_actor(
    authorization: Annotated[str | None, Header()] = None,
    x_internal_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
    x_telegram_id: Annotated[int | None, Header(alias="X-Telegram-Id")] = None,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Allow either Bearer JWT user or authenticated internal Telegram Bot actor."""
    if authorization and authorization.lower().startswith("bearer "):
        return await get_current_user(authorization=authorization, db=db, settings=settings)

    if x_internal_secret and x_telegram_id is not None:
        if not verify_internal_bot_secret(x_internal_secret, settings):
            raise AppError(
                code="FORBIDDEN_INTERNAL",
                message="Invalid internal service signature",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        stmt = select(User).where(User.telegram_id == x_telegram_id)
        user = (await db.execute(stmt)).scalar_one_or_none()
        if user is None:
            raise AppError(
                code="USER_NOT_FOUND",
                message="Telegram user is not registered",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        _raise_if_blocked(user)
        return user

    raise AppError(
        code="UNAUTHORIZED",
        message="Authentication credentials required",
        status_code=status.HTTP_401_UNAUTHORIZED,
    )
