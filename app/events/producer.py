import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from aiokafka import AIOKafkaProducer

from app.core.config import settings

logger = logging.getLogger(__name__)


class EventBus:
    """
    Тонкая обёртка над Kafka producer'ом.

    Обёрнута отдельным классом (а не голым вызовом producer.send() в коде
    эндпоинтов) по двум причинам:
      1. Если завтра решим сменить брокер (RabbitMQ) — меняем только эту
         реализацию, код эндпоинтов/сервисов не трогаем.
      2. В тестах EventBus легко подменить моком — публикация в реальный
         Kafka в юнит/интеграционных тестах API не нужна и не должна быть
         обязательной (вспомни: мокать стоит именно внешние зависимости).
    """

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
