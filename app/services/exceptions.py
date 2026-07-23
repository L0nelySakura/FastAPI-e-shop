class NotFoundError(Exception):
    """Сущность не найдена."""


class BusinessRuleError(Exception):
    """Нарушено бизнес-правило (например, недостаточно товара на складе)."""


class ConflictError(Exception):
    """Конфликт с текущим состоянием (например, email уже занят)."""
