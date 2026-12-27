"""Authentication, password hashing, signed bearer tokens, and rate limiting for web mode."""
from __future__ import annotations

import base64
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import secrets
import time
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import WEB_MODE
from app.db.database import get_db
from app.db.models import UserAccount

_EPHEMERAL_SECRET = secrets.token_urlsafe(32)
_bearer = HTTPBearer(auto_error=False)


def _get_jwt_secret() -> bytes:
    secret = os.environ.get("SUPRASTRO_JWT_SECRET") or _EPHEMERAL_SECRET
    return secret.encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 260_000)
    return "pbkdf2_sha256$260000$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(dk).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_str)
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(dk_b64.encode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def create_access_token(user_id: str, email: str, expires_hours: int = 24 * 7) -> str:
    now = int(time.time())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {"sub": user_id, "email": email, "iat": now, "exp": now + expires_hours * 3600},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_access_token(token: str) -> dict | None:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(sig_b64, expected_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def get_optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> UserAccount | None:
    if not creds or not creds.credentials:
        return None
    payload = decode_access_token(creds.credentials)
    if not payload or not payload.get("sub"):
        return None
    user = db.get(UserAccount, payload["sub"])
    if not user or not user.is_active:
        return None
    return user


def get_current_user_if_web(
    user: UserAccount | None = Depends(get_optional_user),
) -> UserAccount | None:
    """In WEB_MODE, require an authenticated user. In desktop mode, allow local anonymous access."""
    if WEB_MODE and user is None:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in to SuprAstro.")
    return user


def require_user(
    user: UserAccount | None = Depends(get_optional_user),
) -> UserAccount:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


# Simple sliding-window rate limiter for public web mode
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(request: Request, bucket_name: str, max_requests: int = 30, window_sec: int = 60) -> None:
    if not WEB_MODE:
        return
    client_ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown"
    )
    key = f"{bucket_name}:{client_ip}"
    now = time.monotonic()
    q = _RATE_BUCKETS[key]
    while q and q[0] < now - window_sec:
        q.popleft()
    if len(q) >= max_requests:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment and try again.")
    q.append(now)


def utc_expiry(minutes: int = 30) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)
