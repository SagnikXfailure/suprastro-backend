"""Dedicated SQLite connection, WAL/FK pragmas, backups, and migrations for Personal AI."""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sqlite3
import uuid

from app.config import DATA_DIR


def get_personal_ai_dir() -> Path:
    env_dir = os.environ.get("SUPRASTRO_PERSONAL_AI_DIR")
    base = Path(env_dir) if env_dir else (DATA_DIR / "personal_ai")
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_personal_ai_db_path() -> Path:
    env_db = os.environ.get("SUPRASTRO_PERSONAL_AI_DB_PATH")
    if env_db:
        p = Path(env_db)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    return get_personal_ai_dir() / "personal_ai.db"


def get_personal_ai_backups_dir() -> Path:
    d = get_personal_ai_dir() / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_uuid() -> str:
    return str(uuid.uuid4())


def connect_personal_ai(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_personal_ai_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def backup_personal_ai_db(db_path: Path | None = None, reason: str = "manual") -> Path | None:
    src = db_path or get_personal_ai_db_path()
    if not src.exists() or src.stat().st_size == 0:
        return None
    bdir = get_personal_ai_backups_dir()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dst = bdir / f"personal_ai_{reason}_{ts}.db"
    src_conn = sqlite3.connect(str(src), timeout=5.0)
    dst_conn = sqlite3.connect(str(dst), timeout=5.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dst


def restore_personal_ai_db(backup_path: Path, target_path: Path | None = None) -> Path:
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup not found: {backup_path}")
    dst = target_path or get_personal_ai_db_path()
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(str(backup_path), timeout=5.0)
    dst_conn = sqlite3.connect(str(dst), timeout=5.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dst


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS pai_schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    author_or_publisher TEXT NOT NULL DEFAULT 'Not specified',
    source_type TEXT NOT NULL,
    source_uri TEXT NULL,
    file_id TEXT NULL,
    edition_or_version TEXT NULL,
    published_at TEXT NULL,
    retrieved_at TEXT NULL,
    license_note TEXT NULL,
    reliability_level TEXT NOT NULL DEFAULT 'secondary',
    verification_notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS knowledge_records (
    id TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    canonical_text TEXT NOT NULL,
    simple_explanation TEXT NOT NULL DEFAULT '',
    technical_explanation TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'en',
    quality_status TEXT NOT NULL DEFAULT 'draft',
    confidence REAL NOT NULL DEFAULT 0.5 CHECK (confidence >= 0.0 AND confidence <= 1.0),
    record_version INTEGER NOT NULL DEFAULT 1,
    valid_from TEXT NULL,
    valid_until TEXT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_kr_domain_cat ON knowledge_records(domain, category);
CREATE INDEX IF NOT EXISTS idx_kr_quality ON knowledge_records(quality_status);

CREATE TABLE IF NOT EXISTS knowledge_claims (
    id TEXT PRIMARY KEY,
    knowledge_record_id TEXT NOT NULL REFERENCES knowledge_records(id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    object_text TEXT NOT NULL,
    qualifier_json TEXT NOT NULL DEFAULT '{}',
    claim_type TEXT NOT NULL DEFAULT 'definition',
    confidence REAL NOT NULL DEFAULT 0.5 CHECK (confidence >= 0.0 AND confidence <= 1.0),
    source_id TEXT NULL REFERENCES sources(id) ON DELETE SET NULL,
    source_locator TEXT NOT NULL DEFAULT '',
    verification_status TEXT NOT NULL DEFAULT 'draft',
    valid_from TEXT NULL,
    valid_until TEXT NULL
);

CREATE INDEX IF NOT EXISTS idx_kc_record ON knowledge_claims(knowledge_record_id);
CREATE INDEX IF NOT EXISTS idx_kc_source ON knowledge_claims(source_id);

CREATE TABLE IF NOT EXISTS concepts (
    id TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    domain TEXT NOT NULL,
    definition_record_id TEXT NULL REFERENCES knowledge_records(id) ON DELETE SET NULL,
    parent_concept_id TEXT NULL REFERENCES concepts(id) ON DELETE SET NULL,
    concept_type TEXT NOT NULL DEFAULT 'concept',
    preferred_language TEXT NOT NULL DEFAULT 'en'
);

CREATE INDEX IF NOT EXISTS idx_concepts_domain ON concepts(domain);

CREATE TABLE IF NOT EXISTS concept_aliases (
    id TEXT PRIMARY KEY,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    alias TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    script TEXT NOT NULL DEFAULT 'Latin',
    transliteration_scheme TEXT NULL,
    alias_type TEXT NOT NULL DEFAULT 'synonym',
    is_preferred INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_ca_concept ON concept_aliases(concept_id);
CREATE INDEX IF NOT EXISTS idx_ca_alias ON concept_aliases(alias);

CREATE TABLE IF NOT EXISTS knowledge_relations (
    id TEXT PRIMARY KEY,
    source_concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL,
    target_concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    source_id TEXT NULL REFERENCES sources(id) ON DELETE SET NULL,
    confidence REAL NOT NULL DEFAULT 0.7,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_krel_src ON knowledge_relations(source_concept_id);
CREATE INDEX IF NOT EXISTS idx_krel_tgt ON knowledge_relations(target_concept_id);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT 'GENERAL',
    started_at TEXT NOT NULL,
    last_message_at TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    summary_version INTEGER NOT NULL DEFAULT 0,
    is_archived INTEGER NOT NULL DEFAULT 0,
    retention_status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sequence_number INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    created_at TEXT NOT NULL,
    token_estimate INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, sequence_number);

CREATE TABLE IF NOT EXISTS personal_facts (
    id TEXT PRIMARY KEY,
    subject_key TEXT NOT NULL DEFAULT 'user',
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    value_type TEXT NOT NULL DEFAULT 'string',
    user_confirmed INTEGER NOT NULL DEFAULT 0,
    memory_status TEXT NOT NULL DEFAULT 'candidate',
    sensitivity TEXT NOT NULL DEFAULT 'personal',
    source_conversation_id TEXT NULL REFERENCES conversations(id) ON DELETE SET NULL,
    source_message_id TEXT NULL REFERENCES messages(id) ON DELETE SET NULL,
    source_id TEXT NULL REFERENCES sources(id) ON DELETE SET NULL,
    confidence REAL NOT NULL DEFAULT 0.7,
    valid_from TEXT NULL,
    valid_until TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pf_status ON personal_facts(memory_status);
CREATE INDEX IF NOT EXISTS idx_pf_key ON personal_facts(subject_key, fact_key);

CREATE TABLE IF NOT EXISTS personal_preferences (
    id TEXT PRIMARY KEY,
    preference_category TEXT NOT NULL,
    preference_key TEXT NOT NULL,
    preference_value TEXT NOT NULL,
    strength TEXT NOT NULL DEFAULT 'explicit',
    explicitly_stated INTEGER NOT NULL DEFAULT 1,
    source_conversation_id TEXT NULL REFERENCES conversations(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS personal_goals (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    domain TEXT NOT NULL DEFAULT 'GENERAL',
    status TEXT NOT NULL DEFAULT 'active',
    priority INTEGER NOT NULL DEFAULT 2,
    start_date TEXT NULL,
    target_date TEXT NULL,
    progress_percent REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    project_type TEXT NOT NULL DEFAULT 'software',
    status TEXT NOT NULL DEFAULT 'active',
    root_path TEXT NULL,
    technology_stack TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_decisions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    decision_title TEXT NOT NULL,
    decision TEXT NOT NULL,
    reasoning TEXT NOT NULL DEFAULT '',
    alternatives_considered TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'accepted',
    source_conversation_id TEXT NULL REFERENCES conversations(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    supersedes_decision_id TEXT NULL
);

CREATE TABLE IF NOT EXISTS conversation_memory_links (
    id TEXT PRIMARY KEY,
    memory_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id TEXT NULL REFERENCES messages(id) ON DELETE SET NULL,
    evidence_excerpt TEXT NOT NULL DEFAULT '',
    link_type TEXT NOT NULL DEFAULT 'derived_from'
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    local_uri TEXT NOT NULL,
    mime_type TEXT NOT NULL DEFAULT 'text/plain',
    file_size INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL,
    document_type TEXT NOT NULL DEFAULT 'txt',
    language TEXT NOT NULL DEFAULT 'en',
    indexed_at TEXT NOT NULL,
    modified_at TEXT NOT NULL,
    index_status TEXT NOT NULL DEFAULT 'indexed',
    is_available INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    page_number INTEGER NULL,
    heading_path TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    chunk_hash TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dc_doc ON document_chunks(document_id, chunk_index);

CREATE TABLE IF NOT EXISTS tasks_and_events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    item_type TEXT NOT NULL DEFAULT 'task',
    status TEXT NOT NULL DEFAULT 'pending',
    priority TEXT NOT NULL DEFAULT 'normal',
    due_at TEXT NULL,
    completed_at TEXT NULL,
    source_conversation_id TEXT NULL REFERENCES conversations(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS external_research_cache (
    id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    result_title TEXT NOT NULL,
    result_summary TEXT NOT NULL,
    source_uri TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '',
    published_at TEXT NULL,
    retrieved_at TEXT NOT NULL,
    expires_at TEXT NULL,
    reliability_level TEXT NOT NULL DEFAULT 'secondary',
    content_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_audit_log (
    id TEXT PRIMARY KEY,
    operation TEXT NOT NULL,
    record_type TEXT NOT NULL,
    record_id TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'user',
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

-- 5 SEPARATE FTS5 INDEXES (Section 7)
CREATE VIRTUAL TABLE IF NOT EXISTS pai_knowledge_fts USING fts5(
    record_id UNINDEXED,
    domain UNINDEXED,
    category UNINDEXED,
    title,
    canonical_text,
    simple_explanation,
    technical_explanation,
    tokenize='unicode61 remove_diacritics 0'
);

CREATE VIRTUAL TABLE IF NOT EXISTS pai_personal_context_fts USING fts5(
    record_id UNINDEXED,
    record_type UNINDEXED,
    fact_key,
    fact_value,
    tokenize='unicode61 remove_diacritics 0'
);

CREATE VIRTUAL TABLE IF NOT EXISTS pai_conversation_fts USING fts5(
    message_id UNINDEXED,
    conversation_id UNINDEXED,
    role UNINDEXED,
    content,
    tokenize='unicode61 remove_diacritics 0'
);

CREATE VIRTUAL TABLE IF NOT EXISTS pai_document_fts USING fts5(
    chunk_id UNINDEXED,
    document_id UNINDEXED,
    heading_path,
    text,
    tokenize='unicode61 remove_diacritics 0'
);

CREATE VIRTUAL TABLE IF NOT EXISTS pai_research_fts USING fts5(
    research_id UNINDEXED,
    query,
    result_title,
    result_summary,
    tokenize='unicode61 remove_diacritics 0'
);

-- Transactional Sync Triggers
CREATE TRIGGER IF NOT EXISTS trg_kr_ai AFTER INSERT ON knowledge_records BEGIN
    INSERT INTO pai_knowledge_fts(record_id, domain, category, title, canonical_text, simple_explanation, technical_explanation)
    VALUES (new.id, new.domain, new.category, new.title, new.canonical_text, new.simple_explanation, new.technical_explanation);
END;

CREATE TRIGGER IF NOT EXISTS trg_kr_ad AFTER DELETE ON knowledge_records BEGIN
    DELETE FROM pai_knowledge_fts WHERE record_id = old.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_kr_au AFTER UPDATE ON knowledge_records BEGIN
    DELETE FROM pai_knowledge_fts WHERE record_id = old.id;
    INSERT INTO pai_knowledge_fts(record_id, domain, category, title, canonical_text, simple_explanation, technical_explanation)
    VALUES (new.id, new.domain, new.category, new.title, new.canonical_text, new.simple_explanation, new.technical_explanation);
END;

CREATE TRIGGER IF NOT EXISTS trg_pf_ai AFTER INSERT ON personal_facts WHEN new.memory_status = 'approved' BEGIN
    INSERT INTO pai_personal_context_fts(record_id, record_type, fact_key, fact_value)
    VALUES (new.id, 'fact', new.fact_key, new.fact_value);
END;

CREATE TRIGGER IF NOT EXISTS trg_pf_ad AFTER DELETE ON personal_facts BEGIN
    DELETE FROM pai_personal_context_fts WHERE record_id = old.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_pf_au AFTER UPDATE ON personal_facts BEGIN
    DELETE FROM pai_personal_context_fts WHERE record_id = old.id;
    INSERT INTO pai_personal_context_fts(record_id, record_type, fact_key, fact_value)
    SELECT new.id, 'fact', new.fact_key, new.fact_value WHERE new.memory_status = 'approved';
END;

CREATE TRIGGER IF NOT EXISTS trg_msg_ai AFTER INSERT ON messages BEGIN
    INSERT INTO pai_conversation_fts(message_id, conversation_id, role, content)
    VALUES (new.id, new.conversation_id, new.role, new.content);
END;

CREATE TRIGGER IF NOT EXISTS trg_msg_ad AFTER DELETE ON messages BEGIN
    DELETE FROM pai_conversation_fts WHERE message_id = old.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_dc_ai AFTER INSERT ON document_chunks BEGIN
    INSERT INTO pai_document_fts(chunk_id, document_id, heading_path, text)
    VALUES (new.id, new.document_id, new.heading_path, new.text);
END;

CREATE TRIGGER IF NOT EXISTS trg_dc_ad AFTER DELETE ON document_chunks BEGIN
    DELETE FROM pai_document_fts WHERE chunk_id = old.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_rc_ai AFTER INSERT ON external_research_cache BEGIN
    INSERT INTO pai_research_fts(research_id, query, result_title, result_summary)
    VALUES (new.id, new.query, new.result_title, new.result_summary);
END;

CREATE TRIGGER IF NOT EXISTS trg_rc_ad AFTER DELETE ON external_research_cache BEGIN
    DELETE FROM pai_research_fts WHERE research_id = old.id;
END;
"""


def run_personal_ai_migrations(db_path: Path | None = None) -> list[str]:
    """Run idempotent migrations on personal_ai.db with automatic pre-migration backup."""
    target = db_path or get_personal_ai_db_path()
    backup_personal_ai_db(target, reason="pre_migration")
    conn = connect_personal_ai(target)
    applied: list[str] = []
    try:
        conn.executescript(SCHEMA_SQL)
        existing = {r["version"] for r in conn.execute("SELECT version FROM pai_schema_migrations").fetchall()}
        if "001_personal_ai_core" not in existing:
            conn.execute(
                "INSERT INTO pai_schema_migrations(version, description, applied_at) VALUES (?, ?, ?)",
                ("001_personal_ai_core", "Personal AI relational schema, memory, documents, graph, and 5 FTS5 indexes", utc_now_iso()),
            )
            applied.append("001_personal_ai_core")

        if "002_personal_ai_nlu_and_models" not in existing:
            kr_cols = {r[1] for r in conn.execute("PRAGMA table_info(knowledge_records)").fetchall()}
            for col_name, col_def in [
                ("practical_examples", "TEXT NOT NULL DEFAULT ''"),
                ("common_misconceptions", "TEXT NOT NULL DEFAULT ''"),
                ("prerequisites", "TEXT NOT NULL DEFAULT ''"),
                ("source_locator", "TEXT NOT NULL DEFAULT ''"),
                ("last_reviewed_at", "TEXT NOT NULL DEFAULT ''"),
            ]:
                if col_name not in kr_cols:
                    conn.execute(f"ALTER TABLE knowledge_records ADD COLUMN {col_name} {col_def}")

            conv_cols = {r[1] for r in conn.execute("PRAGMA table_info(conversations)").fetchall()}
            if "constraints_json" not in conv_cols:
                conn.execute("ALTER TABLE conversations ADD COLUMN constraints_json TEXT NOT NULL DEFAULT '{}'")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pai_model_registry (
                    id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    quantization TEXT NOT NULL DEFAULT 'Q4_K_M',
                    sha256 TEXT NOT NULL DEFAULT '',
                    expected_size_bytes INTEGER NOT NULL DEFAULT 0,
                    min_ram_gb REAL NOT NULL DEFAULT 4.0,
                    default_context INTEGER NOT NULL DEFAULT 2048,
                    license TEXT NOT NULL DEFAULT 'Apache-2.0',
                    source_url TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 0,
                    registered_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT INTO pai_schema_migrations(version, description, applied_at) VALUES (?, ?, ?)",
                ("002_personal_ai_nlu_and_models", "Add NLU/provenance columns, conversation constraints, and local model registry", utc_now_iso()),
            )
            applied.append("002_personal_ai_nlu_and_models")
        conn.commit()
    finally:
        conn.close()
    return applied


def rebuild_personal_ai_fts(conn: sqlite3.Connection) -> dict:
    """Rebuild all 5 FTS5 indexes transactionally from their source tables."""
    with conn:
        conn.execute("DELETE FROM pai_knowledge_fts;")
        conn.execute(
            """
            INSERT INTO pai_knowledge_fts(record_id, domain, category, title, canonical_text, simple_explanation, technical_explanation)
            SELECT id, domain, category, title, canonical_text, simple_explanation, technical_explanation FROM knowledge_records;
            """
        )
        conn.execute("DELETE FROM pai_personal_context_fts;")
        conn.execute(
            """
            INSERT INTO pai_personal_context_fts(record_id, record_type, fact_key, fact_value)
            SELECT id, 'fact', fact_key, fact_value FROM personal_facts WHERE memory_status = 'approved';
            """
        )
        conn.execute("DELETE FROM pai_conversation_fts;")
        conn.execute(
            """
            INSERT INTO pai_conversation_fts(message_id, conversation_id, role, content)
            SELECT id, conversation_id, role, content FROM messages;
            """
        )
        conn.execute("DELETE FROM pai_document_fts;")
        conn.execute(
            """
            INSERT INTO pai_document_fts(chunk_id, document_id, heading_path, text)
            SELECT id, document_id, heading_path, text FROM document_chunks;
            """
        )
        conn.execute("DELETE FROM pai_research_fts;")
        conn.execute(
            """
            INSERT INTO pai_research_fts(research_id, query, result_title, result_summary)
            SELECT id, query, result_title, result_summary FROM external_research_cache;
            """
        )
    return {"rebuilt": True}
