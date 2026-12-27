"""Birth Profiles, Kundli Generation, Divisional Charts, Dashas, and PDF/CSV/JSON Export API."""
from __future__ import annotations

import csv
import io
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.astronomy.ephemeris import compute_sky_snapshot, compute_time_sensitivity
from app.auth import check_rate_limit, get_current_user_if_web, get_optional_user
from app.config import WEB_MODE, decrypt_sensitive, encrypt_sensitive
from app.db.database import get_db
from app.db.models import BirthProfile, ChartPlacement, SavedChart, UserAccount
from app.engines.aspects_dignity import compute_jaimini_rashi_drishti, compute_parashari_graha_drishti
from app.engines.bhava import assign_bhava, get_functional_nature, get_house_lords
from app.engines.dasha import compute_vimshottari_dasha, compute_yogini_dasha
from app.engines.interpretation import generate_interpretations
from app.engines.nakshatra import identify_nakshatra
from app.engines.navagraha import detect_planetary_war, evaluate_dignity, is_combust
from app.engines.rashi import identify_rashi
from app.engines.varga import compute_varga_chart
from app.engines.yoga import evaluate_yogas

router = APIRouter(prefix="/api", tags=["charts"])


class BirthProfileCreate(BaseModel):
    full_name: str
    birth_date: str  # YYYY-MM-DD
    birth_time: str  # HH:MM:SS
    city: str
    country: str
    latitude: float
    longitude: float
    timezone_id: str = "Asia/Kolkata"
    time_accuracy: str = "exact"
    notes: str = ""
    encrypt: bool = False


class ChartGenerateRequest(BaseModel):
    profile_id: str | None = None
    full_name: str | None = None
    birth_date: str | None = None
    birth_time: str | None = None
    city: str = "New Delhi"
    country: str = "India"
    latitude: float | None = None
    longitude: float | None = None
    timezone_id: str = "Asia/Kolkata"
    time_accuracy: str = "exact"
    ayanamsa_id: str = "lahiri"
    zodiac_type: str = "sidereal"
    node_model: str = "true"
    house_system: str = "whole_sign"
    school_id: str = "school.parashari"
    year_length: float = 365.2425
    include_abhijit: bool = False
    save_chart: bool = True


@router.get("/profiles")
def list_profiles(
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    q = db.query(BirthProfile)
    if user is not None:
        q = q.filter(BirthProfile.owner_user_id == user.id)
    rows = q.order_by(BirthProfile.updated_at.desc()).all()
    return [
        {
            "id": p.id,
            "full_name": p.full_name,
            "birth_date": decrypt_sensitive(p.birth_date),
            "birth_time": decrypt_sensitive(p.birth_time),
            "city": p.city,
            "country": p.country,
            "latitude": p.latitude,
            "longitude": p.longitude,
            "timezone_id": p.timezone_id,
            "time_accuracy": p.time_accuracy,
            "notes": p.notes,
            "is_encrypted": p.is_encrypted,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/profiles")
def create_profile(
    payload: BirthProfileCreate,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    pid = f"profile.{uuid.uuid4().hex[:12]}"
    bdate = encrypt_sensitive(payload.birth_date) if payload.encrypt else payload.birth_date
    btime = encrypt_sensitive(payload.birth_time) if payload.encrypt else payload.birth_time
    prof = BirthProfile(
        id=pid,
        owner_user_id=user.id if user else None,
        full_name=payload.full_name,
        birth_date=bdate or payload.birth_date,
        birth_time=btime or payload.birth_time,
        city=payload.city,
        country=payload.country,
        latitude=payload.latitude,
        longitude=payload.longitude,
        timezone_id=payload.timezone_id,
        time_accuracy=payload.time_accuracy,
        notes=payload.notes,
        is_encrypted=payload.encrypt,
    )
    db.add(prof)
    db.commit()
    return {"id": pid, "full_name": prof.full_name}


@router.delete("/profiles/{profile_id}")
def delete_profile(
    profile_id: str,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    prof = db.get(BirthProfile, profile_id)
    if not prof or (user is not None and prof.owner_user_id != user.id):
        raise HTTPException(status_code=404, detail="Profile not found")
    db.delete(prof)
    db.commit()
    return {"status": "deleted", "id": profile_id}


@router.post("/charts/generate")
def generate_chart(
    req: ChartGenerateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_optional_user),
):
    check_rate_limit(request, "chart_generate", max_requests=60, window_sec=60)
    if req.profile_id:
        if WEB_MODE and user is None:
            raise HTTPException(status_code=401, detail="Authentication required to load a saved profile.")
        prof = db.get(BirthProfile, req.profile_id)
        if not prof or (user is not None and prof.owner_user_id != user.id):
            raise HTTPException(status_code=404, detail="Birth profile not found")
        birth_date = decrypt_sensitive(prof.birth_date) or prof.birth_date
        birth_time = decrypt_sensitive(prof.birth_time) or prof.birth_time
        lat, lon = prof.latitude, prof.longitude
        tz_id = prof.timezone_id
        time_acc = prof.time_accuracy
        person_name = prof.full_name
    else:
        if not (req.birth_date and req.birth_time and req.latitude is not None and req.longitude is not None):
            raise HTTPException(status_code=400, detail="Provide either profile_id or birth_date, birth_time, latitude, longitude")
        birth_date = req.birth_date
        birth_time = req.birth_time
        lat, lon = req.latitude, req.longitude
        tz_id = req.timezone_id
        time_acc = req.time_accuracy
        person_name = req.full_name or "Unnamed Chart"

    snap = compute_sky_snapshot(
        date_str=birth_date,
        time_str=birth_time,
        timezone_id=tz_id,
        latitude=lat,
        longitude=lon,
        ayanamsa_id=req.ayanamsa_id,
        zodiac_type=req.zodiac_type,
        node_model=req.node_model,
        house_system=req.house_system,
    )

    asc_rashi = identify_rashi(db, snap.ascendant_sidereal)
    asc_nak = identify_nakshatra(db, snap.ascendant_sidereal, include_abhijit=req.include_abhijit)
    house_lords = get_house_lords(asc_rashi["order"])

    placements: list[dict] = []
    planet_lons: dict[str, float] = {}
    sun_sid_lon = snap.planets["graha.surya"].sidereal_longitude
    for gid, p in snap.planets.items():
        planet_lons[gid] = p.sidereal_longitude
        r = identify_rashi(db, p.sidereal_longitude)
        n = identify_nakshatra(db, p.sidereal_longitude, include_abhijit=req.include_abhijit)
        bh = assign_bhava(p.sidereal_longitude, snap.ascendant_sidereal, req.house_system, snap.house_cusps_sidereal)
        dig = evaluate_dignity(gid, r["order"], degree_in_rashi=r["degree_in_rashi"])
        combust = is_combust(gid, p.sidereal_longitude, sun_sid_lon, p.retrograde)
        func_nat = get_functional_nature(gid, asc_rashi["order"])
        parashari_aspects = compute_parashari_graha_drishti(gid, bh)
        jaimini_aspects = compute_jaimini_rashi_drishti(r["order"])
        placements.append({
            "graha_id": gid,
            "tropical_longitude": round(p.tropical_longitude, 6),
            "sidereal_longitude": round(p.sidereal_longitude, 6),
            "dms": p.dms_sidereal,
            "speed": round(p.speed, 6),
            "retrograde": p.retrograde,
            "motion_status": p.motion_status,
            "latitude_ecl": round(p.latitude_ecl, 6),
            "distance_au": round(p.distance_au, 6),
            "combust": combust,
            "rashi": r,
            "rashi_order": r["order"],
            "nakshatra": n,
            "bhava_number": bh,
            "dignity": dig,
            "functional_nature": func_nat,
            "parashari_aspects": parashari_aspects,
            "jaimini_rashi_aspects": jaimini_aspects,
        })

    planetary_wars = detect_planetary_war(planet_lons)

    # Boundary & time accuracy warnings
    warnings: list[str] = list(snap.warnings)
    if time_acc != "exact":
        warnings.append(f"Birth time accuracy is marked '{time_acc}'; Lagna and divisional charts near boundaries may shift.")
    lagna_deg = asc_rashi["degree_in_rashi"]
    if lagna_deg < 0.5 or lagna_deg > 29.5:
        warnings.append(f"Lagna is within 0.5° of a Rashi boundary ({lagna_deg:.2f}°).")
    if snap.ephemeris_fallback_used and not snap.fallback_reason:
        warnings.append("Using Swiss Ephemeris built-in Moshier model (FLG_MOSEPH); no .se1 files found in ephe/.")

    sens_map = {"approx_5m": 5, "approx_15m": 15, "approx_1h": 60, "rounded": 10, "recalled": 30, "unknown": 60}
    time_sensitivity = compute_time_sensitivity(
        date_str=birth_date,
        time_str=birth_time,
        timezone_id=tz_id,
        latitude=lat,
        longitude=lon,
        ayanamsa_id=req.ayanamsa_id,
        window_minutes=sens_map.get(time_acc, 0),
    )

    # Divisional Charts (All 16 Shodashavarga)
    varga_codes = ["D1", "D2", "D3", "D4", "D7", "D9", "D10", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60"]
    vargas = {code: compute_varga_chart(snap.ascendant_sidereal, planet_lons, code) for code in varga_codes}

    # Yogas
    yogas = evaluate_yogas(db, ascendant_rashi_order=asc_rashi["order"], placements=placements, school_id=req.school_id)

    # Dashas
    moon_p = next(x for x in placements if x["graha_id"] == "graha.chandra")
    vimshottari = compute_vimshottari_dasha(
        birth_utc_iso=snap.utc_iso,
        moon_nakshatra_lord=moon_p["nakshatra"]["vimshottari_lord"],
        remaining_fraction=moon_p["nakshatra"]["remaining_fraction"],
        year_length=req.year_length,
        max_depth=4,
    )
    yogini = compute_yogini_dasha(
        birth_utc_iso=snap.utc_iso,
        moon_nakshatra_order=moon_p["nakshatra"]["order"],
        remaining_fraction=moon_p["nakshatra"]["remaining_fraction"],
        year_length=req.year_length,
    )

    # Interpretations
    interpretations = generate_interpretations(
        db,
        ascendant_rashi=asc_rashi,
        placements=placements,
        yogas=yogas,
        dasha=vimshottari,
        school_id=req.school_id,
    )

    chart_id = f"chart.{uuid.uuid4().hex[:12]}"
    payload = {
        "chart_id": chart_id,
        "profile_id": req.profile_id,
        "person_name": person_name,
        "birth_date": birth_date,
        "birth_time": birth_time,
        "local_iso": snap.local_iso,
        "utc_iso": snap.utc_iso,
        "timezone_id": snap.timezone_id,
        "latitude": lat,
        "longitude": lon,
        "time_accuracy": time_acc,
        "config": {
            "ayanamsa_id": req.ayanamsa_id,
            "ayanamsa_value": snap.ayanamsa_value,
            "zodiac_type": req.zodiac_type,
            "node_model": req.node_model,
            "house_system": req.house_system,
            "school_id": req.school_id,
            "year_length": req.year_length,
            "ephemeris_name": snap.ephemeris_name,
            "ephemeris_version": snap.ephemeris_version,
            "ephemeris_mode": snap.ephemeris_mode,
            "ephemeris_fallback_used": snap.ephemeris_fallback_used,
            "coordinate_origin": snap.coordinate_origin,
            "position_type": snap.position_type,
            "equinox_convention": snap.equinox_convention,
            "time_scale": snap.time_scale,
            "delta_t_sec": snap.delta_t_sec,
            "utc_offset_str": snap.utc_offset_str,
        },
        "planetary_wars": planetary_wars,
        "time_sensitivity": time_sensitivity,
        "ascendant": {
            "tropical": round(snap.ascendant_tropical, 6),
            "sidereal": round(snap.ascendant_sidereal, 6),
            "rashi": asc_rashi,
            "nakshatra": asc_nak,
        },
        "mc_sidereal": round(snap.mc_sidereal, 6),
        "house_cusps_sidereal": [round(c, 6) for c in snap.house_cusps_sidereal],
        "house_lords": house_lords,
        "placements": placements,
        "vargas": vargas,
        "yogas": yogas,
        "dashas": {"vimshottari": vimshottari, "yogini": yogini},
        "interpretations": interpretations,
        "warnings": warnings,
    }

    should_save = req.save_chart and (not WEB_MODE or user is not None)
    if should_save:
        saved = SavedChart(
            id=chart_id,
            owner_user_id=user.id if user else None,
            profile_id=req.profile_id,
            chart_type="natal",
            birth_datetime_local=snap.local_iso,
            birth_datetime_utc=snap.utc_iso,
            timezone_id=snap.timezone_id,
            latitude=lat,
            longitude=lon,
            config_snapshot_json=payload["config"],
            ascendant_tropical=snap.ascendant_tropical,
            ascendant_sidereal=snap.ascendant_sidereal,
            ascendant_rashi_id=asc_rashi["rashi_id"],
            ayanamsa_value=snap.ayanamsa_value,
            chart_payload_json=payload,
        )
        db.add(saved)
        for pl in placements:
            db.add(
                ChartPlacement(
                    chart_id=chart_id,
                    object_id=pl["graha_id"],
                    tropical_longitude=pl["tropical_longitude"],
                    sidereal_longitude=pl["sidereal_longitude"],
                    rashi_id=pl["rashi"]["rashi_id"],
                    degree_in_rashi=pl["rashi"]["degree_in_rashi"],
                    nakshatra_id=pl["nakshatra"]["nakshatra_id"],
                    pada=pl["nakshatra"]["pada"],
                    retrograde=pl["retrograde"],
                    speed=pl["speed"],
                    bhava_number=pl["bhava_number"],
                    dignity=pl["dignity"],
                )
            )
        db.commit()

    return payload


@router.get("/charts")
def list_charts(
    limit: int = 20,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    q = db.query(SavedChart)
    if user is not None:
        q = q.filter(SavedChart.owner_user_id == user.id)
    rows = q.order_by(SavedChart.created_at.desc()).limit(limit).all()
    return [
        {
            "chart_id": c.id,
            "profile_id": c.profile_id,
            "person_name": c.chart_payload_json.get("person_name", "Chart"),
            "birth_datetime_local": c.birth_datetime_local,
            "ascendant_rashi_id": c.ascendant_rashi_id,
            "ayanamsa_id": c.config_snapshot_json.get("ayanamsa_id"),
            "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


@router.get("/charts/{chart_id}")
def get_chart(
    chart_id: str,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    c = db.get(SavedChart, chart_id)
    if not c or (user is not None and c.owner_user_id != user.id):
        raise HTTPException(status_code=404, detail="Chart not found")
    return c.chart_payload_json


@router.get("/charts/{chart_id}/export/csv")
def export_chart_csv(
    chart_id: str,
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    c = db.get(SavedChart, chart_id)
    if not c or (user is not None and c.owner_user_id != user.id):
        raise HTTPException(status_code=404, detail="Chart not found")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Graha", "Sidereal Longitude", "DMS", "Rashi", "Nakshatra", "Pada", "Bhava", "Dignity", "Retrograde"])
    for p in c.chart_payload_json.get("placements", []):
        writer.writerow([
            p["graha_id"],
            p["sidereal_longitude"],
            p["dms"],
            p["rashi"]["transliteration"],
            p["nakshatra"]["transliteration"],
            p["nakshatra"]["pada"],
            p["bhava_number"],
            p["dignity"],
            p["retrograde"],
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={chart_id}.csv"},
    )


@router.get("/charts/{chart_id}/export/pdf")
def export_chart_pdf(
    chart_id: str,
    mode: str = "simple",
    lang: str = "en",
    db: Session = Depends(get_db),
    user: UserAccount | None = Depends(get_current_user_if_web),
):
    c = db.get(SavedChart, chart_id)
    if not c or (user is not None and c.owner_user_id != user.id):
        raise HTTPException(status_code=404, detail="Chart not found")
    data = c.chart_payload_json
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    pdf.setTitle(f"SuprAstro ({mode.title()}) - {data.get('person_name', chart_id)}")
    y = 800
    pdf.setFont("Helvetica-Bold", 15)
    mode_label = "Simple Guide" if mode == "simple" else "Astrologer Technical Report"
    pdf.drawString(40, y, f"SUPRASTRO — {mode_label} ({data.get('person_name', '')})")
    y -= 22
    pdf.setFont("Helvetica", 10)
    pdf.drawString(40, y, f"Local: {data.get('local_iso')} | UTC: {data.get('utc_iso')} | Lat/Lon: {data.get('latitude')}, {data.get('longitude')}")
    y -= 16
    cfg = data.get("config", {})
    if mode == "simple":
        asc = data.get("ascendant", {}).get("rashi", {})
        moon = next((p for p in data.get("placements", []) if p["graha_id"] == "graha.chandra"), None)
        dasha_chain = " -> ".join(data.get("dashas", {}).get("vimshottari", {}).get("active_chain", []))
        pdf.drawString(40, y, f"Rising Sign (Lagna): {asc.get('english_name', '')} ({asc.get('transliteration', '')})")
        y -= 16
        if moon:
            pdf.drawString(40, y, f"Moon Sign: {moon['rashi']['english_name']} | Birth Star: {moon['nakshatra']['english_name']} (Pada {moon['nakshatra']['pada']})")
            y -= 16
        pdf.drawString(40, y, f"Current Planetary Period: {dasha_chain or 'N/A'}")
        y -= 24
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(40, y, "Key Traditional Insights")
        y -= 16
        pdf.setFont("Helvetica", 9)
        for it in data.get("interpretations", [])[:6]:
            pdf.drawString(40, y, f"- {it['category']}: {it['title']}")
            y -= 13
            pdf.drawString(50, y, it["interpretation"][:95])
            y -= 16
            if y < 60:
                pdf.showPage()
                y = 800
    else:
        pdf.drawString(40, y, f"Ayanamsa: {cfg.get('ayanamsa_id')} ({cfg.get('ayanamsa_value')} deg) | Node: {cfg.get('node_model')} | House: {cfg.get('house_system')}")
        y -= 26
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(40, y, "Planetary Positions")
        y -= 16
        pdf.setFont("Helvetica", 9)
        for p in data.get("placements", []):
            line = f"{p['graha_id']:15s} | {p['rashi']['english_name']:12s} | {p['dms']} | Nak: {p['nakshatra']['english_name']} P{p['nakshatra']['pada']} | H{p['bhava_number']} | {p['dignity']}"
            pdf.drawString(40, y, line)
            y -= 14
            if y < 60:
                pdf.showPage()
                y = 800
    pdf.save()
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={chart_id}_{mode}.pdf"},
    )
