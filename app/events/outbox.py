import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxMessage


def enqueue_event(db: AsyncSession, topic: str, payload: dict) -> str:
    event_id = str(uuid4())
    envelope = {
        "event_id": event_id,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }
    db.add(
        OutboxMessage(
            event_id=event_id,
            topic=topic,
            body=json.dumps(envelope),
        )
    )
    return event_id
