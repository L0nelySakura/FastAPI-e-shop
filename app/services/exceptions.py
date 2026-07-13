class NotFoundError(Exception):
    """Сущность не найдена. Сервисный слой не должен знать про HTTP-коды —
    перевод в конкретный статус (404) происходит в глобальном exception_handler,
    см. app/main.py."""


class BusinessRuleError(Exception):
    """Нарушено бизнес-правило (например, недостаточно товара на складе)."""
