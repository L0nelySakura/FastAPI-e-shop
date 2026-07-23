"""
Тесты бизнес-логики уведомлений (app.services.notification_service) для обеих
веток + маршрутизация диспетчера воркера по topic.
"""
from sqlalchemy import func, select

from app.events.topics import TOPIC_ORDER_CREATED, TOPIC_ORDER_PROCESSED
from app.models import ProcessedEvent
from app.services.notification_service import (
    CONSUMER_NAME,
    notify_order_created,
    notify_order_processed,
)
from app.workers.notification_worker import _dispatch


def _created_event(event_id: str) -> dict:
    return {
        "event_id": event_id,
        "occurred_at": "2026-07-23T00:00:00+00:00",
        "payload": {"order_id": 1, "user_id": 42, "items": []},
    }


def _processed_event(event_id: str, status: str) -> dict:
    return {
        "event_id": event_id,
        "occurred_at": "2026-07-23T00:00:00+00:00",
        "payload": {"order_id": 1, "user_id": 42, "status": status},
    }


async def _processed_count(maker, event_id: str) -> int:
    async with maker() as s:
        return await s.scalar(
            select(func.count())
            .select_from(ProcessedEvent)
            .where(
                ProcessedEvent.event_id == event_id,
                ProcessedEvent.consumer_name == CONSUMER_NAME,
            )
        )


async def test_order_created_marks_processed(worker_session_maker):
    async with worker_session_maker() as db:
        await notify_order_created(db, _created_event("note-created"))
    assert await _processed_count(worker_session_maker, "note-created") == 1


async def test_order_processed_confirmed_marks_processed(worker_session_maker):
    async with worker_session_maker() as db:
        await notify_order_processed(db, _processed_event("note-ok", "processed"))
    assert await _processed_count(worker_session_maker, "note-ok") == 1


async def test_order_processed_failed_marks_processed(worker_session_maker):
    async with worker_session_maker() as db:
        await notify_order_processed(db, _processed_event("note-fail", "failed"))
    assert await _processed_count(worker_session_maker, "note-fail") == 1


async def test_duplicate_delivery_is_idempotent(worker_session_maker):
    async with worker_session_maker() as db:
        await notify_order_processed(db, _processed_event("note-dup", "processed"))
    async with worker_session_maker() as db:
        # то же событие второй раз — не падает и не создаёт вторую отметку
        await notify_order_processed(db, _processed_event("note-dup", "processed"))
    assert await _processed_count(worker_session_maker, "note-dup") == 1


async def test_dispatch_routes_by_topic(worker_session_maker):
    # воркер-диспетчер сам открывает сессию (patched maker) и зовёт нужный сервис
    await _dispatch(TOPIC_ORDER_CREATED, _created_event("disp-created"))
    await _dispatch(TOPIC_ORDER_PROCESSED, _processed_event("disp-processed", "processed"))

    assert await _processed_count(worker_session_maker, "disp-created") == 1
    assert await _processed_count(worker_session_maker, "disp-processed") == 1
