"""Muhurta (Electional Timing) Engine with explicit rule provenance."""
from __future__ import annotations

from datetime import datetime
from sqlalchemy.orm import Session

from app.engines.nakshatra import identify_nakshatra
from app.engines.panchanga import compute_daily_panchanga

ACTIVITY_PREFERRED_NAKSHATRAS: dict[str, set[int]] = {
    "marriage": {4, 5, 11, 12, 13, 15, 17, 19, 21, 26, 27},
    "business_opening": {1, 4, 7, 8, 12, 13, 14, 15, 17, 21, 22, 23, 26, 27},
    "housewarming": {4, 5, 8, 12, 13, 14, 17, 21, 22, 26, 27},
    "travel": {1, 5, 7, 8, 13, 15, 17, 22, 23, 27},
    "education": {1, 4, 5, 7, 8, 13, 14, 15, 17, 22, 27},
    "property_purchase": {4, 5, 8, 12, 13, 17, 19, 21, 26, 27},
    "naming_ceremony": {1, 4, 5, 7, 8, 12, 13, 15, 17, 21, 22, 23, 26, 27},
}


def evaluate_muhurta(
    session: Session,
    *,
    activity: str,
    date_str: str,
    time_str: str,
    timezone_id: str,
    latitude: float,
    longitude: float,
    school_id: str = "school.parashari",
    ayanamsa_id: str = "lahiri",
) -> dict:
    """Evaluate a date/time window for an intended activity using transparent Panchanga rules."""
    panch = compute_daily_panchanga(
        date_str=date_str,
        time_str=time_str,
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        ayanamsa_id=ayanamsa_id,
    )
    nak = identify_nakshatra(session, panch["moon_sidereal_longitude"])
    rules_evaluated: list[dict] = []

    # Rule 1: Rikta Tithis (4, 9, 14, 19, 24, 29) & Amavasya (30) traditionally avoided
    tithi_idx = panch["tithi_index"]
    is_rikta = tithi_idx in {4, 9, 14, 19, 24, 29, 30}
    rules_evaluated.append({
        "rule": "Tithi Suitability (Avoid Rikta 4/9/14 & Amavasya)",
        "passed": not is_rikta,
        "detail": f"Tithi is {panch['tithi_name']} ({panch['paksha']}, index {tithi_idx}).",
        "confidence_code": "TRADITIONAL-COMMON",
    })

    # Rule 2: Activity Nakshatra alignment
    pref_naks = ACTIVITY_PREFERRED_NAKSHATRAS.get(activity, ACTIVITY_PREFERRED_NAKSHATRAS["business_opening"])
    nak_ok = nak["order"] in pref_naks
    rules_evaluated.append({
        "rule": f"Nakshatra Alignment for {activity.replace('_', ' ').title()}",
        "passed": nak_ok,
        "detail": f"Moon is in {nak['transliteration']} (Order {nak['order']}).",
        "confidence_code": "SCHOOL-SPECIFIC",
    })

    # Rule 3: Vishti (Bhadra) Karana exclusion
    is_vishti = "Viṣṭi" in panch["karana_name"]
    rules_evaluated.append({
        "rule": "Karana Exclusion (Avoid Viṣṭi / Bhadrā)",
        "passed": not is_vishti,
        "detail": f"Current Karana is {panch['karana_name']}.",
        "confidence_code": "TRADITIONAL-COMMON",
    })

    # Rule 4: Rahu Kalam exclusion
    in_rahu_kalam = False
    if panch["rahu_kalam"]:
        target_dt = datetime.fromisoformat(f"{date_str}T{time_str}").replace(
            tzinfo=datetime.fromisoformat(panch["sunrise"]).tzinfo
        )
        rk_start = datetime.fromisoformat(panch["rahu_kalam"]["start"])
        rk_end = datetime.fromisoformat(panch["rahu_kalam"]["end"])
        in_rahu_kalam = rk_start <= target_dt <= rk_end
    rules_evaluated.append({
        "rule": "Rahu Kalam Exclusion",
        "passed": not in_rahu_kalam,
        "detail": "Selected time falls inside Rahu Kalam." if in_rahu_kalam else "Selected time is outside Rahu Kalam.",
        "confidence_code": "TRADITIONAL-COMMON",
    })

    passed_count = sum(1 for r in rules_evaluated if r["passed"])
    return {
        "activity": activity,
        "school_id": school_id,
        "date": date_str,
        "time": time_str,
        "timezone_id": timezone_id,
        "panchanga": panch,
        "nakshatra": nak,
        "rules_evaluated": rules_evaluated,
        "passed_rules": passed_count,
        "total_rules": len(rules_evaluated),
        "summary": (
            f"{passed_count}/{len(rules_evaluated)} configured rules satisfied under {school_id}. "
            "Muhurta conventions vary by region, family tradition, and activity."
        ),
        "section_id": "section.14",
    }
