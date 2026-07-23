# FastAPI-e-shop
Интернет-магазин на FastAPI с событийной архитектурой (EDA) на Kafka и паттерном Transactional Outbox

## Технологии
- [Python](https://www.python.org/) 3.12+
- [FastAPI](https://fastapi.tiangolo.com/)
- [SQLAlchemy 2.0](https://www.sqlalchemy.org/) (async) + [asyncpg](https://github.com/MagicStack/asyncpg)
- [PostgreSQL](https://www.postgresql.org/) 16
- [Apache Kafka](https://kafka.apache.org/) 4.0 + [aiokafka](https://github.com/aio-libs/aiokafka)
- [Pydantic](https://docs.pydantic.dev/) 2
- [pytest](https://docs.pytest.org/) + [testcontainers](https://testcontainers.com/)
- [Docker Compose](https://docs.docker.com/compose/)

## Использование
### Требования
Установите [Docker](https://docs.docker.com/get-docker/) и Docker Compose - всё остальное поднимается в контейнерах, локальный Python не нужен.

### Сборка и запуск
1) Скачайте репозиторий:
```sh
git clone https://github.com/L0nelySakura/FastAPI-e-shop
```
2) Перейдите в папку проекта:
```sh
cd FastAPI-e-shop
```
3) Создайте `.env` из примера:
```sh
cp .env.example .env
```
4) Запустите весь стек:
```sh
docker compose up --build
```
API поднимется на `http://localhost:8000`, документация - на `http://localhost:8000/docs`.

### Конфигурация
Параметры задаются в `.env` (пример — в `.env.example`):

| Поле | Тип | Описание                                           |
|------|-----|----------------------------------------------------|
| `POSTGRES_USER` | string | Пользователь БД                                    |
| `POSTGRES_PASSWORD` | string | Пароль БД                                          |
| `POSTGRES_DB` | string | Имя базы                                           |
| `POSTGRES_HOST` | string | Хост БД (в docker - имя сервиса `postgres`)        |
| `POSTGRES_PORT` | int | Порт БД на хосте                                   |
| `KAFKA_EXTERNAL_PORT` | int | Порт Kafka на хосте                                |
| `KAFKA_BOOTSTRAP_SERVERS` | string | Адрес брокера (в docker - `kafka:9092`)            |
| `KAFKA_TOPIC_ORDER_CREATED` | string | Топик события «заказ создан»                       |
| `KAFKA_TOPIC_ORDER_PROCESSED` | string | Топик события «заказ обработан»                    |
| `DEBUG` | bool | DEBUG-логи приложения                              |
| `SQL_ECHO` | bool | Эхо SQL-запросов (только для отладки)              |
| `PROCESSED_EVENTS_RETENTION_DAYS` | int | Сколько хранить записи об обработанных событиях    |
| `OUTBOX_RETENTION_DAYS` | int | Через сколько удалять опубликованные строки outbox |

Пример `.env`:
```sh
POSTGRES_USER=eda_user
POSTGRES_PASSWORD=eda_password
POSTGRES_DB=ecommerce
POSTGRES_HOST=postgres
POSTGRES_PORT=5432

KAFKA_EXTERNAL_PORT=9092
KAFKA_BOOTSTRAP_SERVERS=kafka:9092
KAFKA_TOPIC_ORDER_CREATED=order.created
KAFKA_TOPIC_ORDER_PROCESSED=order.processed

DEBUG=true
SQL_ECHO=false
```

### API
Базовый адрес — `http://localhost:8000`, полная схема — в `/docs`.

| Метод | Путь | Описание |
|-------|------|----------|
| `POST` | `/users` | Создать пользователя (409 — email занят) |
| `GET` | `/users/{user_id}` | Получить пользователя (404) |
| `POST` | `/items` | Создать товар |
| `GET` | `/items` | Список товаров |
| `GET` | `/items/{item_id}` | Получить товар (404) |
| `POST` | `/orders` | Создать заказ (404 — нет пользователя/товара) |
| `GET` | `/orders/{order_id}` | Получить заказ со списком позиций (404) |
| `GET` | `/health` | Проверка живости |

### Пример
```sh
curl -X POST localhost:8000/users -H 'Content-Type: application/json' \
  -d '{"email": "ivan@test.com", "name": "Ivan"}'
curl -X POST localhost:8000/items -H 'Content-Type: application/json' \
  -d '{"name": "Widget", "price": 19.99, "stock": 100}'
curl -X POST localhost:8000/orders -H 'Content-Type: application/json' \
  -d '{"user_id": 1, "items": [{"item_id": 1, "quantity": 3}]}'
```
Заказ создаётся в статусе `pending` (обработка асинхронная), `total` считается на сервере:
```json
{
  "id": 1,
  "user_id": 1,
  "status": "pending",
  "total": 59.97,
  "created_at": "2026-07-23T10:00:00",
  "items": [{"item_id": 1, "quantity": 3, "price_at_purchase": 19.99}]
}
```
Ход обработки виден в логах воркеров:
```sh
docker compose logs -f warehouse_worker notification_worker
```

### Тесты
Тесты гоняются на реальном Postgres (через testcontainers), поэтому запускаются в docker:
```sh
docker compose run --rm tests
```
Подробный вывод:
```sh
docker compose run --rm tests pytest -v
```
