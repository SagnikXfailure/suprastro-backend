"""Natural Language Understanding (NLU) & Conversational Context Engine for SuprAstro Personal AI."""
from __future__ import annotations

import re
import sqlite3
import unicodedata

from app.engines.search_nlp import detect_language, fold_iast_diacritics
from app.personal_ai.jyotisha_bridge import is_jyotisha_query

ROMAN_BN_MARKERS = {
    "kivabe", "kibhabe", "bojhao", "bojhaw", "bujhao", "amar", "amader",
    "er sathe", "kore", "koro", "eta", "ota", "keno", "kothay", "chokrobriddhi",
}

REFERENCE_PATTERNS = [
    re.compile(r"(?i)\b(it|that|this|the previous one|the second option|the first option|same as before|continue|earlier version)\b"),
    re.compile(r"(?i)\b(explain why|make it cheaper|what if i increase|don't understand the previous|from where we stopped|what we discussed)\b"),
    re.compile(r"(?i)\b(eta|ota|er sathe|previous)\b"),
    re.compile(r"(আগের|এটা|ওটা|আরও সহজ|চালিয়ে যাও)"),
]


def detect_mixed_language(text: str) -> dict:
    """Detect primary script language, Romanized Bengali, and output language constraints."""
    norm = unicodedata.normalize("NFC", text or "").strip()
    low = norm.lower()
    script_lang = detect_language(norm)

    is_roman_bn = any(m in low for m in ROMAN_BN_MARKERS)
    wants_bengali = (
        script_lang == "bn"
        or is_roman_bn
        or bool(re.search(r"(?i)\b(in bengali|in bangla|bengali te|bangla te|বাংলায়)\b", norm))
    )
    keep_english_terms = bool(re.search(r"(?i)\b(keep|retain).{0,25}(english|technical|code)\b", norm))
    wants_simple = bool(re.search(r"(?i)\b(simply|simple|easy|beginner|sahaj|সহজ|simple kore)\b", norm))

    return {
        "script_language": script_lang,
        "is_romanized_bengali": is_roman_bn,
        "response_language": "bn" if wants_bengali else script_lang,
        "keep_english_terms": keep_english_terms,
        "wants_simple": wants_simple,
    }


def classify_nlu_intent(query: str) -> str:
    q = fold_iast_diacritics(query)
    if is_jyotisha_query(query):
        return "jyotisha_query"
    if any(w in q for w in ("clarify", "what do you mean", "don't understand", "confused", "বুঝিনি")):
        return "clarification_request"
    if any(w in q for w in ("did we decide", "project decision", "architecture", "our project", "project files")):
        return "project_context_recall"
    if any(w in q for w in ("remember", "my preference", "my goal", "what did i tell", "what we discussed", "মনে রাখ")):
        return "personal_memory_recall"
    if any(w in q for w in ("my document", "my report", "my pdf", "in the file", "uploaded", "document")):
        return "document_question"
    if any(w in q for w in ("debug", "traceback", "stack trace", "exception", "bug", "error in")):
        return "debugging"
    if any(w in q for w in ("write code", "python code", "rust code", "typescript", "function", "snippet", "algorithm")):
        return "coding_assistance"
    if any(w in q for w in ("differ", "difference", "compare", "versus", "vs", "পার্থক্য", "compare koro")):
        return "comparison"
    if any(w in q for w in ("summarize", "summary", "tl;dr", "সারাংশ")):
        return "summarization"
    if any(w in q for w in ("calculate", "compute", "formula", "how much", "percentage", "increase the amount")):
        return "calculation"
    if any(w in q for w in ("plan", "roadmap", "milestone", "step by step", "steps to")):
        return "planning"
    if any(w in q for w in ("recommend", "should i", "which is better", "suitable", "cheaper")):
        return "recommendation"
    if any(w in q for w in ("current price", "today's rate", "latest version", "stock price", "interest rate today")):
        return "current_information_request"
    if any(w in q for w in ("write an email", "draft", "essay", "letter", "rewrite")):
        return "writing_request"
    if any(w in q for w in ("why", "reason", "suitable", "trade-off", "pros and cons")):
        return "reasoning"
    if any(w in q for w in ("continue", "what about", "make it", "same as before", "second option", "previous")):
        return "follow_up"
    if any(w in q for w in ("explain", "what is", "how does", "define", "bojhao", "kivabe", "কী", "ব্যাখ্যা", "क्या")):
        return "explanation"
    return "general_question"


def _extract_topic_from_history(recent_messages: list[dict]) -> str | None:
    for msg in reversed(recent_messages):
        if msg["role"] == "user":
            txt = msg["content"].strip()
            if not any(p.search(txt) for p in REFERENCE_PATTERNS) and len(txt) >= 4:
                return txt
    return None


def resolve_references(query: str, recent_messages: list[dict]) -> dict:
    """Resolve follow-up pronouns ('it', 'that', 'second option', 'previous') using recent turns."""
    norm = unicodedata.normalize("NFC", query or "").strip()
    has_ref = any(p.search(norm) for p in REFERENCE_PATTERNS)
    if not has_ref:
        return {
            "has_reference": False,
            "resolved_query": norm,
            "resolved_topic": None,
            "needs_clarification": False,
        }

    prior_topic = _extract_topic_from_history(recent_messages)
    if not prior_topic:
        # Check if any assistant message has numbered options for "second option"
        return {
            "has_reference": True,
            "resolved_query": norm,
            "resolved_topic": None,
            "needs_clarification": True,
        }

    # Combine prior topic with current follow-up constraint without altering numbers/negations
    rewritten = f"{prior_topic} — Follow-up: {norm}"
    return {
        "has_reference": True,
        "resolved_query": rewritten,
        "resolved_topic": prior_topic,
        "needs_clarification": False,
    }


def decompose_complex_query(query: str) -> list[str]:
    """Decompose multi-aspect or comparative queries into focused sub-queries."""
    norm = unicodedata.normalize("NFC", query or "").strip()

    # Pattern 1: "X differs from Y" / "X vs Y"
    m = re.search(r"(?i)(?:how\s+)?(.+?)\s+(?:differs?\s+from|versus|vs\.?|compared\s+to)\s+(.+?)[?.!]*$", norm)
    if m:
        left = re.sub(r"(?i)^(explain|compare|what is|difference between)\s+", "", m.group(1)).strip()
        right = m.group(2).strip()
        parts = [p for p in (left, right) if len(p) >= 2]
        if len(parts) >= 2:
            return parts

    # Pattern 2: Multi-aspect engineering/suitability query ("... with document search and personal memory")
    if " with " in norm.lower() or " and " in norm.lower():
        clauses = re.split(r"(?i)\b(?:with|and|alongside|plus)\b|,", norm)
        cleaned = [re.sub(r"(?i)^(tell me whether|explain|is|are|can)\s+", "", c).strip(" ?.") for c in clauses]
        valid = [c for c in cleaned if len(c) >= 4]
        if len(valid) >= 2:
            return [norm] + valid[:5]

    return [norm]


def analyze_nlu(conn: sqlite3.Connection, query: str, conversation_id: str | None = None) -> dict:
    """Full NLU pass: language/mixed-script, intent, reference resolution, decomposition, and rewriting."""
    recent_msgs: list[dict] = []
    conv_summary = ""
    if conversation_id:
        rows = conn.execute(
            "SELECT role, content, language FROM messages WHERE conversation_id = ? ORDER BY sequence_number DESC LIMIT 8",
            (conversation_id,),
        ).fetchall()
        recent_msgs = [dict(r) for r in reversed(rows)]
        crow = conn.execute("SELECT summary FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if crow:
            conv_summary = crow["summary"] or ""

    lang_info = detect_mixed_language(query)
    ref_info = resolve_references(query, recent_msgs)
    effective_query = ref_info["resolved_query"]
    intent = classify_nlu_intent(effective_query)
    sub_queries = decompose_complex_query(effective_query)

    return {
        "original_query": query,
        "rewritten_query": effective_query,
        "intent": intent,
        "language": lang_info,
        "reference_resolution": ref_info,
        "sub_queries": sub_queries,
        "recent_turns_count": len(recent_msgs),
        "conversation_summary": conv_summary,
    }


def update_conversation_summary(conn: sqlite3.Connection, conversation_id: str) -> str:
    """Maintain a compact summary of older turns so long conversations stay within token budgets."""
    msgs = conn.execute(
        "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY sequence_number ASC",
        (conversation_id,),
    ).fetchall()
    if len(msgs) <= 4:
        return ""
    older = msgs[:-4]
    user_topics = [m["content"][:80].replace("\n", " ") for m in older if m["role"] == "user"][-5:]
    summary = "Earlier topics: " + " | ".join(user_topics)
    with conn:
        conn.execute(
            "UPDATE conversations SET summary = ?, summary_version = summary_version + 1 WHERE id = ?",
            (summary, conversation_id),
        )
    return summary
