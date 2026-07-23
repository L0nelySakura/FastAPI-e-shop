import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.logging import setup_logging
from app.db.session import async_session_maker
from app.events.producer import create_producer
from app.models import OutboxMessage

setup_logging()
logger = logging.getLogger("outbox_relay")

POLL_INTERVAL = 1.0
BATCH_SIZE = 100


async def relay_batch(db, producer) -> int:
    result = await db.execute(
        select(OutboxMessage)
        .where(OutboxMessage.published_at.is_(None))
        .order_by(OutboxMessage.id)
        .limit(BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    messages = list(result.scalars().all())

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for msg in messages:
        await producer.send_and_wait(msg.topic, msg.body.encode("utf-8"))
        msg.published_at = now
        logger.info("Relayed event %s to %s", msg.event_id, msg.topic)

    await db.commit()
    return len(messages)


async def main() -> None:
    producer = await create_producer()
    logger.info("outbox_relay started")
    try:
        while True:
            async with async_session_maker() as db:
                sent = await relay_batch(db, producer)
            if sent == 0:
                await asyncio.sleep(POLL_INTERVAL)
    finally:
        await producer.stop()


if __name__ == "__main__":
    asyncio.run(main())
