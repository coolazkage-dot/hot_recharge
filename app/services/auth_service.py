"""
Auth Service — password hashing, session management, server-side revocation.
Secure HTTP-only signed cookie sessions via itsdangerous.TimestampSigner + SQLite session table.
"""

from datetime import datetime, timedelta, timezone
import json
import secrets
from typing import Optional

import bcrypt
from fastapi import HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner

from app.config import config
from app.services.storage_service import storage_service

SESSION_MAX_AGE = config.SESSION_MAX_AGE_SECONDS

signer = TimestampSigner(config.SECRET_KEY)


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_session_token(user_id: int, user_agent: str = "") -> str:
    jti = secrets.token_hex(16)
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=SESSION_MAX_AGE)).isoformat()
    storage_service.create_session(jti=jti, user_id=user_id, expires_at=expires_at, user_agent=user_agent)
    payload = json.dumps({"uid": user_id, "jti": jti}, separators=(",", ":"))
    return signer.sign(payload).decode("utf-8")


def decode_session_token(token: str) -> Optional[tuple[int, str]]:
    try:
        raw = signer.unsign(token, max_age=SESSION_MAX_AGE).decode("utf-8")
        data = json.loads(raw)
        uid = int(data["uid"])
        jti = str(data["jti"])
        if not jti:
            return None
        return uid, jti
    except (BadSignature, SignatureExpired, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def extract_request_token(request: Request) -> Optional[str]:
    """Extract session token from Authorization: Bearer header (explicit/mobile) or HTTP-only cookie (web)."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        bearer = auth_header[7:].strip()
        if bearer:
            return bearer
    cookie_token = request.cookies.get("hot_session")
    if cookie_token:
        return cookie_token
    return None


def get_current_user(request: Request) -> Optional[dict]:
    token = extract_request_token(request)
    if not token:
        return None
    parsed = decode_session_token(token)
    if parsed is None:
        return None
    user_id, jti = parsed
    if not storage_service.is_session_valid(jti, user_id):
        return None
    user = storage_service.get_user_by_id(user_id)
    if not user or not user.get("is_active", 1):
        return None
    user["_session_jti"] = jti
    return user


def revoke_request_session(request: Request) -> None:
    token = extract_request_token(request)
    if not token:
        return
    parsed = decode_session_token(token)
    if parsed:
        storage_service.revoke_session(parsed[1])


def require_auth(request: Request) -> dict:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
