import asyncio
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.ai.provider import get_llm_provider
from app.core.database import get_engine
from app.core.redis import get_redis

router = APIRouter(prefix="/health", tags=["health"])


async def _check_database() -> bool:
    try:
        async with asyncio.timeout(3):
            async with get_engine().connect() as conn:
                await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _check_redis() -> bool:
    try:
        async with asyncio.timeout(2):
            return bool(await get_redis().ping())
    except Exception:
        return False


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready() -> JSONResponse:
    """Ready when AAP's own dependencies (metadata DB, Redis) respond.

    The AI provider is reported but does not gate readiness: the admin interface
    remains fully usable without natural-language features.
    """
    database, redis, ai = await asyncio.gather(
        _check_database(), _check_redis(), get_llm_provider().health()
    )
    checks: dict[str, Any] = {
        "database": "ok" if database else "unavailable",
        "redis": "ok" if redis else "unavailable",
        "ai": "ok" if ai else "unavailable",
    }
    healthy = database and redis
    status = "ok" if healthy and ai else ("degraded" if healthy else "unavailable")
    return JSONResponse(
        status_code=200 if healthy else 503, content={"status": status, "checks": checks}
    )
