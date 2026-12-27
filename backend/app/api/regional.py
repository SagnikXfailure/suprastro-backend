"""Regional Jyotisha API Router (Bengal Jyotisha & extensible regional architecture)."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import (
    RegionalCalculationConfiguration,
    RegionalCalendarProfile,
    RegionalMuhurtaRule,
    RegionalObservance,
    RegionalPanjikaSystem,
    RegionalSource,
    RegionalTerminology,
    RegionalTradition,
)
from app.engines.bengal_calendar import compute_bengal_daily_panjika, compute_bengal_solar_date

router = APIRouter(prefix="/regional/bengal", tags=["Regional Jyotisha - Bengal"])


@router.get("/overview")
def get_bengal_overview(db: Session = Depends(get_db)):
    traditions = db.query(RegionalTradition).filter(RegionalTradition.region_code == "bengal").all()
    panjika_systems = db.query(RegionalPanjikaSystem).all()
    calendar_profiles = db.query(RegionalCalendarProfile).all()
    sources = db.query(RegionalSource).order_by(RegionalSource.priority_tier.asc()).all()
    configs = db.query(RegionalCalculationConfiguration).all()
    return {
        "traditions": [
            {
                "id": t.id,
                "parent_id": t.parent_id,
                "name_local": t.name_local,
                "name_english": t.name_english,
                "description": t.description,
                "simple_explanation_local": t.simple_explanation_local,
                "simple_explanation_en": t.simple_explanation_en,
            }
            for t in traditions
        ],
        "panjika_systems": [
            {
                "id": p.id,
                "system_name": p.system_name,
                "original_terminology": p.original_terminology,
                "calculation_model": p.calculation_model,
                "ayanamsa": p.ayanamsa,
                "reference_meridian": p.reference_meridian,
                "sunrise_convention": p.sunrise_convention,
                "tithi_method": p.tithi_method,
                "nakshatra_method": p.nakshatra_method,
                "solar_month_convention": p.solar_month_convention,
                "regional_applicability": p.regional_applicability,
                "simple_explanation_local": p.simple_explanation_local,
                "traditional_method_local": p.traditional_method_local,
                "calculation_details_local": p.calculation_details_local,
                "source_id": p.source_id,
                "confidence_code": p.confidence_code,
            }
            for p in panjika_systems
        ],
        "calendar_profiles": [
            {
                "id": c.id,
                "name_local": c.name_local,
                "name_english": c.name_english,
                "era_name": c.era_name,
                "sankranti_rule": c.sankranti_rule,
                "months": c.months_json,
                "special_cases_note": c.special_cases_note,
                "is_implemented": c.is_implemented,
                "source_id": c.source_id,
                "confidence_code": c.confidence_code,
            }
            for c in calendar_profiles
        ],
        "sources": [
            {
                "id": s.id,
                "priority_tier": s.priority_tier,
                "title": s.title,
                "author_or_publisher": s.author_or_publisher,
                "edition": s.edition,
                "publication_date": s.publication_date,
                "chapter_or_page": s.chapter_or_page,
                "url_or_citation": s.url_or_citation,
                "verification_status": s.verification_status,
                "notes": s.notes,
            }
            for s in sources
        ],
        "configurations": [
            {
                "id": cfg.id,
                "name": cfg.name,
                "panjika_system_id": cfg.panjika_system_id,
                "calendar_profile_id": cfg.calendar_profile_id,
                "ayanamsa_id": cfg.ayanamsa_id,
                "reference_latitude": cfg.reference_latitude,
                "reference_longitude": cfg.reference_longitude,
                "timezone_id": cfg.timezone_id,
                "is_default": cfg.is_default,
            }
            for cfg in configs
        ],
    }


@router.get("/panjika")
def get_bengal_panjika(
    date: str | None = Query(default=None),
    latitude: float = Query(default=22.5726),
    longitude: float = Query(default=88.3639),
    timezone_id: str = Query(default="Asia/Kolkata"),
    ayanamsa_id: str = Query(default="lahiri"),
):
    target_date = date or datetime.now(ZoneInfo(timezone_id)).strftime("%Y-%m-%d")
    return compute_bengal_daily_panjika(
        date_str=target_date,
        latitude=latitude,
        longitude=longitude,
        timezone_id=timezone_id,
        ayanamsa_id=ayanamsa_id,
    )


@router.get("/solar-date")
def get_bengal_solar_date(
    date: str | None = Query(default=None),
    latitude: float = Query(default=22.5726),
    longitude: float = Query(default=88.3639),
    timezone_id: str = Query(default="Asia/Kolkata"),
    ayanamsa_id: str = Query(default="lahiri"),
):
    target_date = date or datetime.now(ZoneInfo(timezone_id)).strftime("%Y-%m-%d")
    return compute_bengal_solar_date(
        date_str=target_date,
        latitude=latitude,
        longitude=longitude,
        timezone_id=timezone_id,
        ayanamsa_id=ayanamsa_id,
    )


@router.get("/observances")
def get_bengal_observances(db: Session = Depends(get_db)):
    rows = db.query(RegionalObservance).all()
    return [
        {
            "id": r.id,
            "name_english": r.name_english,
            "name_local": r.name_local,
            "description_en": r.description_en,
            "description_local": r.description_local,
            "relevant_tithi": r.relevant_tithi,
            "calendar_convention": r.calendar_convention,
            "regional_applicability": r.regional_applicability,
            "observance_rule": r.observance_rule,
            "calculation_status": r.calculation_status,
            "source_id": r.source_id,
            "confidence_code": r.confidence_code,
        }
        for r in rows
    ]


@router.get("/muhurta")
def get_bengal_muhurta(db: Session = Depends(get_db)):
    rows = db.query(RegionalMuhurtaRule).all()
    return [
        {
            "id": r.id,
            "ceremony_name_en": r.ceremony_name_en,
            "ceremony_name_local": r.ceremony_name_local,
            "traditional_criteria_en": r.traditional_criteria_en,
            "traditional_criteria_local": r.traditional_criteria_local,
            "calculation_status": r.calculation_status,
            "unavailable_reason": r.unavailable_reason,
            "source_id": r.source_id,
            "confidence_code": r.confidence_code,
        }
        for r in rows
    ]


@router.get("/glossary")
def get_bengal_glossary(q: str = Query(default=""), db: Session = Depends(get_db)):
    query = db.query(RegionalTerminology)
    if q.strip():
        pat = f"%{q.strip()}%"
        query = query.filter(
            or_(
                RegionalTerminology.term_local.ilike(pat),
                RegionalTerminology.sanskrit_original.ilike(pat),
                RegionalTerminology.transliteration.ilike(pat),
                RegionalTerminology.simple_meaning_local.ilike(pat),
                RegionalTerminology.english_meaning.ilike(pat),
            )
        )
    rows = query.all()
    return [
        {
            "id": r.id,
            "term_local": r.term_local,
            "sanskrit_original": r.sanskrit_original,
            "transliteration": r.transliteration,
            "simple_meaning_local": r.simple_meaning_local,
            "english_meaning": r.english_meaning,
            "technical_explanation": r.technical_explanation,
            "source_id": r.source_id,
        }
        for r in rows
    ]
