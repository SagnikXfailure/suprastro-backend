"""Schema-validated JSONL Importer for Personal AI Knowledge Records."""
from __future__ import annotations

import json
import sqlite3
import unicodedata
from typing import Iterable

from app.personal_ai.db import new_uuid, utc_now_iso

VALID_QUALITY_STATES = {"draft", "reviewed", "verified", "contested", "time_sensitive", "retired"}
QUALITY_RANK = {"draft": 1, "reviewed": 2, "verified": 3, "contested": 3, "time_sensitive": 3, "retired": 4}


def _nfc(val: str | None) -> str:
    return unicodedata.normalize("NFC", val or "").strip()


def import_jsonl_lines(conn: sqlite3.Connection, lines: Iterable[str]) -> dict:
    """Validate and upsert JSONL knowledge records transactionally without downgrading verified records."""
    inserted = 0
    updated = 0
    skipped = 0
    rejected = 0
    errors: list[dict] = []
    now = utc_now_iso()

    with conn:
        for line_no, raw in enumerate(lines, start=1):
            s = raw.strip()
            if not s:
                continue
            try:
                rec = json.loads(s)
            except json.JSONDecodeError as exc:
                rejected += 1
                errors.append({"line": line_no, "reason": f"Invalid JSON: {exc}"})
                continue

            if not isinstance(rec, dict):
                rejected += 1
                errors.append({"line": line_no, "reason": "Record must be a JSON object"})
                continue

            rid = _nfc(rec.get("id"))
            domain = _nfc(rec.get("domain"))
            category = _nfc(rec.get("category"))
            title = _nfc(rec.get("title"))
            canonical_text = _nfc(rec.get("canonical_text") or rec.get("simple_explanation") or rec.get("definition"))
            if not rid or not domain or not category or not title or not canonical_text:
                rejected += 1
                errors.append({"line": line_no, "reason": "Missing required field (id, domain, category, title, canonical_text)"})
                continue

            quality = _nfc(rec.get("quality_status") or "draft").lower()
            if quality not in VALID_QUALITY_STATES:
                rejected += 1
                errors.append({"line": line_no, "reason": f"Invalid quality_status: {quality}"})
                continue

            conf = rec.get("confidence", 0.5)
            try:
                conf_f = float(conf)
                if not (0.0 <= conf_f <= 1.0):
                    raise ValueError("out of range")
            except Exception:
                rejected += 1
                errors.append({"line": line_no, "reason": f"Invalid confidence: {conf}"})
                continue

            simple_exp = _nfc(rec.get("simple_explanation") or canonical_text)
            tech_exp = _nfc(rec.get("technical_explanation") or "")
            lang = _nfc(rec.get("language") or "en")
            subcat = _nfc(rec.get("subcategory") or "")
            ver = int(rec.get("record_version") or 1)
            meta = json.dumps({"tags": rec.get("tags", []), "aliases": rec.get("aliases", [])}, ensure_ascii=False)

            existing = conn.execute(
                "SELECT id, quality_status, record_version, canonical_text FROM knowledge_records WHERE id = ?",
                (rid,),
            ).fetchone()

            if existing is None:
                conn.execute(
                    """
                    INSERT INTO knowledge_records(
                        id, domain, category, subcategory, title, canonical_text,
                        simple_explanation, technical_explanation, language,
                        quality_status, confidence, record_version, valid_from, valid_until,
                        metadata_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rid, domain, category, subcat, title, canonical_text,
                        simple_exp, tech_exp, lang, quality, conf_f, ver,
                        rec.get("valid_from"), rec.get("valid_until"), meta, now, now,
                    ),
                )
                inserted += 1
            else:
                # Never downgrade reviewed/verified records to draft
                old_q = existing["quality_status"]
                if QUALITY_RANK.get(quality, 1) < QUALITY_RANK.get(old_q, 1):
                    quality = old_q
                if existing["record_version"] == ver and existing["canonical_text"] == canonical_text and old_q == quality:
                    skipped += 1
                else:
                    conn.execute(
                        """
                        UPDATE knowledge_records
                        SET domain=?, category=?, subcategory=?, title=?, canonical_text=?,
                            simple_explanation=?, technical_explanation=?, language=?,
                            quality_status=?, confidence=?, record_version=?, metadata_json=?, updated_at=?
                        WHERE id=?
                        """,
                        (
                            domain, category, subcat, title, canonical_text,
                            simple_exp, tech_exp, lang, quality, conf_f, max(ver, existing["record_version"]),
                            meta, now, rid,
                        ),
                    )
                    updated += 1

            # Optional claim + source linking
            for sid in rec.get("source_ids", []) or []:
                src_exists = conn.execute("SELECT 1 FROM sources WHERE id = ?", (sid,)).fetchone()
                if src_exists:
                    claim_id = f"claim.{rid}.{sid}"
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO knowledge_claims(
                            id, knowledge_record_id, subject, predicate, object_text,
                            claim_type, confidence, source_id, source_locator, verification_status
                        ) VALUES (?, ?, ?, 'defined_as', ?, 'definition', ?, ?, ?, ?)
                        """,
                        (claim_id, rid, title, canonical_text[:300], conf_f, sid, _nfc(rec.get("source_locator")), quality),
                    )

            # Optional aliases
            if rec.get("aliases"):
                concept_id = f"concept.{rid}"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO concepts(id, canonical_name, domain, definition_record_id, concept_type, preferred_language)
                    VALUES (?, ?, ?, ?, 'concept', ?)
                    """,
                    (concept_id, title, domain, rid, lang),
                )
                for al in rec["aliases"]:
                    al_nfc = _nfc(al)
                    if al_nfc:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO concept_aliases(id, concept_id, alias, language, script, alias_type, is_preferred)
                            VALUES (?, ?, ?, ?, 'Unicode', 'synonym', 0)
                            """,
                            (f"alias.{rid}.{abs(hash(al_nfc)) % 10**9}", concept_id, al_nfc, lang),
                        )

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "rejected": rejected,
        "errors": errors,
    }
