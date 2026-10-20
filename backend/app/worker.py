"""Background worker: runs scheduled jobs once a minute (data alerts, scheduled reports).

    python -m app.worker

Several workers may run (e.g. after a scale-up): a Redis lock makes sure each minute's
jobs run once. Every job reads customer data through the permission engine, as the
person who created it.
"""

import asyncio
import contextlib
import signal
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import dispose_engine, get_sessionmaker, utcnow
from app.core.logging import configure_logging, get_logger
from app.core.redis import close_redis, get_redis
from app.data_alerts.service import run_due_alerts
from app.database_connections.engines import dispose_all_customer_engines
from app.scheduled_reports.service import run_due_reports

logger = get_logger(__name__)

LOCK_KEY = "aap:worker:tick"
TICK_SECONDS = 60
Job = Callable[[AsyncSession], Awaitable[int]]


async def _alerts(db: AsyncSession) -> int:
    return await run_due_alerts(db, utcnow())


async def _reports(db: AsyncSession) -> int:
    return await run_due_reports(db, utcnow())


JOBS: dict[str, Job] = {"data_alerts": _alerts, "scheduled_reports": _reports}


async def tick() -> dict[str, int]:
    """Run every job once, each in its own session; one failing job doesn't stop others."""
    results: dict[str, int] = {}
    for name, job in JOBS.items():
        try:
            async with get_sessionmaker()() as db:
                results[name] = await job(db)
        except Exception:
            logger.exception("worker_job_failed", job=name)
            results[name] = -1
    return results


async def run_forever(stop: asyncio.Event) -> None:
    redis = get_redis()
    logger.info("worker_started")
    while not stop.is_set():
        # Only one worker runs this minute's jobs.
        if await redis.set(LOCK_KEY, "1", nx=True, ex=TICK_SECONDS - 5):
            results = await tick()
            logger.info("worker_tick", **results)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=TICK_SECONDS)
    logger.info("worker_stopped")


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.environment != "development")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    try:
        await run_forever(stop)
    finally:
        await dispose_all_customer_engines()
        await dispose_engine()
        await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
