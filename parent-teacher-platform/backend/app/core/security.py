import base64
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet
from sqlalchemy.types import String, TypeDecorator

from app.core.config import get_settings


def _prehash(password: str) -> bytes:
    # bcrypt only reads 72 bytes, so hash first to keep long passwords meaningful.
    return base64.b64encode(hashlib.sha256(password.encode()).digest())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return bcrypt.checkpw(_prehash(password), hashed.encode())


def create_access_token(user_id: int, token_version: int) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(hours=s.access_token_hours)
    return jwt.encode({"sub": str(user_id), "ver": token_version, "exp": exp}, s.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> tuple[int, int] | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
        return int(data["sub"]), int(data["ver"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def new_token() -> str:
    return secrets.token_urlsafe(24)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


PHONE_RE = re.compile(r"^\+251[79]\d{8}$")


def normalize_phone(raw: str) -> str:
    """Return +2519XXXXXXXX / +2517XXXXXXXX or raise ValueError."""
    p = re.sub(r"[\s\-()]", "", raw or "")
    if p.startswith("00"):
        p = "+" + p[2:]
    if p.startswith("0"):
        p = "+251" + p[1:]
    elif p.startswith("251"):
        p = "+" + p
    elif re.match(r"^[79]\d{8}$", p):
        p = "+251" + p
    if not PHONE_RE.match(p):
        raise ValueError("Enter a valid Ethiopian phone number, e.g. 0911 234 567")
    return p


class EncryptedText(TypeDecorator):
    """Text encrypted at rest with DATA_ENCRYPTION_KEY."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return Fernet(get_settings().data_encryption_key).encrypt(str(value).encode()).decode()

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return Fernet(get_settings().data_encryption_key).decrypt(value.encode()).decode()
