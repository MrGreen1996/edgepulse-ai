from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.config import Settings, get_settings
from app.core.responses import AppError, api_success
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    normalize_e164_phone,
    validate_telegram_init_data,
    verify_password,
)
from app.models.user import AuthToken, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MagicLoginRequest,
    RefreshRequest,
    TelegramMiniAppAuthRequest,
    UserSummary,
)
from app.services.trade_ingest import ensure_utc

router = APIRouter(prefix="/auth", tags=["Auth"])


def _sync_admin_role_and_activity(user: User, settings: Settings) -> bool:
    changed = False
    user.last_active_at = datetime.now(timezone.utc)
    changed = True
    admin_tg_raw = str(settings.ADMIN_TELEGRAM_ID or "").strip()
    if admin_tg_raw and user.telegram_id is not None:
        try:
            if int(admin_tg_raw) == int(user.telegram_id) and user.role != "admin":
                user.role = "admin"
        except ValueError:
            pass
    return changed


def _user_summary(user: User) -> dict[str, Any]:
    return UserSummary(
        id=user.id,
        telegram_id=user.telegram_id,
        phone_number=user.phone_number,
        username=user.username,
        full_name=user.full_name,
        locale=user.locale,
        timezone=user.timezone,
        role=user.role,
        onboarding_completed=bool(user.onboarding_completed),
        tour_completed=bool(user.tour_completed),
        history_import_consent=str(user.history_import_consent or "PENDING"),
        created_at=user.created_at,
    ).model_dump(mode="json")


async def _issue_token_pair(
    db: AsyncSession,
    user: User,
    settings: Settings,
    device_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _sync_admin_role_and_activity(user, settings)
    access_token, access_exp = create_access_token(user.id, user.role, settings)
    raw_refresh = secrets.token_urlsafe(48)
    refresh_hash = hash_token(raw_refresh, settings.JWT_SECRET_KEY)
    refresh_exp = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    db.add(
        AuthToken(
            user_id=user.id,
            token_type="refresh",
            token_hash=refresh_hash,
            expires_at=refresh_exp,
            device_info=device_info,
        )
    )
    await db.commit()

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "Bearer",
        "expires_at": access_exp.isoformat(),
        "user": _user_summary(user),
    }


@router.post("/login")
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    identifier = body.identifier.strip()
    candidates = [identifier]
    try:
        candidates.append(normalize_e164_phone(identifier))
    except ValueError:
        pass

    stmt = select(User).where(
        or_(User.username == identifier, User.phone_number.in_(candidates))
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid username/phone or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_BLOCKED",
            message=user.blocked_reason or "Account is blocked by administrator",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    data = await _issue_token_pair(db, user, settings, body.device_info)
    return api_success(data=data)


@router.post("/refresh")
async def refresh_tokens(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    token_hash = hash_token(body.refresh_token.strip(), settings.JWT_SECRET_KEY)
    stmt = select(AuthToken).where(
        AuthToken.token_hash == token_hash,
        AuthToken.token_type == "refresh",
    )
    token_row = (await db.execute(stmt)).scalar_one_or_none()
    if token_row is None:
        raise AppError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token not found",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(timezone.utc)
    if token_row.used_at is not None:
        # Refresh token reuse detected -> revoke all active refresh tokens for this user
        await db.execute(
            update(AuthToken)
            .where(
                AuthToken.user_id == token_row.user_id,
                AuthToken.token_type == "refresh",
                AuthToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        await db.commit()
        raise AppError(
            code="REFRESH_TOKEN_REUSED",
            message="Refresh token has already been used; all sessions revoked",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if ensure_utc(token_row.expires_at) <= now:
        raise AppError(
            code="REFRESH_TOKEN_EXPIRED",
            message="Refresh token has expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = await db.get(User, token_row.user_id)
    if user is None:
        raise AppError(
            code="USER_INACTIVE",
            message="User account unavailable",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_BLOCKED",
            message=user.blocked_reason or "Account is blocked by administrator",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    token_row.used_at = now
    data = await _issue_token_pair(db, user, settings, token_row.device_info)
    return api_success(data=data)


@router.post("/logout")
async def logout(
    body: LogoutRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    now = datetime.now(timezone.utc)
    if body.refresh_token:
        token_hash = hash_token(body.refresh_token.strip(), settings.JWT_SECRET_KEY)
        await db.execute(
            update(AuthToken)
            .where(
                AuthToken.user_id == current_user.id,
                AuthToken.token_type == "refresh",
                AuthToken.token_hash == token_hash,
                AuthToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
    else:
        await db.execute(
            update(AuthToken)
            .where(
                AuthToken.user_id == current_user.id,
                AuthToken.token_type == "refresh",
                AuthToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
    await db.commit()
    return api_success(data={"logged_out": True})


@router.post("/change-password")
async def change_password(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(body.current_password, current_user.password_hash):
        raise AppError(
            code="INVALID_CURRENT_PASSWORD",
            message="Current password is incorrect",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    current_user.password_hash = hash_password(body.new_password)
    # Revoke active refresh tokens on password change
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == current_user.id,
            AuthToken.token_type == "refresh",
            AuthToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    await db.commit()
    return api_success(data={"password_updated": True})


@router.post("/magic-login")
async def magic_login(
    body: MagicLoginRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    token_hash = hash_token(body.token.strip(), settings.JWT_SECRET_KEY)
    stmt = select(AuthToken).where(
        AuthToken.token_hash == token_hash,
        AuthToken.token_type == "magic_login",
    )
    token_row = (await db.execute(stmt)).scalar_one_or_none()
    if token_row is None:
        raise AppError(
            code="INVALID_MAGIC_TOKEN",
            message="Magic login token is invalid",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(timezone.utc)
    if token_row.used_at is not None:
        raise AppError(
            code="MAGIC_TOKEN_USED",
            message="Magic login link has already been used",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if ensure_utc(token_row.expires_at) <= now:
        raise AppError(
            code="MAGIC_TOKEN_EXPIRED",
            message="Magic login link has expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = await db.get(User, token_row.user_id)
    if user is None:
        raise AppError(
            code="USER_INACTIVE",
            message="User account unavailable",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_BLOCKED",
            message=user.blocked_reason or "Account is blocked by administrator",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    token_row.used_at = now
    data = await _issue_token_pair(db, user, settings, body.device_info)
    return api_success(data=data)


@router.post("/telegram-miniapp")
async def telegram_miniapp_auth(
    body: TelegramMiniAppAuthRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        verified = validate_telegram_init_data(body.init_data, settings.TELEGRAM_BOT_TOKEN)
    except ValueError as exc:
        raise AppError(
            code="INVALID_TELEGRAM_INIT_DATA",
            message=str(exc),
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    tg_user_id = int(verified["user"]["id"])
    stmt = select(User).where(User.telegram_id == tg_user_id)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise AppError(
            code="TELEGRAM_USER_UNREGISTERED",
            message="Please register via /start and Share Contact in the Telegram bot first.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_BLOCKED",
            message=user.blocked_reason or "Account is blocked by administrator",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    data = await _issue_token_pair(
        db,
        user,
        settings,
        body.device_info or {"channel": "telegram_miniapp"},
    )
    return api_success(data=data)


@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _sync_admin_role_and_activity(current_user, settings)
    await db.commit()
    return api_success(data=_user_summary(current_user))


@router.post("/tour-completed")
async def mark_tour_completed(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.tour_completed = True
    current_user.last_active_at = datetime.now(timezone.utc)
    await db.commit()
    return api_success(data={"tour_completed": True, "user": _user_summary(current_user)})
