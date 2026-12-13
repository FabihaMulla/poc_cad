"""AuthService: email + password login, JWT (HS256) in an httpOnly cookie, 12 h expiry."""
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..domain.models import User
from .passwords import hash_password, verify_password

COOKIE = "dcad_session"
TTL = timedelta(hours=12)


@lru_cache
def _dummy_hash() -> str:
    """Unknown e-mails still pay for one bcrypt check, so timing does not reveal which e-mails exist."""
    return hash_password("not-a-real-password")


def login(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if not user:
        verify_password(password, _dummy_hash())
        return None
    if not user.active or not verify_password(password, user.password_hash):
        return None
    return user


def issue_token(user: User) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user.user_id), "lab": str(user.lab_id), "role": user.role,
              "iat": int(now.timestamp()), "exp": int((now + TTL).timestamp())}
    return jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")


def read_token(token: str) -> uuid.UUID | None:
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
