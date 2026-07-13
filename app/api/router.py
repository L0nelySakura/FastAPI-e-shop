from fastapi import APIRouter

from app.api import items, orders, users

# Единая точка сборки всех роутеров проекта. Когда добавляется новый модуль
# в api/ (например, payments.py) — правится ТОЛЬКО этот файл, добавлением
# одной строки ниже. main.py от этого не меняется вообще — ему достаточно
# подключить один router = app.include_router(api_router).
api_router = APIRouter()

api_router.include_router(users.router)
api_router.include_router(items.router)
api_router.include_router(orders.router)
