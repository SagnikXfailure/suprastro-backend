"""Database-backed Bhava (12 Houses) Engine."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.astronomy.math_utils import normalize_0_360
from app.db.models import Bhava
from app.engines.navagraha import RASHI_LORD_BY_ORDER


def get_all_bhavas(session: Session) -> list[Bhava]:
    return session.query(Bhava).order_by(Bhava.number.asc()).all()


def assign_bhava(
    sidereal_longitude: float,
    ascendant_sidereal: float,
    house_system: str = "whole_sign",
    cusps_sidereal: list[float] | None = None,
) -> int:
    """Return 1-12 house number for a sidereal longitude under the configured house system."""
    lon = normalize_0_360(sidereal_longitude)
    if house_system == "whole_sign" or not cusps_sidereal or len(cusps_sidereal) != 12:
        asc_sign = int(normalize_0_360(ascendant_sidereal) // 30.0)
        planet_sign = int(lon // 30.0)
        return ((planet_sign - asc_sign) % 12) + 1

    # Cusp-based house assignment (Sripati / Placidus / Equal)
    for idx in range(12):
        start = cusps_sidereal[idx]
        end = cusps_sidereal[(idx + 1) % 12]
        if start < end:
            if start <= lon < end:
                return idx + 1
        else:
            if lon >= start or lon < end:
                return idx + 1
    return 1


def get_house_lords(ascendant_rashi_order: int) -> dict[int, str]:
    """Return {house_number: ruler_graha_id} for Whole Sign houses from Lagna."""
    lords: dict[int, str] = {}
    for house in range(1, 13):
        sign_order = ((ascendant_rashi_order - 1 + (house - 1)) % 12) + 1
        lords[house] = RASHI_LORD_BY_ORDER[sign_order]
    return lords


def get_functional_nature(graha_id: str, ascendant_rashi_order: int) -> str:
    """Classify a graha's functional nature for the given Lagna (Parashari trikona/dusthana rule)."""
    if graha_id in {"graha.rahu", "graha.ketu"}:
        return "school_specific_node"
    house_lords = get_house_lords(ascendant_rashi_order)
    ruled_houses = [h for h, lord in house_lords.items() if lord == graha_id]
    if not ruled_houses:
        return "neutral"
    has_trikona = any(h in {1, 5, 9} for h in ruled_houses)
    has_kendra = any(h in {4, 7, 10} for h in ruled_houses)
    has_dusthana = any(h in {6, 8, 12} for h in ruled_houses)
    if has_trikona and has_kendra:
        return "yogakaraka"
    if has_trikona:
        return "functional_benefic"
    if has_dusthana and not has_kendra:
        return "functional_malefic"
    if has_kendra:
        return "kendra_lord_mixed"
    return "neutral"
