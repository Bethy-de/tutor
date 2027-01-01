"""Conversation state kept in PostgreSQL so restarts do not lose half-filled forms.

Answers include phone numbers and home coordinates, so the whole payload is encrypted,
and abandoned forms are deleted.
"""
import json
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import BotSession, ProcessedUpdate

KEEP_HOURS = 24


def _cipher() -> Fernet:
    return Fernet(get_settings().data_encryption_key)


def _row(db: Session, chat_id: int, tg_id: int) -> BotSession | None:
    return db.scalar(select(BotSession).where(BotSession.chat_id == chat_id, BotSession.telegram_id == tg_id))


def get(db: Session, chat_id: int, tg_id: int) -> tuple[str | None, dict]:
    row = _row(db, chat_id, tg_id)
    if not row:
        return None, {}
    return row.state, json.loads(_cipher().decrypt(row.data["enc"].encode()))


def put(db: Session, chat_id: int, tg_id: int, state: str, data: dict) -> None:
    row = _row(db, chat_id, tg_id)
    if not row:
        row = BotSession(chat_id=chat_id, telegram_id=tg_id)
        db.add(row)
    row.state, row.data = state, {"enc": _cipher().encrypt(json.dumps(data).encode()).decode()}
    db.commit()


def clear(db: Session, chat_id: int, tg_id: int) -> None:
    row = _row(db, chat_id, tg_id)
    if row:
        db.delete(row)
        db.commit()


def purge_old(db: Session) -> None:
    now = datetime.now(timezone.utc)
    db.execute(delete(BotSession).where(BotSession.updated_at < now - timedelta(hours=KEEP_HOURS)))
    db.execute(delete(ProcessedUpdate).where(ProcessedUpdate.created_at < now - timedelta(days=7)))
    db.commit()
