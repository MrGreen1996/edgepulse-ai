from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.config import Settings, get_settings
from app.core.responses import AppError, api_success
from app.core.security import generate_ea_token, hash_ea_token
from app.models.ai_gamification import RiskAndPropProfile
from app.models.trading import TradingAccount
from app.models.user import User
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

    resp = RotateTokenResponse(
        account_id=account.id,
        ea_api_token=raw_token,
        ea_api_token_prefix=prefix,
    ).model_dump(mode="json")
    return api_success(data=resp)
