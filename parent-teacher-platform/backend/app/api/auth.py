from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import COOKIE, current_user
from app.core.config import get_settings
from app.core.ratelimit import limit
from app.core.security import create_access_token, hash_password, normalize_phone, verify_password
from app.database.session import get_db
from app.models import Role, User
from app.schemas import LoginIn, PasswordIn, RegisterIn, TokenIn
from app.services import accounts
from app.services.notify import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def me_view(u: User) -> dict:
    return {"id": u.id, "role": u.role.value, "full_name": u.full_name, "phone": u.phone,
            "telegram_linked": bool(u.telegram_id), "has_password": bool(u.password_hash),
            "has_teacher_profile": bool(u.teacher_profile) if u.role == Role.TEACHER else False}


def start_session(response: Response, user: User) -> dict:
    s = get_settings()
    response.set_cookie(COOKIE, create_access_token(user.id, user.token_version), httponly=True,
                        samesite="strict", secure=s.is_production, max_age=s.access_token_hours * 3600)
    return me_view(user)


@router.post("/register", status_code=201, dependencies=[Depends(limit("register", 5, 300))])
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    try:
        phone = normalize_phone(body.phone)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if db.scalar(select(User.id).where(User.phone == phone)):
        raise HTTPException(409, "That phone number is already registered. Sign in instead.")
    user = User(role=Role(body.role), full_name=body.full_name, phone=phone,
                password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "That phone number is already registered. Sign in instead.")
    audit(db, f"user:{user.id}", "user.registered", "user", user.id)
    db.commit()
    return start_session(response, user)


@router.post("/login", dependencies=[Depends(limit("login", 8, 60))])
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        phone = None
    user = db.scalar(select(User).where(User.phone == phone)) if phone else None
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        audit(db, "anonymous", "login.failed", "user", user.id if user else None)
        db.commit()
        raise HTTPException(401, "Wrong phone number or password")
    audit(db, f"user:{user.id}", "login", "user", user.id)
    db.commit()
    return start_session(response, user)


@router.post("/token", dependencies=[Depends(limit("token", 10, 60))])
def token_login(body: TokenIn, response: Response, db: Session = Depends(get_db)):
    user = accounts.consume_link_token(db, body.token)
    if not user or not user.is_active or user.role == Role.ADMIN:
        raise HTTPException(401, "This sign-in link has expired. Ask the bot for a new one.")
    audit(db, f"user:{user.id}", "login.telegram_link", "user", user.id)
    db.commit()
    return start_session(response, user)


@router.post("/logout")
def logout(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.token_version += 1  # invalidates every issued token
    db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return me_view(user)


@router.post("/password", dependencies=[Depends(limit("password", 5, 300))])
def set_password(body: PasswordIn, response: Response, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    if user.password_hash and not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    audit(db, f"user:{user.id}", "password.changed", "user", user.id)
    db.commit()
    return start_session(response, user)


@router.post("/telegram-link")
def telegram_link(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    if user.role == Role.ADMIN:
        raise HTTPException(403, "Admins are authorised through ADMIN_TELEGRAM_IDS")
    if not s.telegram_bot_username:
        raise HTTPException(503, "Telegram is not configured yet")
    token = accounts.issue_link_token(db, user)
    return {"url": f"https://t.me/{s.telegram_bot_username}?start=link_{token}"}
