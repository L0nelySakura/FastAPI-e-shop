import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

_test_container = None


def _resolve_test_database_url() -> str:
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return explicit

    global _test_container
    from testcontainers.postgres import PostgresContainer

    _test_container = PostgresContainer("postgres:16-alpine")
    _test_container.start()

    raw_url = _test_container.get_connection_url()
    return raw_url.replace("postgresql+psycopg2", "postgresql+asyncpg")


TEST_DATABASE_URL = _resolve_test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402

test_engine = create_async_engine(TEST_DATABASE_URL, future=True, poolclass=NullPool)
TestSessionLocal = async_sessionmaker(
    test_engine, expire_on_commit=False, join_transaction_mode="create_savepoint"
)


@pytest.fixture(scope="session", autouse=True)
def create_test_schema():
    import asyncio

    async def _setup():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await test_engine.dispose()

    async def _teardown():
        await test_engine.dispose()

    asyncio.run(_setup())
    yield
    asyncio.run(_teardown())

    # Явно гасим testcontainer, который мы подняли на импорте. Иначе при
    # TESTCONTAINERS_RYUK_DISABLED=true (см. docker-compose) reaper его не
    # уберёт, и каждый прогон тестов оставляет висеть postgres:16-alpine.
    if _test_container is not None:
        _test_container.stop()



@pytest.fixture
async def db_session():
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
            await transaction.rollback()


@pytest.fixture
async def client(db_session):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
async def worker_session_maker(monkeypatch):
    """
    Изоляция для тестов воркеров.

    Воркеры сами открывают сессию через ``async_session_maker`` из
    ``app.db.session`` и делают реальный ``commit()``. Чтобы такие коммиты
    не утекали между тестами, подменяем session-maker воркеров на
    фабрику, привязанную к одному соединению с внешней транзакцией,
    которая откатывается в конце теста. ``join_transaction_mode=
    "create_savepoint"`` превращает commit() воркера в savepoint, поэтому
    внутренняя логика (в т.ч. ловля IntegrityError с rollback) работает
    как в проде, но ничего не персистится.

    Фикстура отдаёт саму фабрику — используй её же для arrange/assert,
    открывая сессии последовательно (`async with worker_session_maker() as s`),
    чтобы на одном соединении в моменте была только одна активная сессия.
    """
    async with test_engine.connect() as conn:
        transaction = await conn.begin()
        maker = async_sessionmaker(
            bind=conn,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        monkeypatch.setattr(
            "app.workers.warehouse_worker.async_session_maker", maker
        )
        monkeypatch.setattr(
            "app.workers.notification_worker.async_session_maker", maker
        )
        monkeypatch.setattr(
            "app.workers.outbox_relay.async_session_maker", maker
        )
        monkeypatch.setattr(
            "app.workers.cleanup_worker.async_session_maker", maker
        )
        try:
            yield maker
        finally:
            await transaction.rollback()
