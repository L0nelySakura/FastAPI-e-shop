"""
Тесты обработки сообщения с ретраями и DLQ (без Kafka и БД).

Паттерн: несколько попыток на временные сбои, а при их исчерпании —
сообщение уходит в dead-letter топик, чтобы не застопорить партицию.
"""
import json
from unittest.mock import AsyncMock

from app.events.consumer import handle_with_retry

VALUE = json.dumps({"event_id": "e1", "payload": {}}).encode("utf-8")


async def test_success_on_first_try_no_dlq():
    handler = AsyncMock()
    dlq = AsyncMock()

    await handle_with_retry(
        "topic", VALUE, handler, dlq_producer=dlq, dlq_topic="topic.dlq",
        max_retries=3, backoff_base=0,
    )

    handler.assert_awaited_once()
    dlq.send_and_wait.assert_not_awaited()


async def test_transient_failure_then_success_no_dlq():
    calls = {"n": 0}

    async def flaky(topic, event):
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("temporary")

    dlq = AsyncMock()
    await handle_with_retry(
        "topic", VALUE, flaky, dlq_producer=dlq, dlq_topic="topic.dlq",
        max_retries=3, backoff_base=0,
    )

    assert calls["n"] == 2  # упал один раз, со второй попытки успех
    dlq.send_and_wait.assert_not_awaited()


async def test_poison_message_goes_to_dlq_after_retries():
    async def always_fail(topic, event):
        raise ValueError("poison")

    dlq = AsyncMock()
    await handle_with_retry(
        "topic", VALUE, always_fail, dlq_producer=dlq, dlq_topic="topic.dlq",
        max_retries=3, backoff_base=0,
    )

    # исчерпали 3 попытки → одно сообщение в DLQ с исходным value
    dlq.send_and_wait.assert_awaited_once_with("topic.dlq", VALUE)
