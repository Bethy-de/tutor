"""The whole journey through the real dispatcher and worker, with a fake Telegram on the other end."""
import asyncio
import itertools
import json
from datetime import datetime, timezone

from aiogram.types import Update
from sqlalchemy import select

from app.models import (
    ApplicationStatus as A, BotSession, Job, JobStatus as J, ParentRequest, RequestStatus as R, TeacherApplication,
    TelegramNotification,
)
from app.telegram.bot import dispatcher, make_bot
from app.telegram.worker import drain
from tests.conftest import FakeTelegram, png

PARENT, TEACHER, ADMIN_ID, INTRUDER = 500, 600, 900, 666
GROUP, CHANNEL = -100222, -100111
ids = itertools.count(1)


class Sim:
    def __init__(self):
        self.tg = FakeTelegram()
        self.bot = make_bot(session=self.tg)

    def _feed(self, **payload):
        update = Update.model_validate({"update_id": next(ids), **payload}, context={"bot": self.bot})

        async def run():
            await dispatcher().feed_update(self.bot, update)
            await drain(self.bot)

        asyncio.run(run())

    @staticmethod
    def _user(uid):
        return {"id": uid, "is_bot": False, "first_name": f"U{uid}"}

    def _message(self, uid, chat_id, **extra):
        return {"message_id": next(ids), "date": int(datetime.now(timezone.utc).timestamp()),
                "chat": {"id": chat_id, "type": "private" if chat_id > 0 else "supergroup"},
                "from": self._user(uid), **extra}

    def say(self, uid, text=None, chat=None, **extra):
        if text is not None:
            extra["text"] = text
            if text.startswith("/"):
                extra["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        self._feed(message=self._message(uid, chat or uid, **extra))

    def press(self, uid, data, chat=None):
        self._feed(callback_query={"id": str(next(ids)), "from": self._user(uid), "chat_instance": "x",
                                   "data": data, "message": self._message(uid, chat or uid, text="x")})

    def answer_prompt(self, uid, text):
        prompt = [m for m in self.tg.calls if type(m).__name__ == "SendMessage" and "ForceReply" in
                  type(m.reply_markup).__name__][-1]
        index = self.tg.calls.index(prompt)
        sends = [m for m in self.tg.calls[:index + 1] if type(m).__name__.startswith("Send")]
        message_id = 1000 + len(sends) - 1  # FakeTelegram numbers sent messages from 1000
        self.say(uid, text, chat=GROUP, reply_to_message=self._message(1, GROUP, text="?") |
                 {"message_id": message_id})

    def photo(self, uid):
        self.tg.download = png()
        self.say(uid, photo=[{"file_id": "f", "file_unique_id": "u", "width": 40, "height": 40,
                              "file_size": len(self.tg.download)}])


def contact(uid, phone, owner=None):
    return {"contact": {"phone_number": phone, "first_name": "x", "user_id": owner or uid}}


def test_full_journey(db, world):
    sim = Sim()

    # Parent fills the form in the bot.
    sim.say(PARENT, "/start")
    sim.say(PARENT, "🔎 Find a Teacher")
    sim.say(PARENT, **contact(PARENT, "251911223344", owner=1))  # someone else's contact card
    assert "share your own number" in sim.tg.sent_to(PARENT)
    sim.say(PARENT, **contact(PARENT, "251911223344"))
    for answer in ("Abebe Kebede", "2", "5", "2", "300"):
        sim.say(PARENT, answer)
    sim.press(PARENT, f"f:city:{world['city']}")
    sim.press(PARENT, f"f:hood:{world['hood']}")
    sim.say(PARENT, location={"latitude": 9.0012345, "longitude": 38.8012345})
    assert "Please check your request" in sim.tg.sent_to(PARENT)
    stored = json.dumps(db.scalars(select(BotSession)).one().data)
    assert "911223344" not in stored and "9.0012345" not in stored
    sim.press(PARENT, "f:submit:0")
    sim.press(PARENT, "f:submit:0")  # double tap
    req = db.scalars(select(ParentRequest)).one()
    assert "NEW PARENT REQUEST" in sim.tg.sent_to(GROUP)

    # A stranger, and an admin outside the group, cannot approve.
    sim.press(INTRUDER, f"req:ok:{req.id}", chat=GROUP)
    sim.press(ADMIN_ID, f"req:ok:{req.id}", chat=ADMIN_ID)
    db.refresh(req)
    assert req.status == R.PENDING_ADMIN_APPROVAL

    sim.press(ADMIN_ID, f"req:ok:{req.id}", chat=GROUP)
    db.refresh(req)
    assert req.status == R.PUBLISHED
    post = sim.tg.sent_to(CHANNEL)
    assert "NEW HOME TUTORING OPPORTUNITY" in post and "Gerji" in post
    for secret in ("911223344", "9.0012345", "Abebe"):
        assert secret not in post

    # Teacher arrives from the channel's Apply button and registers first.
    sim.say(TEACHER, f"/start apply_{req.job_id}")
    sim.say(TEACHER, **contact(TEACHER, "0922334455"))
    for answer in ("Hana Tesfaye", "Female", "26", "BSc", "AAU", "Maths", "3 years", "Maths, Physics", "Gerji"):
        sim.say(TEACHER, answer)
    sim.photo(TEACHER)
    sim.say(TEACHER, "skip")
    assert "6,000 ETB" in sim.tg.sent_to(TEACHER)
    sim.press(TEACHER, f"t:apply:{req.job_id}")
    app_ = db.scalars(select(TeacherApplication)).one()
    assert "NEW TEACHER APPLICATION" in sim.tg.sent_to(GROUP)

    sim.press(ADMIN_ID, f"app:info:{app_.id}", chat=GROUP)
    sim.answer_prompt(ADMIN_ID, "Which grades have you taught?")
    assert "Which grades" in sim.tg.sent_to(TEACHER)
    sim.press(TEACHER, f"t:answer:{app_.id}")
    sim.say(TEACHER, "Grades 5 to 8")
    assert "Grades 5 to 8" in sim.tg.sent_to(GROUP)

    sim.press(ADMIN_ID, f"app:ok:{app_.id}", chat=GROUP)
    assert "RELEASE BANK DETAILS" in sim.tg.sent_to(GROUP)
    assert "999000111" not in sim.tg.sent_to(TEACHER)
    sim.press(ADMIN_ID, f"bank:ok:{app_.id}", chat=GROUP)
    assert "999000111" in sim.tg.sent_to(TEACHER)

    # Pay, get rejected, pay again.
    sim.press(TEACHER, f"t:pay:{app_.id}")
    sim.photo(TEACHER)
    assert "PAYMENT VERIFICATION" in sim.tg.sent_to(GROUP)
    sim.press(ADMIN_ID, f"pay:no:1", chat=GROUP)
    sim.answer_prompt(ADMIN_ID, "Money not received")
    assert "Money not received" in sim.tg.sent_to(TEACHER)
    sim.press(TEACHER, f"t:pay:{app_.id}")
    sim.photo(TEACHER)
    assert "911223344" not in sim.tg.sent_to(TEACHER)

    sim.press(ADMIN_ID, "pay:ok:2", chat=GROUP)
    sim.answer_prompt(ADMIN_ID, "FT24123456")

    db.refresh(app_)
    job = db.get(Job, req.job_id, populate_existing=True)
    assert app_.status == A.PAYMENT_VERIFIED and job.status == J.ASSIGNED
    teacher_chat = sim.tg.sent_to(TEACHER)
    for private in ("+251911223344", "Abebe Kebede", "maps?q=9.0012345,38.8012345", "LOCATION 9.0012345"):
        assert private in teacher_chat
    assert "teacher has been assigned" in sim.tg.sent_to(PARENT)
    edits = [m for m in sim.tg.calls if type(m).__name__ == "EditMessageText"]
    assert len(edits) == 1 and "JOB CLOSED" in edits[0].text and edits[0].reply_markup is None
    assert "911223344" not in sim.tg.sent_to(CHANNEL)
    assert not db.scalars(select(TelegramNotification).where(TelegramNotification.status != "SENT",
                                                             TelegramNotification.status != "CANCELLED")).all()

    sim.say(TEACHER + 1, f"/start apply_{req.job_id}")
    sim.say(TEACHER, f"/start apply_{req.job_id}")
    assert "no longer available" in sim.tg.sent_to(TEACHER)


def test_webhook_requires_the_secret(client):
    c = client()
    assert c.post("/api/telegram/webhook", json={}).status_code == 403
    assert c.post("/api/telegram/webhook", json={},
                  headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
