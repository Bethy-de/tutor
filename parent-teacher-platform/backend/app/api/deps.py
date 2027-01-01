from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import Role, User

COOKIE = "ptm_session"


def current_user(ptm_session: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> User:
    claims = decode_access_token(ptm_session) if ptm_session else None
    user = db.get(User, claims[0]) if claims else None
    if not user or not user.is_active or user.token_version != claims[1]:
        raise HTTPException(401, "Please sign in")
    return user


def require(role: Role):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role != role:
            raise HTTPException(403, "You do not have access to this")
        return user

    return dependency


parent_user = require(Role.PARENT)
teacher_user = require(Role.TEACHER)
admin_user = require(Role.ADMIN)
