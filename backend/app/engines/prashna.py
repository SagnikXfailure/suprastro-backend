"""Prashna (Horary) Module connected to the astronomy and knowledge engines."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.astronomy.ephemeris import compute_sky_snapshot
from app.engines.bhava import assign_bhava, get_house_lords
from app.engines.nakshatra import identify_nakshatra
from app.engines.navagraha import evaluate_dignity
from app.engines.rashi import identify_rashi


def analyze_prashna(
    session: Session,
    *,
    question: str,
    date_str: str,
    time_str: str,
    timezone_id: str,
    latitude: float,
    longitude: float,
    school_id: str = "school.parashari",
    ayanamsa_id: str = "lahiri",
    node_model: str = "true",
) -> dict:
    """Cast a Prashna chart for the question instant and return school-scoped traditional analysis."""
    snap = compute_sky_snapshot(
        date_str=date_str,
        time_str=time_str,
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        ayanamsa_id=ayanamsa_id,
        node_model=node_model,
        house_system="whole_sign",
    )
    lagna_rashi = identify_rashi(session, snap.ascendant_sidereal)
    lagna_nak = identify_nakshatra(session, snap.ascendant_sidereal)
    house_lords = get_house_lords(lagna_rashi["order"])
    lagna_lord_id = house_lords[1]

    placements = []
    for gid, p in snap.planets.items():
        r = identify_rashi(session, p.sidereal_longitude)
        n = identify_nakshatra(session, p.sidereal_longitude)
        bh = assign_bhava(p.sidereal_longitude, snap.ascendant_sidereal, "whole_sign")
        dig = evaluate_dignity(gid, r["order"])
        placements.append({
            "graha_id": gid,
            "sidereal_longitude": p.sidereal_longitude,
            "dms": p.dms_sidereal,
            "rashi": r,
            "nakshatra": n,
            "bhava_number": bh,
            "dignity": dig,
            "retrograde": p.retrograde,
        })

    by_id = {x["graha_id"]: x for x in placements}
    lagna_lord = by_id.get(lagna_lord_id)
    moon = by_id.get("graha.chandra")

    observations = [
        f"Prashna Lagna is {lagna_rashi['transliteration']} ({lagna_rashi['english_name']}) in {lagna_nak['transliteration']} Pada {lagna_nak['pada']}.",
    ]
    if lagna_lord:
        observations.append(
            f"Lagna Lord ({lagna_lord_id}) is placed in House {lagna_lord['bhava_number']} "
            f"in {lagna_lord['rashi']['transliteration']} ({lagna_lord['dignity']})."
        )
    if moon:
        observations.append(
            f"Prashna Moon is in House {moon['bhava_number']} ({moon['rashi']['transliteration']}), "
            f"Nakshatra {moon['nakshatra']['transliteration']} Pada {moon['nakshatra']['pada']}."
        )

    return {
        "question": question,
        "school_id": school_id,
        "utc_iso": snap.utc_iso,
        "local_iso": snap.local_iso,
        "ayanamsa_id": ayanamsa_id,
        "ayanamsa_value": snap.ayanamsa_value,
        "lagna_rashi": lagna_rashi,
        "lagna_nakshatra": lagna_nak,
        "placements": placements,
        "traditional_observations": observations,
        "confidence_code": "TRADITIONAL-COMMON; SCHOOL-SPECIFIC",
        "section_id": "section.14",
        "disclaimer": (
            "Prashna analysis reflects traditional horary principles for the selected school and question timestamp; "
            "it is not a scientifically established predictive method."
        ),
    }
