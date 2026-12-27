"""Local Document Intelligence: Extraction (TXT, MD, CSV, JSON, DOCX, XLSX, PPTX, PDF), Chunking & Indexing."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

from app.personal_ai.db import new_uuid, utc_now_iso


def _chunk_text(text: str, heading: str = "", page_number: int | None = None, max_chars: int = 900) -> list[dict]:
    clean = unicodedata.normalize("NFC", text or "").strip()
    if not clean:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", clean) if p.strip()]
    chunks: list[dict] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 <= max_chars:
            buf = f"{buf}\n\n{para}".strip()
        else:
            if buf:
                chunks.append({"heading": heading, "page_number": page_number, "text": buf})
            buf = para[:max_chars] if len(para) > max_chars else para
    if buf:
        chunks.append({"heading": heading, "page_number": page_number, "text": buf})
    return chunks


def extract_document_segments(filename: str, raw_bytes: bytes) -> tuple[list[dict], str, str]:
    """Extract structured segments from local files. Returns (segments, index_status, note)."""
    ext = Path(filename).suffix.lower()

    if ext in {".txt", ".md", ".markdown"}:
        txt = raw_bytes.decode("utf-8", errors="replace")
        segments: list[dict] = []
        current_heading = "Document"
        buf: list[str] = []
        for line in txt.splitlines():
            if ext in {".md", ".markdown"} and line.lstrip().startswith("#"):
                if buf:
                    segments.extend(_chunk_text("\n".join(buf), heading=current_heading))
                    buf = []
                current_heading = line.lstrip("# ").strip() or current_heading
            else:
                buf.append(line)
        if buf:
            segments.extend(_chunk_text("\n".join(buf), heading=current_heading))
        return segments, "indexed", "Full text extracted"

    if ext == ".csv":
        txt = raw_bytes.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(txt))
        rows = list(reader)
        if not rows:
            return [], "indexed", "Empty CSV"
        header = " | ".join(rows[0])
        body_lines = [f"{header}\n" + "\n".join(" | ".join(r) for r in rows[i : i + 20]) for i in range(1, len(rows), 20)]
        segs = []
        for idx, b in enumerate(body_lines or [header], start=1):
            segs.extend(_chunk_text(b, heading=f"CSV Table Part {idx}"))
        return segs, "indexed", "CSV table extracted"

    if ext == ".json":
        txt = raw_bytes.decode("utf-8", errors="replace")
        try:
            pretty = json.dumps(json.loads(txt), indent=2, ensure_ascii=False)
        except Exception:
            pretty = txt
        return _chunk_text(pretty, heading="JSON Document"), "indexed", "JSON extracted"

    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paras = []
            for p in root.iter():
                if p.tag.endswith("}p"):
                    texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                    if texts:
                        paras.append("".join(texts))
            return _chunk_text("\n\n".join(paras), heading="DOCX Document"), "indexed", "DOCX XML extracted"
        except Exception as exc:
            return [], "failed", f"DOCX extraction failed: {exc}"

    if ext == ".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                shared: list[str] = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in sroot.iter():
                        if si.tag.endswith("}si"):
                            shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
                segs: list[dict] = []
                for name in sorted(zf.namelist()):
                    if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                        wroot = ET.fromstring(zf.read(name))
                        row_lines = []
                        for row in wroot.iter():
                            if row.tag.endswith("}row"):
                                vals = []
                                for c in row:
                                    if c.tag.endswith("}c"):
                                        ctype = c.attrib.get("t", "")
                                        v = next((ch.text for ch in c if ch.tag.endswith("}v") and ch.text), "")
                                        if ctype == "s" and v.isdigit() and int(v) < len(shared):
                                            vals.append(shared[int(v)])
                                        elif v:
                                            vals.append(v)
                                if vals:
                                    row_lines.append(" | ".join(vals))
                        if row_lines:
                            segs.extend(_chunk_text("\n".join(row_lines), heading=Path(name).stem))
                return segs, "indexed", "XLSX sheets extracted"
        except Exception as exc:
            return [], "failed", f"XLSX extraction failed: {exc}"

    if ext == ".pptx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                segs = []
                slide_names = sorted(n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                for s_idx, sname in enumerate(slide_names, start=1):
                    sroot = ET.fromstring(zf.read(sname))
                    texts = [t.text for t in sroot.iter() if t.tag.endswith("}t") and t.text]
                    if texts:
                        segs.extend(_chunk_text("\n".join(texts), heading=f"Slide {s_idx}", page_number=s_idx))
                return segs, "indexed", "PPTX slides extracted"
        except Exception as exc:
            return [], "failed", f"PPTX extraction failed: {exc}"

    if ext == ".pdf":
        # Check optional pypdf / fitz; never claim a PDF was fully read if no PDF parser is installed
        try:
            import pypdf  # type: ignore
            reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
            segs = []
            for p_idx, page in enumerate(reader.pages, start=1):
                segs.extend(_chunk_text(page.extract_text() or "", heading=f"Page {p_idx}", page_number=p_idx))
            return segs, "indexed", "PDF extracted via pypdf"
        except Exception:
            return [], "partial", "PDF parser (pypdf) not bundled in offline runtime; binary PDF registered without full text extraction."

    return [], "unsupported", f"Unsupported file extension: {ext}"


def index_document_bytes(
    conn: sqlite3.Connection,
    *,
    filename: str,
    raw_bytes: bytes,
    local_uri: str = "",
    language: str = "en",
) -> dict:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    existing = conn.execute("SELECT id, display_name, index_status FROM documents WHERE sha256 = ?", (sha,)).fetchone()
    if existing:
        cnt = conn.execute("SELECT COUNT(*) FROM document_chunks WHERE document_id = ?", (existing["id"],)).fetchone()[0]
        return {
            "document_id": existing["id"],
            "duplicate": True,
            "index_status": existing["index_status"],
            "chunks_indexed": cnt,
        }

    segments, status, note = extract_document_segments(filename, raw_bytes)
    doc_id = new_uuid()
    now = utc_now_iso()
    ext = Path(filename).suffix.lstrip(".").lower() or "txt"

    with conn:
        conn.execute(
            """
            INSERT INTO documents(
                id, display_name, original_filename, local_uri, mime_type,
                file_size, sha256, document_type, language, indexed_at, modified_at,
                index_status, is_available
            ) VALUES (?, ?, ?, ?, 'application/octet-stream', ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (doc_id, Path(filename).name, filename, local_uri or filename, len(raw_bytes), sha, ext, language, now, now, status),
        )
        for idx, seg in enumerate(segments):
            ch_id = new_uuid()
            ch_hash = hashlib.sha256(seg["text"].encode("utf-8")).hexdigest()
            tok_est = max(1, len(seg["text"].split()))
            conn.execute(
                """
                INSERT INTO document_chunks(
                    id, document_id, chunk_index, page_number, heading_path,
                    text, token_count, chunk_hash, language, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ch_id, doc_id, idx, seg.get("page_number"), seg.get("heading", ""), seg["text"], tok_est, ch_hash, language, now),
            )

    return {
        "document_id": doc_id,
        "duplicate": False,
        "index_status": status,
        "note": note,
        "chunks_indexed": len(segments),
    }


def search_documents(conn: sqlite3.Connection, query: str, limit: int = 10) -> list[dict]:
    # Check if query explicitly names an indexed document filename
    q_low = (query or "").lower()
    all_docs = conn.execute("SELECT id, display_name, local_uri FROM documents WHERE is_available = 1").fetchall()
    named_hits: list[dict] = []
    for d in all_docs:
        if d["display_name"].lower() in q_low:
            chunks = conn.execute(
                """
                SELECT dc.id, dc.document_id, dc.page_number, dc.heading_path, dc.text,
                       ? AS display_name, ? AS local_uri, 0.0 AS score
                FROM document_chunks dc
                WHERE dc.document_id = ?
                ORDER BY dc.chunk_index ASC
                LIMIT ?
                """,
                (d["display_name"], d["local_uri"], d["id"], limit),
            ).fetchall()
            named_hits.extend(dict(c) for c in chunks)
    if named_hits:
        return named_hits[:limit]

    cleaned = re.sub(r'["*:^()\[\]{}\\/|<>~!@#$%&=+,;?.-]+', " ", query or "").strip()
    if not cleaned:
        return []
    tokens = [f'"{t}"*' for t in cleaned.split() if len(t) >= 2][:6]
    if not tokens:
        return []
    expr = " OR ".join(tokens)
    try:
        rows = conn.execute(
            """
            SELECT dc.id, dc.document_id, dc.page_number, dc.heading_path, dc.text,
                   d.display_name, d.local_uri, bm25(pai_document_fts) AS score
            FROM pai_document_fts
            JOIN document_chunks dc ON dc.id = pai_document_fts.chunk_id
            JOIN documents d ON d.id = dc.document_id
            WHERE pai_document_fts MATCH ? AND d.is_available = 1
            ORDER BY score ASC
            LIMIT ?
            """,
            (expr, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def delete_document_index(conn: sqlite3.Connection, doc_id: str) -> dict:
    row = conn.execute("SELECT id FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if not row:
        raise KeyError(f"Document not found: {doc_id}")
    with conn:
        conn.execute("DELETE FROM pai_document_fts WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return {"deleted": True, "id": doc_id}
