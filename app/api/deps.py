from fastapi import Request

from app.events.producer import EventBus


async def get_event_bus(request: Request) -> EventBus:
    """
    EventBus создаётся один раз при старте приложения (см. lifespan в main.py)
    и хранится в app.state — так же, как единственный producer переиспользуется
    между всеми запросами, вместо того чтобы поднимать соединение с Kafka
    на каждый запрос заново.
    """
    return request.app.state.event_bus
