import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.events.consumer import try_mark_processed

logger = logging.getLogger(__name__)

CONSUMER_NAME = "notification-service"


async def notify_order_created(db: AsyncSession, event: dict) -> None:
    event_id = event["event_id"]
    payload = event["payload"]

    if not await try_mark_processed(db, event_id, CONSUMER_NAME):
        logger.info(
            "Event %s already processed by %s, skipping", event_id, CONSUMER_NAME
        )
        return

    logger.info(
        "Sending order confirmation to user %s about order %s",
        payload["user_id"],
        payload["order_id"],
    )


async def notify_order_processed(db: AsyncSession, event: dict) -> None:
    event_id = event["event_id"]
    payload = event["payload"]

    if not await try_mark_processed(db, event_id, CONSUMER_NAME):
        logger.info(
            "Event %s already processed by %s, skipping", event_id, CONSUMER_NAME
        )
        return

    if payload["status"] == "processed":
        logger.info(
            "Notifying user %s: order %s confirmed",
            payload["user_id"],
            payload["order_id"],
        )
    else:
        logger.info(
            "Notifying user %s: order %s rejected (out of stock)",
            payload["user_id"],
            payload["order_id"],
        )
