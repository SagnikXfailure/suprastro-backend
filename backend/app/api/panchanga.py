"""Panchanga, Muhurta, Prashna, and Ashtakoota Matching API."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.engines.matching import compute_ashtakoota
from app.engines.muhurta import evaluate_muhurta
from app.engines.nakshatra import identify_nakshatra
from app.engines.panchanga import compute_daily_panchanga
from app.engines.prashna import analyze_prashna

router = APIRouter(prefix="/api", tags=["panchanga_matching"])


class PanchangaRequest(BaseModel):
    date_str: str
    time_str: str = "06:00:00"
    timezone_id: str = "Asia/Kolkata"
    latitude: float = 28.6139
    longitude: float = 77.2090
    ayanamsa_id: str = "lahiri"
    calendar_system: str = "amanta"


class MuhurtaRequest(BaseModel):
    activity: str = "business_opening"
    date_str: str
    time_str: str = "09:30:00"
    timezone_id: str = "Asia/Kolkata"
    latitude: float = 28.6139
    longitude: float = 77.2090
    school_id: str = "school.parashari"
    ayanamsa_id: str = "lahiri"


class PrashnaRequest(BaseModel):
    question: str
    date_str: str | None = None
    time_str: str | None = None
    timezone_id: str = "Asia/Kolkata"
    latitude: float = 28.6139
    longitude: float = 77.2090
    school_id: str = "school.parashari"
    ayanamsa_id: str = "lahiri"


class MatchingRequest(BaseModel):
    bride_moon_longitude: float
    groom_moon_longitude: float
    convention: str = "Standard North Indian (BPHS-aligned)"
    include_manglik: bool = False
    bride_mars_house: int | None = None
    groom_mars_house: int | None = None


@router.get("/panchanga/today")
def get_today_panchanga(
    timezone_id: str = "Asia/Kolkata",
    latitude: float = 28.6139,
    longitude: float = 77.2090,
    ayanamsa_id: str = "lahiri",
    db: Session = Depends(get_db),
):
    now = datetime.now(ZoneInfo(timezone_id))
    res = compute_daily_panchanga(
        date_str=now.strftime("%Y-%m-%d"),
        time_str=now.strftime("%H:%M:%S"),
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        ayanamsa_id=ayanamsa_id,
    )
    nak = identify_nakshatra(db, res["moon_sidereal_longitude"])
    res["nakshatra"] = nak
    return res


@router.post("/panchanga/calculate")
def calculate_panchanga(req: PanchangaRequest, db: Session = Depends(get_db)):
    res = compute_daily_panchanga(**req.model_dump())
    res["nakshatra"] = identify_nakshatra(db, res["moon_sidereal_longitude"])
    return res


@router.post("/muhurta/evaluate")
def run_muhurta(req: MuhurtaRequest, db: Session = Depends(get_db)):
    return evaluate_muhurta(db, **req.model_dump())


@router.post("/prashna/analyze")
def run_prashna(req: PrashnaRequest, db: Session = Depends(get_db)):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question text is required")
    now = datetime.now(ZoneInfo(req.timezone_id))
    return analyze_prashna(
        db,
        question=req.question,
        date_str=req.date_str or now.strftime("%Y-%m-%d"),
        time_str=req.time_str or now.strftime("%H:%M:%S"),
        timezone_id=req.timezone_id,
        latitude=req.latitude,
        longitude=req.longitude,
        school_id=req.school_id,
        ayanamsa_id=req.ayanamsa_id,
    )


@router.post("/matching/ashtakoota")
def run_matching(req: MatchingRequest, db: Session = Depends(get_db)):
    b_rashi = int((req.bride_moon_longitude % 360.0) // 30.0) + 1
    g_rashi = int((req.groom_moon_longitude % 360.0) // 30.0) + 1
    b_nak = identify_nakshatra(db, req.bride_moon_longitude)
    g_nak = identify_nakshatra(db, req.groom_moon_longitude)
    return compute_ashtakoota(
        bride_rashi_order=b_rashi,
        bride_nakshatra_order=b_nak["order"],
        bride_gana=b_nak["gana"],
        bride_yoni=b_nak["yoni"],
        bride_nadi=b_nak["nadi"],
        groom_rashi_order=g_rashi,
        groom_nakshatra_order=g_nak["order"],
        groom_gana=g_nak["gana"],
        groom_yoni=g_nak["yoni"],
        groom_nadi=g_nak["nadi"],
        convention=req.convention,
        include_manglik=req.include_manglik,
        bride_mars_house=req.bride_mars_house,
        groom_mars_house=req.groom_mars_house,
    )
