"""Lightweight Multilingual NLP Pipeline & Weighted SQLite FTS5 BM25 Search."""
from __future__ import annotations

import re
import time
import unicodedata
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import KnowledgeEntry

STOPWORDS = {
    "what", "is", "the", "a", "an", "in", "of", "and", "or", "to", "for", "how", "why",
    "when", "where", "between", "explain", "tell", "me", "about", "does", "do", "two",
    "difference", "happens", "with", "on", "are", "from",
    "কী", "কি", "কেন", "হয়", "হয়", "এবং", "ও", "মধ্যে", "ব্যাখ্যা", "করুন", "দুটি", "ঘরে", "প্রভাব",
    "क्या", "है", "क्यों", "और", "में", "का", "की", "के", "होता", "बताएं", "भाव",
}

SYNONYM_GROUPS: list[tuple[str, list[str]]] = [
    ("graha.surya", ["sun", "surya", "sūrya", "ravi", "সূর্য", "रवि", "सूर्य", "太阳", "sol", "soleil", "matahari", "الشمس", "سورج"]),
    ("graha.chandra", ["moon", "chandra", "candra", "soma", "চাঁদ", "চন্দ্র", "चंद्र", "चांद", "月亮", "luna", "lune", "bulan", "القمر", "چاند"]),
    ("graha.mangala", ["mars", "mangala", "maṅgala", "kuja", "মঙ্গল", "मंगल", "火星", "marte", "المريخ", "مریخ"]),
    ("graha.budha", ["mercury", "budha", "বুধ", "बुध", "水星", "mercurio", "mercure", "عطارد"]),
    ("graha.guru", ["jupiter", "guru", "brihaspati", "bṛhaspati", "বৃহস্পতি", "गुरु", "बृहस्पति", "木星", "júpiter", "المشتري", "مشتری"]),
    ("graha.shukra", ["venus", "shukra", "śukra", "শুক্র", "शुक्र", "金星", "vénus", "الزهرة", "زہرہ"]),
    ("graha.shani", ["saturn", "shani", "śani", "শনি", "शनि", "土星", "saturno", "saturne", "زحل"]),
    ("graha.rahu", ["rahu", "rāhu", "রাহু", "राहु", "罗睺", "راهو"]),
    ("graha.ketu", ["ketu", "কেতু", "केतु", "计都", "كيتو"]),
    ("bhava.07", ["seventh house", "7th house", "saptama", "kalatra", "সপ্তম ঘর", "সপ্তম ভাব", "सातवें भाव", "सातवां भाव"]),
    ("bhava.01", ["first house", "1st house", "lagna", "ascendant", "লগ্ন", "लग्न"]),
    ("dasha.vimshottari", ["vimshottari", "viṃśottarī", "dasha", "daśā", "দশা", "বিংশোत्तरी", "বিংশোত্তরী", "विंशोत्तरी", "दशा"]),
    ("varga.d9", ["d9", "navamsha", "navamsa", "navāṃśa", "নবাংশ", "नवांश"]),
    ("varga.d1", ["d1", "rashi", "rāśi", "রাশি", "राशि"]),
    ("nakshatra.rohini", ["rohini", "rohiṇī", "রোহিণী", "रोहिणी"]),
    ("yoga.neechabhanga", ["neechabhanga", "nīcabhaṅga", "नीचभंग", "নীচভঙ্গ"]),
    ("matching.ashtakoota", ["ashtakoota", "aṣṭakūṭa", "matching", "guna milan", "অষ্টকূট", "अष्टकूट"]),
    ("bengal.bangabda", ["bangabda", "baṅgābda", "bengali calendar", "poila boishakh", "বঙ্গাব্দ", "বাংলা পঞ্জিকা", "পহেলা বৈশাখ"]),
    ("bengal.panjika", ["panjika", "pañjikā", "surya siddhanta", "visuddha", "vishuddha", "drik", "পঞ্জিকা", "বিশুদ্ধ সিদ্ধান্ত", "সূর্যসিদ্ধান্ত"]),
]


def normalize_unicode(text_val: str) -> str:
    return unicodedata.normalize("NFC", text_val or "").strip()


def fold_iast_diacritics(text_val: str) -> str:
    """Fold IAST diacritics (ā->a, ś->s, ṣ->s, ṇ->n, ṃ->m, ṛ->r) for ASCII-friendly matching."""
    nfd = unicodedata.normalize("NFD", text_val or "")
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return stripped.lower()


def detect_language(query: str) -> str:
    q = normalize_unicode(query)
    for ch in q:
        cp = ord(ch)
        if 0x0980 <= cp <= 0x09FF:
            return "bn"
        if 0x0900 <= cp <= 0x097F:
            return "hi"
        if 0x0600 <= cp <= 0x06FF:
            return "ar"
        if 0x4E00 <= cp <= 0x9FFF:
            return "zh-CN"
    return "en"


def extract_entities(query: str) -> list[dict]:
    q_norm = normalize_unicode(query).lower()
    q_fold = fold_iast_diacritics(query)
    found: list[dict] = []
    seen: set[str] = set()
    for canonical_id, aliases in SYNONYM_GROUPS:
        for alias in aliases:
            alias_l = alias.lower()
            alias_f = fold_iast_diacritics(alias)
            if (len(alias_l) >= 2 and alias_l in q_norm) or (len(alias_f) >= 2 and alias_f in q_fold):
                if canonical_id not in seen:
                    seen.add(canonical_id)
                    found.append({"entity_id": canonical_id, "matched_term": alias})
                break
    return found


def classify_intent(query: str) -> str:
    q = fold_iast_diacritics(query)
    if any(w in q for w in ("difference", "differ", "compare", "vs", "পার্থক্য", "अंतर", "ভিন্ন")):
        return "comparison"
    if any(w in q for w in ("seventh", "7th", "house", "bhava", "ঘরে", "भाव में", "in the")):
        return "placement_interpretation"
    if any(w in q for w in ("bangabda", "panjika", "puja", "sankranti", "বঙ্গাব্দ", "পঞ্জিকা", "দুর্গাপূজা")):
        return "regional_custom"
    if any(w in q for w in ("what is", "explain", "define", "কী", "ব্যাখ্যা", "क्या है")):
        return "definition"
    return "general_search"


def _sanitize_fts_tokens(text_val: str) -> list[str]:
    cleaned = re.sub(r'["*:^()\[\]{}\\/|<>~!@#$%&=+,;?.-]+', " ", text_val)
    tokens = []
    for tok in cleaned.split():
        tl = tok.lower()
        if tl in {"or", "and", "not", "near"} or tl in STOPWORDS:
            continue
        if len(tok) >= 2:
            tokens.append(tok)
    return tokens


def build_fts_match_expression(query: str, entities: list[dict]) -> str:
    tokens = _sanitize_fts_tokens(query)
    folded_tokens = _sanitize_fts_tokens(fold_iast_diacritics(query))

    parts: list[str] = []
    for tok in tokens[:8]:
        parts.append(f'"{tok}"*')
    for ft in folded_tokens[:8]:
        if ft not in tokens:
            parts.append(f'"{ft}"*')

    # Expand with canonical ASCII English terms for cross-language queries (e.g. Bengali/Hindi -> English/IAST)
    entity_expansions = {
        "graha.surya": ["Surya", "Sun"],
        "graha.chandra": ["Chandra", "Moon"],
        "graha.mangala": ["Mangala", "Mars"],
        "graha.budha": ["Budha", "Mercury"],
        "graha.guru": ["Guru", "Jupiter"],
        "graha.shukra": ["Shukra", "Venus"],
        "graha.shani": ["Shani", "Saturn"],
        "graha.rahu": ["Rahu"],
        "graha.ketu": ["Ketu"],
        "bhava.07": ["Seventh", "Saptama"],
        "bhava.01": ["First", "Lagna"],
        "dasha.vimshottari": ["Vimshottari", "Dasha"],
        "varga.d9": ["D9", "Navamsha", "Navamsa"],
        "varga.d1": ["D1", "Rashi"],
        "nakshatra.rohini": ["Rohini"],
        "yoga.neechabhanga": ["Neechabhanga"],
        "matching.ashtakoota": ["Ashtakoota"],
        "bengal.bangabda": ["Bangabda", "Bengali"],
        "bengal.panjika": ["Panjika", "Siddhanta"],
    }
    for ent in entities:
        for exp in entity_expansions.get(ent["entity_id"], []):
            parts.append(f'"{exp}"*')

    # Deduplicate preserving order
    unique = list(dict.fromkeys(parts))
    return " OR ".join(unique)


def analyze_query(query: str) -> dict:
    norm = normalize_unicode(query)
    lang = detect_language(norm)
    entities = extract_entities(norm)
    intent = classify_intent(norm)
    fts_expr = build_fts_match_expression(norm, entities)
    return {
        "original_query": query,
        "normalized_query": norm,
        "folded_query": fold_iast_diacritics(norm),
        "detected_language": lang,
        "intent": intent,
        "entities": entities,
        "fts_expression": fts_expr,
    }


def search_knowledge_bm25(
    session: Session,
    *,
    q: str = "",
    category: str = "",
    school_id: str = "",
    confidence: str = "",
    region_code: str = "",
    source_category: str = "",
    verification_status: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Weighted FTS5 BM25 search with NLP expansion, filters, pagination, and latency measurement."""
    t0 = time.perf_counter()
    analysis = analyze_query(q) if q.strip() else None

    where_clauses: list[str] = []
    params: dict = {"limit": limit, "offset": offset}

    if category:
        where_clauses.append("ke.category = :category")
        params["category"] = category
    if school_id:
        where_clauses.append("ke.school_id = :school_id")
        params["school_id"] = school_id
    if confidence:
        where_clauses.append("ke.confidence_code = :confidence")
        params["confidence"] = confidence
    if region_code:
        where_clauses.append("ke.region_code = :region_code")
        params["region_code"] = region_code
    if source_category:
        where_clauses.append("ke.source_category = :source_category")
        params["source_category"] = source_category
    if verification_status:
        where_clauses.append("ke.verification_status = :verification_status")
        params["verification_status"] = verification_status

    filter_sql = (" AND " + " AND ".join(where_clauses)) if where_clauses else ""

    ranked_ids: list[tuple[str, float]] = []
    is_sqlite = session.bind is not None and session.bind.dialect.name == "sqlite"
    if is_sqlite and analysis and analysis["fts_expression"]:
        params["fts_q"] = analysis["fts_expression"]
        try:
            sql = text(
                f"""
                SELECT ke.id, bm25(knowledge_fts_v2, 10.0, 8.0, 8.0, 6.0, 4.0, 3.0, 2.0, 1.0) AS score
                FROM knowledge_fts_v2
                JOIN knowledge_entries ke ON ke.id = knowledge_fts_v2.id
                WHERE knowledge_fts_v2 MATCH :fts_q {filter_sql}
                ORDER BY score ASC
                LIMIT :limit OFFSET :offset
                """
            )
            ranked_ids = [(r[0], float(r[1])) for r in session.execute(sql, params).fetchall()]
        except Exception:
            session.rollback()
            ranked_ids = []

    if ranked_ids:
        score_map = {eid: sc for eid, sc in ranked_ids}
        entries_by_id = {
            e.id: e
            for e in session.query(KnowledgeEntry).filter(KnowledgeEntry.id.in_(list(score_map.keys()))).all()
        }
        items = [entries_by_id[eid] for eid, _ in ranked_ids if eid in entries_by_id]
        count_sql = text(
            f"""
            SELECT COUNT(*)
            FROM knowledge_fts_v2
            JOIN knowledge_entries ke ON ke.id = knowledge_fts_v2.id
            WHERE knowledge_fts_v2 MATCH :fts_q {filter_sql}
            """
        )
        total = int(session.execute(count_sql, params).scalar() or len(items))
    else:
        query = session.query(KnowledgeEntry)
        if category:
            query = query.filter(KnowledgeEntry.category == category)
        if school_id:
            query = query.filter(KnowledgeEntry.school_id == school_id)
        if confidence:
            query = query.filter(KnowledgeEntry.confidence_code == confidence)
        if region_code:
            query = query.filter(KnowledgeEntry.region_code == region_code)
        if source_category:
            query = query.filter(KnowledgeEntry.source_category == source_category)
        if verification_status:
            query = query.filter(KnowledgeEntry.verification_status == verification_status)
        if q.strip():
            like = f"%{q.strip()}%"
            query = query.filter(
                KnowledgeEntry.english_name.ilike(like)
                | KnowledgeEntry.sanskrit_name.ilike(like)
                | KnowledgeEntry.transliteration.ilike(like)
                | KnowledgeEntry.keywords.ilike(like)
                | KnowledgeEntry.description.ilike(like)
            )
        total = query.count()
        items = query.order_by(KnowledgeEntry.english_name.asc()).offset(offset).limit(limit).all()
        score_map = {}

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "total": total,
        "latency_ms": latency_ms,
        "nlp": analysis,
        "items": [
            {
                "id": e.id,
                "category": e.category,
                "sanskrit_name": e.sanskrit_name,
                "transliteration": e.transliteration,
                "english_name": e.english_name,
                "description": e.description,
                "simple_explanation": e.simple_explanation,
                "technical_explanation": e.technical_explanation,
                "keywords": e.keywords,
                "school_id": e.school_id,
                "source_reference_id": e.source_reference_id,
                "source_citation": e.source_citation,
                "source_category": e.source_category,
                "verification_status": e.verification_status,
                "region_code": e.region_code,
                "language_code": e.language_code,
                "confidence_code": e.confidence_code,
                "is_disputed": e.is_disputed,
                "is_incomplete": e.is_incomplete,
                "bm25_score": score_map.get(e.id),
            }
            for e in items
        ],
    }
