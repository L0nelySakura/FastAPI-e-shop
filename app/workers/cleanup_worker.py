import asyncio
import logging
from datetime import timedelta

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.session import async_session_maker
from app.services.maintenance import purge_processed_events, purge_published_outbox

setup_logging()
logger = logging.getLogger("cleanup_worker")

INTERVAL_SECONDS = 3600


async def run_cleanup_once() -> tuple[int, int]:
    async with async_session_maker() as db:
        processed = await purge_processed_events(
            db, timedelta(days=settings.processed_events_retention_days)
        )
    async with async_session_maker() as db:
        outbox = await purge_published_outbox(
            db, timedelta(days=settings.outbox_retention_days)
        )
    logger.info(
        "cleanup: removed %d processed_events, %d published outbox rows",
        processed,
        outbox,
    )
    return processed, outbox


async def main() -> None:
    logger.info("cleanup_worker started")
    while True:
        try:
            await run_cleanup_once()
        except Exception:
            logger.exception("cleanup run failed, will retry next interval")
        await asyncio.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
