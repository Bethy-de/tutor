"""Queue Telegram messages. Only ids are stored; text is rendered at send time."""
from sqlalchemy.orm import Session

from app.models import AuditLog, TelegramNotification


def enqueue(db: Session, kind: str, ref_id: int) -> None:
    db.add(TelegramNotification(kind=kind, ref_id=ref_id))


def audit(db: Session, actor: str, action: str, entity: str, entity_id: int | None = None, **details) -> None:
    db.add(AuditLog(actor=actor, action=action, entity=entity, entity_id=entity_id, details=details))
