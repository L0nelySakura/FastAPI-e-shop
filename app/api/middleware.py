import logging
import time

from fastapi import FastAPI, Request

logger = logging.getLogger("app.request")


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.monotonic()
        response = None
        try:
            response = await call_next(request)
        finally:
            duration_ms = (time.monotonic() - start) * 1000
            logger.info(
                "%s %s -> %s (%.1fms)",
                request.method,
                request.url.path,
                getattr(response, "status_code", 500),
                duration_ms,
            )
        return response
