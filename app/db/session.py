from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(settings.database_url, echo=False, future=True)

# expire_on_commit=False — чтобы после commit() можно было спокойно читать
# атрибуты объекта, не уходя за ними в БД повторно (актуально в async-контексте).
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Зависимость FastAPI, отдающая сессию БД на время одного запроса.

    yield здесь — паттерн setup/teardown: сессия открывается перед запросом
    и гарантированно закрывается после него, независимо от того, упал ли
    запрос с ошибкой или отработал успешно.
    """
    async with async_session_maker() as session:
        yield session
