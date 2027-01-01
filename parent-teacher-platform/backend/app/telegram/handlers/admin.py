"""Buttons in the private admin group.

A callback is only a hint about what was pressed. Authorisation = sender id in
ADMIN_TELEGRAM_IDS *and* the chat is the configured admin group; the workflow then
re-reads the current status under a row lock.
"""
from html import escape

from aiogram import F, Router
from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, ForceReply, Message

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.services import workflow
from app.services.errors import DomainError
from app.services.notify import audit
from app.telegram import state

router = Router(name="admin")


class AdminGroup(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        msg = event.message if isinstance(event, CallbackQuery) else event
        return bool(msg) and str(msg.chat.id) == get_settings().telegram_admin_group_id


def actor(tg_id: int) -> workflow.Actor:
    return workflow.Actor(f"tg:{tg_id}", tg_id in get_settings().admin_ids)


PROMPTS = {
    ("req", "no"): "Internal reason for rejecting this request (or send - to skip).",
    ("app", "no"): "Reason for rejecting this application (the teacher will see it; - to skip).",
    ("app", "info"): "What information do you need from the teacher?",
    ("bank", "no"): "Reason for refusing bank release (the teacher will see it; - to skip).",
    ("pay", "no"): "Why is the payment rejected? The teacher will see this.",
    ("pay", "ok"): "Check the bank's own record, then reply with the transaction reference shown there.",
}
DIRECT = {
    ("req", "ok"): lambda db, a, i: workflow.review_request(db, a, i, True),
    ("app", "ok"): workflow.approve_application,
    ("bank", "ok"): workflow.release_bank_details,
}


@router.callback_query(F.data.regexp(r"^(req|app|bank|pay):(ok|no|info):\d{1,9}$"))
async def button(cb: CallbackQuery):
    kind, verb, raw = cb.data.split(":")
    ident, tg_id = int(raw), cb.from_user.id
    with SessionLocal() as db:
        in_group = cb.message and str(cb.message.chat.id) == get_settings().telegram_admin_group_id
        if not in_group or tg_id not in get_settings().admin_ids:
            audit(db, f"tg:{tg_id}", "telegram.unauthorized_action", kind, ident, verb=verb)
            db.commit()
            return await cb.answer("You are not authorised to do this.", show_alert=True)
        if (kind, verb) in DIRECT:
            try:
                DIRECT[(kind, verb)](db, actor(tg_id), ident)
            except DomainError as e:
                db.rollback()
                return await cb.answer(e.message[:190], show_alert=True)
            await cb.answer("Done")
            await cb.message.edit_reply_markup(reply_markup=None)
            return await cb.message.reply(f"✔️ Approved by {escape(cb.from_user.full_name)}")
        if (kind, verb) in PROMPTS:
            who = f'<a href="tg://user?id={tg_id}">{escape(cb.from_user.full_name)}</a>'
            sent = await cb.message.reply(f"{who}: {PROMPTS[(kind, verb)]}",
                                          reply_markup=ForceReply(selective=True))
            state.put(db, cb.message.chat.id, tg_id, "admin_reply",
                      {"kind": kind, "verb": verb, "id": ident, "prompt": sent.message_id})
            return await cb.answer()
    await cb.answer("Unknown action")


@router.message(AdminGroup(), F.text, F.reply_to_message)
async def reply(message: Message):
    tg_id = message.from_user.id
    if tg_id not in get_settings().admin_ids:
        return
    with SessionLocal() as db:
        name, data = state.get(db, message.chat.id, tg_id)
        if name != "admin_reply" or message.reply_to_message.message_id != data["prompt"]:
            return
        kind, verb, ident = data["kind"], data["verb"], data["id"]
        text = "" if message.text.strip() == "-" else message.text.strip()
        a = actor(tg_id)
        try:
            if kind == "req":
                workflow.review_request(db, a, ident, False, text)
            elif kind in ("app", "bank") and verb == "no":
                workflow.reject_application(db, a, ident, text)
            elif kind == "app":
                workflow.request_info(db, a, ident, text)
            elif verb == "no":
                workflow.reject_payment(db, a, ident, text)
            else:
                workflow.verify_payment(db, a, ident, text)
        except DomainError as e:
            db.rollback()
            return await message.reply(f"⚠️ {escape(e.message)}\nReply to my question again to retry.")
        state.clear(db, message.chat.id, tg_id)
    await message.reply("✔️ Recorded.")


@router.message(AdminGroup())
async def ignore_group_chatter(message: Message):
    return
