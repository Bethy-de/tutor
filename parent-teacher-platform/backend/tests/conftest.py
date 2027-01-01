import io
import itertools
import os
import tempfile
from datetime import datetime, timezone

from cryptography.fernet import Fernet

# Configure the app for an isolated test database before anything imports it.
os.environ.update(
    DATABASE_URL=os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://ptm:ptm_dev@localhost:5432/ptm_test"),
    SECRET_KEY="test-secret-key-0123456789-0123456789", DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    UPLOAD_DIR=tempfile.mkdtemp(), ENVIRONMENT="test", RATE_LIMIT_ENABLED="false",
    TELEGRAM_BOT_TOKEN="123456:TEST-TOKEN", TELEGRAM_BOT_USERNAME="test_bot", TELEGRAM_CHANNEL_ID="-100111",
    TELEGRAM_ADMIN_GROUP_ID="-100222", TELEGRAM_WEBHOOK_SECRET="webhook-secret-for-tests",
    TELEGRAM_WEBHOOK_URL="", ADMIN_TELEGRAM_IDS="900",
)

import pytest  # noqa: E402
from aiogram.client.session.base import BaseSession  # noqa: E402
from aiogram.types import Chat, File, Message  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import BankAccount, Neighborhood, Role, SubCity, User  # noqa: E402
from app.services import accounts, workflow  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(__file__))
ADMIN = workflow.Actor("test-admin", True)
_seq = itertools.count(1)


@pytest.fixture(scope="session", autouse=True)
def schema():
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def clean():
    with engine.begin() as c:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def png(color=None) -> bytes:
    n = next(_seq)
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), color or (n % 255, (n * 7) % 255, (n * 13) % 255)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def world(db):
    city = SubCity(name="Bole", neighborhoods=[Neighborhood(name="Gerji")])
    bank = BankAccount(bank_name="Test Bank", holder_name="Test Holder", account_number="999000111",
                       instructions="Use the job ID as the reference", is_active=True)
    db.add_all([city, bank])
    db.commit()
    return {"hood": city.neighborhoods[0].id, "city": city.id}


def make_user(db, role: Role, name="Person", telegram_id=None, password="password123") -> User:
    n = next(_seq)
    user = User(role=role, full_name=name, phone=f"+2519{n:08d}", telegram_id=telegram_id,
                password_hash=hash_password(password))
    db.add(user)
    db.commit()
    return user


PROFILE = dict(gender="Female", age=25, qualification="BSc", institution="AAU", field_of_study="Maths",
               experience="Two years", subjects="Maths", residential_area="Gerji")


def make_teacher(db, **kw) -> User:
    user = make_user(db, Role.TEACHER, **kw)
    accounts.save_teacher_profile(db, user, PROFILE)
    return user


def request_data(hood, **over):
    return {**dict(full_name="Abebe Kebede", phone="0911223344", children=2, days_per_week=5, hours_per_day=2,
                   hourly_rate=300, neighborhood_id=hood, latitude=9.0012345, longitude=38.8012345), **over}


def make_job(db, world, parent=None, publish=True):
    parent = parent or make_user(db, Role.PARENT, "Abebe Kebede")
    req = workflow.create_request(db, parent, **request_data(world["hood"]))
    if publish:
        workflow.review_request(db, ADMIN, req.id, True)
    return parent, req


def to_payment_submitted(db, world):
    _, req = make_job(db, world)
    teacher = make_teacher(db)
    app_ = workflow.apply_for_job(db, teacher, req.job_id)
    workflow.approve_application(db, ADMIN, app_.id)
    workflow.release_bank_details(db, ADMIN, app_.id)
    pay = workflow.submit_payment(db, teacher, app_.id, png())
    return req, teacher, app_, pay


# ---------------------------------------------------------------- HTTP

@pytest.fixture
def client():
    def make(user: User | None = None, password="password123") -> TestClient:
        c = TestClient(app, headers={"X-Requested-With": "ptm"})
        if user:
            r = c.post("/api/auth/login", json={"phone": user.phone, "password": password})
            assert r.status_code == 200, r.text
        return c

    return make


# ---------------------------------------------------------------- fake Telegram

class FakeTelegram(BaseSession):
    """Records every Bot API call instead of sending it."""

    def __init__(self):
        super().__init__()
        self.calls: list = []
        self._ids = itertools.count(1000)
        self.download = b""

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):
        yield self.download

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name.startswith("Send"):
            return Message(message_id=next(self._ids), date=datetime.now(timezone.utc),
                           chat=Chat(id=int(method.chat_id), type="private"))
        if name == "GetFile":
            return File(file_id=method.file_id, file_unique_id="u", file_path="p")
        return True

    def sent_to(self, chat_id) -> str:
        return "\n".join(
            (getattr(m, "text", None) or getattr(m, "caption", None) or "") +
            (f" LOCATION {m.latitude},{m.longitude}" if type(m).__name__ == "SendLocation" else "")
            for m in self.calls if str(getattr(m, "chat_id", "")) == str(chat_id))
