"""Delivers the outbox with retries. Delivery is at-least-once."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from sqlalchemy import func, select

from app.database.session import SessionLocal
from app.models import NotificationStatus as N, TelegramNotification
from app.telegram import state
from app.telegram.render import RENDERERS, NotConfigured, Skip

log = logging.getLogger("ptm.worker")
MAX_ATTEMPTS = 8


async def deliver_one(bot: Bot, skip_ids: set[int]) -> int | None:
    """Claim and process one due row. Returns its id, or None when nothing is due."""
    with SessionLocal() as db:
        q = (select(TelegramNotification)
             .where(TelegramNotification.status == N.PENDING, TelegramNotification.next_attempt_at <= func.now())
             .order_by(TelegramNotification.id).limit(1).with_for_update(skip_locked=True))
        if skip_ids:
            q = q.where(TelegramNotification.id.not_in(skip_ids))
        row = db.scalar(q)
        if not row:
            return None
        row_id = row.id
        try:
            with db.begin_nested():
                await RENDERERS[row.kind](bot, db, row.ref_id)
            row.status, row.last_error = N.SENT, None
        except Skip as e:
            row.status, row.last_error = N.CANCELLED, str(e)
        except NotConfigured as e:
            # Keep it queued and do not burn attempts while waiting for configuration.
            row.last_error = str(e)
            row.next_attempt_at = datetime.now(timezone.utc) + timedelta(minutes=2)
        except TelegramRetryAfter as e:
            row.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=e.retry_after + 1)
        except TelegramBadRequest as e:
            if "message is not modified" in str(e):
                row.status = N.SENT
            else:
                _failed(row, e)
        except Exception as e:  # network errors, blocked bot, etc.
            _failed(row, e)
        db.commit()
        return row_id


def _failed(row: TelegramNotification, error: Exception) -> None:
    row.attempts += 1
    # Exception text can quote request URLs, which contain the token; store the class and message only.
    row.last_error = f"{type(error).__name__}: {getattr(error, 'message', '')}"[:300]
    log.warning("notification %s (%s) failed: %s", row.id, row.kind, row.last_error)
    if row.attempts >= MAX_ATTEMPTS:
        row.status = N.FAILED
    else:
        row.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=min(5 * 2 ** row.attempts, 900))


async def drain(bot: Bot) -> int:
    seen: set[int] = set()
    while (row_id := await deliver_one(bot, seen)) is not None:
        seen.add(row_id)
    return len(seen)


async def main() -> None:
    from app.core.config import get_settings
    from app.telegram.bot import make_bot

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    get_settings().validate_for_startup()
    while not get_settings().telegram_configured:
        log.warning("TELEGRAM_BOT_TOKEN is not set; notifications stay queued")
        await asyncio.sleep(300)
    bot = make_bot()
    log.info("notification worker started")
    while True:
        try:
            await drain(bot)
            with SessionLocal() as db:
                state.purge_old(db)
        except Exception:
            log.exception("worker loop error")
        await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())
