"""Turns an outbox row into Telegram calls, using the database state at the time of sending."""
from html import escape

from aiogram import Bot
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    ApplicationStatus as A, Job, JobStatus as J, ParentRequest, PaymentRecord, PaymentStatus as P,
    RequestStatus as R, TeacherApplication, TelegramMessage,
)
from app.services import files
from app.services.workflow import OPEN_FOR_APPLICATIONS


class NotConfigured(Exception):
    pass


class Skip(Exception):
    """The message is no longer appropriate (state moved on, or the user has no Telegram)."""


def etb(v) -> str:
    return f"{v:,.2f}".removesuffix(".00") + " ETB"


def kb(*rows: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, url=d) if d.startswith("http") else
         InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


def job_lines(job: Job) -> str:
    r = job.request
    return (f"Job ID: <b>{job.code}</b>\n"
            f"Location: {escape(r.neighborhood.sub_city.name)} → {escape(r.neighborhood.name)}\n"
            f"Children: {r.children}\nDays per week: {job.days_per_week}\n"
            f"Hours per day: {float(job.hours_per_day):g}\nHourly payment: {etb(job.hourly_rate)}")


def channel_text(job: Job) -> str:
    return (f"📚 <b>NEW HOME TUTORING OPPORTUNITY</b>\n\n{job_lines(job)}\n\n"
            "Interested teachers can apply through our Telegram bot.")


def apply_keyboard(job: Job) -> InlineKeyboardMarkup:
    user = get_settings().telegram_bot_username
    if not user:
        raise NotConfigured("TELEGRAM_BOT_USERNAME is not set")
    return kb([("✅ APPLY FOR THIS JOB", f"https://t.me/{user}?start=apply_{job.id}")])


def closed_text(job: Job) -> str:
    why = ("This job has already been assigned to a teacher."
           if job.status in (J.ASSIGNED, J.CLOSED) else "This job is no longer available.")
    return f"🔒 <b>JOB CLOSED</b>\n\nJob ID: {job.code}\n{why}"


def admin_chat() -> str:
    chat = get_settings().telegram_admin_group_id
    if not chat:
        raise NotConfigured("TELEGRAM_ADMIN_GROUP_ID is not set")
    return chat


def channel_chat() -> str:
    chat = get_settings().telegram_channel_id
    if not chat:
        raise NotConfigured("TELEGRAM_CHANNEL_ID is not set")
    return chat


async def private(bot: Bot, user, text: str, **kw):
    if not user.telegram_id:
        raise Skip("User has not linked Telegram")
    await bot.send_message(user.telegram_id, text, **kw)


# ---------------------------------------------------------------- admin group

async def admin_new_request(bot, db, ref):
    r = db.get(ParentRequest, ref)
    if r.status != R.PENDING_ADMIN_APPROVAL:
        raise Skip("Already reviewed")
    await bot.send_message(
        admin_chat(),
        f"🆕 <b>NEW PARENT REQUEST</b>\n\n{job_lines(r.job)}\nParent: {escape(r.contact_name)}\n"
        f"Phone: {escape(r.contact_phone)}\n\nThe home location is on the private dashboard.",
        reply_markup=kb([("✅ APPROVE", f"req:ok:{r.id}"), ("❌ REJECT", f"req:no:{r.id}")]))


def teacher_block(app: TeacherApplication) -> str:
    t = app.teacher
    return (f"Teacher: {escape(t.user.full_name)} ({t.age})\nPhone: {escape(t.user.phone or '-')}\n"
            f"Qualification: {escape(t.qualification)}, {escape(t.field_of_study)}\n"
            f"Institution: {escape(t.institution)}\nSubjects: {escape(t.subjects)}\n"
            f"Experience: {escape(t.experience[:500])}\nArea: {escape(t.residential_area)}")


def application_keyboard(app_id: int) -> InlineKeyboardMarkup:
    return kb([("✅ APPROVE", f"app:ok:{app_id}"), ("❌ REJECT", f"app:no:{app_id}")],
              [("❓ REQUEST INFO", f"app:info:{app_id}")])


async def admin_new_application(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.status != A.PENDING_ADMIN_APPROVAL:
        raise Skip("Already reviewed")
    note = f"\nNote: {escape(a.cover_note[:500])}" if a.cover_note else ""
    await bot.send_message(admin_chat(), f"🧑‍🏫 <b>NEW TEACHER APPLICATION</b>\n\nJob ID: {a.job.code}\n"
                                         f"{teacher_block(a)}{note}", reply_markup=application_keyboard(a.id))


async def admin_info_answer(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.status != A.PENDING_ADMIN_APPROVAL or not a.info_response:
        raise Skip("No longer pending")
    await bot.send_message(
        admin_chat(), f"💬 <b>TEACHER REPLIED</b> ({a.job.code}, {escape(a.teacher.user.full_name)})\n\n"
                      f"Asked: {escape(a.info_request or '')}\nAnswer: {escape(a.info_response)}",
        reply_markup=application_keyboard(a.id))


async def admin_bank_release(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.status != A.APPROVED:
        raise Skip("Already handled")
    await bot.send_message(
        admin_chat(), f"🏦 <b>RELEASE BANK DETAILS?</b>\n\nJob ID: {a.job.code}\n"
                      f"Teacher: {escape(a.teacher.user.full_name)}\nCommission: <b>{etb(a.commission_amount)}</b>",
        reply_markup=kb([("✅ APPROVE RELEASE", f"bank:ok:{a.id}"), ("❌ REJECT", f"bank:no:{a.id}")]))


async def admin_payment(bot, db, ref):
    p = db.get(PaymentRecord, ref)
    if p.status != P.SUBMITTED:
        raise Skip("Already processed")
    a = p.application
    await bot.send_photo(
        admin_chat(), FSInputFile(files.path_of(p.screenshot_file)),
        caption=(f"💳 <b>PAYMENT VERIFICATION</b>\n\nTeacher: {escape(a.teacher.user.full_name)}\n"
                 f"Job ID: {a.job.code}\nExpected amount: <b>{etb(p.expected_amount)}</b>\n\n"
                 "⚠️ A screenshot is not proof. Check the bank's own record before verifying."),
        reply_markup=kb([("✅ VERIFY PAYMENT", f"pay:ok:{p.id}"), ("❌ REJECT PAYMENT", f"pay:no:{p.id}")]))


# ---------------------------------------------------------------- channel

async def channel_post(bot, db, ref):
    job = db.scalar(select(Job).where(Job.id == ref).with_for_update())
    if job.status not in OPEN_FOR_APPLICATIONS:
        raise Skip("Job is no longer open")
    if not db.scalar(select(TelegramMessage.id).where(TelegramMessage.job_id == job.id,
                                                      TelegramMessage.purpose == "channel")):
        msg = await bot.send_message(channel_chat(), channel_text(job), reply_markup=apply_keyboard(job))
        db.add(TelegramMessage(job_id=job.id, purpose="channel", chat_id=channel_chat(),
                               message_id=msg.message_id))
    if job.request.status == R.APPROVED:
        job.request.status = R.PUBLISHED


async def channel_close(bot, db, ref):
    job = db.scalar(select(Job).where(Job.id == ref).with_for_update())
    post = db.scalar(select(TelegramMessage).where(TelegramMessage.job_id == job.id,
                                                   TelegramMessage.purpose == "channel"))
    if not post:
        raise Skip("The job was never posted")
    await bot.edit_message_text(closed_text(job), chat_id=post.chat_id, message_id=post.message_id,
                                reply_markup=None)


# ---------------------------------------------------------------- parents

async def parent_received(bot, db, ref):
    r = db.get(ParentRequest, ref)
    await private(bot, r.parent.user, f"✅ We received your request <b>{r.job.code}</b>. "
                                      "An administrator will review it shortly.")


async def parent_approved(bot, db, ref):
    r = db.get(ParentRequest, ref)
    await private(bot, r.parent.user, f"🎉 Your request <b>{r.job.code}</b> was approved. We are now looking "
                                      "for a teacher. Your phone and home location stay private.")


async def parent_rejected(bot, db, ref):
    r = db.get(ParentRequest, ref)
    await private(bot, r.parent.user, f"We could not approve your request <b>{r.job.code}</b>. "
                                      "Please contact support or submit a corrected request.")


async def parent_assigned(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.job.assigned_application_id != a.id:
        raise Skip("Not assigned")
    t = a.teacher
    await private(bot, a.job.request.parent.user,
                  f"👩‍🏫 A teacher has been assigned to <b>{a.job.code}</b>.\n\n"
                  f"Name: {escape(t.user.full_name)}\nPhone: {escape(t.user.phone or '-')}\n"
                  f"Qualification: {escape(t.qualification)}\nSubjects: {escape(t.subjects)}",
                  protect_content=True)


# ---------------------------------------------------------------- teachers

async def teacher_approved(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.status == A.REJECTED:
        raise Skip("Withdrawn")
    await private(bot, a.teacher.user, f"✅ Your application for <b>{a.job.code}</b> was approved. "
                                       "Payment details will follow after an admin releases them.")


async def teacher_rejected(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    reason = f"\nReason: {escape(a.rejection_reason)}" if a.rejection_reason else ""
    await private(bot, a.teacher.user, f"Your application for <b>{a.job.code}</b> was not accepted.{reason}")


async def teacher_info_request(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.status != A.PENDING_ADMIN_APPROVAL or not a.info_request:
        raise Skip("No longer pending")
    await private(bot, a.teacher.user, f"❓ More information is needed for <b>{a.job.code}</b>:\n\n"
                                       f"{escape(a.info_request)}",
                  reply_markup=kb([("✍️ Reply", f"t:answer:{a.id}")]))


async def teacher_bank_details(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    if a.status != A.PAYMENT_PENDING:
        raise Skip("Payment is no longer pending")
    b = a.bank_account
    await private(
        bot, a.teacher.user,
        f"🏦 <b>Payment details for {a.job.code}</b>\n\nBank: {escape(b.bank_name)}\n"
        f"Account holder: {escape(b.holder_name)}\nAccount number: <code>{escape(b.account_number)}</code>\n"
        f"Amount: <b>{etb(a.commission_amount)}</b>\n\n{escape(b.instructions)}\n\n"
        "After paying, send the screenshot here as a photo.",
        reply_markup=kb([("📤 Upload screenshot", f"t:pay:{a.id}")]), protect_content=True)


async def teacher_payment_received(bot, db, ref):
    p = db.get(PaymentRecord, ref)
    await private(bot, p.application.teacher.user,
                  "📨 Screenshot received. An administrator will check it against the bank record.")


async def teacher_payment_rejected(bot, db, ref):
    p = db.get(PaymentRecord, ref)
    a = p.application
    if a.status != A.PAYMENT_PENDING:
        raise Skip("Payment is no longer pending")
    await private(bot, a.teacher.user, f"❌ Payment for <b>{a.job.code}</b> was not verified.\n"
                                       f"Reason: {escape(p.rejection_reason or '')}",
                  reply_markup=kb([("📤 Upload a new screenshot", f"t:pay:{a.id}")]))


def contact_text(a: TeacherApplication) -> tuple[str, float, float]:
    r = a.job.request
    lat, lng = float(r.latitude_enc), float(r.longitude_enc)
    return (f"🔓 <b>You are assigned to {a.job.code}</b>\n\nParent: {escape(r.contact_name)}\n"
            f"Phone: {escape(r.contact_phone)}\n\n{job_lines(a.job)}\n"
            f"Monthly payment: {etb(a.job.monthly_payment)}\n\n"
            f"Map: https://www.google.com/maps?q={lat},{lng}\n\n"
            "This information is private. Do not share it."), lat, lng


async def teacher_contact_release(bot, db, ref):
    a = db.get(TeacherApplication, ref)
    # Last gate before private data leaves the system.
    if (a.job.assigned_application_id != a.id or a.status != A.PAYMENT_VERIFIED
            or a.job.status not in (J.ASSIGNED, J.CLOSED)):
        raise Skip("Teacher is not the assigned teacher")
    text, lat, lng = contact_text(a)
    await private(bot, a.teacher.user, text, protect_content=True)
    await bot.send_location(a.teacher.user.telegram_id, latitude=lat, longitude=lng, protect_content=True)


RENDERERS = {f.__name__: f for f in (
    admin_new_request, admin_new_application, admin_info_answer, admin_bank_release, admin_payment,
    channel_post, channel_close, parent_received, parent_approved, parent_rejected, parent_assigned,
    teacher_approved, teacher_rejected, teacher_info_request, teacher_bank_details,
    teacher_payment_received, teacher_payment_rejected, teacher_contact_release)}
