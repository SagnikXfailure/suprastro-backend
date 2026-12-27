"""Knowledge Library & Knowledge Management Admin API."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from pydantic import BaseModel
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import (
    AstrologySchool,
    Bhava,
    ConfidenceClassification,
    DashaSystem,
    DivisionalChart,
    Graha,
    HistoricalText,
    KnowledgeEntry,
    KnowledgeImportHistory,
    KnowledgeRelationship,
    KnowledgeRevision,
    KnowledgeSection,
    Nakshatra,
    Rashi,
    SourceReference,
    YogaDefinition,
)
from app.importer.service import import_knowledge_text
from app.engines.search_nlp import search_knowledge_bm25

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


class KnowledgeEntryCreate(BaseModel):
    id: str
    category: str
    sanskrit_name: str = ""
    transliteration: str = ""
    english_name: str
    description: str
    keywords: str = ""
    school_id: str | None = None
    source_reference_id: str | None = None
    confidence_code: str = "TRADITIONAL-COMMON"
    extra_json: dict[str, Any] = {}


class KnowledgeEntryUpdate(BaseModel):
    sanskrit_name: str | None = None
    transliteration: str | None = None
    english_name: str | None = None
    description: str | None = None
    keywords: str | None = None
    school_id: str | None = None
    source_reference_id: str | None = None
    confidence_code: str | None = None
    is_disputed: bool | None = None
    is_incomplete: bool | None = None
    change_reason: str = "Admin update"


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    rows = (
        db.query(KnowledgeEntry.category, func.count(KnowledgeEntry.id))
        .group_by(KnowledgeEntry.category)
        .order_by(KnowledgeEntry.category.asc())
        .all()
    )
    return [{"category": cat, "count": cnt} for cat, cnt in rows]


@router.get("/entries")
def search_entries(
    q: str = Query(default="", description="Full-text search across Sanskrit, IAST, English, Bengali, Hindi, keywords"),
    category: str = Query(default=""),
    school_id: str = Query(default=""),
    confidence: str = Query(default=""),
    region_code: str = Query(default=""),
    source_category: str = Query(default=""),
    verification_status: str = Query(default=""),
    sort: str = Query(default="relevance"),
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    return search_knowledge_bm25(
        db,
        q=q,
        category=category,
        school_id=school_id,
        confidence=confidence,
        region_code=region_code,
        source_category=source_category,
        verification_status=verification_status,
        limit=limit,
        offset=offset,
    )


@router.get("/entries/{entry_id}")
def get_entry_detail(entry_id: str, db: Session = Depends(get_db)):
    entry = db.get(KnowledgeEntry, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")

    section = db.get(KnowledgeSection, entry.section_id) if entry.section_id else None
    rels = (
        db.query(KnowledgeRelationship)
        .filter((KnowledgeRelationship.source_id == entry_id) | (KnowledgeRelationship.target_id == entry_id))
        .all()
    )
    revisions = (
        db.query(KnowledgeRevision)
        .filter_by(entry_id=entry_id)
        .order_by(KnowledgeRevision.changed_at.desc())
        .all()
    )
    return {
        "id": entry.id,
        "entity_table": entry.entity_table,
        "category": entry.category,
        "sanskrit_name": entry.sanskrit_name,
        "transliteration": entry.transliteration,
        "english_name": entry.english_name,
        "description": entry.description,
        "keywords": entry.keywords,
        "school_id": entry.school_id,
        "source_reference_id": entry.source_reference_id,
        "confidence_code": entry.confidence_code,
        "section_id": entry.section_id,
        "section_title": section.title if section else None,
        "version": entry.version,
        "raw_content": entry.raw_content,
        "extra_json": entry.extra_json,
        "is_protected_original": entry.is_protected_original,
        "is_disputed": entry.is_disputed,
        "is_incomplete": entry.is_incomplete,
        "relationships": [
            {
                "source_id": r.source_id,
                "target_id": r.target_id,
                "relation_type": r.relation_type,
                "notes": r.notes,
            }
            for r in rels
        ],
        "revisions": [
            {
                "previous_version": rv.previous_version,
                "new_version": rv.new_version,
                "changed_by": rv.changed_by,
                "change_reason": rv.change_reason,
                "changed_at": rv.changed_at.isoformat(),
            }
            for rv in revisions
        ],
    }


@router.post("/entries")
def create_entry(payload: KnowledgeEntryCreate, db: Session = Depends(get_db)):
    if db.get(KnowledgeEntry, payload.id):
        raise HTTPException(status_code=409, detail="Entry ID already exists")
    entry = KnowledgeEntry(
        id=payload.id,
        entity_table="custom_entries",
        category=payload.category,
        sanskrit_name=payload.sanskrit_name,
        transliteration=payload.transliteration,
        english_name=payload.english_name,
        description=payload.description,
        keywords=payload.keywords,
        school_id=payload.school_id,
        source_reference_id=payload.source_reference_id,
        confidence_code=payload.confidence_code,
        version="1.0-custom",
        raw_content=payload.description,
        extra_json=payload.extra_json,
        is_protected_original=False,
        is_disputed="DISPUTED" in payload.confidence_code,
    )
    db.add(entry)
    db.commit()
    return {"status": "created", "id": entry.id}


@router.put("/entries/{entry_id}")
def update_entry(entry_id: str, payload: KnowledgeEntryUpdate, db: Session = Depends(get_db)):
    entry = db.get(KnowledgeEntry, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")

    prev_snapshot = {
        "english_name": entry.english_name,
        "transliteration": entry.transliteration,
        "sanskrit_name": entry.sanskrit_name,
        "description": entry.description,
        "confidence_code": entry.confidence_code,
        "is_disputed": entry.is_disputed,
        "is_incomplete": entry.is_incomplete,
    }
    prev_ver = entry.version

    for field in ["sanskrit_name", "transliteration", "english_name", "description", "keywords", "school_id", "source_reference_id", "confidence_code", "is_disputed", "is_incomplete"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(entry, field, val)

    new_ver = f"{prev_ver}.edited" if ".edited" not in prev_ver else prev_ver
    entry.version = new_ver
    entry.is_protected_original = False  # Mark as admin-edited so re-imports won't overwrite silently

    new_snapshot = {
        "english_name": entry.english_name,
        "transliteration": entry.transliteration,
        "sanskrit_name": entry.sanskrit_name,
        "description": entry.description,
        "confidence_code": entry.confidence_code,
        "is_disputed": entry.is_disputed,
        "is_incomplete": entry.is_incomplete,
    }
    db.add(
        KnowledgeRevision(
            entry_id=entry.id,
            previous_version=prev_ver,
            new_version=new_ver,
            change_reason=payload.change_reason,
            previous_snapshot_json=prev_snapshot,
            new_snapshot_json=new_snapshot,
        )
    )
    db.commit()
    return {"status": "updated", "id": entry.id, "version": new_ver}


@router.get("/sections")
def list_sections(db: Session = Depends(get_db)):
    secs = db.query(KnowledgeSection).order_by(KnowledgeSection.section_number.asc()).all()
    return [
        {
            "id": s.id,
            "section_number": s.section_number,
            "title": s.title,
            "version": s.version,
            "raw_content": s.raw_content,
            "unparsed_content": s.unparsed_content,
        }
        for s in secs
    ]


@router.get("/history")
def import_history(db: Session = Depends(get_db)):
    rows = db.query(KnowledgeImportHistory).order_by(KnowledgeImportHistory.imported_at.desc()).all()
    return [
        {
            "id": r.id,
            "document_id": r.document_id,
            "filename": r.filename,
            "version": r.version,
            "sha256": r.sha256,
            "status": r.status,
            "counts": r.counts_json,
            "validation_errors": r.validation_errors_json,
            "imported_at": r.imported_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/import/txt")
async def upload_txt(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw_bytes = await file.read()
    raw_text = raw_bytes.decode("utf-8")
    return import_knowledge_text(db, raw_text, filename=file.filename or "uploaded.txt")


@router.post("/import/json")
def import_json_records(records: list[KnowledgeEntryCreate], db: Session = Depends(get_db)):
    added = 0
    skipped = 0
    for rec in records:
        if db.get(KnowledgeEntry, rec.id):
            skipped += 1
            continue
        db.add(
            KnowledgeEntry(
                id=rec.id,
                entity_table="json_import",
                category=rec.category,
                sanskrit_name=rec.sanskrit_name,
                transliteration=rec.transliteration,
                english_name=rec.english_name,
                description=rec.description,
                keywords=rec.keywords,
                school_id=rec.school_id,
                source_reference_id=rec.source_reference_id,
                confidence_code=rec.confidence_code,
                version="1.0-json",
                raw_content=rec.description,
                extra_json=rec.extra_json,
                is_protected_original=False,
            )
        )
        added += 1
    db.commit()
    return {"added": added, "skipped": skipped}


@router.get("/export")
def export_knowledge(db: Session = Depends(get_db)):
    entries = db.query(KnowledgeEntry).order_by(KnowledgeEntry.category.asc(), KnowledgeEntry.id.asc()).all()
    return {
        "total": len(entries),
        "entries": [
            {
                "id": e.id,
                "category": e.category,
                "sanskrit_name": e.sanskrit_name,
                "transliteration": e.transliteration,
                "english_name": e.english_name,
                "description": e.description,
                "school_id": e.school_id,
                "source_reference_id": e.source_reference_id,
                "confidence_code": e.confidence_code,
                "section_id": e.section_id,
                "version": e.version,
                "extra_json": e.extra_json,
            }
            for e in entries
        ],
    }


@router.get("/rashis")
def get_rashis(db: Session = Depends(get_db)):
    return [
        {
            "id": r.id, "order": r.order, "sanskrit_name": r.sanskrit_name,
            "transliteration": r.transliteration, "english_name": r.english_name,
            "start_longitude": r.start_longitude, "end_longitude": r.end_longitude,
            "element": r.element, "modality": r.modality, "ruler": r.ruler,
            "keywords": r.keywords, "confidence_code": r.confidence_code, "section_id": r.section_id,
        }
        for r in db.query(Rashi).order_by(Rashi.order.asc()).all()
    ]


@router.get("/nakshatras")
def get_nakshatras(include_abhijit: bool = False, db: Session = Depends(get_db)):
    q = db.query(Nakshatra)
    if not include_abhijit:
        q = q.filter_by(is_optional_28th=False)
    return [
        {
            "id": n.id, "order": n.order, "transliteration": n.transliteration,
            "english_name": n.english_name, "deity": n.deity,
            "vimshottari_lord": n.vimshottari_lord, "symbol": n.symbol,
            "start_longitude": n.start_longitude, "end_longitude": n.end_longitude,
            "is_optional_28th": n.is_optional_28th, "confidence_code": n.confidence_code,
        }
        for n in q.order_by(Nakshatra.order.asc()).all()
    ]


@router.get("/grahas")
def get_grahas(db: Session = Depends(get_db)):
    return [
        {
            "id": g.id, "order": g.order, "sanskrit_name": g.sanskrit_name,
            "transliteration": g.transliteration, "english_name": g.english_name,
            "astronomical_class": g.astronomical_class, "weekday": g.weekday,
            "natural_status": g.natural_status, "description": g.description,
            "own_signs": g.own_signs_json, "exaltation": g.exaltation, "debilitation": g.debilitation,
            "is_disputed_node": g.is_disputed_node, "confidence_code": g.confidence_code,
        }
        for g in db.query(Graha).order_by(Graha.order.asc()).all()
    ]


@router.get("/bhavas")
def get_bhavas(db: Session = Depends(get_db)):
    return [
        {
            "id": b.id, "number": b.number, "transliteration": b.transliteration,
            "english_name": b.english_name, "description": b.description,
            "significations": b.significations_json, "house_groups": b.house_groups_json,
            "confidence_code": b.confidence_code,
        }
        for b in db.query(Bhava).order_by(Bhava.number.asc()).all()
    ]


@router.get("/vargas")
def get_vargas(db: Session = Depends(get_db)):
    return [
        {
            "id": v.id, "code": v.code, "division_factor": v.division_factor,
            "transliteration": v.transliteration, "english_name": v.english_name,
            "reference_available": v.reference_available, "algorithm_verified": v.algorithm_verified,
            "calculation_implemented": v.calculation_implemented, "calculation_tested": v.calculation_tested,
            "confidence_code": v.confidence_code,
        }
        for v in db.query(DivisionalChart).order_by(DivisionalChart.division_factor.asc()).all()
    ]


@router.get("/yogas")
def get_yogas(db: Session = Depends(get_db)):
    return [
        {
            "id": y.id, "transliteration": y.transliteration, "english_name": y.english_name,
            "description": y.description, "school_id": y.school_id,
            "confidence_code": y.confidence_code, "algorithm_status": y.algorithm_status,
        }
        for y in db.query(YogaDefinition).order_by(YogaDefinition.english_name.asc()).all()
    ]


@router.get("/schools")
def get_schools(db: Session = Depends(get_db)):
    return [
        {
            "id": s.id, "english_name": s.english_name, "description": s.description,
            "default_ayanamsa": s.default_ayanamsa, "default_node_model": s.default_node_model,
            "default_house_system": s.default_house_system, "default_dasha": s.default_dasha,
            "confidence_code": s.confidence_code,
        }
        for s in db.query(AstrologySchool).all()
    ]
