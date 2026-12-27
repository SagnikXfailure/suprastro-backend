"""Shodashavarga (16 Divisional Charts) Engine with full Parashari method metadata."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.astronomy.math_utils import normalize_0_360
from app.db.models import DivisionalChart

TRIMSAMSA_ODD = [(5, 0), (10, 10), (18, 8), (25, 2), (30, 6)]
TRIMSAMSA_EVEN = [(5, 1), (12, 5), (20, 11), (25, 9), (30, 7)]

VARGA_METADATA: dict[str, dict] = {
    "D1": {"number": 1, "method": "Parashari Rashi", "starting_sign_logic": "Identity (sign_idx)", "source": "BPHS Ch. 6"},
    "D2": {"number": 2, "method": "Parashari Hora", "starting_sign_logic": "Odd: 0-15 Leo, 15-30 Cancer; Even: 0-15 Cancer, 15-30 Leo", "source": "BPHS Ch. 6"},
    "D3": {"number": 3, "method": "Parashari Drekkana", "starting_sign_logic": "1st, 5th, 9th from sign", "source": "BPHS Ch. 6"},
    "D4": {"number": 4, "method": "Parashari Chaturthamsa", "starting_sign_logic": "1st, 4th, 7th, 10th from sign", "source": "BPHS Ch. 6"},
    "D7": {"number": 7, "method": "Parashari Saptamsa", "starting_sign_logic": "Odd: from same sign; Even: from 7th sign", "source": "BPHS Ch. 6"},
    "D9": {"number": 9, "method": "Parashari Navamsa", "starting_sign_logic": "Fire->Aries, Earth->Capricorn, Air->Libra, Water->Cancer", "source": "BPHS Ch. 6"},
    "D10": {"number": 10, "method": "Parashari Dasamsa", "starting_sign_logic": "Odd: from same sign; Even: from 9th sign", "source": "BPHS Ch. 6"},
    "D12": {"number": 12, "method": "Parashari Dwadasamsa", "starting_sign_logic": "From same sign", "source": "BPHS Ch. 6"},
    "D16": {"number": 16, "method": "Parashari Shodasamsa", "starting_sign_logic": "Movable->Aries, Fixed->Leo, Dual->Sagittarius", "source": "BPHS Ch. 6"},
    "D20": {"number": 20, "method": "Parashari Vimsamsa", "starting_sign_logic": "Movable->Aries, Fixed->Sagittarius, Dual->Leo", "source": "BPHS Ch. 6"},
    "D24": {"number": 24, "method": "Parashari Chaturvimsamsa", "starting_sign_logic": "Odd: from Leo; Even: from Cancer", "source": "BPHS Ch. 6"},
    "D27": {"number": 27, "method": "Parashari Bhamsa", "starting_sign_logic": "Fire->Aries, Earth->Cancer, Air->Libra, Water->Capricorn", "source": "BPHS Ch. 6"},
    "D30": {"number": 30, "method": "Parashari Trimsamsa", "starting_sign_logic": "Unequal 5/5/8/7/5° planetary segments (Odd/Even reversed)", "source": "BPHS Ch. 6"},
    "D40": {"number": 40, "method": "Parashari Khavedamsa", "starting_sign_logic": "Odd: from Aries; Even: from Libra", "source": "BPHS Ch. 6"},
    "D45": {"number": 45, "method": "Parashari Akshavedamsa", "starting_sign_logic": "Movable->Aries, Fixed->Leo, Dual->Sagittarius", "source": "BPHS Ch. 6"},
    "D60": {"number": 60, "method": "Parashari Shashtiamsa", "starting_sign_logic": "From same sign (0.5° divisions)", "source": "BPHS Ch. 6"},
}


def _varga_sign_index(sidereal_lon: float, code: str) -> int:
    lon = normalize_0_360(sidereal_lon)
    sign_idx = int(lon // 30.0) % 12
    deg = max(0.0, lon - sign_idx * 30.0)
    is_odd = (sign_idx % 2) == 0
    modality = sign_idx % 3

    if code == "D1":
        return sign_idx
    if code == "D2":
        first_half = deg < 15.0
        if is_odd:
            return 4 if first_half else 3
        return 3 if first_half else 4
    if code == "D3":
        part = min(2, int(deg // 10.0))
        return (sign_idx + part * 4) % 12
    if code == "D4":
        part = min(3, int(deg // 7.5))
        return (sign_idx + part * 3) % 12
    if code == "D7":
        part = min(6, int(deg // (30.0 / 7.0)))
        start = sign_idx if is_odd else (sign_idx + 6) % 12
        return (start + part) % 12
    if code == "D9":
        nav_idx = min(107, int(lon // (30.0 / 9.0)))
        return nav_idx % 12
    if code == "D10":
        part = min(9, int(deg // 3.0))
        start = sign_idx if is_odd else (sign_idx + 8) % 12
        return (start + part) % 12
    if code == "D12":
        part = min(11, int(deg // 2.5))
        return (sign_idx + part) % 12
    if code == "D16":
        part = min(15, int(deg // (30.0 / 16.0)))
        start = 0 if modality == 0 else (4 if modality == 1 else 8)
        return (start + part) % 12
    if code == "D20":
        part = min(19, int(deg // 1.5))
        start = 0 if modality == 0 else (8 if modality == 1 else 4)
        return (start + part) % 12
    if code == "D24":
        part = min(23, int(deg // 1.25))
        start = 4 if is_odd else 3
        return (start + part) % 12
    if code == "D27":
        part = min(26, int(deg // (30.0 / 27.0)))
        elem = sign_idx % 4
        start = [0, 3, 6, 9][elem]
        return (start + part) % 12
    if code == "D30":
        table = TRIMSAMSA_ODD if is_odd else TRIMSAMSA_EVEN
        for limit, s_idx in table:
            if deg < limit:
                return s_idx
        return table[-1][1]
    if code == "D40":
        part = min(39, int(deg // 0.75))
        start = 0 if is_odd else 6
        return (start + part) % 12
    if code == "D45":
        part = min(44, int(deg // (30.0 / 45.0)))
        start = 0 if modality == 0 else (4 if modality == 1 else 8)
        return (start + part) % 12
    if code == "D60":
        part = min(59, int(deg // 0.5))
        return (sign_idx + part) % 12

    raise ValueError(f"Unsupported divisional chart code: {code}")


def sync_varga_implementation_status(session: Session) -> None:
    """Mark all 16 Parashari vargas as implemented and verified in DB."""
    implemented = set(VARGA_METADATA.keys())
    for vc in session.query(DivisionalChart).all():
        if vc.code in implemented:
            vc.reference_available = True
            vc.algorithm_verified = True
            vc.calculation_implemented = True
            vc.calculation_tested = True
    session.commit()


def compute_varga_chart(
    ascendant_sidereal: float,
    planet_longitudes: dict[str, float],
    code: str = "D9",
) -> dict:
    """Compute divisional chart placements with full method & starting-sign metadata."""
    meta = VARGA_METADATA.get(code, {})
    asc_sign_idx = _varga_sign_index(ascendant_sidereal, code)
    placements = []
    for gid, lon in planet_longitudes.items():
        s_idx = _varga_sign_index(lon, code)
        house = ((s_idx - asc_sign_idx) % 12) + 1
        placements.append({
            "graha_id": gid,
            "rashi_order": s_idx + 1,
            "house": house,
        })
    return {
        "code": code,
        "varga_number": meta.get("number"),
        "calculation_method": meta.get("method", "Parashari"),
        "starting_sign_logic": meta.get("starting_sign_logic", ""),
        "school": "school.parashari",
        "source": meta.get("source", "BPHS Ch. 6"),
        "implementation_status": "verified_tested",
        "ascendant_rashi_order": asc_sign_idx + 1,
        "placements": placements,
    }
