"""Database-backed Nakshatra Engine (27 standard + configurable Abhijit)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.astronomy.math_utils import normalize_0_360
from app.db.models import Nakshatra

NAKSHATRA_SPAN = 360.0 / 27.0  # 13°20'
PADA_SPAN = NAKSHATRA_SPAN / 4.0  # 3°20'

# Standard Ashtakoota attributes (Gana, Yoni, Nadi) for the 27 Nakshatras
# Stored as standard reference metadata when not in the v1 TXT table
NAKSHATRA_KOOTA_METADATA = {
    1: ("Deva", "Horse", "Adi"),
    2: ("Manushya", "Elephant", "Madhya"),
    3: ("Rakshasa", "Sheep", "Antya"),
    4: ("Manushya", "Serpent", "Antya"),
    5: ("Deva", "Serpent", "Madhya"),
    6: ("Manushya", "Dog", "Adi"),
    7: ("Deva", "Cat", "Adi"),
    8: ("Deva", "Sheep", "Madhya"),
    9: ("Rakshasa", "Cat", "Antya"),
    10: ("Rakshasa", "Rat", "Antya"),
    11: ("Manushya", "Rat", "Madhya"),
    12: ("Manushya", "Cow", "Adi"),
    13: ("Deva", "Buffalo", "Adi"),
    14: ("Rakshasa", "Tiger", "Madhya"),
    15: ("Deva", "Buffalo", "Antya"),
    16: ("Rakshasa", "Deer", "Antya"),
    17: ("Deva", "Deer", "Madhya"),
    18: ("Rakshasa", "Monkey", "Adi"),
    19: ("Rakshasa", "Dog", "Adi"),
    20: ("Manushya", "Monkey", "Madhya"),
    21: ("Manushya", "Mongoose", "Antya"),
    22: ("Deva", "Monkey", "Antya"),
    23: ("Rakshasa", "Lion", "Madhya"),
    24: ("Rakshasa", "Horse", "Adi"),
    25: ("Manushya", "Lion", "Adi"),
    26: ("Manushya", "Cow", "Madhya"),
    27: ("Deva", "Elephant", "Antya"),
}


def get_all_nakshatras(session: Session, include_abhijit: bool = False) -> list[Nakshatra]:
    q = session.query(Nakshatra)
    if not include_abhijit:
        q = q.filter_by(is_optional_28th=False)
    return q.order_by(Nakshatra.order.asc()).all()


def identify_nakshatra(
    session: Session,
    sidereal_longitude: float,
    include_abhijit: bool = False,
) -> dict:
    """Identify Nakshatra, Pada (1-4), and traversed/remaining fractions from sidereal longitude."""
    lon = normalize_0_360(sidereal_longitude)

    # Optional 28th Nakshatra (Abhijit: 276°40' to 280°53'20" in traditional Muhurta/28-nakshatra convention)
    if include_abhijit and (276.6666667 <= lon < 280.8888889):
        abh = session.get(Nakshatra, "nakshatra.abhijit")
        if abh:
            span = 280.8888889 - 276.6666667
            offset = lon - 276.6666667
            traversed = offset / span
            return {
                "nakshatra_id": abh.id,
                "order": 28,
                "transliteration": abh.transliteration,
                "english_name": abh.english_name,
                "deity": abh.deity,
                "vimshottari_lord": abh.vimshottari_lord,
                "symbol": abh.symbol,
                "pada": int(traversed * 4) + 1,
                "traversed_fraction": round(traversed, 8),
                "remaining_fraction": round(1.0 - traversed, 8),
                "is_optional_28th": True,
                "gana": "Deva",
                "yoni": "Mongoose",
                "nadi": "Not specified",
                "confidence_code": abh.confidence_code,
                "section_id": abh.section_id,
            }

    order = int(lon // NAKSHATRA_SPAN) + 1
    if order > 27:
        order = 27
    offset = lon - (order - 1) * NAKSHATRA_SPAN
    pada = int(offset // PADA_SPAN) + 1
    if pada > 4:
        pada = 4
    traversed = offset / NAKSHATRA_SPAN
    remaining = 1.0 - traversed

    nak = session.query(Nakshatra).filter_by(order=order, is_optional_28th=False).first()
    if not nak:
        raise ValueError(f"Nakshatra order {order} not found in database. Run knowledge import first.")

    gana, yoni, nadi = NAKSHATRA_KOOTA_METADATA.get(order, ("Not specified", "Not specified", "Not specified"))
    return {
        "nakshatra_id": nak.id,
        "order": nak.order,
        "transliteration": nak.transliteration,
        "english_name": nak.english_name,
        "deity": nak.deity,
        "vimshottari_lord": nak.vimshottari_lord,
        "symbol": nak.symbol,
        "pada": pada,
        "traversed_fraction": round(traversed, 8),
        "remaining_fraction": round(remaining, 8),
        "is_optional_28th": False,
        "gana": gana,
        "yoni": yoni,
        "nadi": nadi,
        "confidence_code": nak.confidence_code,
        "section_id": nak.section_id,
    }
