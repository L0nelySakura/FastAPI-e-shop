"""
Второй независимый подписчик на ТОТ ЖЕ топик "order.created" — наглядная
демонстрация fan-out через Kafka: у этого воркера свой group_id
("notification-service"), отличный от warehouse_worker'а, поэтому оба
воркера получают полную копию каждого события независимо друг от друга.

Запуск: python -m app.workers.notification_worker
"""
import asyncio
import json
import logging

from app.core.logging import setup_logging
from app.db.session import async_session_maker
from app.events.consumer import create_consumer, try_mark_processed
from app.events.topics import TOPIC_ORDER_CREATED

setup_logging()
logger = logging.getLogger("notification_worker")

CONSUMER_NAME = "notification-service"


async def handle_order_created(event: dict) -> None:
    event_id = event["event_id"]
    payload = event["payload"]

    async with async_session_maker() as db:
        is_new = await try_mark_processed(db, event_id, CONSUMER_NAME)
        if not is_new:
            logger.info("Event %s already processed by %s, skipping", event_id, CONSUMER_NAME)
            return

        # Тут был бы реальный вызов email/push-провайдера. В демо — просто лог,
        # но идемпотентность уже гарантирована на уровне БД выше, так что
        # даже реальная отправка письма не задублируется при повторной
        # доставке события.
        logger.info(
            "Sending order confirmation to user %s about order %s",
            payload["user_id"],
            payload["order_id"],
        )


async def main() -> None:
    consumer = create_consumer(TOPIC_ORDER_CREATED, group_id=CONSUMER_NAME)
    await consumer.start()
    logger.info("notification_worker started, listening to %s", TOPIC_ORDER_CREATED)
    try:
        async for message in consumer:
            event = json.loads(message.value.decode("utf-8"))
            await handle_order_created(event)
    finally:
        await consumer.stop()


if __name__ == "__main__":
    asyncio.run(main())
