from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.events.producer import EventBus
from app.events.topics import TOPIC_ORDER_CREATED
from app.models import Item, Order, OrderItem
from app.schemas.order import OrderCreate
from app.services.exceptions import NotFoundError


async def create_order(db: AsyncSession, bus: EventBus, data: OrderCreate) -> Order:
    # Собираем все запрошенные item_id и достаём их из БД ОДНИМ запросом,
    # а не в цикле по одному — та самая N+1 проблема, которую разбирали.
    item_ids = [i.item_id for i in data.items]
    result = await db.execute(select(Item).where(Item.id.in_(item_ids)))
    items_by_id = {item.id: item for item in result.scalars().all()}

    missing = set(item_ids) - set(items_by_id.keys())
    if missing:
        raise NotFoundError(f"Items not found: {sorted(missing)}")

    order = Order(user_id=data.user_id)
    total = 0.0
    for entry in data.items:
        item = items_by_id[entry.item_id]
        # Цена берётся ИЗ БД, а не из запроса клиента — клиент прислал
        # только item_id и quantity, цену подделать невозможно.
        price = float(item.price)
        total += price * entry.quantity
        order.items.append(
            OrderItem(item_id=item.id, quantity=entry.quantity, price_at_purchase=price)
        )
    order.total = total

    db.add(order)
    await db.commit()

    # Перечитываем заказ с уже подгруженными items одним запросом
    # (selectinload), чтобы response_model мог сериализовать items
    # без дополнительных ленивых походов в БД.
    result = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
    )
    order = result.scalar_one()

    await bus.publish(
        TOPIC_ORDER_CREATED,
        {
            "order_id": order.id,
            "user_id": order.user_id,
            "items": [{"item_id": i.item_id, "quantity": i.quantity} for i in order.items],
        },
    )

    return order


async def get_order(db: AsyncSession, order_id: int) -> Order:
    result = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise NotFoundError(f"Order {order_id} not found")
    return order
