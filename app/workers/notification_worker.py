import asyncio
import logging

from app.core.logging import setup_logging
from app.db.session import async_session_maker
from app.events.consumer import run_worker
from app.events.topics import TOPIC_ORDER_CREATED, TOPIC_ORDER_PROCESSED
from app.services import notification_service
from app.services.notification_service import CONSUMER_NAME

setup_logging()
logger = logging.getLogger("notification_worker")

DLQ_TOPIC = f"{CONSUMER_NAME}.dlq"


async def _dispatch(topic: str, event: dict) -> None:
    async with async_session_maker() as db:
        if topic == TOPIC_ORDER_CREATED:
            await notification_service.notify_order_created(db, event)
        elif topic == TOPIC_ORDER_PROCESSED:
            await notification_service.notify_order_processed(db, event)
        else:
            logger.warning("Unexpected topic %s, ignoring", topic)


async def main() -> None:
    await run_worker(
        topics=[TOPIC_ORDER_CREATED, TOPIC_ORDER_PROCESSED],
        group_id=CONSUMER_NAME,
        handler=_dispatch,
        dlq_topic=DLQ_TOPIC,
    )


if __name__ == "__main__":
    asyncio.run(main())
