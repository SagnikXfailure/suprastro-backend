"""Database-backed Rashi (Zodiac Sign) Engine."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.astronomy.math_utils import normalize_0_360
from app.db.models import Rashi


def get_all_rashis(session: Session) -> list[Rashi]:
    return session.query(Rashi).order_by(Rashi.order.asc()).all()


def identify_rashi(session: Session, sidereal_longitude: float) -> dict:
    """Identify the Rashi and degree-in-rashi from a sidereal longitude."""
    lon = normalize_0_360(sidereal_longitude)
    order = min(12, max(1, int(lon // 30.0) + 1))
    deg_in_sign = max(0.0, lon - (order - 1) * 30.0)
    rashi = session.query(Rashi).filter_by(order=order).first()
    if not rashi:
        raise ValueError(f"Rashi order {order} not found in database. Run knowledge import first.")
    return {
        "rashi_id": rashi.id,
        "order": rashi.order,
        "sanskrit_name": rashi.sanskrit_name,
        "transliteration": rashi.transliteration,
        "english_name": rashi.english_name,
        "degree_in_rashi": round(deg_in_sign, 6),
        "element": rashi.element,
        "modality": rashi.modality,
        "ruler": rashi.ruler,
        "ruler_graha_id": rashi.ruler_graha_id,
        "keywords": rashi.keywords,
        "confidence_code": rashi.confidence_code,
        "section_id": rashi.section_id,
    }
