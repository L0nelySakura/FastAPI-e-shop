import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from aiokafka import AIOKafkaConsumer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.events.producer import create_producer
from app.models.processed_event import ProcessedEvent

logger = logging.getLogger(__name__)

# handler(topic, event) -> None
Handler = Callable[[str, dict], Awaitable[None]]


def create_consumer(
    *topics: str, group_id: str, enable_auto_commit: bool = True
) -> AIOKafkaConsumer:
    return AIOKafkaConsumer(
        *topics,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=group_id,
        auto_offset_reset="earliest",
        enable_auto_commit=enable_auto_commit,
    )


def add_processed_event(db: AsyncSession, event_id: str, consumer_name: str) -> None:
    db.add(ProcessedEvent(event_id=event_id, consumer_name=consumer_name))


async def try_mark_processed(db: AsyncSession, event_id: str, consumer_name: str) -> bool:
    db.add(ProcessedEvent(event_id=event_id, consumer_name=consumer_name))
    try:
        await db.commit()
        return True
    except IntegrityError:
        await db.rollback()
        return False


async def handle_with_retry(
    topic: str,
    value: bytes,
    handler: Handler,
    *,
    dlq_producer,
    dlq_topic: str,
    max_retries: int = 3,
    backoff_base: float = 0.5,
) -> None:

    event = json.loads(value.decode("utf-8"))
    for attempt in range(1, max_retries + 1):
        try:
            await handler(topic, event)
            return
        except Exception:
            logger.exception(
                "Handler failed for topic %s (attempt %d/%d)", topic, attempt, max_retries
            )
            if attempt < max_retries:
                await asyncio.sleep(backoff_base * attempt)

    logger.error(
        "Max retries (%d) exhausted for a message from %s, sending to DLQ %s",
        max_retries,
        topic,
        dlq_topic,
    )
    await dlq_producer.send_and_wait(dlq_topic, value)


async def run_worker(
    *,
    topics: list[str],
    group_id: str,
    handler: Handler,
    dlq_topic: str,
    max_retries: int = 3,
    backoff_base: float = 0.5,
) -> None:

    consumer = create_consumer(*topics, group_id=group_id, enable_auto_commit=False)
    dlq_producer = await create_producer()

    await consumer.start()
    logger.info("%s started, listening to %s", group_id, topics)
    try:
        async for message in consumer:
            await handle_with_retry(
                message.topic,
                message.value,
                handler,
                dlq_producer=dlq_producer,
                dlq_topic=dlq_topic,
                max_retries=max_retries,
                backoff_base=backoff_base,
            )
            await consumer.commit()
    finally:
        await consumer.stop()
        await dlq_producer.stop()
