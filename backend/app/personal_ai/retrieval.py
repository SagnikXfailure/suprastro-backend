"""Hybrid Retrieval Engine: FTS5/BM25 + Alias/Typo Matching + Query Decomposition + Knowledge Graph."""
from __future__ import annotations

import re
import sqlite3
import time
import unicodedata

from app.engines.search_nlp import detect_language, fold_iast_diacritics
from app.personal_ai.documents import search_documents
from app.personal_ai.memory import get_active_memories
from app.personal_ai.nlu import classify_nlu_intent, decompose_complex_query

QUALITY_SCORE = {
    "verified": 1.0,
    "reviewed": 0.8,
    "contested": 0.65,
    "time_sensitive": 0.6,
    "draft": 0.5,
    "retired": 0.1,
}

BENGALI_ROMAN_MAP = {
    "gor": "গড়",
    "chokrobriddhi": "চক্রবৃদ্ধি",
    "mudrasphiti": "মুদ্রাস্ফীতি",
    "onubad": "অনুবাদ",
    "juktakkhor": "যুক্তাক্ষর",
    "python": "পাইথন",
}


def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
        prev = curr
    return prev[-1]


def classify_personal_intent(query: str) -> str:
    q = fold_iast_diacritics(query)
    if any(w in q for w in ("differ", "difference", "compare", "versus", "vs", "পার্থক্য", "तुलना")):
        return "compare"
    if any(w in q for w in ("summarize", "summary", "document", "report", "file", "সারাংশ")):
        return "summarize"
    if any(w in q for w in ("remember", "my ", "goal", "project", "preference", "মনে রাখ")):
        return "recall"
    if any(w in q for w in ("debug", "error", "traceback", "fix", "bug")):
        return "debug"
    if any(w in q for w in ("plan", "milestone", "roadmap", "schedule")):
        return "plan"
    if any(w in q for w in ("explain", "what is", "how does", "define", "কী", "ব্যাখ্যা", "क्या")):
        return "explain"
    return "explain"


def decompose_query(query: str) -> list[str]:
    """Split comparative/multi-part queries into focused sub-queries (e.g., 'TCP differs from UDP' -> ['TCP', 'UDP'])."""
    q_norm = unicodedata.normalize("NFC", query or "").strip()
    m = re.search(r"(?i)(?:how\s+)?(.+?)\s+(?:differs?\s+from|versus|vs\.?|compared\s+to|and)\s+(.+?)[?.!]*$", q_norm)
    if m:
        left = re.sub(r"(?i)^(explain|compare|what is|difference between)\s+", "", m.group(1)).strip()
        right = m.group(2).strip()
        parts = [p for p in (left, right) if len(p) >= 2]
        if len(parts) >= 2:
            return parts
    return [q_norm]


def _safe_fts_expr(text_val: str) -> str:
    cleaned = re.sub(r'["*:^()\[\]{}\\/|<>~!@#$%&=+,;?.-]+', " ", text_val or "").strip()
    stop = {"what", "is", "the", "how", "does", "from", "differ", "differs", "explain", "and", "or", "in", "of", "to", "a", "an", "between", "my"}
    tokens = []
    for t in cleaned.split():
        tl = t.lower()
        if tl in stop or len(tl) < 2:
            continue
        tokens.append(f'"{t}"*')
        if tl in BENGALI_ROMAN_MAP:
            tokens.append(f'"{BENGALI_ROMAN_MAP[tl]}"*')
    return " OR ".join(list(dict.fromkeys(tokens))[:8])


def hybrid_retrieve(
    conn: sqlite3.Connection,
    *,
    query: str,
    domain: str = "",
    limit: int = 8,
    include_memory: bool = True,
    include_documents: bool = True,
) -> dict:
    """Hybrid retrieval across knowledge_records (FTS5 + aliases + typos + graph), memory, and documents."""
    t0 = time.perf_counter()
    q_norm = unicodedata.normalize("NFC", query or "").strip()
    lang = detect_language(q_norm)
    intent = classify_nlu_intent(q_norm)
    sub_queries = decompose_complex_query(q_norm)

    scored: dict[str, dict] = {}
    graph_notes: list[str] = []

    def _add_record(row: sqlite3.Row, lexical_score: float, entity_bonus: float = 0.0) -> None:
        rid = row["id"]
        qual = QUALITY_SCORE.get(row["quality_status"], 0.5)
        # Embeddings unavailable -> redistribute 0.30 semantic weight to lexical + entity match
        total_score = round(0.50 * lexical_score + 0.25 * entity_bonus + 0.15 * qual + 0.10 * row["confidence"], 4)
        if rid not in scored or total_score > scored[rid]["score"]:
            sources = conn.execute(
                """
                SELECT s.id, s.source_name, s.source_type, s.source_uri, s.reliability_level
                FROM knowledge_claims kc
                JOIN sources s ON s.id = kc.source_id
                WHERE kc.knowledge_record_id = ?
                """,
                (rid,),
            ).fetchall()
            scored[rid] = {
                "id": rid,
                "domain": row["domain"],
                "category": row["category"],
                "title": row["title"],
                "canonical_text": row["canonical_text"],
                "simple_explanation": row["simple_explanation"],
                "technical_explanation": row["technical_explanation"],
                "quality_status": row["quality_status"],
                "confidence": row["confidence"],
                "score": total_score,
                "sources": [dict(s) for s in sources],
            }

    for sq in sub_queries:
        expr = _safe_fts_expr(sq)
        if expr:
            sql = """
                SELECT kr.*, bm25(pai_knowledge_fts, 10.0, 4.0, 3.0, 2.0) AS bscore
                FROM pai_knowledge_fts
                JOIN knowledge_records kr ON kr.id = pai_knowledge_fts.record_id
                WHERE pai_knowledge_fts MATCH ?
            """
            params: list = [expr]
            if domain:
                sql += " AND kr.domain = ?"
                params.append(domain)
            sql += " ORDER BY bscore ASC LIMIT ?"
            params.append(limit)
            try:
                for r in conn.execute(sql, params).fetchall():
                    lex = min(1.0, 1.0 / (1.0 + max(0.0, -float(r["bscore"])) * 0.05))
                    _add_record(r, lexical_score=lex, entity_bonus=0.2)
            except Exception:
                pass

        # Alias matching (exact for short tokens, substring for >= 4 chars)
        sq_low = sq.lower()
        stop_alias = {
            "what", "is", "the", "my", "in", "on", "at", "of", "to", "for", "by", "an", "as", "or",
            "do", "does", "say", "are", "was", "were", "exact", "tell", "about", "how", "why",
            "কী", "কি", "হয়", "হয়", "আমার", "क्या", "है", "मेरा",
        }
        raw_tokens = [
            t.lower()
            for t in re.sub(r'[?.!,;:"\'()]+', " ", sq_low).split()
            if len(t) >= 2 and t.lower() not in stop_alias
        ]
        alias_terms = [sq_low] + raw_tokens + [BENGALI_ROMAN_MAP[t] for t in raw_tokens if t in BENGALI_ROMAN_MAP]
        for aterm in list(dict.fromkeys(alias_terms))[:6]:
            if len(aterm) >= 4:
                alias_rows = conn.execute(
                    """
                    SELECT DISTINCT kr.*
                    FROM concept_aliases ca
                    JOIN concepts c ON c.id = ca.concept_id
                    JOIN knowledge_records kr ON kr.id = c.definition_record_id
                    WHERE LOWER(ca.alias) = ? OR LOWER(ca.alias) LIKE ?
                    LIMIT ?
                    """,
                    (aterm, f"%{aterm}%", limit),
                ).fetchall()
            else:
                alias_rows = conn.execute(
                    """
                    SELECT DISTINCT kr.*
                    FROM concept_aliases ca
                    JOIN concepts c ON c.id = ca.concept_id
                    JOIN knowledge_records kr ON kr.id = c.definition_record_id
                    WHERE LOWER(ca.alias) = ?
                    LIMIT ?
                    """,
                    (aterm, limit),
                ).fetchall()
            for r in alias_rows:
                _add_record(r, lexical_score=0.85, entity_bonus=0.9)

    # Typo-tolerant fallback if < 2 hits (Levenshtein <= 2 on single tokens >= 4 chars)
    if len(scored) < 2:
        tokens = [t.lower() for t in re.findall(r"\w+", q_norm) if len(t) >= 4]
        if tokens:
            cand_rows = conn.execute(
                """
                SELECT ca.alias AS txt, c.definition_record_id AS rid
                FROM concept_aliases ca
                JOIN concepts c ON c.id = ca.concept_id
                WHERE c.definition_record_id IS NOT NULL
                UNION
                SELECT title AS txt, id AS rid FROM knowledge_records
                """
            ).fetchall()
            matched_rids = set()
            for tok in tokens:
                for cr in cand_rows:
                    for word in re.findall(r"\w+", cr["txt"].lower()):
                        if len(word) >= 4 and abs(len(word) - len(tok)) <= 2 and _levenshtein(tok, word) <= 2:
                            matched_rids.add(cr["rid"])
                            break
            for mrid in list(matched_rids)[:4]:
                row = conn.execute("SELECT * FROM knowledge_records WHERE id = ?", (mrid,)).fetchone()
                if row and (not domain or row["domain"] == domain):
                    _add_record(row, lexical_score=0.65, entity_bonus=0.7)

    # Knowledge Graph 1-hop expansion for top retrieved concepts
    top_ids = [item["id"] for item in sorted(scored.values(), key=lambda x: x["score"], reverse=True)[:3]]
    for tid in top_ids:
        cid = f"concept.{tid}"
        rels = conn.execute(
            """
            SELECT r.relation_type, r.notes, c2.definition_record_id AS related_rid
            FROM knowledge_relations r
            JOIN concepts c2 ON c2.id = r.target_concept_id
            WHERE r.source_concept_id = ?
            UNION
            SELECT r.relation_type, r.notes, c1.definition_record_id AS related_rid
            FROM knowledge_relations r
            JOIN concepts c1 ON c1.id = r.source_concept_id
            WHERE r.target_concept_id = ?
            """,
            (cid, cid),
        ).fetchall()
        for rel in rels:
            if rel["notes"]:
                graph_notes.append(f"[{rel['relation_type']}] {rel['notes']}")
            rrid = rel["related_rid"]
            if rrid and rrid not in scored:
                row = conn.execute("SELECT * FROM knowledge_records WHERE id = ?", (rrid,)).fetchone()
                if row and (not domain or row["domain"] == domain):
                    _add_record(row, lexical_score=0.45, entity_bonus=0.5)

    ranked = sorted(scored.values(), key=lambda x: x["score"], reverse=True)[:limit]

    # Personal Memory retrieval (approved & non-expired only)
    memories: list[dict] = []
    if include_memory:
        expr = _safe_fts_expr(q_norm)
        if expr:
            try:
                mrows = conn.execute(
                    """
                    SELECT pf.*
                    FROM pai_personal_context_fts pcf
                    JOIN personal_facts pf ON pf.id = pcf.record_id
                    WHERE pai_personal_context_fts MATCH ? AND pf.memory_status = 'approved'
                    LIMIT 5
                    """,
                    (expr,),
                ).fetchall()
                memories = [dict(m) for m in mrows]
            except Exception:
                memories = []
        if not memories and intent == "recall":
            memories = get_active_memories(conn, limit=5)

    # Local Document retrieval
    doc_hits = search_documents(conn, q_norm, limit=4) if include_documents else []

    # Evidence classification with keyword-overlap sanity gate
    content_tokens = [
        t.lower()
        for t in re.findall(r"\w+", q_norm)
        if len(t) >= 3 and t.lower() not in {"what", "when", "where", "which", "who", "how", "why", "the", "and", "for", "with", "from", "that", "this", "exact", "tell", "explain", "does", "are"}
    ]
    has_contested = any(r["quality_status"] == "contested" for r in ranked)
    if not ranked and not memories and not doc_hits:
        evidence_status = "insufficient"
    elif has_contested:
        evidence_status = "conflicting"
    elif ranked and not memories and not doc_hits and len(content_tokens) >= 2:
        top_blob = f"{ranked[0]['title']} {ranked[0]['canonical_text']}".lower()
        overlap = sum(1 for tok in content_tokens if tok in top_blob)
        if overlap == 0 and ranked[0]["score"] < 0.70:
            evidence_status = "insufficient"
            ranked = []
        elif overlap < 2 and len(content_tokens) >= 3 and ranked[0]["score"] < 0.75:
            evidence_status = "insufficient"
            ranked = []
        elif ranked[0]["score"] >= 0.45:
            evidence_status = "relevant"
        else:
            evidence_status = "partial"
    elif ranked and ranked[0]["score"] >= 0.45:
        evidence_status = "relevant"
    elif memories or doc_hits:
        evidence_status = "relevant"
    else:
        evidence_status = "partial"

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "query": q_norm,
        "detected_language": lang,
        "intent": intent,
        "sub_queries": sub_queries,
        "evidence_status": evidence_status,
        "semantic_active": False,
        "latency_ms": latency_ms,
        "records": ranked,
        "graph_relations": list(dict.fromkeys(graph_notes))[:6],
        "memories": memories,
        "document_chunks": doc_hits,
    }
