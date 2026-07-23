from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxMessage, ProcessedEvent


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def purge_processed_events(db: AsyncSession, older_than: timedelta) -> int:
    cutoff = _utcnow_naive() - older_than
    result = await db.execute(
        delete(ProcessedEvent).where(ProcessedEvent.processed_at < cutoff)
    )
    await db.commit()
    return result.rowcount


async def purge_published_outbox(db: AsyncSession, older_than: timedelta) -> int:
    cutoff = _utcnow_naive() - older_than
    result = await db.execute(
        delete(OutboxMessage).where(
            OutboxMessage.published_at.is_not(None),
            OutboxMessage.published_at < cutoff,
        )
    )
    await db.commit()
    return result.rowcount
