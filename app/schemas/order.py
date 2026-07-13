from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.order import OrderStatus


class OrderItemCreate(BaseModel):
    item_id: int
    quantity: int = Field(gt=0)


class OrderCreate(BaseModel):
    user_id: int
    items: list[OrderItemCreate] = Field(min_length=1)
    # Обрати внимание — тут НЕТ поля total и НЕТ цены товара.
    # Клиент не может прислать сумму заказа — она всегда считается на
    # сервере, из актуальных цен в БД. Иначе — прямой путь к тому,
    # чтобы кто-то подделал запрос и заплатил меньше.


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: int
    quantity: int
    price_at_purchase: float


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    status: OrderStatus
    total: float
    created_at: datetime
    items: list[OrderItemResponse]
