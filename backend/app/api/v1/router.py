from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.accounts import router as accounts_router
from app.api.v1.admin import router as admin_router
from app.api.v1.ai import router as ai_router
from app.api.v1.auth import router as auth_router
from app.api.v1.calendar import router as calendar_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.ea import router as ea_router
from app.api.v1.gamification import router as gamification_router
from app.api.v1.ghost_trades import router as ghost_trades_router
from app.api.v1.health import router as health_router
from app.api.v1.internal import router as internal_router
from app.api.v1.mentor import router as mentor_router
from app.api.v1.mobile import router as mobile_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.playbooks import router as playbooks_router
from app.api.v1.quant import router as quant_router
from app.api.v1.risk import router as risk_router
from app.api.v1.trades import router as trades_router
from app.services.subscription import subscriptions_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(internal_router)
api_v1_router.include_router(accounts_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(ea_router)
api_v1_router.include_router(trades_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(calendar_router)
api_v1_router.include_router(playbooks_router)
api_v1_router.include_router(ghost_trades_router)
api_v1_router.include_router(quant_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(gamification_router)
api_v1_router.include_router(risk_router)
api_v1_router.include_router(mentor_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(subscriptions_router)
api_v1_router.include_router(mobile_router)