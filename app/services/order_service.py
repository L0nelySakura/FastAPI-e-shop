from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.events.outbox import enqueue_event
from app.events.topics import TOPIC_ORDER_CREATED
from app.models import Item, Order, OrderItem, User
from app.schemas.order import OrderCreate
from app.services.exceptions import NotFoundError


async def create_order(db: AsyncSession, data: OrderCreate) -> Order:
    if await db.get(User, data.user_id) is None:
        raise NotFoundError(f"User {data.user_id} not found")

    item_ids = [i.item_id for i in data.items]
    result = await db.execute(select(Item).where(Item.id.in_(item_ids)))
    items_by_id = {item.id: item for item in result.scalars().all()}

    missing = set(item_ids) - set(items_by_id.keys())
    if missing:
        raise NotFoundError(f"Items not found: {sorted(missing)}")

    order = Order(user_id=data.user_id)
    total = Decimal("0")
    for entry in data.items:
        item = items_by_id[entry.item_id]

        price = Decimal(str(item.price))
        total += price * entry.quantity
        order.items.append(
            OrderItem(item_id=item.id, quantity=entry.quantity, price_at_purchase=price)
        )
    order.total = total

    db.add(order)
    await db.flush()

    enqueue_event(
        db,
        TOPIC_ORDER_CREATED,
        {
            "order_id": order.id,
            "user_id": order.user_id,
            "items": [
                {"item_id": e.item_id, "quantity": e.quantity} for e in data.items
            ],
        },
    )

    await db.commit()
    # Возвращаем тот же объект (items уже в памяти) — без тяжёлого повторного
    # selectinload. Точечно догружаем только server-default created_at, чтобы
    # сериализация ответа не упёрлась в ленивую подгрузку в async-контексте.
    await db.refresh(order, attribute_names=["created_at"])
    return order


async def get_order(db: AsyncSession, order_id: int) -> Order:
    result = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise NotFoundError(f"Order {order_id} not found")
    return order
