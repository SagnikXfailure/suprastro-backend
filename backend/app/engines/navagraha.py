"""Database-backed Navagraha Engine: Exaltation, Moolatrikona, Panchadha Maitri, Combustion, Graha Yuddha."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.astronomy.math_utils import wraparound_difference
from app.db.models import Graha

PARASHARI_OWN_SIGNS: dict[str, list[int]] = {
    "graha.surya": [5],
    "graha.chandra": [4],
    "graha.mangala": [1, 8],
    "graha.budha": [3, 6],
    "graha.guru": [9, 12],
    "graha.shukra": [2, 7],
    "graha.shani": [10, 11],
}

# BPHS Ch. 3 Moolatrikona (rashi_order, start_deg, end_deg)
PARASHARI_MOOLATRIKONA: dict[str, tuple[int, float, float]] = {
    "graha.surya": (5, 0.0, 20.0),
    "graha.chandra": (2, 3.0, 30.0),
    "graha.mangala": (1, 0.0, 12.0),
    "graha.budha": (6, 15.0, 20.0),
    "graha.guru": (9, 0.0, 10.0),
    "graha.shukra": (7, 0.0, 15.0),
    "graha.shani": (11, 0.0, 20.0),
}

PARASHARI_EXALTATION: dict[str, tuple[int, float]] = {
    "graha.surya": (1, 10.0),
    "graha.chandra": (2, 3.0),
    "graha.mangala": (10, 28.0),
    "graha.budha": (6, 15.0),
    "graha.guru": (4, 5.0),
    "graha.shukra": (12, 27.0),
    "graha.shani": (7, 20.0),
}

PARASHARI_DEBILITATION: dict[str, tuple[int, float]] = {
    "graha.surya": (7, 10.0),
    "graha.chandra": (8, 3.0),
    "graha.mangala": (4, 28.0),
    "graha.budha": (12, 15.0),
    "graha.guru": (10, 5.0),
    "graha.shukra": (6, 27.0),
    "graha.shani": (1, 20.0),
}

NATURAL_FRIENDS: dict[str, set[str]] = {
    "graha.surya": {"graha.chandra", "graha.mangala", "graha.guru"},
    "graha.chandra": {"graha.surya", "graha.budha"},
    "graha.mangala": {"graha.surya", "graha.chandra", "graha.guru"},
    "graha.budha": {"graha.surya", "graha.shukra"},
    "graha.guru": {"graha.surya", "graha.chandra", "graha.mangala"},
    "graha.shukra": {"graha.budha", "graha.shani"},
    "graha.shani": {"graha.budha", "graha.shukra"},
}

NATURAL_ENEMIES: dict[str, set[str]] = {
    "graha.surya": {"graha.shukra", "graha.shani"},
    "graha.chandra": set(),
    "graha.mangala": {"graha.budha"},
    "graha.budha": {"graha.chandra"},
    "graha.guru": {"graha.budha", "graha.shukra"},
    "graha.shukra": {"graha.surya", "graha.chandra"},
    "graha.shani": {"graha.surya", "graha.chandra", "graha.mangala"},
}

RASHI_LORD_BY_ORDER: dict[int, str] = {
    1: "graha.mangala", 2: "graha.shukra", 3: "graha.budha", 4: "graha.chandra",
    5: "graha.surya", 6: "graha.budha", 7: "graha.shukra", 8: "graha.mangala",
    9: "graha.guru", 10: "graha.shani", 11: "graha.shani", 12: "graha.guru",
}

# Surya Siddhanta / Common Parashari combustion thresholds (direct, retrograde)
COMBUSTION_ORBS: dict[str, tuple[float, float]] = {
    "graha.chandra": (12.0, 12.0),
    "graha.mangala": (17.0, 17.0),
    "graha.budha": (14.0, 12.0),
    "graha.guru": (11.0, 11.0),
    "graha.shukra": (10.0, 8.0),
    "graha.shani": (15.0, 15.0),
}


def get_all_grahas(session: Session) -> list[Graha]:
    return session.query(Graha).order_by(Graha.order.asc()).all()


def is_combust(graha_id: str, planet_lon: float, sun_lon: float, retrograde: bool = False) -> bool:
    if graha_id not in COMBUSTION_ORBS:
        return False
    direct_orb, retro_orb = COMBUSTION_ORBS[graha_id]
    orb = retro_orb if retrograde else direct_orb
    return abs(wraparound_difference(planet_lon, sun_lon)) <= orb


def detect_planetary_war(planet_longitudes: dict[str, float]) -> list[dict]:
    """Detect Graha Yuddha (< 1° separation among Mars, Mercury, Jupiter, Venus, Saturn)."""
    war_candidates = ["graha.mangala", "graha.budha", "graha.guru", "graha.shukra", "graha.shani"]
    wars: list[dict] = []
    for i in range(len(war_candidates)):
        for j in range(i + 1, len(war_candidates)):
            g1, g2 = war_candidates[i], war_candidates[j]
            if g1 not in planet_longitudes or g2 not in planet_longitudes:
                continue
            sep = abs(wraparound_difference(planet_longitudes[g1], planet_longitudes[g2]))
            if sep < 1.0:
                wars.append({"graha_1": g1, "graha_2": g2, "separation_deg": round(sep, 4)})
    return wars


def compound_relationship(
    graha_id: str,
    other_graha_id: str,
    graha_rashi: int,
    other_rashi: int,
) -> str:
    """Compute Panchadha (5-fold) Maitri: Natural + Tatkalika (2,3,4,10,11,12)."""
    if graha_id == other_graha_id:
        return "self"
    if graha_id in {"graha.rahu", "graha.ketu"} or other_graha_id in {"graha.rahu", "graha.ketu"}:
        return "school_specific_node"

    nat = 1 if other_graha_id in NATURAL_FRIENDS.get(graha_id, set()) else (-1 if other_graha_id in NATURAL_ENEMIES.get(graha_id, set()) else 0)
    dist = ((other_rashi - graha_rashi) % 12) + 1
    tat = 1 if dist in {2, 3, 4, 10, 11, 12} else -1
    total = nat + tat
    if total == 2:
        return "adhimitra_great_friend"
    if total == 1:
        return "mitra_friend"
    if total == 0:
        return "sama_neutral"
    if total == -1:
        return "shatru_enemy"
    return "adishatru_bitter_enemy"


def evaluate_dignity(
    graha_id: str,
    rashi_order: int,
    degree_in_rashi: float | None = None,
    allow_disputed_nodes: bool = False,
) -> str:
    """Evaluate Parashari dignity (Exaltation, Moolatrikona, Own, Friendly, Neutral, Enemy, Debilitation)."""
    if graha_id in {"graha.rahu", "graha.ketu"}:
        return "school_specific_node" if allow_disputed_nodes else "disputed_node"

    if graha_id in PARASHARI_EXALTATION and PARASHARI_EXALTATION[graha_id][0] == rashi_order:
        return "uccha_exalted"
    if graha_id in PARASHARI_DEBILITATION and PARASHARI_DEBILITATION[graha_id][0] == rashi_order:
        return "nicha_debilitated"

    if degree_in_rashi is not None and graha_id in PARASHARI_MOOLATRIKONA:
        mt_sign, mt_start, mt_end = PARASHARI_MOOLATRIKONA[graha_id]
        if rashi_order == mt_sign and mt_start <= degree_in_rashi < mt_end:
            return "moolatrikona"

    if rashi_order in PARASHARI_OWN_SIGNS.get(graha_id, []):
        return "svakshetra_own"

    sign_lord = RASHI_LORD_BY_ORDER.get(rashi_order)
    if sign_lord in NATURAL_FRIENDS.get(graha_id, set()):
        return "mitra_friendly"
    if sign_lord in NATURAL_ENEMIES.get(graha_id, set()):
        return "shatru_enemy"
    return "sama_neutral"
