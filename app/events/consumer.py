from aiokafka import AIOKafkaConsumer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.processed_event import ProcessedEvent


def create_consumer(topic: str, group_id: str) -> AIOKafkaConsumer:
    """
    group_id — это то, что превращает нескольких подписчиков в независимый
    fan-out (см. разговор про Kafka consumer groups): у warehouse-воркера
    и notification-воркера РАЗНЫЕ group_id, поэтому оба получают полную
    копию потока событий из топика "order.created", не деля его между собой.
    """
    return AIOKafkaConsumer(
        topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=group_id,
        auto_offset_reset="earliest",
    )


async def try_mark_processed(db: AsyncSession, event_id: str, consumer_name: str) -> bool:
    """
    Пытается зафиксировать факт "я (consumer_name) обработал событие event_id".

    Возвращает True, если это первая обработка (можно выполнять бизнес-логику).
    Возвращает False, если событие уже было обработано этим consumer'ом ранее —
    at-least-once доставка Kafka может прислать одно и то же сообщение дважды,
    и это ожидаемая, штатная ситуация, а не баг (мы это разбирали на примере
    с двойным письмом подтверждения).

    Полагаемся на UNIQUE constraint (event_id, consumer_name) в БД, а не на
    прочитать-потом-записать в Python — иначе сама эта проверка была бы
    подвержена гонке при параллельной обработке.
    """
    db.add(ProcessedEvent(event_id=event_id, consumer_name=consumer_name))
    try:
        await db.commit()
        return True
    except IntegrityError:
        await db.rollback()
        return False
