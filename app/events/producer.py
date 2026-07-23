import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from aiokafka import AIOKafkaProducer

from app.core.config import settings

logger = logging.getLogger(__name__)


class EventBus:
    def __init__(self, producer: AIOKafkaProducer):
        self._producer = producer

    async def publish(self, topic: str, payload: dict) -> str:
        event_id = str(uuid4())
        envelope = {
            "event_id": event_id,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        await self._producer.send_and_wait(topic, json.dumps(envelope).encode("utf-8"))
        logger.info("Published event %s to topic %s", event_id, topic)
        return event_id


async def create_producer() -> AIOKafkaProducer:
    producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_bootstrap_servers)
    await producer.start()
    return producer
