from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_redis
from app.core.config import Settings, get_settings
from app.core.redis import RedisManager
from app.core.responses import api_success
from app.services.storage import storage_client

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
    settings: Settings = Depends(get_settings),
):
    db_status = "error"
    try:
        val = (await db.execute(text("SELECT 1"))).scalar()
        if val == 1:
            db_status = "ok"
    except Exception:
        db_status = "error"

    redis_ok = await redis_mgr.ping()
    redis_status = "ok" if redis_ok else "error"
    storage_status = "configured" if storage_client.is_configured else "unconfigured"

    overall_ok = db_status == "ok" and redis_status == "ok"
    payload = {
        "status": "healthy" if overall_ok else "degraded",
        "service": "edgepulse-api",
        "version": "1.0.0",
        "environment": settings.APP_ENV,
        "database": db_status,
        "redis": redis_status,
        "storage": storage_status,
        "bucket": settings.SUPABASE_STORAGE_BUCKET,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return api_success(
        data=payload,
        status_code=status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )
