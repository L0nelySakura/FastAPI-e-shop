"""
Unit-тест контракта EventBus.publish (без Kafka и без БД).

Форма конверта — это контракт между producer'ом (API) и consumer'ами
(воркерами): они читают event["event_id"] и event["payload"]. Если конверт
поедет, воркеры сломаются в проде, а остальные тесты этого не заметят, т.к.
шину они мокают. Здесь фиксируем сам формат.
"""
import json
from datetime import datetime
from unittest.mock import AsyncMock
from uuid import UUID

from app.events.producer import EventBus


async def test_publish_wraps_payload_and_returns_event_id():
    producer = AsyncMock()
    bus = EventBus(producer)

    payload = {"order_id": 7, "items": [{"item_id": 1, "quantity": 2}]}
    event_id = await bus.publish("order.created", payload)

    producer.send_and_wait.assert_awaited_once()
    topic, raw = producer.send_and_wait.await_args.args

    assert topic == "order.created"
    assert isinstance(raw, bytes)  # в Kafka уходят именно байты

    envelope = json.loads(raw.decode("utf-8"))
    assert envelope["event_id"] == event_id
    assert envelope["payload"] == payload
    # event_id — валидный UUID
    assert UUID(event_id)
    # occurred_at — валидный ISO-таймстамп
    assert datetime.fromisoformat(envelope["occurred_at"])


async def test_publish_generates_unique_event_ids():
    producer = AsyncMock()
    bus = EventBus(producer)

    first = await bus.publish("order.created", {})
    second = await bus.publish("order.created", {})

    assert first != second
