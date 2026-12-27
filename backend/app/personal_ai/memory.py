"""Personal Memory Lifecycle, Secret Rejection, Preferences, Projects, and Audit Log."""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata

from app.personal_ai.db import new_uuid, utc_now_iso

SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"(?i)\b(password|passwd|api[_\s-]?key|secret[_\s-]?key|auth[_\s-]?token|bearer)\s*[:=]\s*\S+"),
    re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
]


def contains_secret(text: str) -> bool:
    for pat in SECRET_PATTERNS:
        if pat.search(text or ""):
            return True
    return False


def _audit(conn: sqlite3.Connection, op: str, rtype: str, rid: str, reason: str = "", actor: str = "user") -> None:
    # Audit logs must never store deleted sensitive content itself
    conn.execute(
        """
        INSERT INTO memory_audit_log(id, operation, record_type, record_id, reason, timestamp, actor, metadata_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, '{}')
        """,
        (new_uuid(), op, rtype, rid, reason, utc_now_iso(), actor),
    )


def create_memory_candidate(
    conn: sqlite3.Connection,
    *,
    fact_key: str,
    fact_value: str,
    subject_key: str = "user",
    value_type: str = "string",
    sensitivity: str = "personal",
    source_conversation_id: str | None = None,
    source_message_id: str | None = None,
    confidence: float = 0.7,
    valid_until: str | None = None,
    auto_approve: bool = False,
) -> dict:
    fk = unicodedata.normalize("NFC", fact_key).strip()
    fv = unicodedata.normalize("NFC", fact_value).strip()
    if not fk or not fv:
        raise ValueError("fact_key and fact_value are required.")
    if contains_secret(fk) or contains_secret(fv):
        raise ValueError("Secret or credential patterns are prohibited in Personal AI memory.")

    mid = new_uuid()
    now = utc_now_iso()
    status = "approved" if auto_approve else "candidate"
    confirmed = 1 if auto_approve else 0

    with conn:
        if auto_approve:
            conn.execute(
                """
                UPDATE personal_facts
                SET memory_status = 'superseded', updated_at = ?
                WHERE subject_key = ? AND fact_key = ? AND memory_status = 'approved'
                """,
                (now, subject_key, fk),
            )
        conn.execute(
            """
            INSERT INTO personal_facts(
                id, subject_key, fact_key, fact_value, value_type, user_confirmed,
                memory_status, sensitivity, source_conversation_id, source_message_id,
                confidence, valid_from, valid_until, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mid, subject_key, fk, fv, value_type, confirmed,
                status, sensitivity, source_conversation_id, source_message_id,
                float(confidence), now, valid_until, now, now,
            ),
        )
        _audit(conn, "create_approved" if auto_approve else "create_candidate", "personal_fact", mid, fk)

    return get_memory(conn, mid)


def approve_memory(conn: sqlite3.Connection, memory_id: str) -> dict:
    row = conn.execute("SELECT * FROM personal_facts WHERE id = ?", (memory_id,)).fetchone()
    if not row:
        raise KeyError(f"Memory not found: {memory_id}")
    now = utc_now_iso()
    with conn:
        conn.execute(
            """
            UPDATE personal_facts
            SET memory_status = 'superseded', updated_at = ?
            WHERE subject_key = ? AND fact_key = ? AND memory_status = 'approved' AND id != ?
            """,
            (now, row["subject_key"], row["fact_key"], memory_id),
        )
        conn.execute(
            "UPDATE personal_facts SET memory_status = 'approved', user_confirmed = 1, updated_at = ? WHERE id = ?",
            (now, memory_id),
        )
        _audit(conn, "approve", "personal_fact", memory_id, row["fact_key"])
    return get_memory(conn, memory_id)


def update_memory(conn: sqlite3.Connection, memory_id: str, *, fact_value: str | None = None, memory_status: str | None = None, valid_until: str | None = None) -> dict:
    row = conn.execute("SELECT * FROM personal_facts WHERE id = ?", (memory_id,)).fetchone()
    if not row:
        raise KeyError(f"Memory not found: {memory_id}")
    new_val = unicodedata.normalize("NFC", fact_value).strip() if fact_value is not None else row["fact_value"]
    if contains_secret(new_val):
        raise ValueError("Secret or credential patterns are prohibited in Personal AI memory.")
    new_status = memory_status or row["memory_status"]
    new_vu = valid_until if valid_until is not None else row["valid_until"]
    now = utc_now_iso()
    with conn:
        conn.execute(
            "UPDATE personal_facts SET fact_value = ?, memory_status = ?, valid_until = ?, updated_at = ? WHERE id = ?",
            (new_val, new_status, new_vu, now, memory_id),
        )
        _audit(conn, "update", "personal_fact", memory_id, new_status)
    return get_memory(conn, memory_id)


def delete_memory(conn: sqlite3.Connection, memory_id: str) -> dict:
    row = conn.execute("SELECT id FROM personal_facts WHERE id = ?", (memory_id,)).fetchone()
    if not row:
        raise KeyError(f"Memory not found: {memory_id}")
    with conn:
        conn.execute("DELETE FROM conversation_memory_links WHERE memory_id = ?", (memory_id,))
        conn.execute("DELETE FROM personal_facts WHERE id = ?", (memory_id,))
        conn.execute("DELETE FROM pai_personal_context_fts WHERE record_id = ?", (memory_id,))
        _audit(conn, "delete", "personal_fact", memory_id, "user_deleted")
    return {"deleted": True, "id": memory_id}


def get_memory(conn: sqlite3.Connection, memory_id: str) -> dict:
    r = conn.execute("SELECT * FROM personal_facts WHERE id = ?", (memory_id,)).fetchone()
    if not r:
        raise KeyError(f"Memory not found: {memory_id}")
    return dict(r)


def list_memories(conn: sqlite3.Connection, status: str = "") -> list[dict]:
    if status:
        rows = conn.execute(
            "SELECT * FROM personal_facts WHERE memory_status = ? ORDER BY updated_at DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM personal_facts WHERE memory_status != 'deleted' ORDER BY updated_at DESC").fetchall()
    return [dict(r) for r in rows]


def get_active_memories(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    now = utc_now_iso()
    rows = conn.execute(
        """
        SELECT * FROM personal_facts
        WHERE memory_status = 'approved' AND user_confirmed = 1
          AND (valid_until IS NULL OR valid_until = '' OR valid_until >= ?)
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (now, limit),
    ).fetchall()
    return [dict(r) for r in rows]
