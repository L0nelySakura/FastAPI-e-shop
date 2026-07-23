"""
Тесты бизнес-логики склада (app.services.warehouse_service): резерв остатков,
статусы, идемпотентность и запись результата в outbox. Сервис принимает
сессию напрямую — воркер здесь не участвует.
"""
import json
from uuid import uuid4

from sqlalchemy import func, select

from app.events.topics import TOPIC_ORDER_PROCESSED
from app.models import (
    Item,
    Order,
    OrderItem,
    OrderStatus,
    OutboxMessage,
    ProcessedEvent,
    User,
)
from app.services.warehouse_service import CONSUMER_NAME, process_order_created


async def _seed_order(maker, *, stock: int, quantity: int):
    """Создаёт пользователя, товар и заказ PENDING. Возвращает (user_id, item_id, order_id)."""
    async with maker() as s:
        user = User(email=f"buyer-{uuid4()}@test.com", name="Buyer")
        item = Item(name="Widget", price=5, stock=stock)
        s.add_all([user, item])
        await s.flush()

        order = Order(user_id=user.id, total=5 * quantity)
        order.items.append(
            OrderItem(item_id=item.id, quantity=quantity, price_at_purchase=5)
        )
        s.add(order)
        await s.commit()
        return user.id, item.id, order.id


def _event(event_id: str, order_id: int, item_id: int, quantity: int) -> dict:
    return {
        "event_id": event_id,
        "occurred_at": "2026-07-23T00:00:00+00:00",
        "payload": {
            "order_id": order_id,
            "user_id": 1,
            "items": [{"item_id": item_id, "quantity": quantity}],
        },
    }


async def _run(maker, event: dict) -> None:
    async with maker() as db:
        await process_order_created(db, event)


async def _processed_outbox(maker, order_id: int):
    async with maker() as s:
        rows = (
            await s.execute(
                select(OutboxMessage).where(OutboxMessage.topic == TOPIC_ORDER_PROCESSED)
            )
        ).scalars().all()
    for row in rows:
        payload = json.loads(row.body)["payload"]
        if payload["order_id"] == order_id:
            return payload
    return None


async def test_enough_stock_processes_order_and_decrements(worker_session_maker):
    user_id, item_id, order_id = await _seed_order(worker_session_maker, stock=10, quantity=3)

    await _run(worker_session_maker, _event("evt-ok", order_id, item_id, 3))

    async with worker_session_maker() as s:
        order = await s.get(Order, order_id)
        item = await s.get(Item, item_id)
        assert order.status == OrderStatus.PROCESSED
        assert item.stock == 7  # 10 - 3

    payload = await _processed_outbox(worker_session_maker, order_id)
    assert payload == {"order_id": order_id, "user_id": user_id, "status": "processed"}


async def test_insufficient_stock_marks_failed_and_keeps_stock(worker_session_maker):
    user_id, item_id, order_id = await _seed_order(worker_session_maker, stock=2, quantity=5)

    await _run(worker_session_maker, _event("evt-short", order_id, item_id, 5))

    async with worker_session_maker() as s:
        order = await s.get(Order, order_id)
        item = await s.get(Item, item_id)
        assert order.status == OrderStatus.FAILED
        assert item.stock == 2

    payload = await _processed_outbox(worker_session_maker, order_id)
    assert payload == {"order_id": order_id, "user_id": user_id, "status": "failed"}


async def test_duplicate_event_does_not_decrement_twice(worker_session_maker):
    _, item_id, order_id = await _seed_order(worker_session_maker, stock=10, quantity=3)

    async with worker_session_maker() as s:
        s.add(ProcessedEvent(event_id="evt-dup", consumer_name=CONSUMER_NAME))
        await s.commit()

    await _run(worker_session_maker, _event("evt-dup", order_id, item_id, 3))

    async with worker_session_maker() as s:
        order = await s.get(Order, order_id)
        item = await s.get(Item, item_id)
        assert item.stock == 10  # НЕ списано повторно
        assert order.status == OrderStatus.PENDING
        count = await s.scalar(
            select(func.count())
            .select_from(OutboxMessage)
            .where(OutboxMessage.topic == TOPIC_ORDER_PROCESSED)
        )
        assert count == 0


async def test_missing_order_is_skipped_without_outbox(worker_session_maker):
    _, item_id, _ = await _seed_order(worker_session_maker, stock=10, quantity=3)

    await _run(worker_session_maker, _event("evt-noorder", 999999, item_id, 3))

    async with worker_session_maker() as s:
        item = await s.get(Item, item_id)
        assert item.stock == 10
        count = await s.scalar(
            select(func.count())
            .select_from(OutboxMessage)
            .where(OutboxMessage.topic == TOPIC_ORDER_PROCESSED)
        )
        assert count == 0
