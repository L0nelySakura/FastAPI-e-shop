from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.exceptions import BusinessRuleError, ConflictError, NotFoundError

_EXCEPTION_STATUS: dict[type[Exception], int] = {
    NotFoundError: 404,
    BusinessRuleError: 400,
    ConflictError: 409,
}


def register_exception_handlers(app: FastAPI) -> None:
    def make_handler(status_code: int):
        async def handler(request: Request, exc: Exception) -> JSONResponse:
            return JSONResponse(status_code=status_code, content={"detail": str(exc)})

        return handler

    for exc_class, status_code in _EXCEPTION_STATUS.items():
        app.add_exception_handler(exc_class, make_handler(status_code))
