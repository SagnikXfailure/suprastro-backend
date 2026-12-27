"""Multi-user authentication, registration, preferences, and account deletion API."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import os
import secrets
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import (
    check_rate_limit,
    create_access_token,
    hash_password,
    require_user,
    utc_expiry,
    verify_password,
)
from app.db.database import get_db
from app.db.models import PasswordResetToken, UserAccount

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=200)


class PreferencesUpdate(BaseModel):
    language: str | None = None
    theme: str | None = None
    readingMode: str | None = None


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class PasswordResetConfirm(BaseModel):
    token: str = Field(..., min_length=10, max_length=255)
    new_password: str = Field(..., min_length=8, max_length=200)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


def _serialize_user(user: UserAccount) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "preferences": user.preferences_json or {},
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/register")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    check_rate_limit(request, "auth_register", max_requests=10, window_sec=60)
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    existing = db.query(UserAccount).filter(UserAccount.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = UserAccount(
        id=f"user.{uuid.uuid4().hex[:12]}",
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        preferences_json={"language": "en", "theme": "dark", "readingMode": "simple"},
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    check_rate_limit(request, "auth_login", max_requests=20, window_sec=60)
    email = payload.email.strip().lower()
    user = db.query(UserAccount).filter(UserAccount.email == email).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token(user.id, user.email)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.post("/logout")
def logout():
    return {"status": "logged_out"}


@router.get("/me")
def me(user: UserAccount = Depends(require_user)):
    return _serialize_user(user)


@router.put("/preferences")
def update_preferences(
    payload: PreferencesUpdate,
    user: UserAccount = Depends(require_user),
    db: Session = Depends(get_db),
):
    prefs = dict(user.preferences_json or {})
    if payload.language is not None:
        prefs["language"] = payload.language
    if payload.theme is not None:
        prefs["theme"] = payload.theme
    if payload.readingMode is not None:
        prefs["readingMode"] = payload.readingMode
    user.preferences_json = prefs
    db.add(user)
    db.commit()
    db.refresh(user)
    return _serialize_user(user)


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    check_rate_limit(request, "auth_reset_req", max_requests=5, window_sec=60)
    email = payload.email.strip().lower()
    user = db.query(UserAccount).filter(UserAccount.email == email).first()
    raw_token: str | None = None
    if user and user.is_active:
        raw_token = secrets.token_urlsafe(24)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        db.add(
            PasswordResetToken(
                id=f"prt.{uuid.uuid4().hex[:12]}",
                user_id=user.id,
                token_hash=token_hash,
                expires_at=utc_expiry(30),
                used=False,
            )
        )
        db.commit()

    resp = {
        "status": "accepted",
        "message": "If an account exists for that email, a password reset token has been generated.",
    }
    if raw_token and os.environ.get("SUPRASTRO_EXPOSE_RESET_TOKEN", "").lower() in ("1", "true", "yes"):
        resp["reset_token"] = raw_token
    return resp


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    check_rate_limit(request, "auth_reset_confirm", max_requests=10, window_sec=60)
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    prt = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    now = datetime.now(timezone.utc)
    if not prt or prt.used:
        raise HTTPException(status_code=400, detail="Invalid or already-used reset token.")
    exp = prt.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Reset token has expired.")

    user = db.get(UserAccount, prt.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")
    user.password_hash = hash_password(payload.new_password)
    prt.used = True
    db.add(user)
    db.add(prt)
    db.commit()
    return {"status": "password_updated"}


@router.delete("/account")
def delete_account(
    payload: DeleteAccountRequest,
    user: UserAccount = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Password verification failed.")
    db.delete(user)
    db.commit()
    return {"status": "account_deleted"}
