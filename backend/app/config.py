"""Application configuration, production data directories, and optional local profile encryption."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sys
from pathlib import Path


def _resolve_resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


RESOURCE_ROOT = _resolve_resource_root()
BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _default_data_dir() -> Path:
    env_dir = os.environ.get("BHARAT_JYOTISHA_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    if getattr(sys, "frozen", False):
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local_app) / "BharatJyotisha"
    return BACKEND_ROOT / "data"


DATA_DIR = _default_data_dir()
DB_DIR = DATA_DIR / "database"
BACKUPS_DIR = DATA_DIR / "backups"
LOGS_DIR = DATA_DIR / "logs"
CACHE_DIR = DATA_DIR / "cache"
CONFIG_DIR = DATA_DIR / "configuration"

for _d in (DATA_DIR, DB_DIR, BACKUPS_DIR, LOGS_DIR, CACHE_DIR, CONFIG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

_legacy_db = DATA_DIR / "bharat_jyotisha.db"
DEFAULT_DB_PATH = _legacy_db if _legacy_db.exists() else (DB_DIR / "bharat_jyotisha.db")


def _normalize_database_url(raw_url: str) -> str:
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
    return raw_url


DATABASE_URL = _normalize_database_url(
    os.environ.get("BHARAT_JYOTISHA_DB_URL")
    or os.environ.get("DATABASE_URL")
    or f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
)


def _resolve_kb_path() -> Path:
    env_kb = os.environ.get("BHARAT_JYOTISHA_KB_PATH")
    if env_kb and Path(env_kb).exists():
        return Path(env_kb)
    candidates = [
        RESOURCE_ROOT / "Indian_Jyotisha_Knowledge_Base_v1.txt",
        Path(__file__).resolve().parents[2] / "Indian_Jyotisha_Knowledge_Base_v1.txt",
        Path.cwd() / "Indian_Jyotisha_Knowledge_Base_v1.txt",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


KNOWLEDGE_TXT_PATH = _resolve_kb_path()
APP_VERSION = "1.2.1"
AUTH_TOKEN = os.environ.get("BHARAT_JYOTISHA_AUTH_TOKEN", "")
WEB_MODE = os.environ.get("SUPRASTRO_WEB_MODE", "").strip().lower() in ("1", "true", "yes")
WEB_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "SUPRASTRO_WEB_ORIGINS",
        "https://suprastro-app.studydesk-web.workers.dev,https://suprastro.studydesk-web.workers.dev",
    ).split(",")
    if o.strip()
]


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def get_cipher():
    secret = os.environ.get("BHARAT_JYOTISHA_ENCRYPTION_KEY")
    if not secret:
        return None
    try:
        from cryptography.fernet import Fernet
        return Fernet(_derive_fernet_key(secret))
    except Exception:
        return None


def _stdlib_encrypt(value: str, secret: str) -> str:
    key = hashlib.sha256(secret.encode("utf-8")).digest()
    nonce = secrets.token_bytes(16)
    data = value.encode("utf-8")
    stream = b"".join(hashlib.sha256(key + nonce + i.to_bytes(4, "big")).digest() for i in range((len(data) + 31) // 32))
    ct = bytes(a ^ b for a, b in zip(data, stream[: len(data)]))
    mac = hmac.new(key, nonce + ct, hashlib.sha256).digest()
    return "enc2:" + base64.urlsafe_b64encode(nonce + mac + ct).decode("ascii")


def _stdlib_decrypt(token: str, secret: str) -> str:
    raw = base64.urlsafe_b64decode(token[5:].encode("ascii"))
    nonce, mac, ct = raw[:16], raw[16:48], raw[48:]
    key = hashlib.sha256(secret.encode("utf-8")).digest()
    if not hmac.compare_digest(mac, hmac.new(key, nonce + ct, hashlib.sha256).digest()):
        raise ValueError("Invalid encryption MAC")
    stream = b"".join(hashlib.sha256(key + nonce + i.to_bytes(4, "big")).digest() for i in range((len(ct) + 31) // 32))
    return bytes(a ^ b for a, b in zip(ct, stream[: len(ct)])).decode("utf-8")


def encrypt_sensitive(value: str | None) -> str | None:
    if value is None:
        return None
    secret = os.environ.get("BHARAT_JYOTISHA_ENCRYPTION_KEY")
    if not secret:
        return value
    cipher = get_cipher()
    if cipher is not None:
        return "enc:" + cipher.encrypt(value.encode("utf-8")).decode("ascii")
    return _stdlib_encrypt(value, secret)


def decrypt_sensitive(value: str | None) -> str | None:
    if value is None:
        return None
    secret = os.environ.get("BHARAT_JYOTISHA_ENCRYPTION_KEY")
    if value.startswith("enc2:") and secret:
        return _stdlib_decrypt(value, secret)
    if not value.startswith("enc:"):
        return value
    cipher = get_cipher()
    if cipher is None:
        return value
    return cipher.decrypt(value[4:].encode("ascii")).decode("utf-8")
