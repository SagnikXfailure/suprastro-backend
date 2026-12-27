"""Rule-based Yoga Identification Engine with complete formation & cancellation checks."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import YogaDefinition
from app.engines.aspects_dignity import compute_parashari_graha_drishti
from app.engines.bhava import get_house_lords
from app.engines.navagraha import PARASHARI_EXALTATION, RASHI_LORD_BY_ORDER, is_combust

KENDRAS = {1, 4, 7, 10}
TRIKONAS = {1, 5, 9}
DUSTHANAS = {6, 8, 12}


def evaluate_yogas(
    session: Session,
    *,
    ascendant_rashi_order: int,
    placements: list[dict],
    school_id: str = "school.parashari",
) -> list[dict]:
    """Evaluate verified Parashari Yoga rules deterministically with explicit formation/rejection reasons."""
    by_id = {p["graha_id"]: p for p in placements}
    house_lords = get_house_lords(ascendant_rashi_order)
    yoga_defs = {y.id: y for y in session.query(YogaDefinition).all()}

    results: list[dict] = []

    def add_result(
        yoga_id: str,
        present: bool,
        factors: list[str],
        cancellations: list[str] | None = None,
        strength: str = "moderate",
        status: str = "verified_implemented",
    ):
        ydef = yoga_defs.get(yoga_id)
        results.append({
            "yoga_id": yoga_id,
            "name": ydef.english_name if ydef else yoga_id,
            "transliteration": ydef.transliteration if ydef else yoga_id,
            "present": present,
            "factors": factors,
            "cancellations": cancellations or [],
            "strength": strength,
            "school_id": school_id,
            "confidence_code": ydef.confidence_code if ydef else "TRADITIONAL-COMMON",
            "section_id": ydef.section_id if ydef else "section.10",
            "algorithm_status": status,
            "description": ydef.description if ydef else "",
        })

    # 1. Gajakesari Yoga
    moon = by_id.get("graha.chandra")
    jup = by_id.get("graha.guru")
    sun = by_id.get("graha.surya")
    if moon and jup:
        rel_house = ((jup["rashi_order"] - moon["rashi_order"]) % 12) + 1
        present = rel_house in KENDRAS
        cancellations = []
        if present and sun and is_combust("graha.guru", jup["sidereal_longitude"], sun["sidereal_longitude"], jup.get("retrograde", False)):
            cancellations.append("Jupiter is combust (within 11° of Sun), weakening Gajakesari strength.")
        if present and jup["dignity"] == "nicha_debilitated":
            cancellations.append("Jupiter is debilitated, reducing Gajakesari expression unless cancelled.")
        strength = "strong" if (present and not cancellations and jup["dignity"] in {"uccha_exalted", "svakshetra_own", "moolatrikona"}) else ("moderate" if present else "none")
        add_result("yoga.gajakesari_yoga", present, [f"Jupiter is in house {rel_house} from Moon ({jup['dignity']})."], cancellations=cancellations, strength=strength)

    # 2. Budha-Aditya Yoga
    merc = by_id.get("graha.budha")
    if sun and merc:
        same_sign = sun["rashi_order"] == merc["rashi_order"]
        comb = same_sign and is_combust("graha.budha", merc["sidereal_longitude"], sun["sidereal_longitude"], merc.get("retrograde", False))
        cancellations = ["Mercury is within combustion orb of Sun (traditional strength qualification)."] if comb else []
        add_result(
            "yoga.budha_aditya_yoga",
            same_sign,
            [f"Sun and Mercury in Rashi {sun['rashi_order']}." if same_sign else "Sun and Mercury are in different signs."],
            cancellations=cancellations,
            strength="moderate" if (same_sign and not comb) else ("weak" if same_sign else "none"),
        )

    # 3. Chandra-Mangala Yoga
    mars = by_id.get("graha.mangala")
    if moon and mars:
        rel = ((mars["rashi_order"] - moon["rashi_order"]) % 12) + 1
        present = rel in {1, 7}
        add_result("yoga.candra_mangala_yoga", present, [f"Mars is in house {rel} from Moon."], strength="moderate" if present else "none")

    # 4. Pancha Mahapurusha Yogas
    mahapurusha_candidates = [
        ("graha.mangala", "Ruchaka"),
        ("graha.budha", "Bhadra"),
        ("graha.guru", "Hamsa"),
        ("graha.shukra", "Malavya"),
        ("graha.shani", "Sasha"),
    ]
    found_mp = []
    for gid, mname in mahapurusha_candidates:
        p = by_id.get(gid)
        if p and p["bhava_number"] in KENDRAS and p["dignity"] in {"uccha_exalted", "svakshetra_own", "moolatrikona"}:
            found_mp.append(f"{mname} Yoga ({gid} in house {p['bhava_number']}, {p['dignity']})")
    add_result(
        "yoga.panca_mahapurusa_yogas",
        len(found_mp) > 0,
        found_mp if found_mp else ["No classical planet in own/moolatrikona/exalted sign in a Kendra."],
        strength="strong" if found_mp else "none",
    )

    # 5. Raja Yoga (Conjunction, Mutual Aspect, or Parivartana of Kendra & Trikona lords)
    kendra_lords = {house_lords[h] for h in {4, 7, 10}}
    trikona_lords = {house_lords[h] for h in {1, 5, 9}}
    raja_hits = []
    for kl in kendra_lords:
        for tl in trikona_lords:
            pk, pt = by_id.get(kl), by_id.get(tl)
            if not pk or not pt:
                continue
            if kl == tl:
                raja_hits.append(f"Yogakaraka {kl} rules both Kendra and Trikona.")
            elif pk["rashi_order"] == pt["rashi_order"]:
                raja_hits.append(f"Kendra lord {kl} conjunct Trikona lord {tl} in house {pk['bhava_number']}.")
            else:
                k_asps = compute_parashari_graha_drishti(kl, pk["bhava_number"])
                t_asps = compute_parashari_graha_drishti(tl, pt["bhava_number"])
                if pt["bhava_number"] in k_asps and pk["bhava_number"] in t_asps:
                    raja_hits.append(f"Mutual aspect between Kendra lord {kl} (H{pk['bhava_number']}) and Trikona lord {tl} (H{pt['bhava_number']}).")
                elif RASHI_LORD_BY_ORDER[pk["rashi_order"]] == tl and RASHI_LORD_BY_ORDER[pt["rashi_order"]] == kl:
                    raja_hits.append(f"Parivartana (sign exchange) between Kendra lord {kl} and Trikona lord {tl}.")
    add_result(
        "yoga.raja_yoga",
        len(raja_hits) > 0,
        raja_hits if raja_hits else ["No Kendra-Trikona lord conjunction, mutual aspect, exchange, or Yogakaraka detected."],
        strength="strong" if raja_hits else "none",
    )

    # 6. Dhana Yoga
    dhana_lords = list({house_lords[h] for h in [2, 5, 9, 11]})
    dhana_hits = []
    for i in range(len(dhana_lords)):
        for j in range(i + 1, len(dhana_lords)):
            p1, p2 = by_id.get(dhana_lords[i]), by_id.get(dhana_lords[j])
            if p1 and p2 and p1["rashi_order"] == p2["rashi_order"]:
                dhana_hits.append(f"Wealth-house lords {dhana_lords[i]} & {dhana_lords[j]} conjunct in house {p1['bhava_number']}.")
    add_result("yoga.dhana_yoga", len(dhana_hits) > 0, dhana_hits if dhana_hits else ["No conjunction among lords of houses 2, 5, 9, 11."], strength="moderate" if dhana_hits else "none")

    # 7. Vipareeta Raja Yoga
    vip_hits = []
    for dh in [6, 8, 12]:
        lord = house_lords[dh]
        pl = by_id.get(lord)
        if pl and pl["bhava_number"] in DUSTHANAS:
            vip_hits.append(f"Lord of house {dh} ({lord}) placed in dusthana house {pl['bhava_number']}.")
    add_result("yoga.viparita_raja_yoga", len(vip_hits) > 0, vip_hits if vip_hits else ["No dusthana lord placed in a dusthana house."], strength="moderate" if vip_hits else "none")

    # 8. Neechabhanga Raja Yoga (Requires actual cancellation condition, NOT just debilitation!)
    nb_hits = []
    nb_rejected = []
    moon_rashi = moon["rashi_order"] if moon else None
    for p in placements:
        if p["dignity"] != "nicha_debilitated":
            continue
        gid = p["graha_id"]
        deb_sign = p["rashi_order"]
        dispositor_id = RASHI_LORD_BY_ORDER.get(deb_sign)
        disp = by_id.get(dispositor_id) if dispositor_id else None
        exalt_sign = PARASHARI_EXALTATION[gid][0] if gid in PARASHARI_EXALTATION else None
        exalt_lord_id = RASHI_LORD_BY_ORDER.get(exalt_sign) if exalt_sign else None
        exalt_lord = by_id.get(exalt_lord_id) if exalt_lord_id else None

        conds = []
        if disp:
            if disp["bhava_number"] in KENDRAS:
                conds.append(f"Dispositor {dispositor_id} is in Kendra (H{disp['bhava_number']}) from Lagna.")
            if moon_rashi and disp["graha_id"] != "graha.chandra" and (((disp["rashi_order"] - moon_rashi) % 12) + 1) in KENDRAS:
                conds.append(f"Dispositor {dispositor_id} is in Kendra from Moon.")
            if p["bhava_number"] in compute_parashari_graha_drishti(dispositor_id, disp["bhava_number"]):
                conds.append(f"Debilitated {gid} is aspected by its dispositor {dispositor_id}.")
        if exalt_lord:
            if exalt_lord["bhava_number"] in KENDRAS:
                conds.append(f"Exaltation-sign lord {exalt_lord_id} is in Kendra (H{exalt_lord['bhava_number']}) from Lagna.")
            if moon_rashi and (((exalt_lord["rashi_order"] - moon_rashi) % 12) + 1) in KENDRAS:
                conds.append(f"Exaltation-sign lord {exalt_lord_id} is in Kendra from Moon.")

        if conds:
            nb_hits.append(f"{gid} debilitation cancelled: {' '.join(conds)}")
        else:
            nb_rejected.append(f"{gid} is debilitated in H{p['bhava_number']} without Neechabhanga cancellation.")
    add_result(
        "yoga.nicabhanga_raja_yoga",
        len(nb_hits) > 0,
        nb_hits if nb_hits else (nb_rejected if nb_rejected else ["No debilitated planet in chart."]),
        strength="strong" if nb_hits else "none",
    )

    # 9. Kemadruma Yoga
    if moon:
        m_sign = moon["rashi_order"]
        adj_signs = {((m_sign - 2) % 12) + 1, (m_sign % 12) + 1}
        neighbors = [
            p["graha_id"] for p in placements
            if p["graha_id"] not in {"graha.surya", "graha.chandra", "graha.rahu", "graha.ketu"}
            and p["rashi_order"] in adj_signs
        ]
        kendra_from_moon = [
            p["graha_id"] for p in placements
            if p["graha_id"] not in {"graha.surya", "graha.chandra", "graha.rahu", "graha.ketu"}
            and (((p["rashi_order"] - m_sign) % 12) + 1) in KENDRAS
        ]
        present = len(neighbors) == 0
        cancellations = [f"Mitigated by {len(kendra_from_moon)} planet(s) in Kendra from Moon."] if (present and kendra_from_moon) else []
        add_result(
            "yoga.kemadruma_yoga",
            present,
            ["No classical planet in 2nd/12th sign from Moon."] if present else [f"Planets adjacent to Moon: {', '.join(neighbors)}"],
            cancellations=cancellations,
            strength="mitigated" if cancellations else ("present" if present else "none"),
        )

    # 10. Kuja / Mangal Dosha
    if mars:
        dosha_houses = {1, 2, 4, 7, 8, 12}
        present = mars["bhava_number"] in dosha_houses
        cancellations = []
        if present and mars["dignity"] in {"svakshetra_own", "moolatrikona", "uccha_exalted"}:
            cancellations.append(f"Traditional cancellation noted when Mars is in {mars['dignity']}.")
        add_result(
            "yoga.kuja_mangal_dosa",
            present,
            [f"Mars in house {mars['bhava_number']} from Lagna (tradition-dependent house list: 1,2,4,7,8,12)."],
            cancellations=cancellations,
            strength="conditional" if present else "none",
        )

    return results
