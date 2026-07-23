import logging
from collections import Counter

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.events.consumer import add_processed_event
from app.events.outbox import enqueue_event
from app.events.topics import TOPIC_ORDER_PROCESSED
from app.models import Item, Order, OrderStatus

logger = logging.getLogger(__name__)


CONSUMER_NAME = "warehouse-service"


async def process_order_created(db: AsyncSession, event: dict) -> None:
    event_id = event["event_id"]
    payload = event["payload"]
    order_id = payload["order_id"]

    requested_qty: Counter[int] = Counter()
    for entry in payload["items"]:
        requested_qty[entry["item_id"]] += entry["quantity"]

    add_processed_event(db, event_id, CONSUMER_NAME)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        logger.info(
            "Event %s already processed by %s, skipping", event_id, CONSUMER_NAME
        )
        return

    item_ids = list(requested_qty.keys())
    result = await db.execute(
        select(Item).where(Item.id.in_(item_ids)).with_for_update()
    )
    items_by_id = {item.id: item for item in result.scalars().all()}

    order = await db.get(Order, order_id)
    if order is None:
        logger.error("Order %s from event %s not found, skipping", order_id, event_id)
        await db.rollback()
        return

    enough_stock = all(
        items_by_id[item_id].stock >= qty for item_id, qty in requested_qty.items()
    )

    if enough_stock:
        for item_id, qty in requested_qty.items():
            items_by_id[item_id].stock -= qty
        order.status = OrderStatus.PROCESSED
    else:
        order.status = OrderStatus.FAILED

    enqueue_event(
        db,
        TOPIC_ORDER_PROCESSED,
        {"order_id": order_id, "user_id": order.user_id, "status": order.status.value},
    )
    await db.commit()

    if order.status == OrderStatus.PROCESSED:
        logger.info("Order %s: stock reserved successfully", order_id)
    else:
        logger.warning("Order %s: not enough stock, marking as failed", order_id)
