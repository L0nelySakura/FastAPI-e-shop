async def test_create_and_get_user(client):
    response = await client.post("/users", json={"email": "test@example.com", "name": "Test"})
    assert response.status_code == 201
    user_id = response.json()["id"]

    response = await client.get(f"/users/{user_id}")
    assert response.status_code == 200
    assert response.json()["email"] == "test@example.com"


async def test_duplicate_email_returns_409(client):
    payload = {"email": "dup@example.com", "name": "First"}
    first = await client.post("/users", json=payload)
    assert first.status_code == 201

    # тот же email — вместо голого 500 должен быть осмысленный 409
    second = await client.post("/users", json={"email": "dup@example.com", "name": "Second"})
    assert second.status_code == 409
    assert "already exists" in second.json()["detail"]


async def test_get_nonexistent_user_returns_404(client):
    response = await client.get("/users/999999")
    assert response.status_code == 404


async def test_create_item_rejects_negative_price(client):
    response = await client.post("/items", json={"name": "Bad item", "price": -5, "stock": 10})
    assert response.status_code == 422  # Field(gt=0) отсекает до бизнес-логики


async def test_create_and_list_items(client):
    await client.post("/items", json={"name": "Widget A", "price": 9.99, "stock": 5})
    await client.post("/items", json={"name": "Widget B", "price": 19.99, "stock": 3})

    response = await client.get("/items")
    assert response.status_code == 200
    names = {item["name"] for item in response.json()}
    assert {"Widget A", "Widget B"}.issubset(names)
