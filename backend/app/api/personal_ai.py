"""Personal AI API Router (Knowledge, Memory, Documents, Conversations, Backup/Restore, Admin)."""
from __future__ import annotations

import json
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.personal_ai.assistant import ask_personal_ai
from app.personal_ai.db import (
    backup_personal_ai_db,
    connect_personal_ai,
    get_personal_ai_backups_dir,
    get_personal_ai_db_path,
    rebuild_personal_ai_fts,
    restore_personal_ai_db,
)
from app.personal_ai.documents import delete_document_index, index_document_bytes, search_documents
from app.personal_ai.importer import import_jsonl_lines
from app.personal_ai.memory import (
    approve_memory,
    create_memory_candidate,
    delete_memory,
    list_memories,
    update_memory,
)
from app.personal_ai.retrieval import hybrid_retrieve

router = APIRouter(prefix="/api/personal-ai", tags=["personal-ai"])


class MemoryCreateReq(BaseModel):
    fact_key: str
    fact_value: str
    subject_key: str = "user"
    sensitivity: str = "personal"
    confidence: float = 0.7
    valid_until: str | None = None
    auto_approve: bool = False


class MemoryPatchReq(BaseModel):
    fact_value: str | None = None
    memory_status: str | None = None
    valid_until: str | None = None


class AskReq(BaseModel):
    question: str
    conversation_id: str | None = None
    domain: str = ""
    use_ai: bool = False


class ImportJsonlReq(BaseModel):
    jsonl_text: str


class RestoreReq(BaseModel):
    backup_filename: str


class ConvRenameReq(BaseModel):
    title: str


@router.get("/status")
def personal_ai_status():
    conn = connect_personal_ai()
    try:
        db_path = get_personal_ai_db_path()
        db_size = db_path.stat().st_size if db_path.exists() else 0
        total_records = conn.execute("SELECT COUNT(*) FROM knowledge_records").fetchone()[0]
        by_domain = [
            {"domain": r["domain"], "count": r["cnt"]}
            for r in conn.execute("SELECT domain, COUNT(*) AS cnt FROM knowledge_records GROUP BY domain ORDER BY cnt DESC").fetchall()
        ]
        by_quality = {
            r["quality_status"]: r["cnt"]
            for r in conn.execute("SELECT quality_status, COUNT(*) AS cnt FROM knowledge_records GROUP BY quality_status").fetchall()
        }
        sources_count = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        concepts_count = conn.execute("SELECT COUNT(*) FROM concepts").fetchone()[0]
        aliases_count = conn.execute("SELECT COUNT(*) FROM concept_aliases").fetchone()[0]
        relations_count = conn.execute("SELECT COUNT(*) FROM knowledge_relations").fetchone()[0]
        memories_approved = conn.execute("SELECT COUNT(*) FROM personal_facts WHERE memory_status = 'approved'").fetchone()[0]
        memories_candidate = conn.execute("SELECT COUNT(*) FROM personal_facts WHERE memory_status = 'candidate'").fetchone()[0]
        docs_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        chunks_count = conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
        convs_count = conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
        backups = sorted([p.name for p in get_personal_ai_backups_dir().glob("*.db")], reverse=True)
        return {
            "status": "ok",
            "db_path": str(db_path),
            "db_size_bytes": db_size,
            "total_records": total_records,
            "by_domain": by_domain,
            "by_quality": by_quality,
            "sources_count": sources_count,
            "concepts_count": concepts_count,
            "aliases_count": aliases_count,
            "relations_count": relations_count,
            "memories_approved": memories_approved,
            "memories_candidate": memories_candidate,
            "documents_count": docs_count,
            "document_chunks_count": chunks_count,
            "conversations_count": convs_count,
            "fts_indexes": ["pai_knowledge_fts", "pai_personal_context_fts", "pai_conversation_fts", "pai_document_fts", "pai_research_fts"],
            "backups": backups[:10],
        }
    finally:
        conn.close()


@router.get("/knowledge/search")
def search_knowledge(
    q: str = Query(default=""),
    domain: str = Query(default=""),
    limit: int = Query(default=20, le=100),
):
    conn = connect_personal_ai()
    try:
        if not q.strip():
            sql = "SELECT * FROM knowledge_records"
            params: list = []
            if domain:
                sql += " WHERE domain = ?"
                params.append(domain)
            sql += " ORDER BY domain ASC, title ASC LIMIT ?"
            params.append(limit)
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
            return {"query": "", "records": rows, "total": len(rows), "latency_ms": 0.0}
        return hybrid_retrieve(conn, query=q, domain=domain, limit=limit, include_memory=False, include_documents=False)
    finally:
        conn.close()


@router.get("/knowledge/records/{record_id}")
def get_record(record_id: str):
    conn = connect_personal_ai()
    try:
        row = conn.execute("SELECT * FROM knowledge_records WHERE id = ?", (record_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Record not found")
        claims = [dict(c) for c in conn.execute("SELECT * FROM knowledge_claims WHERE knowledge_record_id = ?", (record_id,)).fetchall()]
        return {**dict(row), "claims": claims}
    finally:
        conn.close()


@router.post("/knowledge/import")
def import_knowledge(req: ImportJsonlReq):
    conn = connect_personal_ai()
    try:
        return import_jsonl_lines(conn, req.jsonl_text.splitlines())
    finally:
        conn.close()


@router.post("/indexes/rebuild")
def rebuild_indexes():
    conn = connect_personal_ai()
    try:
        return rebuild_personal_ai_fts(conn)
    finally:
        conn.close()


@router.get("/memory")
def get_memories(status: str = Query(default="")):
    conn = connect_personal_ai()
    try:
        return list_memories(conn, status=status)
    finally:
        conn.close()


@router.post("/memory/candidates")
def add_memory_candidate(req: MemoryCreateReq):
    conn = connect_personal_ai()
    try:
        return create_memory_candidate(
            conn,
            fact_key=req.fact_key,
            fact_value=req.fact_value,
            subject_key=req.subject_key,
            sensitivity=req.sensitivity,
            confidence=req.confidence,
            valid_until=req.valid_until,
            auto_approve=req.auto_approve,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@router.post("/memory/{memory_id}/approve")
def approve_memory_endpoint(memory_id: str):
    conn = connect_personal_ai()
    try:
        return approve_memory(conn, memory_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Memory not found")
    finally:
        conn.close()


@router.patch("/memory/{memory_id}")
def patch_memory_endpoint(memory_id: str, req: MemoryPatchReq):
    conn = connect_personal_ai()
    try:
        return update_memory(conn, memory_id, fact_value=req.fact_value, memory_status=req.memory_status, valid_until=req.valid_until)
    except KeyError:
        raise HTTPException(status_code=404, detail="Memory not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@router.delete("/memory/{memory_id}")
def delete_memory_endpoint(memory_id: str):
    conn = connect_personal_ai()
    try:
        return delete_memory(conn, memory_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Memory not found")
    finally:
        conn.close()


@router.get("/conversations")
def list_conversations():
    conn = connect_personal_ai()
    try:
        rows = conn.execute("SELECT * FROM conversations WHERE retention_status = 'active' ORDER BY last_message_at DESC LIMIT 50").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: str):
    conn = connect_personal_ai()
    try:
        c = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        if not c:
            raise HTTPException(status_code=404, detail="Conversation not found")
        msgs = [dict(m) for m in conn.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY sequence_number ASC", (conv_id,)).fetchall()]
        return {**dict(c), "messages": msgs}
    finally:
        conn.close()


@router.patch("/conversations/{conv_id}")
def rename_conversation(conv_id: str, req: ConvRenameReq):
    conn = connect_personal_ai()
    try:
        with conn:
            cur = conn.execute("UPDATE conversations SET title = ? WHERE id = ?", (req.title[:120], conv_id))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Conversation not found")
        return {"id": conv_id, "title": req.title[:120]}
    finally:
        conn.close()


@router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: str):
    conn = connect_personal_ai()
    try:
        with conn:
            conn.execute("DELETE FROM pai_conversation_fts WHERE conversation_id = ?", (conv_id,))
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Conversation not found")
        return {"deleted": True, "id": conv_id}
    finally:
        conn.close()


@router.post("/documents/index")
async def index_document(file: UploadFile = File(...)):
    raw = await file.read()
    conn = connect_personal_ai()
    try:
        return index_document_bytes(conn, filename=file.filename or "document.txt", raw_bytes=raw)
    finally:
        conn.close()


@router.get("/documents")
def list_documents():
    conn = connect_personal_ai()
    try:
        rows = conn.execute("SELECT * FROM documents ORDER BY indexed_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.get("/documents/search")
def search_docs(q: str = Query(default=""), limit: int = Query(default=10, le=50)):
    conn = connect_personal_ai()
    try:
        return search_documents(conn, q, limit=limit)
    finally:
        conn.close()


@router.delete("/documents/{doc_id}/index")
def delete_doc_index(doc_id: str):
    conn = connect_personal_ai()
    try:
        return delete_document_index(conn, doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Document not found")
    finally:
        conn.close()


@router.post("/ask")
def ask_endpoint(req: AskReq):
    conn = connect_personal_ai()
    try:
        return ask_personal_ai(conn, question=req.question, conversation_id=req.conversation_id, domain=req.domain, use_ai=req.use_ai)
    finally:
        conn.close()


@router.post("/backup")
def create_backup():
    p = backup_personal_ai_db(reason="manual")
    return {"backup_created": p is not None, "filename": p.name if p else None}


@router.post("/restore")
def restore_backup(req: RestoreReq):
    bpath = get_personal_ai_backups_dir() / Path(req.backup_filename).name
    try:
        dst = restore_personal_ai_db(bpath)
        return {"restored": True, "db_path": str(dst)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/export")
def export_db():
    p = get_personal_ai_db_path()
    if not p.exists():
        raise HTTPException(status_code=404, detail="Personal AI database not initialized")
    return FileResponse(path=str(p), filename="personal_ai.db", media_type="application/octet-stream")
