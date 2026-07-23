from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.exception_handlers import register_exception_handlers
from app.api.middleware import register_middleware
from app.api.router import api_router
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.session import engine

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield

    # shutdown
    await engine.dispose()


app = FastAPI(title="E-commerce EDA Demo", lifespan=lifespan)
app.include_router(api_router)
register_middleware(app)
register_exception_handlers(app)


@app.get("/health")
async def health():
    return {"status": "ok"}
