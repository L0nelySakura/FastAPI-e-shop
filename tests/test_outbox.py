"""
Тесты transactional outbox: запись события в той же транзакции (enqueue_event)
и relay, который вычитывает неопубликованные строки и шлёт их в Kafka.
"""
import json
from unittest.mock import AsyncMock

from sqlalchemy import func, select

from app.events.outbox import enqueue_event
from app.models import OutboxMessage
from app.workers.outbox_relay import relay_batch


async def test_enqueue_adds_unpublished_envelope(worker_session_maker):
    async with worker_session_maker() as s:
        event_id = enqueue_event(s, "some.topic", {"x": 1})
        await s.flush()

        row = await s.scalar(
            select(OutboxMessage).where(OutboxMessage.event_id == event_id)
        )
        assert row is not None
        assert row.topic == "some.topic"
        assert row.published_at is None  # ещё не отправлено

        envelope = json.loads(row.body)
        assert envelope["event_id"] == event_id
        assert envelope["payload"] == {"x": 1}
        assert "occurred_at" in envelope


async def test_relay_publishes_and_marks_sent(worker_session_maker):
    async with worker_session_maker() as s:
        enqueue_event(s, "t.topic", {"a": 1})
        enqueue_event(s, "t.topic", {"a": 2})
        await s.commit()

    producer = AsyncMock()

    async with worker_session_maker() as s:
        sent = await relay_batch(s, producer)

    assert sent == 2
    assert producer.send_and_wait.await_count == 2
    # уходят именно (topic, bytes)
    topic, body = producer.send_and_wait.await_args_list[0].args
    assert topic == "t.topic"
    assert isinstance(body, bytes)

    # повторный проход — уже нечего слать, published_at проставлен
    async with worker_session_maker() as s:
        assert await relay_batch(s, producer) == 0
        remaining = await s.scalar(
            select(func.count())
            .select_from(OutboxMessage)
            .where(OutboxMessage.published_at.is_(None))
        )
        assert remaining == 0
