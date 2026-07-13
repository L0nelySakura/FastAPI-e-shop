import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.session import engine
from app.events.producer import EventBus, create_producer
from app.services.exceptions import BusinessRuleError, NotFoundError

setup_logging()
logger = logging.getLogger("app.request")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup ---
    # Для демо-проекта создаём таблицы напрямую из моделей. В реальном
    # проекте здесь были бы миграции Alembic, а не create_all.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    producer = await create_producer()
    app.state.event_bus = EventBus(producer)

    yield

    # --- shutdown ---
    await producer.stop()
    await engine.dispose()


app = FastAPI(title="E-commerce EDA Demo", lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Логирует метод, путь, статус-код и время выполнения КАЖДОГО запроса —
    сквозная забота, одинаковая для всех эндпоинтов, поэтому middleware,
    а не Depends на отдельные роуты (см. правило: middleware — для логики,
    нужной везде и одинаково; Depends — для выборочной логики).
    """
    start_time = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start_time) * 1000

    logger.info(
        "%s %s -> %s (%.1fms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    response.headers["X-Process-Time-Ms"] = f"{duration_ms:.1f}"
    return response

app.include_router(api_router)


@app.exception_handler(NotFoundError)
async def not_found_handler(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(BusinessRuleError)
async def business_rule_handler(request: Request, exc: BusinessRuleError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/health")
async def health():
    return {"status": "ok"}
