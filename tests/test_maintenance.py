"""
Тесты retention-чистки: удаляем старьё, свежее и неопубликованное — не трогаем.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.models import OutboxMessage, ProcessedEvent
from app.services.maintenance import purge_processed_events, purge_published_outbox


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def test_purge_old_processed_events_keeps_recent(worker_session_maker):
    old = _utcnow_naive() - timedelta(days=30)
    async with worker_session_maker() as s:
        s.add(ProcessedEvent(event_id="old", consumer_name="c", processed_at=old))
        s.add(ProcessedEvent(event_id="fresh", consumer_name="c"))  # processed_at = now()
        await s.commit()

    async with worker_session_maker() as s:
        removed = await purge_processed_events(s, timedelta(days=7))

    assert removed == 1
    async with worker_session_maker() as s:
        remaining = (
            await s.execute(select(ProcessedEvent.event_id))
        ).scalars().all()
    assert remaining == ["fresh"]


async def test_purge_published_outbox_keeps_unpublished_and_recent(worker_session_maker):
    old = _utcnow_naive() - timedelta(days=5)
    async with worker_session_maker() as s:
        s.add(OutboxMessage(event_id="pub-old", topic="t", body="{}", published_at=old))
        s.add(
            OutboxMessage(
                event_id="pub-new", topic="t", body="{}", published_at=_utcnow_naive()
            )
        )
        s.add(OutboxMessage(event_id="unpub", topic="t", body="{}"))  # published_at IS NULL
        await s.commit()

    async with worker_session_maker() as s:
        removed = await purge_published_outbox(s, timedelta(days=1))

    assert removed == 1  # только pub-old
    async with worker_session_maker() as s:
        remaining = set(
            (await s.execute(select(OutboxMessage.event_id))).scalars().all()
        )
    assert remaining == {"pub-new", "unpub"}
