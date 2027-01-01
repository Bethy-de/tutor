"""Private conversations with parents and teachers.

Forms are a list of steps; the current step index and answers live in bot_sessions.
"""
import io
import secrets
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import normalize_phone
from app.database.session import SessionLocal
from app.models import (
    ApplicationStatus as A, Job, Neighborhood, ParentProfile, ParentRequest, Role, SubCity,
    TeacherApplication, User,
)
from app.services import accounts, files, workflow
from app.services.errors import DomainError
from app.telegram import state
from app.telegram.render import contact_text, etb, job_lines, kb

router = Router(name="users")
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")


def menu(user: User | None) -> ReplyKeyboardMarkup:
    if user and user.role == Role.PARENT:
        rows = [["🔎 Find a Teacher", "📋 My requests"], ["🌐 Web dashboard"]]
    elif user and user.role == Role.TEACHER:
        rows = [["💼 Browse jobs", "📨 My applications"], ["👤 Update profile", "🌐 Web dashboard"]]
    else:
        rows = [["🔎 Find a Teacher"], ["🧑‍🏫 I am a teacher"]]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in r] for r in rows],
                               resize_keyboard=True)


def who(db: Session, tg_id: int) -> User | None:
    user = db.scalar(select(User).where(User.telegram_id == tg_id))
    return user if user and user.is_active else None


# ---------------------------------------------------------------- form definitions

PARENT_STEPS = ["contact", "full_name", "children", "days_per_week", "hours_per_day", "hourly_rate",
                "sub_city", "neighborhood", "gps", "confirm"]
TEACHER_STEPS = ["contact", "full_name", "gender", "age", "qualification", "institution", "field_of_study",
                 "experience", "subjects", "residential_area", "photo", "cv"]
QUESTIONS = {
    "contact": "Please share your phone number using the button below.",
    "full_name": "What is your full name?",
    "children": "How many children need tutoring?",
    "days_per_week": "How many days per week? (1-7)",
    "hours_per_day": "How many hours per day? (e.g. 2 or 1.5)",
    "hourly_rate": "What will you pay per hour, in ETB?",
    "sub_city": "Choose your sub-city (Kifle Ketema):",
    "neighborhood": "Choose your neighborhood:",
    "gps": "Now share your <b>home location</b>. Use the button, or tap 📎 → Location to pick a point on the map. "
           "It is never published.",
    "gender": "Your gender?",
    "age": "Your age?",
    "qualification": "Your highest educational qualification?",
    "institution": "Which university or institution?",
    "field_of_study": "Department or field of study?",
    "experience": "Describe your teaching experience.",
    "subjects": "Which subjects can you teach?",
    "residential_area": "Which area do you live in?",
    "photo": "Send a profile picture (as a photo).",
    "cv": "Send your CV (PDF or image), or type <b>skip</b>.",
}


def reply_buttons(*buttons: KeyboardButton) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[b] for b in buttons] + [[KeyboardButton(text="Cancel")]],
                               resize_keyboard=True, one_time_keyboard=True)


async def ask(message: Message, db: Session, step: str, data: dict):
    markup = reply_buttons()
    if step == "contact":
        markup = reply_buttons(KeyboardButton(text="📱 Share my phone number", request_contact=True))
    elif step == "gps":
        markup = reply_buttons(KeyboardButton(text="📍 Send my current location", request_location=True))
    elif step == "gender":
        markup = reply_buttons(*[KeyboardButton(text=t) for t in ("Female", "Male", "Prefer not to say")])
    elif step == "sub_city":
        cities = db.scalars(select(SubCity).where(SubCity.is_active).order_by(SubCity.name)).all()
        markup = kb(*[[(c.name, f"f:city:{c.id}") for c in cities[i:i + 2]] for i in range(0, len(cities), 2)])
    elif step == "neighborhood":
        hoods = db.scalars(select(Neighborhood).where(
            Neighborhood.sub_city_id == data["sub_city"], Neighborhood.is_active).order_by(Neighborhood.name)).all()
        rows = [[(h.name, f"f:hood:{h.id}") for h in hoods[i:i + 2]] for i in range(0, len(hoods), 2)]
        markup = kb(*rows, [("⬅️ Change sub-city", "f:back:0")])
    elif step == "confirm":
        hood = db.get(Neighborhood, data["neighborhood"])
        monthly = float(data["hourly_rate"]) * float(data["hours_per_day"]) * data["days_per_week"] * 4
        await message.answer("Location saved.", reply_markup=ReplyKeyboardRemove())
        return await message.answer(
            "<b>Please check your request</b>\n\n"
            f"Name: {escape(data['full_name'])}\nPhone: {data['phone']}\nChildren: {data['children']}\n"
            f"Days per week: {data['days_per_week']}\nHours per day: {float(data['hours_per_day']):g}\n"
            f"Hourly payment: {etb(float(data['hourly_rate']))}\nEstimated monthly: {etb(monthly)}\n"
            f"Location: {escape(hood.sub_city.name)} → {escape(hood.name)}\nHome location: ✔️ saved (private)",
            reply_markup=kb([("✅ Submit", "f:submit:0"), ("✖️ Cancel", "f:cancel:0")]))
    await message.answer(QUESTIONS[step], reply_markup=markup)


async def start_form(message: Message, db: Session, tg_id: int, role: Role, pending_job: int | None = None):
    user = who(db, tg_id)
    wanted = "parent" if role == Role.PARENT else "teacher"
    if user and user.role != role:
        return await message.answer(f"This Telegram account is registered as a {user.role.value.lower()}, "
                                    f"so it cannot be used as a {wanted}.", reply_markup=menu(user))
    steps = PARENT_STEPS if role == Role.PARENT else TEACHER_STEPS
    data = {"pending_job": pending_job, "key": secrets.token_hex(16)}
    index = 0
    if user:
        data["phone"] = user.phone
        index = 1
    state.put(db, message.chat.id, tg_id, f"form:{role.value}:{index}", data)
    await ask(message, db, steps[index], data)


async def advance(message: Message, db: Session, tg_id: int, role: Role, index: int, data: dict, bot: Bot):
    steps = PARENT_STEPS if role == Role.PARENT else TEACHER_STEPS
    index += 1
    if index == len(steps):  # only the teacher form ends here; parents confirm with a button
        return await finish_teacher(message, db, tg_id, data)
    state.put(db, message.chat.id, tg_id, f"form:{role.value}:{index}", data)
    await ask(message, db, steps[index], data)


async def finish_teacher(message: Message, db: Session, tg_id: int, data: dict):
    try:
        user = accounts.telegram_user(db, tg_id, Role.TEACHER, data["phone"], data["full_name"])
        user.full_name = data["full_name"]
        accounts.save_teacher_profile(db, user, data)
    except DomainError as e:
        db.rollback()
        return await message.answer(f"⚠️ {escape(e.message)}")
    state.clear(db, message.chat.id, tg_id)
    await message.answer("✅ Your teacher profile is saved.", reply_markup=menu(user))
    if data.get("pending_job"):
        await show_job(message, db, data["pending_job"])


async def show_job(message: Message, db: Session, job_id: int):
    job = db.get(Job, job_id)
    if not job or job.status not in workflow.OPEN_FOR_APPLICATIONS:
        return await message.answer("Sorry, this job is no longer available.")
    await message.answer(
        f"{job_lines(job)}\n\nMonthly payment: {etb(job.monthly_payment)}\n"
        f"Platform commission (paid once, after approval): <b>{etb(job.commission_amount)}</b>\n"
        f"You keep from the first month: {etb(job.teacher_amount)}",
        reply_markup=kb([("✅ Confirm application", f"t:apply:{job.id}")]))


# ---------------------------------------------------------------- commands and menu

@router.message(CommandStart())
async def start(message: Message, command: CommandObject):
    tg_id, payload = message.from_user.id, command.args or ""
    with SessionLocal() as db:
        state.clear(db, message.chat.id, tg_id)
        if payload.startswith("link_"):
            user = accounts.consume_link_token(db, payload[5:])
            if not user:
                return await message.answer("That link has expired. Create a new one on the website.")
            try:
                accounts.link_telegram(db, user, tg_id)
            except DomainError as e:
                db.rollback()
                return await message.answer(escape(e.message))
            return await message.answer("✅ Telegram linked to your account.", reply_markup=menu(user))
        user = who(db, tg_id)
        if payload.startswith("apply_") and payload[6:].isdigit() and len(payload) < 16:
            job_id = int(payload[6:])
            if user and user.role == Role.TEACHER and user.teacher_profile:
                return await show_job(message, db, job_id)
            await message.answer("To apply, first complete your teacher profile.")
            return await start_form(message, db, tg_id, Role.TEACHER, pending_job=job_id)
        await message.answer("Selam! 👋 Find a home tutor in Addis Ababa, or find tutoring work.",
                             reply_markup=menu(user))


@router.message(Command("cancel"))
@router.message(F.text == "Cancel")
async def cancel(message: Message):
    with SessionLocal() as db:
        state.clear(db, message.chat.id, message.from_user.id)
        await message.answer("Cancelled.", reply_markup=menu(who(db, message.from_user.id)))


@router.message(F.text == "🔎 Find a Teacher")
async def find_teacher(message: Message):
    with SessionLocal() as db:
        await start_form(message, db, message.from_user.id, Role.PARENT)


@router.message(F.text.in_({"🧑‍🏫 I am a teacher", "👤 Update profile"}))
async def teacher_register(message: Message):
    with SessionLocal() as db:
        await start_form(message, db, message.from_user.id, Role.TEACHER)


@router.message(F.text == "📋 My requests")
async def my_requests(message: Message):
    with SessionLocal() as db:
        user = who(db, message.from_user.id)
        rows = db.scalars(select(ParentRequest).join(ParentProfile, ParentProfile.id == ParentRequest.parent_id)
                          .where(ParentProfile.user_id == (user.id if user else 0))
                          .order_by(ParentRequest.id.desc()).limit(10)).all()
        if not rows:
            return await message.answer("You have no requests yet.")
        await message.answer("\n".join(
            f"<b>{r.job.code}</b>: request {r.status.value.replace('_', ' ').lower()}, "
            f"job {r.job.status.value.replace('_', ' ').lower()}" for r in rows))


@router.message(F.text == "💼 Browse jobs")
async def browse(message: Message):
    with SessionLocal() as db:
        jobs = db.scalars(select(Job).where(Job.status.in_(workflow.OPEN_FOR_APPLICATIONS))
                          .order_by(Job.published_at.desc()).limit(5)).all()
        if not jobs:
            return await message.answer("There are no open jobs right now.")
        for job in jobs:
            await message.answer(job_lines(job), reply_markup=kb([("View and apply", f"t:view:{job.id}")]))
        await message.answer("To search by location, pay or schedule, use 🌐 Web dashboard.")


@router.message(F.text == "📨 My applications")
async def my_applications(message: Message):
    with SessionLocal() as db:
        user = who(db, message.from_user.id)
        if not user or not user.teacher_profile:
            return await message.answer("Complete your teacher profile first.")
        rows = db.scalars(select(TeacherApplication)
                          .where(TeacherApplication.teacher_id == user.teacher_profile.id)
                          .order_by(TeacherApplication.id.desc()).limit(10)).all()
        if not rows:
            return await message.answer("You have not applied for any job yet.")
        for a in rows:
            buttons = None
            if a.status == A.PAYMENT_PENDING:
                buttons = kb([("📤 Upload screenshot", f"t:pay:{a.id}")])
            elif a.status == A.PENDING_ADMIN_APPROVAL and a.info_request and not a.info_response:
                buttons = kb([("✍️ Reply", f"t:answer:{a.id}")])
            elif a.status == A.PAYMENT_VERIFIED:
                buttons = kb([("📍 Parent details", f"t:contact:{a.id}")])
            payment = f"\nPayment: {a.payments[-1].status.value.lower()}" if a.payments else ""
            await message.answer(f"<b>{a.job.code}</b>: {a.status.value.replace('_', ' ').lower()}{payment}",
                                 reply_markup=buttons)


@router.message(F.text == "🌐 Web dashboard")
async def web(message: Message):
    with SessionLocal() as db:
        user = who(db, message.from_user.id)
        if not user:
            return await message.answer("Register first.")
        url = f"{get_settings().public_web_url.rstrip('/')}/telegram-login#{accounts.issue_link_token(db, user, 10)}"
    await message.answer(f"Your one-time sign-in link (valid 10 minutes, do not forward it):\n{url}",
                         protect_content=True, disable_web_page_preview=True)


# ---------------------------------------------------------------- inline buttons

@router.callback_query(F.data.regexp(r"^f:(city|hood|back|submit|cancel):\d{1,9}$"))
async def form_button(cb: CallbackQuery, bot: Bot):
    _, action, raw = cb.data.split(":")
    tg_id, message = cb.from_user.id, cb.message
    with SessionLocal() as db:
        name, data = state.get(db, message.chat.id, tg_id)
        if not name or not name.startswith("form:PARENT:"):
            return await cb.answer("This form has expired. Start again.", show_alert=True)
        step = PARENT_STEPS[int(name.rsplit(":", 1)[1])]
        await cb.answer()
        if action == "cancel":
            state.clear(db, message.chat.id, tg_id)
            return await message.answer("Cancelled.", reply_markup=menu(who(db, tg_id)))
        if action == "city" and step == "sub_city":
            data["sub_city"] = int(raw)
            return await advance(message, db, tg_id, Role.PARENT, PARENT_STEPS.index("sub_city"), data, bot)
        if action == "back" and step == "neighborhood":
            index = PARENT_STEPS.index("sub_city")
            state.put(db, message.chat.id, tg_id, f"form:PARENT:{index}", data)
            return await ask(message, db, "sub_city", data)
        if action == "hood" and step == "neighborhood":
            hood = db.get(Neighborhood, int(raw))
            if not hood or hood.sub_city_id != data["sub_city"]:
                return
            data["neighborhood"] = hood.id
            return await advance(message, db, tg_id, Role.PARENT, PARENT_STEPS.index("neighborhood"), data, bot)
        if action == "submit" and step == "confirm":
            try:
                user = accounts.telegram_user(db, tg_id, Role.PARENT, data["phone"], data["full_name"])
                req = workflow.create_request(
                    db, user, full_name=data["full_name"], phone=data["phone"], children=data["children"],
                    days_per_week=data["days_per_week"], hours_per_day=data["hours_per_day"],
                    hourly_rate=data["hourly_rate"], neighborhood_id=data["neighborhood"],
                    latitude=data["latitude"], longitude=data["longitude"], idempotency_key=data["key"])
            except DomainError as e:
                db.rollback()
                return await message.answer(f"⚠️ {escape(e.message)}")
            code = req.job.code
            state.clear(db, message.chat.id, tg_id)
            await message.edit_reply_markup(reply_markup=None)
            await message.answer(f"Submitted. Your job ID is <b>{code}</b>.", reply_markup=menu(user))


@router.callback_query(F.data.regexp(r"^t:(view|apply|pay|answer|contact):\d{1,9}$"))
async def teacher_button(cb: CallbackQuery):
    _, action, raw = cb.data.split(":")
    ident, tg_id, message = int(raw), cb.from_user.id, cb.message
    with SessionLocal() as db:
        user = who(db, tg_id)
        if not user or user.role != Role.TEACHER or not user.teacher_profile:
            return await cb.answer("Complete your teacher profile first.", show_alert=True)
        await cb.answer()
        if action == "view":
            return await show_job(message, db, ident)
        if action == "apply":
            try:
                workflow.apply_for_job(db, user, ident)
            except DomainError as e:
                db.rollback()
                return await message.answer(f"⚠️ {escape(e.message)}")
            await message.edit_reply_markup(reply_markup=None)
            return await message.answer("✅ Application sent. An administrator will review it.")
        app = db.get(TeacherApplication, ident)
        if not app or app.teacher.user_id != user.id:  # never act on another teacher's record
            return await message.answer("Application not found.")
        if action == "pay" and app.status == A.PAYMENT_PENDING:
            state.put(db, message.chat.id, tg_id, "payment", {"application": app.id})
            return await message.answer(f"Send the payment screenshot for {app.job.code} "
                                        f"({etb(app.commission_amount)}) as a photo.")
        if action == "answer" and app.info_request and app.status == A.PENDING_ADMIN_APPROVAL:
            state.put(db, message.chat.id, tg_id, "answer", {"application": app.id})
            return await message.answer("Type your answer.")
        if action == "contact" and app.status == A.PAYMENT_VERIFIED and app.job.assigned_application_id == app.id:
            return await message.answer(contact_text(app)[0], protect_content=True)
        await message.answer("That action is no longer available.")


# ---------------------------------------------------------------- free input

async def download(bot: Bot, file_id: str, size: int | None) -> bytes:
    if size and size > get_settings().max_upload_mb * 1024 * 1024:
        raise DomainError(f"File is larger than {get_settings().max_upload_mb} MB")
    buffer = io.BytesIO()
    await bot.download(file_id, destination=buffer)
    return buffer.getvalue()


@router.message()
async def answer(message: Message, bot: Bot):
    tg_id, text = message.from_user.id, (message.text or "").strip()
    with SessionLocal() as db:
        name, data = state.get(db, message.chat.id, tg_id)
        user = who(db, tg_id)
        image = message.photo[-1] if message.photo else None

        if image and name != "payment" and not (name or "").startswith("form:") and user and user.teacher_profile:
            # A screenshot sent without pressing the button: accept it only if unambiguous.
            waiting = db.scalars(select(TeacherApplication).where(
                TeacherApplication.teacher_id == user.teacher_profile.id,
                TeacherApplication.status == A.PAYMENT_PENDING)).all()
            if len(waiting) == 1:
                name, data = "payment", {"application": waiting[0].id}
        try:
            if name == "payment":
                if not image:
                    return await message.answer("Please send the screenshot as a photo.")
                raw = await download(bot, image.file_id, image.file_size)
                workflow.submit_payment(db, user, data["application"], raw)
                return state.clear(db, message.chat.id, tg_id)
            if name == "answer":
                workflow.answer_info(db, user, data["application"], text)
                state.clear(db, message.chat.id, tg_id)
                return await message.answer("Thank you. Your answer was sent.")
            if not name or not name.startswith("form:"):
                return await message.answer("Choose an option from the menu.", reply_markup=menu(user))

            _, role_name, index = name.split(":")
            role, index = Role(role_name), int(index)
            step = (PARENT_STEPS if role == Role.PARENT else TEACHER_STEPS)[index]

            if step == "contact":
                c = message.contact
                if not c or c.user_id != tg_id:  # must be the sender's own, Telegram-verified number
                    return await message.answer("Please use the button to share your own number.")
                data["phone"] = normalize_phone(c.phone_number)
            elif step == "gps":
                if not message.location:
                    return await message.answer("Please send a location.")
                lat, lng = message.location.latitude, message.location.longitude
                if not (8.8 <= lat <= 9.15 and 38.6 <= lng <= 38.95):
                    return await message.answer("That point is outside Addis Ababa. Pick your home on the map.")
                data["latitude"], data["longitude"] = lat, lng
            elif step == "photo":
                if not image:
                    return await message.answer("Please send a photo.")
                data["photo_file"] = files.save_image(await download(bot, image.file_id, image.file_size))[0]
            elif step == "cv":
                doc = message.document or image
                if doc:
                    data["cv_file"] = files.save_document(await download(bot, doc.file_id, doc.file_size))
                elif text.lower() != "skip":
                    return await message.answer("Send a PDF or image, or type skip.")
            elif step in ("sub_city", "neighborhood", "confirm"):
                return await message.answer("Please use the buttons above.")
            else:
                if not text:
                    return await message.answer("Please type your answer.")
                if step in ("children", "days_per_week", "age"):
                    low, high = {"children": (1, 10), "days_per_week": (1, 7), "age": (18, 80)}[step]
                    if not (text.isdigit() and len(text) < 4 and low <= int(text) <= high):
                        return await message.answer(f"Enter a number from {low} to {high}.")
                    data[step] = int(text)
                elif step in ("hours_per_day", "hourly_rate"):
                    low, high = (0.5, 8) if step == "hours_per_day" else (50, 10000)
                    try:
                        value = float(text.replace(",", ""))
                    except ValueError:
                        value = 0
                    if not low <= value <= high or (step == "hours_per_day" and value * 2 % 1):
                        return await message.answer(f"Enter a number from {low} to {high:,}.")
                    data[step] = str(value)
                else:
                    limits = {"full_name": 120, "gender": 20, "qualification": 120, "institution": 160,
                              "field_of_study": 160, "subjects": 400, "residential_area": 160}
                    if len(text) > limits.get(step, 2000) or (step == "full_name" and len(text) < 3):
                        return await message.answer("That answer is too short or too long. Try again.")
                    data[step] = text
            await advance(message, db, tg_id, role, index, data, bot)
        except (DomainError, ValueError) as e:
            db.rollback()
            await message.answer(f"⚠️ {escape(str(e))}")
