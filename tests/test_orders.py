import pytest

from app.events.topics import TOPIC_ORDER_CREATED
from app.models import Item, User


async def _create_user(db_session) -> User:
    user = User(email="ivan@test.com", name="Ivan")
    db_session.add(user)
    await db_session.flush()
    return user


async def _create_item(db_session, price: float, stock: int = 100) -> Item:
    item = Item(name="Widget", price=price, stock=stock)
    db_session.add(item)
    await db_session.flush()
    return item


async def test_create_order_computes_total_on_server(client, db_session, mock_event_bus):
    user = await _create_user(db_session)
    item = await _create_item(db_session, price=25.5)
    await db_session.commit()

    response = await client.post(
        "/orders",
        json={"user_id": user.id, "items": [{"item_id": item.id, "quantity": 3}]},
    )

    assert response.status_code == 201
    data = response.json()
    # 3 * 25.5 = 76.5 — посчитано на сервере из цены в БД, а не из запроса
    assert data["total"] == 76.5
    assert data["status"] == "pending"


async def test_create_order_ignores_client_supplied_price(client, db_session, mock_event_bus):
    """
    Клиент физически не может прислать цену — в схеме OrderItemCreate её нет,
    поэтому даже если бы кто-то попытался подсунуть лишнее поле "price"
    в JSON, Pydantic его просто проигнорирует (лишние поля по умолчанию
    отбрасываются), а total всё равно посчитается из БД.
    """
    user = await _create_user(db_session)
    item = await _create_item(db_session, price=10.0)
    await db_session.commit()

    response = await client.post(
        "/orders",
        json={
            "user_id": user.id,
            "items": [{"item_id": item.id, "quantity": 2, "price": 0.01}],  # подделка цены
        },
    )

    assert response.status_code == 201
    assert response.json()["total"] == 20.0  # не 0.02 — подделка не сработала


async def test_create_order_publishes_event(client, db_session, mock_event_bus):
    user = await _create_user(db_session)
    item = await _create_item(db_session, price=15.0)
    await db_session.commit()

    response = await client.post(
        "/orders",
        json={"user_id": user.id, "items": [{"item_id": item.id, "quantity": 1}]},
    )

    order_id = response.json()["id"]

    mock_event_bus.publish.assert_awaited_once()
    call_args = mock_event_bus.publish.await_args
    topic, payload = call_args.args
    assert topic == TOPIC_ORDER_CREATED
    assert payload["order_id"] == order_id
    assert payload["items"] == [{"item_id": item.id, "quantity": 1}]


async def test_create_order_with_missing_item_returns_404(client, db_session, mock_event_bus):
    user = await _create_user(db_session)
    await db_session.commit()

    response = await client.post(
        "/orders",
        json={"user_id": user.id, "items": [{"item_id": 999999, "quantity": 1}]},
    )

    assert response.status_code == 404
    mock_event_bus.publish.assert_not_awaited()  # раз заказ не создан — событие точно не публикуется


async def test_create_order_rejects_zero_quantity(client, db_session, mock_event_bus):
    user = await _create_user(db_session)
    item = await _create_item(db_session, price=10.0)
    await db_session.commit()

    response = await client.post(
        "/orders",
        json={"user_id": user.id, "items": [{"item_id": item.id, "quantity": 0}]},
    )

    assert response.status_code == 422  # Pydantic Field(gt=0) отсекает это до бизнес-логики
