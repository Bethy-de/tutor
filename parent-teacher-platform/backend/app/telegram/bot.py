from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.ratelimit import allow
from app.database.session import SessionLocal
from app.models import ProcessedUpdate
from app.telegram.handlers import admin, users

_dispatcher: Dispatcher | None = None


def make_bot(session: BaseSession | None = None) -> Bot:
    token = get_settings().telegram_bot_token
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")
    return Bot(token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


async def guard(handler, update, data):
    """Drop redelivered updates and throttle noisy users."""
    with SessionLocal() as db:
        fresh = db.execute(insert(ProcessedUpdate).values(update_id=update.update_id)
                           .on_conflict_do_nothing().returning(ProcessedUpdate.update_id)).first()
        db.commit()
    if not fresh:
        return None
    event = update.message or update.callback_query
    if get_settings().rate_limit_enabled and event and event.from_user:
        if event.from_user.id not in get_settings().admin_ids and not allow(f"tg:{event.from_user.id}", 40, 60):
            return None
    return await handler(update, data)


def dispatcher() -> Dispatcher:
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = Dispatcher()
        _dispatcher.update.outer_middleware(guard)
        _dispatcher.include_routers(admin.router, users.router)
    return _dispatcher
