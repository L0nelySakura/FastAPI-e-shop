from aiokafka import AIOKafkaProducer

from app.core.config import settings


async def create_producer() -> AIOKafkaProducer:
    producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_bootstrap_servers)
    await producer.start()
    return producer
