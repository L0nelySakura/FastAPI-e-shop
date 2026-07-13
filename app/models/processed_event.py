from datetime import datetime

from sqlalchemy import String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProcessedEvent(Base):
    """
    Журнал уже обработанных событий — по одной записи на пару (consumer, event_id).

    Используется воркерами для идемпотентности: перед обработкой события
    воркер проверяет, нет ли уже записи с таким event_id для СЕБЯ
    (consumer_name разделяет разных подписчиков — то, что уже обработал
    warehouse-воркер, notification-воркер должен обработать отдельно).
    """
    __tablename__ = "processed_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), index=True)
    consumer_name: Mapped[str] = mapped_column(String(100), index=True)
    processed_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        UniqueConstraint("event_id", "consumer_name", name="uq_event_consumer"),
    )
