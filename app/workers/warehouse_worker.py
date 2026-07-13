"""
Отдельный процесс-подписчик (отдельный entrypoint внутри пакета app, но
запускается как самостоятельный процесс/контейнер, не вместе с веб-сервером)
— это и есть хореография из EDA: OrderService понятия не имеет о
существовании этого воркера, просто публикует "order.created" и продолжает
жить своей жизнью.

Запуск: python -m app.workers.warehouse_worker
"""
import asyncio
import json
import logging

from sqlalchemy import select

from app.core.logging import setup_logging
from app.db.session import async_session_maker
from app.events.consumer import create_consumer, try_mark_processed
from app.events.producer import create_producer, EventBus
from app.events.topics import TOPIC_ORDER_CREATED, TOPIC_ORDER_PROCESSED
from app.models import Item, Order, OrderStatus

setup_logging()
logger = logging.getLogger("warehouse_worker")

CONSUMER_NAME = "warehouse-service"


async def handle_order_created(event: dict, bus: EventBus) -> None:
    event_id = event["event_id"]
    payload = event["payload"]
    order_id = payload["order_id"]

    async with async_session_maker() as db:
        is_new = await try_mark_processed(db, event_id, CONSUMER_NAME)
        if not is_new:
            logger.info("Event %s already processed by %s, skipping", event_id, CONSUMER_NAME)
            return

        # Блокируем строки товаров на время проверки/списания остатка —
        # чтобы два параллельных заказа на последнюю единицу товара
        # не прошли оба одновременно (race condition, который разбирали
        # на примере с deposit/withdraw).
        item_ids = [i["item_id"] for i in payload["items"]]
        result = await db.execute(
            select(Item).where(Item.id.in_(item_ids)).with_for_update()
        )
        items_by_id = {item.id: item for item in result.scalars().all()}

        enough_stock = all(
            items_by_id[i["item_id"]].stock >= i["quantity"] for i in payload["items"]
        )

        order = await db.get(Order, order_id)

        if enough_stock:
            for i in payload["items"]:
                items_by_id[i["item_id"]].stock -= i["quantity"]
            order.status = OrderStatus.PROCESSED
            logger.info("Order %s: stock reserved successfully", order_id)
        else:
            order.status = OrderStatus.FAILED
            logger.warning("Order %s: not enough stock, marking as failed", order_id)

        await db.commit()

        await bus.publish(
            TOPIC_ORDER_PROCESSED,
            {"order_id": order_id, "status": order.status.value},
        )


async def main() -> None:
    consumer = create_consumer(TOPIC_ORDER_CREATED, group_id=CONSUMER_NAME)
    producer = await create_producer()
    bus = EventBus(producer)

    await consumer.start()
    logger.info("warehouse_worker started, listening to %s", TOPIC_ORDER_CREATED)
    try:
        async for message in consumer:
            event = json.loads(message.value.decode("utf-8"))
            await handle_order_created(event, bus)
    finally:
        await consumer.stop()
        await producer.stop()


if __name__ == "__main__":
    asyncio.run(main())
