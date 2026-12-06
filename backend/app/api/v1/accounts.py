from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_redis
from app.core.config import Settings, get_settings
from app.core.responses import AppError, api_success
from app.core.redis import RedisManager
from app.services.connection_status import is_ea_connected
from app.core.security import generate_ea_token, hash_ea_token
from app.models.ai_gamification import RiskAndPropProfile
from app.models.ea import EaCommandQueue
from app.models.trading import TradingAccount
from app.models.user import User
from app.services.subscription import check_account_limit
from app.schemas.accounts import (
    RotateTokenResponse,
    TradingAccountCreate,
    TradingAccountOut,
)

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def _serialize_account(acct: TradingAccount) -> dict:
    return TradingAccountOut(
        id=acct.id,
        broker_name=acct.broker_name,
        server_name=acct.server_name,
        account_number=acct.account_number,
        platform=acct.platform,
        currency=acct.currency,
        account_type=acct.account_type,
        ea_api_token_prefix=acct.ea_api_token_prefix,
        initial_balance=acct.initial_balance,
        current_balance=acct.current_balance,
        current_equity=acct.current_equity,
        last_heartbeat_at=acct.last_heartbeat_at,
        is_ea_connected=is_ea_connected(acct.last_heartbeat_at),
        is_hard_locked=acct.is_hard_locked,
        hard_lock_until=acct.hard_lock_until,
        hard_lock_reason=acct.hard_lock_reason,
        created_at=acct.created_at,
    ).model_dump(mode="json")


@router.get("")
async def list_accounts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(TradingAccount)
        .where(TradingAccount.user_id == current_user.id)
        .order_by(TradingAccount.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return api_success(data=[_serialize_account(r) for r in rows])


@router.post("")
async def create_account(
    body: TradingAccountCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await check_account_limit(db, current_user.id)
    raw_token, prefix = generate_ea_token()
    account = TradingAccount(
        user_id=current_user.id,
        broker_name=body.broker_name,
        server_name=body.server_name,
        account_number=body.account_number,
        platform=body.platform,
        currency=body.currency.upper(),
        account_type=body.account_type,
        ea_api_token_hash=hash_ea_token(raw_token, settings.EA_TOKEN_PEPPER),
        ea_api_token_prefix=prefix,
        initial_balance=body.initial_balance,
        current_balance=body.initial_balance,
        current_equity=body.initial_balance,
    )
    db.add(account)
    await db.flush()
    db.add(
        RiskAndPropProfile(
            account_id=account.id,
            daily_loss_limit_pct=Decimal("5.00"),
            max_total_dd_pct=Decimal("10.00"),
            max_risk_per_trade_pct=Decimal("1.00"),
        )
    )
    await db.commit()
    await db.refresh(account)

    data = _serialize_account(account)
    data["ea_api_token"] = raw_token
    return api_success(data=data, status_code=status.HTTP_201_CREATED)


@router.post("/{account_id}/rotate-token")
async def rotate_account_token(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    redis_mgr: RedisManager = Depends(get_redis),
):
    account = await db.get(TradingAccount, account_id)
    if account is None or account.user_id != current_user.id:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="Trading account not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    raw_token, prefix = generate_ea_token()
    account.ea_api_token_hash = hash_ea_token(raw_token, settings.EA_TOKEN_PEPPER)
    account.ea_api_token_prefix = prefix
    await db.commit()
    await redis_mgr.publish_user_event(str(current_user.id), "ea.token_rotated", {"account_id": str(account.id)})

    resp = RotateTokenResponse(
        account_id=account.id,
        ea_api_token=raw_token,
        ea_api_token_prefix=prefix,
    ).model_dump(mode="json")
    return api_success(data=resp)


@router.post("/{account_id}/trigger-history-sync", status_code=status.HTTP_202_ACCEPTED)
async def trigger_enriched_history_sync(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    account = await db.get(TradingAccount, account_id)
    if account is None or account.user_id != current_user.id:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="Trading account not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    existing_cmd = (
        await db.execute(
            select(EaCommandQueue)
            .where(
                EaCommandQueue.account_id == account.id,
                EaCommandQueue.command_type == "IMPORT_ENRICHED_HISTORY",
                EaCommandQueue.status == "PENDING",
            )
            .order_by(EaCommandQueue.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if existing_cmd is not None:
        cmd = existing_cmd
        already_queued = True
    else:
        cmd = EaCommandQueue(
            account_id=account.id,
            command_type="IMPORT_ENRICHED_HISTORY",
            payload={
                "source": "manual_trigger",
                "batch_size": 15,
                "lookback_days": 365,
                "requested_by": str(current_user.id),
            },
            status="PENDING",
        )
        db.add(cmd)
        already_queued = False

    if str(current_user.history_import_consent or "PENDING").upper() == "PENDING":
        current_user.history_import_consent = "ACCEPTED"
    current_user.last_active_at = now
    await db.commit()
    await db.refresh(cmd)

    await redis_mgr.publish_user_event(str(current_user.id), "ea.history_sync_queued", {"account_id": str(account.id), "command_id": str(cmd.id), "already_queued": already_queued})

    return api_success(
        data={
            "command_id": str(cmd.id),
            "account_id": str(account.id),
            "command_type": cmd.command_type,
            "status": cmd.status,
            "already_queued": already_queued,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )
