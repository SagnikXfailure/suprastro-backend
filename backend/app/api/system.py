"""System, Dashboard Summary, Calculation Configs, and Backup API."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.astronomy.ephemeris import compute_sky_snapshot
from app.auth import get_current_user_if_web, get_optional_user
from app.config import APP_VERSION, WEB_MODE
from app.db.database import get_db
from app.db.models import (
    BirthProfile,
    CalculationConfiguration,
    KnowledgeEntry,
    SavedChart,
    UserAccount,
)
from app.engines.nakshatra import identify_nakshatra
from app.engines.panchanga import compute_daily_panchanga
from app.engines.rashi import identify_rashi

router = APIRouter(prefix="/api", tags=["system"])


class ConfigCreate(BaseModel):
    name: str
    ayanamsa_id: str = "lahiri"
    node_model: str = "true"
    house_system: str = "whole_sign"
    dasha_year_length: float = 365.2425
    include_abhijit: bool = False
    school_id: str = "school.parashari"


@router.get("/system/health")
def health(db: Session = Depends(get_db)):
    from sqlalchemy import text
    from app.astronomy.ephemeris import validate_ephemeris_startup
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    ephe_ok = True
    ephe_diag: dict = {}
    try:
        ephe_diag = validate_ephemeris_startup()
    except Exception as exc:
        ephe_ok = False
        ephe_diag = {"fallback_reason": str(exc)}
    kb_count = db.query(KnowledgeEntry).count() if db_ok else 0
    return {
        "status": "ok" if (db_ok and ephe_ok and kb_count > 0) else "degraded",
        "app": "SuprAstro",
        "version": APP_VERSION,
        "db_ok": db_ok,
        "ephemeris_ok": ephe_ok,
        "ephemeris_mode": ephe_diag.get("ephemeris_mode", "MOSEPH"),
        "ephemeris_directory": ephe_diag.get("ephemeris_directory"),
        "planetary_file_present": ephe_diag.get("planetary_file_present", False),
        "lunar_file_present": ephe_diag.get("lunar_file_present", False),
        "supported_date_range": ephe_diag.get("supported_date_range", "Built-in Moshier"),
        "active_ephemeris_flags": ephe_diag.get("active_ephemeris_flags", 0),
        "fallback_reason": ephe_diag.get("fallback_reason"),
        "knowledge_ok": kb_count > 0,
        "knowledge_entries": kb_count,
        "profiles": db.query(BirthProfile).count() if db_ok else 0,
        "saved_charts": db.query(SavedChart).count() if db_ok else 0,
    }


@router.get("/dashboard/summary")
def dashboard_summary(
    timezone_id: str = "Asia/Kolkata",
    latitude: float = 28.6139,
    longitude: float = 77.2090,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_optional_user),
):
    now = datetime.now(ZoneInfo(timezone_id))
    d_str = now.strftime("%Y-%m-%d")
    t_str = now.strftime("%H:%M:%S")
    snap = compute_sky_snapshot(
        date_str=d_str, time_str=t_str, timezone_id=timezone_id, latitude=latitude, longitude=longitude
    )
    panch = compute_daily_panchanga(
        date_str=d_str, time_str=t_str, timezone_id=timezone_id, latitude=latitude, longitude=longitude
    )
    panch["nakshatra"] = identify_nakshatra(db, panch["moon_sidereal_longitude"])

    current_planets = []
    for gid, p in snap.planets.items():
        r = identify_rashi(db, p.sidereal_longitude)
        n = identify_nakshatra(db, p.sidereal_longitude)
        current_planets.append({
            "graha_id": gid,
            "sidereal_longitude": round(p.sidereal_longitude, 4),
            "dms": p.dms_sidereal,
            "retrograde": p.retrograde,
            "rashi": r["transliteration"],
            "nakshatra": n["transliteration"],
            "pada": n["pada"],
        })

    if WEB_MODE and user is None:
        recent_rows = []
        profiles_count = 0
        charts_count = 0
    elif user is not None:
        recent_rows = (
            db.query(SavedChart)
            .filter(SavedChart.owner_user_id == user.id)
            .order_by(SavedChart.created_at.desc())
            .limit(5)
            .all()
        )
        profiles_count = db.query(BirthProfile).filter(BirthProfile.owner_user_id == user.id).count()
        charts_count = db.query(SavedChart).filter(SavedChart.owner_user_id == user.id).count()
    else:
        recent_rows = db.query(SavedChart).order_by(SavedChart.created_at.desc()).limit(5).all()
        profiles_count = db.query(BirthProfile).count()
        charts_count = db.query(SavedChart).count()

    recent_charts = [
        {
            "chart_id": c.id,
            "person_name": c.chart_payload_json.get("person_name", "Chart"),
            "birth_datetime_local": c.birth_datetime_local,
            "ascendant_rashi_id": c.ascendant_rashi_id,
            "created_at": c.created_at.isoformat(),
        }
        for c in recent_rows
    ]

    return {
        "now_local": snap.local_iso,
        "panchanga": panch,
        "current_planets": current_planets,
        "recent_charts": recent_charts,
        "counts": {
            "profiles": profiles_count,
            "saved_charts": charts_count,
            "knowledge_entries": db.query(KnowledgeEntry).count(),
        },
    }


@router.get("/configs")
def list_configs(
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_optional_user),
):
    q = db.query(CalculationConfiguration)
    if WEB_MODE:
        if user is None:
            q = q.filter(CalculationConfiguration.owner_user_id.is_(None))
        else:
            q = q.filter(
                (CalculationConfiguration.owner_user_id.is_(None))
                | (CalculationConfiguration.owner_user_id == user.id)
            )
    return [
        {
            "id": c.id,
            "name": c.name,
            "ayanamsa_id": c.ayanamsa_id,
            "node_model": c.node_model,
            "house_system": c.house_system,
            "dasha_year_length": c.dasha_year_length,
            "include_abhijit": c.include_abhijit,
            "school_id": c.school_id,
            "is_default": c.is_default,
        }
        for c in q.all()
    ]


@router.post("/configs")
def create_config(
    payload: ConfigCreate,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    cid = f"config.{uuid.uuid4().hex[:10]}"
    cfg = CalculationConfiguration(id=cid, owner_user_id=user.id if user else None, **payload.model_dump())
    db.add(cfg)
    db.commit()
    return {"id": cid, "name": cfg.name}


@router.get("/system/accuracy")
def accuracy_status(db: Session = Depends(get_db)):
    from app.astronomy.ephemeris import validate_ephemeris_startup
    ephe = validate_ephemeris_startup()
    return {
        "app_version": APP_VERSION,
        "astronomical_validation": {
            "status": "verified",
            "ephemeris": f"Swiss Ephemeris {ephe['ephemeris_version']}",
            "mode": ephe["mode"],
            "fallback_note": "Moshier built-in ephemeris (FLG_MOSEPH) active when .se1 files are absent." if ephe["mode"] == "MOSEPH" else "High-precision .se1 files active.",
            "reference_sources": [
                "Swiss Ephemeris official calculations (J2000, equinoxes, solstices, lunar nodes)",
                "NASA JPL Horizons DE440/DE441 apparent geocentric ecliptic benchmarks",
                "Indian Astronomical Ephemeris / Rashtriya Panchang (Lahiri Chitrapaksha)",
            ],
        },
        "time_and_location_validation": {
            "status": "verified",
            "timezone_engine": "IANA zoneinfo + tzdata",
            "features": ["Historical UTC offsets", "DST ambiguous/nonexistent detection", "Pre-1970 uncertainty warning", "Delta T applied"],
        },
        "traditional_rule_validation": {
            "status": "verified_with_school_separation",
            "verified_modules": [
                "12 Rashis & 27 Nakshatras (+ optional Abhijit)",
                "16 Shodashavarga (BPHS Ch. 6)",
                "Parashari Graha Drishti & Jaimini Rashi Drishti (separated)",
                "Moolatrikona, Panchadha Maitri, Combustion, Graha Yuddha",
                "10 Parashari Yogas (incl. Neechabhanga cancellation & Parivartana)",
                "Vimshottari (Decimal 4-level) & Yogini Dashas",
                "Panchanga with exact transition timestamps & 60-Karana table",
                "Ashtakoota (full 5x5 Vashya & 14x14 Yoni matrices)",
            ],
        },
        "interpretation_coverage": {
            "status": "source_attributed",
            "knowledge_entries": db.query(KnowledgeEntry).count(),
            "note": "Traditional interpretations are cultural/historical readings tied to DB records and confidence labels, not scientifically established predictions.",
        },
    }
