import os
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

# --- Тестовая БД ---
#
# По умолчанию (локальная разработка, CI с Docker-in-Docker) — тесты сами
# поднимают ЭФЕМЕРНЫЙ Postgres в отдельном Docker-контейнере через
# testcontainers: не нужно руками делать createdb, не нужно держать
# постоянную тестовую БД — контейнер стартует перед прогоном тестов и
# уничтожается вместе с данными сразу после.
#
# Если явно задан TEST_DATABASE_URL (например, в CI без доступа к Docker,
# где тестовая БД поднимается отдельным шагом пайплайна) — используется он,
# testcontainers в этом случае не запускается вообще.
_test_container = None


def _resolve_test_database_url() -> str:
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return explicit

    global _test_container
    from testcontainers.postgres import PostgresContainer

    _test_container = PostgresContainer("postgres:16-alpine")
    _test_container.start()

    # testcontainers по умолчанию отдаёт URL под psycopg2 (синхронный
    # драйвер) — приложение и тесты работают через asyncpg, дралайвер
    # нужно явно подменить в самой строке подключения.
    raw_url = _test_container.get_connection_url()
    return raw_url.replace("postgresql+psycopg2", "postgresql+asyncpg")


TEST_DATABASE_URL = _resolve_test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")  # не используется в тестах API — EventBus мокается

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.api.deps import get_event_bus  # noqa: E402

test_engine = create_async_engine(TEST_DATABASE_URL, future=True, poolclass=NullPool)
TestSessionLocal = async_sessionmaker(
    test_engine, expire_on_commit=False, join_transaction_mode="create_savepoint"
)


@pytest.fixture(scope="session", autouse=True)
def create_test_schema():
    """Один раз за прогон тестов создаём все таблицы в тестовой БД."""
    import asyncio

    async def _setup():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        # Освобождаем пул — соединения, открытые в этом event loop'е
        # (созданном asyncio.run), нельзя переиспользовать в event loop'е
        # тестов (его создаёт pytest-asyncio отдельно для каждого теста).
        await test_engine.dispose()

    async def _teardown():
        await test_engine.dispose()

    asyncio.run(_setup())
    yield
    asyncio.run(_teardown())

    # Гасим контейнер только если это МЫ его подняли (explicit TEST_DATABASE_URL
    # означает, что БД управляется снаружи — её жизненный цикл не наш).
    if _test_container is not None:
        _test_container.stop()


@pytest.fixture
async def db_session():
    """
    Rollback-паттерн: весь тест оборачивается в одну транзакцию, которая
    в конце всегда откатывается — тестовая БД остаётся чистой между тестами
    без ручной очистки таблиц.

    Критично: и код теста (через db_session напрямую), и код приложения
    (через override_get_db) используют ОДНО И ТО ЖЕ соединение — иначе
    они не увидят данные друг друга (см. обсуждение изоляции транзакций).
    """
    async with test_engine.connect() as conn:
        transaction = await conn.begin()
        session = TestSessionLocal(bind=conn)

        async def override_get_db():
            yield session

        app.dependency_overrides[get_db] = override_get_db
        try:
            yield session
        finally:
            await session.close()
            # Явный rollback — conn.begin() как контекстный менеджер КОММИТИТ
            # при успешном выходе (это его поведение по умолчанию), а не
            # откатывает. Чтобы гарантированно не оставлять данные между
            # тестами, откатываем явно, независимо от того, упал тест или нет.
            await transaction.rollback()


@pytest.fixture
def mock_event_bus():
    """
    Kafka — внешняя зависимость. В интеграционных тестах API мы не хотим
    поднимать реальный Kafka и не хотим, чтобы тест падал из-за его
    недоступности — поэтому EventBus мокается, а не поднимается по-настоящему.
    """
    bus = AsyncMock()
    bus.publish = AsyncMock(return_value="fake-event-id")
    app.dependency_overrides[get_event_bus] = lambda: bus
    yield bus
    del app.dependency_overrides[get_event_bus]


@pytest.fixture
async def client(db_session, mock_event_bus):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.pop(get_db, None)
