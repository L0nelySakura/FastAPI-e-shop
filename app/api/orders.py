from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_event_bus
from app.db.session import get_db
from app.events.producer import EventBus
from app.schemas.order import OrderCreate, OrderResponse
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    data: OrderCreate,
    db: AsyncSession = Depends(get_db),
    bus: EventBus = Depends(get_event_bus),
):
    """
    Создаёт заказ в статусе "pending" и публикует событие "order.created".

    Дальнейшая обработка (резервирование товара на складе, уведомление)
    происходит АСИНХРОННО, в отдельных воркерах (см. /workers) — этот
    эндпоинт не ждёт их, клиент получает ответ сразу после того, как
    заказ создан в БД.
    """
    return await order_service.create_order(db, bus, data)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(order_id: int, db: AsyncSession = Depends(get_db)):
    """
    Клиент опрашивает этот эндпоинт, чтобы узнать, изменился ли статус
    заказа (pending -> processed/failed) — статус обновляют воркеры
    в фоне, независимо от этого HTTP-запроса.
    """
    return await order_service.get_order(db, order_id)
