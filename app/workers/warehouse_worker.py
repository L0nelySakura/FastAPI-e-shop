import asyncio
import logging

from app.core.logging import setup_logging
from app.db.session import async_session_maker
from app.events.consumer import run_worker
from app.events.topics import TOPIC_ORDER_CREATED
from app.services import warehouse_service
from app.services.warehouse_service import CONSUMER_NAME

setup_logging()
logger = logging.getLogger("warehouse_worker")

DLQ_TOPIC = f"{CONSUMER_NAME}.dlq"


async def _dispatch(topic: str, event: dict) -> None:
    async with async_session_maker() as db:
        await warehouse_service.process_order_created(db, event)


async def main() -> None:
    await run_worker(
        topics=[TOPIC_ORDER_CREATED],
        group_id=CONSUMER_NAME,
        handler=_dispatch,
        dlq_topic=DLQ_TOPIC,
    )


if __name__ == "__main__":
    asyncio.run(main())
