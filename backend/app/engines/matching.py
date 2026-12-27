"""Ashtakoota (36-Point) Kundli Matching Engine with Full 5x5 Vashya & 14x14 Yoni Matrices."""
from __future__ import annotations

from app.engines.navagraha import NATURAL_ENEMIES, NATURAL_FRIENDS, RASHI_LORD_BY_ORDER

VARNA_BY_RASHI = {
    4: 4, 8: 4, 12: 4,
    1: 3, 5: 3, 9: 3,
    2: 2, 6: 2, 10: 2,
    3: 1, 7: 1, 11: 1,
}

VASHYA_GROUP = {
    1: "Chatushpada", 2: "Chatushpada", 3: "Dwipada", 4: "Jalachara",
    5: "Vanachara", 6: "Dwipada", 7: "Dwipada", 8: "Keeta",
    9: "Chatushpada", 10: "Jalachara", 11: "Dwipada", 12: "Jalachara",
}

# Full 5x5 Vashya Matrix (Bride group, Groom group) -> 0..2 points
VASHYA_MATRIX: dict[tuple[str, str], float] = {
    ("Chatushpada", "Chatushpada"): 2.0, ("Chatushpada", "Dwipada"): 1.0, ("Chatushpada", "Jalachara"): 1.0, ("Chatushpada", "Vanachara"): 0.5, ("Chatushpada", "Keeta"): 1.0,
    ("Dwipada", "Chatushpada"): 1.0, ("Dwipada", "Dwipada"): 2.0, ("Dwipada", "Jalachara"): 0.5, ("Dwipada", "Vanachara"): 0.0, ("Dwipada", "Keeta"): 1.0,
    ("Jalachara", "Chatushpada"): 1.0, ("Jalachara", "Dwipada"): 0.5, ("Jalachara", "Jalachara"): 2.0, ("Jalachara", "Vanachara"): 1.0, ("Jalachara", "Keeta"): 1.0,
    ("Vanachara", "Chatushpada"): 0.5, ("Vanachara", "Dwipada"): 0.0, ("Vanachara", "Jalachara"): 1.0, ("Vanachara", "Vanachara"): 2.0, ("Vanachara", "Keeta"): 0.0,
    ("Keeta", "Chatushpada"): 1.0, ("Keeta", "Dwipada"): 1.0, ("Keeta", "Jalachara"): 1.0, ("Keeta", "Vanachara"): 0.0, ("Keeta", "Keeta"): 2.0,
}

GANA_SCORE = {
    ("Deva", "Deva"): 6.0,
    ("Deva", "Manushya"): 5.0,
    ("Manushya", "Deva"): 6.0,
    ("Manushya", "Manushya"): 6.0,
    ("Rakshasa", "Rakshasa"): 6.0,
    ("Deva", "Rakshasa"): 1.0,
    ("Rakshasa", "Deva"): 0.0,
    ("Manushya", "Rakshasa"): 0.0,
    ("Rakshasa", "Manushya"): 0.0,
}

YONI_ANIMALS = [
    "Horse", "Elephant", "Sheep", "Serpent", "Dog", "Cat", "Rat",
    "Cow", "Buffalo", "Tiger", "Deer", "Monkey", "Mongoose", "Lion",
]

# Full 14x14 Yoni Maitri Matrix (standard Muhurta Chintamani / North Indian Ashtakoota table)
_YONI_ROWS = [
    [4, 2, 2, 3, 2, 2, 2, 1, 0, 1, 3, 3, 2, 1],  # Horse
    [2, 4, 3, 3, 2, 2, 2, 2, 3, 1, 2, 3, 2, 0],  # Elephant
    [2, 3, 4, 2, 1, 2, 1, 3, 3, 1, 2, 0, 3, 1],  # Sheep
    [3, 3, 2, 4, 2, 1, 1, 1, 1, 2, 2, 2, 0, 2],  # Serpent
    [2, 2, 1, 2, 4, 2, 1, 2, 2, 1, 0, 2, 1, 1],  # Dog
    [2, 2, 2, 1, 2, 4, 0, 2, 2, 1, 3, 3, 2, 1],  # Cat
    [2, 2, 1, 1, 1, 0, 4, 2, 2, 2, 2, 2, 1, 2],  # Rat
    [1, 2, 3, 1, 2, 2, 2, 4, 3, 0, 3, 2, 2, 1],  # Cow
    [0, 3, 3, 1, 2, 2, 2, 3, 4, 1, 2, 2, 2, 1],  # Buffalo
    [1, 1, 1, 2, 1, 1, 2, 0, 1, 4, 1, 1, 2, 1],  # Tiger
    [3, 2, 2, 2, 0, 3, 2, 3, 2, 1, 4, 2, 2, 1],  # Deer
    [3, 3, 0, 2, 2, 3, 2, 2, 2, 1, 2, 4, 3, 2],  # Monkey
    [2, 2, 3, 0, 1, 2, 1, 2, 2, 2, 2, 3, 4, 2],  # Mongoose
    [1, 0, 1, 2, 1, 1, 2, 1, 1, 1, 1, 2, 2, 4],  # Lion
]


def _yoni_score(y1: str, y2: str) -> float:
    if y1 in YONI_ANIMALS and y2 in YONI_ANIMALS:
        return float(_YONI_ROWS[YONI_ANIMALS.index(y1)][YONI_ANIMALS.index(y2)])
    return 2.0


def compute_ashtakoota(
    *,
    bride_rashi_order: int,
    bride_nakshatra_order: int,
    bride_gana: str,
    bride_yoni: str,
    bride_nadi: str,
    groom_rashi_order: int,
    groom_nakshatra_order: int,
    groom_gana: str,
    groom_yoni: str,
    groom_nadi: str,
    convention: str = "Standard North Indian (BPHS / Muhūrta Cintāmaṇi)",
    include_manglik: bool = False,
    bride_mars_house: int | None = None,
    groom_mars_house: int | None = None,
) -> dict:
    """Compute the 8 Kootas (max 36 points) using full Vashya & Yoni matrices."""
    kootas: list[dict] = []

    v_b = VARNA_BY_RASHI[bride_rashi_order]
    v_g = VARNA_BY_RASHI[groom_rashi_order]
    varna_pts = 1.0 if v_g >= v_b else 0.0
    kootas.append({
        "name": "Varna",
        "score": varna_pts,
        "max_score": 1.0,
        "explanation": "Traditional temperament/social-role classification based on Moon Rashi element.",
        "exceptions": [],
    })

    vg_b = VASHYA_GROUP[bride_rashi_order]
    vg_g = VASHYA_GROUP[groom_rashi_order]
    vashya_pts = VASHYA_MATRIX.get((vg_b, vg_g), 1.0)
    kootas.append({
        "name": "Vashya",
        "score": vashya_pts,
        "max_score": 2.0,
        "explanation": f"Moon sign Vashya matrix: {vg_b} × {vg_g}.",
        "exceptions": [],
    })

    t_b_to_g = ((groom_nakshatra_order - bride_nakshatra_order) % 27 + 1) % 9
    t_g_to_b = ((bride_nakshatra_order - groom_nakshatra_order) % 27 + 1) % 9
    inauspicious_tara = {3, 5, 7}
    ok1 = t_b_to_g not in inauspicious_tara
    ok2 = t_g_to_b not in inauspicious_tara
    tara_pts = 3.0 if (ok1 and ok2) else (1.5 if (ok1 or ok2) else 0.0)
    kootas.append({
        "name": "Tara",
        "score": tara_pts,
        "max_score": 3.0,
        "explanation": "Nakshatra count cycle (mod 9) between the two birth Moons.",
        "exceptions": [],
    })

    yoni_pts = _yoni_score(bride_yoni, groom_yoni)
    kootas.append({
        "name": "Yoni",
        "score": yoni_pts,
        "max_score": 4.0,
        "explanation": f"14×14 Yoni Maitri matrix: {bride_yoni} × {groom_yoni}.",
        "exceptions": [],
    })

    l_b = RASHI_LORD_BY_ORDER[bride_rashi_order]
    l_g = RASHI_LORD_BY_ORDER[groom_rashi_order]
    if l_b == l_g:
        gm_pts = 5.0
    elif l_g in NATURAL_FRIENDS.get(l_b, set()) and l_b in NATURAL_FRIENDS.get(l_g, set()):
        gm_pts = 5.0
    elif l_g in NATURAL_ENEMIES.get(l_b, set()) and l_b in NATURAL_ENEMIES.get(l_g, set()):
        gm_pts = 0.0
    elif l_g in NATURAL_ENEMIES.get(l_b, set()) or l_b in NATURAL_ENEMIES.get(l_g, set()):
        gm_pts = 1.0
    else:
        gm_pts = 3.5
    kootas.append({
        "name": "Graha Maitri",
        "score": gm_pts,
        "max_score": 5.0,
        "explanation": f"Planetary friendship between Moon sign lords ({l_b} & {l_g}).",
        "exceptions": [],
    })

    gana_pts = GANA_SCORE.get((bride_gana, groom_gana), 1.0)
    kootas.append({
        "name": "Gana",
        "score": gana_pts,
        "max_score": 6.0,
        "explanation": f"Gana pairing: {bride_gana} × {groom_gana}.",
        "exceptions": [],
    })

    rel = ((groom_rashi_order - bride_rashi_order) % 12) + 1
    bhakoot_bad = rel in {2, 5, 6, 8, 9, 12}
    bhakoot_exceptions = []
    if bhakoot_bad and (l_b == l_g or gm_pts >= 4.0):
        bhakoot_pts = 7.0
        bhakoot_exceptions.append("Bhakoot Dosha traditionally cancelled due to same/friendly Moon sign lords.")
    else:
        bhakoot_pts = 0.0 if bhakoot_bad else 7.0
    kootas.append({
        "name": "Bhakoot",
        "score": bhakoot_pts,
        "max_score": 7.0,
        "explanation": f"Relative Moon sign distance: {rel} / {((14 - rel - 1) % 12) + 1}.",
        "exceptions": bhakoot_exceptions,
    })

    nadi_same = bride_nadi == groom_nadi and bride_nadi != "Not specified"
    nadi_exceptions = []
    if nadi_same and bride_rashi_order == groom_rashi_order and bride_nakshatra_order != groom_nakshatra_order:
        nadi_pts = 8.0
        nadi_exceptions.append("Regional exception noted when Rashi is same but Nakshatras differ.")
    else:
        nadi_pts = 0.0 if nadi_same else 8.0
    kootas.append({
        "name": "Nadi",
        "score": nadi_pts,
        "max_score": 8.0,
        "explanation": f"Nadi pairing: {bride_nadi} × {groom_nadi}.",
        "exceptions": nadi_exceptions,
    })

    total = round(sum(k["score"] for k in kootas), 2)
    manglik_info = None
    if include_manglik:
        dosha_houses = {1, 2, 4, 7, 8, 12}
        b_m = bride_mars_house in dosha_houses if bride_mars_house else False
        g_m = groom_mars_house in dosha_houses if groom_mars_house else False
        manglik_info = {
            "bride_mars_house": bride_mars_house,
            "groom_mars_house": groom_mars_house,
            "bride_kuja_dosha": b_m,
            "groom_kuja_dosha": g_m,
            "mutual_cancellation": b_m and g_m,
            "note": "Kuja/Mangal Dosha rules vary widely by region and lineage; never use as a factual reason to stigmatize.",
        }

    return {
        "convention": convention,
        "total_score": total,
        "max_score": 36.0,
        "kootas": kootas,
        "manglik": manglik_info,
        "confidence_code": "TRADITIONAL-COMMON; SCHOOL-SPECIFIC",
        "disclaimer": (
            "Ashtakoota is a traditional cultural compatibility framework. "
            "Scores are not scientifically validated predictions of relationship success."
        ),
    }
