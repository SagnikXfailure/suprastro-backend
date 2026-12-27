"""Controlled Read-Only Bridge to SuprAstro's Specialist Jyotisha Knowledge Base."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.database import engine
from app.engines.search_nlp import analyze_query, search_knowledge_bm25

JYOTISHA_TERMS = {
    "jyotisha", "jyotish", "kundli", "kundali", "horoscope", "rashi", "rāśi",
    "nakshatra", "nakṣatra", "graha", "bhava", "bhāva", "dasha", "daśā",
    "vimshottari", "yogini", "panchanga", "pañcāṅga", "tithi", "muhurta",
    "ashtakoota", "navamsa", "navamsha", "varga", "ayanamsha", "ayanamsa",
    "lahiri", "shani", "sani", "rahu", "ketu", "mangala", "budha", "guru",
    "shukra", "surya", "chandra", "rohini", "lagna", "panjika", "bangabda",
    "neechabhanga", "gajakesari", "raja yoga", "জ্যোতিষ", "কুণ্ডলী", "পঞ্জিকা",
    "বঙ্গাব্দ", "নক্ষত্র", "রাশি", "তিথি", "দশা", "শনি", "লগ্ন", "ज्योतिष", "कुंडली", "शनि",
}


def is_jyotisha_query(query: str) -> bool:
    q = (query or "").lower()
    if any(term in q for term in JYOTISHA_TERMS):
        return True
    astro_context = any(w in q for w in ("house", "bhava", "sign", "rashi", "nakshatra", "dasha", "kundli", "horoscope", "astrology", "jyotisha", "lagna", "yoga"))
    if astro_context:
        analysis = analyze_query(query)
        return len(analysis.get("entities", [])) > 0
    return False


def query_jyotisha_bridge(query: str, limit: int = 4) -> dict:
    """Read-only retrieval from bharat_jyotisha.db preserving tradition, school, and citations."""
    with Session(engine) as session:
        res = search_knowledge_bm25(session, q=query, limit=limit, offset=0)
    return {
        "bridge": "JYOTISHA_BRIDGE",
        "read_only": True,
        "total": res["total"],
        "latency_ms": res["latency_ms"],
        "items": [
            {
                "id": it["id"],
                "title": it["english_name"],
                "sanskrit_name": it["sanskrit_name"],
                "transliteration": it["transliteration"],
                "description": it["description"],
                "simple_explanation": it["simple_explanation"],
                "technical_explanation": it["technical_explanation"],
                "citation": it["source_citation"] or it["source_reference_id"] or "SuprAstro Jyotisha KB",
                "confidence_code": it["confidence_code"],
                "tradition_note": "Traditional / interpretive Jyotisha record (not an empirical measurement).",
            }
            for it in res["items"]
        ],
    }
