from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Единый формат тела ошибки"""
    detail: str
