from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import new_token, token_hash
from app.models import Role, TeacherProfile, User
from app.services.errors import Conflict, DomainError, Forbidden
from app.services.notify import audit


def issue_link_token(db: Session, user: User, minutes: int = 15) -> str:
    """One-time token, used to link Telegram to a web account or to sign in from Telegram."""
    token = new_token()
    user.link_token_hash = token_hash(token)
    user.link_token_expires = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    db.commit()
    return token


def consume_link_token(db: Session, token: str) -> User | None:
    user = db.scalar(select(User).where(User.link_token_hash == token_hash(token)).with_for_update())
    if not user or not user.link_token_expires or user.link_token_expires < datetime.now(timezone.utc):
        return None
    user.link_token_hash, user.link_token_expires = None, None
    return user


def link_telegram(db: Session, user: User, telegram_id: int) -> None:
    if user.role == Role.ADMIN:
        raise Forbidden("Admin accounts cannot be linked this way")
    other = db.scalar(select(User).where(User.telegram_id == telegram_id))
    if other and other.id != user.id:
        raise Conflict("This Telegram account is already linked to a different user")
    user.telegram_id = telegram_id
    audit(db, f"user:{user.id}", "telegram.linked", "user", user.id)
    db.commit()


def telegram_user(db: Session, telegram_id: int, role: Role, phone: str, name: str) -> User:
    """Find or create a user for a phone number that Telegram itself has confirmed."""
    user = db.scalar(select(User).where(User.telegram_id == telegram_id))
    if user:
        if user.role != role:
            raise Conflict(f"This Telegram account is registered as a {user.role.value.lower()}")
        return user
    user = db.scalar(select(User).where(User.phone == phone))
    if user:
        if user.role != role or user.telegram_id:
            raise Conflict("This phone number belongs to another account. Contact support.")
        # Web sign-up does not prove phone ownership; Telegram does. Drop any earlier password.
        user.password_hash = None
        user.token_version += 1
        user.telegram_id = telegram_id
    else:
        user = User(role=role, full_name=name[:120], phone=phone, telegram_id=telegram_id)
        db.add(user)
    db.flush()
    audit(db, f"user:{user.id}", "telegram.registered", "user", user.id)
    db.commit()
    return user


TEACHER_FIELDS = ("gender", "age", "qualification", "institution", "field_of_study", "experience",
                  "subjects", "residential_area")


def save_teacher_profile(db: Session, user: User, data: dict) -> TeacherProfile:
    if user.role != Role.TEACHER:
        raise Forbidden("Only teachers have a teacher profile")
    for f in TEACHER_FIELDS:
        if f not in ("gender", "age") and not str(data.get(f, "")).strip():
            raise DomainError(f"{f.replace('_', ' ').capitalize()} is required")
    if not 18 <= int(data.get("age", 0)) <= 80:
        raise DomainError("Age must be between 18 and 80")
    profile = user.teacher_profile or TeacherProfile(user=user)
    for f in TEACHER_FIELDS:
        value = data.get(f)
        setattr(profile, f, value.strip() if isinstance(value, str) else value)
    for f in ("photo_file", "cv_file"):
        if data.get(f):
            setattr(profile, f, data[f])
    db.add(profile)
    db.flush()
    audit(db, f"user:{user.id}", "teacher.profile_saved", "teacher_profile", profile.id)
    db.commit()
    return profile
