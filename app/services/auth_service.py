"""
Auth Service — password hashing, session management.
Secure HTTP-only signed cookie sessions via itsdangerous.TimestampSigner.
"""
from typing import Optional

import bcrypt
from fastapi import HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner

from app.config import config
from app.services.storage_service import storage_service

SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days in seconds

signer = TimestampSigner(config.SECRET_KEY)


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def create_session_token(user_id: int) -> str:
    return signer.sign(str(user_id)).decode()


def decode_session_token(token: str) -> Optional[int]:
    try:
        value = signer.unsign(token, max_age=SESSION_MAX_AGE)
        return int(value)
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(request: Request) -> Optional[dict]:
    token = request.cookies.get("hot_session")
    if not token:
        return None
    user_id = decode_session_token(token)
    if user_id is None:
        return None
    return storage_service.get_user_by_id(user_id)


def require_auth(request: Request) -> dict:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
