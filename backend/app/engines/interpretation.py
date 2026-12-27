"""Deterministic Rule-Based Horoscope Interpretation Engine with Source Traceability."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import Bhava, Graha, Nakshatra, Rashi


def generate_interpretations(
    session: Session,
    *,
    ascendant_rashi: dict,
    placements: list[dict],
    yogas: list[dict],
    dasha: dict,
    school_id: str = "school.parashari",
) -> list[dict]:
    """
    Generate deterministic, source-traceable horoscope interpretations across 9 life categories.
    Every statement cites its chart factor, school, DB record ID, section ID, and confidence.
    """
    by_id = {p["graha_id"]: p for p in placements}
    rashis = {r.id: r for r in session.query(Rashi).all()}
    nakshatras = {n.id: n for n in session.query(Nakshatra).all()}
    grahas = {g.id: g for g in session.query(Graha).all()}
    bhavas = {b.number: b for b in session.query(Bhava).all()}

    items: list[dict] = []

    def add_item(
        category: str,
        title: str,
        chart_factor: str,
        text: str,
        source_record_id: str,
        section_id: str,
        confidence_code: str,
    ):
        items.append({
            "category": category,
            "title": title,
            "chart_factor": chart_factor,
            "interpretation": text,
            "school_id": school_id,
            "source_record_id": source_record_id,
            "section_id": section_id,
            "confidence_code": confidence_code,
        })

    # 1. Personality (Lagna + Moon Rashi + Moon Nakshatra)
    lagna_rec = rashis.get(ascendant_rashi["rashi_id"])
    if lagna_rec:
        add_item(
            "Personality",
            f"Ascendant (Lagna) in {lagna_rec.transliteration} ({lagna_rec.english_name})",
            f"Lagna in {lagna_rec.transliteration}",
            f"Traditional Lagna themes emphasize {lagna_rec.keywords.lower()} ({lagna_rec.element}, {lagna_rec.modality}).",
            lagna_rec.id,
            lagna_rec.section_id or "section.03",
            lagna_rec.confidence_code,
        )

    moon = by_id.get("graha.chandra")
    if moon:
        m_nak = nakshatras.get(moon["nakshatra"]["nakshatra_id"])
        if m_nak:
            add_item(
                "Personality",
                f"Janma Nakshatra: {m_nak.transliteration} (Pada {moon['nakshatra']['pada']})",
                f"Moon in {m_nak.transliteration} Pada {moon['nakshatra']['pada']}",
                f"Moon occupies {m_nak.transliteration}, associated with Deity {m_nak.deity} and Symbol '{m_nak.symbol}'.",
                m_nak.id,
                m_nak.section_id or "section.04",
                m_nak.confidence_code,
            )

    # 2. Education (5th Bhava & Mercury)
    bh5 = bhavas.get(5)
    merc = by_id.get("graha.budha")
    if bh5 and merc:
        g_merc = grahas.get("graha.budha")
        add_item(
            "Education",
            "5th Bhava & Budha (Mercury) Significations",
            f"Mercury in House {merc['bhava_number']} ({merc['rashi']['transliteration']}, {merc['dignity']})",
            f"House 5 ({bh5.transliteration}) governs {bh5.description} Mercury's placement in house {merc['bhava_number']} colors learning and analytical style.",
            g_merc.id if g_merc else bh5.id,
            "section.06",
            "TRADITIONAL-COMMON",
        )

    # 3. Career (10th Bhava & Sun/Saturn)
    bh10 = bhavas.get(10)
    sun = by_id.get("graha.surya")
    if bh10 and sun:
        add_item(
            "Career",
            "10th Bhava (Karma) & Solar Authority",
            f"Sun in House {sun['bhava_number']} ({sun['rashi']['transliteration']})",
            f"House 10 ({bh10.transliteration}) represents {bh10.description} Sun in house {sun['bhava_number']} highlights where visibility and responsibility are expressed.",
            bh10.id,
            bh10.section_id or "section.06",
            bh10.confidence_code,
        )

    # 4. Financial Tendencies (2nd & 11th Bhavas + Dhana Yoga)
    bh2 = bhavas.get(2)
    if bh2:
        add_item(
            "Financial Tendencies",
            "2nd Bhava (Dhana) & Resource Themes",
            f"2nd House ({bh2.transliteration})",
            f"House 2 traditionally signifies {bh2.description}",
            bh2.id,
            bh2.section_id or "section.06",
            bh2.confidence_code,
        )

    # 5. Marriage & Relationships (7th Bhava & Venus)
    bh7 = bhavas.get(7)
    venus = by_id.get("graha.shukra")
    if bh7 and venus:
        add_item(
            "Marriage & Relationships",
            "7th Bhava (Yuvati) & Śukra (Venus)",
            f"Venus in House {venus['bhava_number']} ({venus['rashi']['transliteration']}, {venus['dignity']})",
            f"House 7 governs {bh7.description} Venus in house {venus['bhava_number']} reflects partnership and aesthetic inclinations.",
            bh7.id,
            bh7.section_id or "section.06",
            bh7.confidence_code,
        )

    # 6. Family (4th Bhava)
    bh4 = bhavas.get(4)
    if bh4:
        add_item(
            "Family",
            "4th Bhava (Sukha) — Home & Foundations",
            f"4th House ({bh4.transliteration})",
            f"House 4 traditionally signifies {bh4.description}",
            bh4.id,
            bh4.section_id or "section.06",
            bh4.confidence_code,
        )

    # 7. Spirituality (9th & 12th Bhavas + Jupiter)
    bh9 = bhavas.get(9)
    jup = by_id.get("graha.guru")
    if bh9 and jup:
        add_item(
            "Spirituality",
            "9th Bhava (Dharma) & Guru (Jupiter)",
            f"Jupiter in House {jup['bhava_number']} ({jup['rashi']['transliteration']}, {jup['dignity']})",
            f"House 9 signifies {bh9.description} Jupiter's placement in house {jup['bhava_number']} shapes philosophical and ethical orientation.",
            bh9.id,
            bh9.section_id or "section.06",
            bh9.confidence_code,
        )

    # 8. Active Yogas
    active_yogas = [y for y in yogas if y["present"]]
    for yg in active_yogas[:4]:
        add_item(
            "General Life Themes",
            f"Yoga Identified: {yg['name']}",
            "; ".join(yg["factors"]),
            yg["description"],
            yg["yoga_id"],
            yg["section_id"],
            yg["confidence_code"],
        )

    # 9. Current Dasha Period
    if dasha.get("active_chain"):
        chain_str = " → ".join(dasha["active_chain"])
        add_item(
            "General Life Themes",
            f"Active {dasha['system']} Period",
            chain_str,
            f"Under {dasha['system']} (cycle {dasha['cycle_years']} years, starting lord {dasha['starting_lord']}), the active period chain is {chain_str}.",
            dasha["system_id"],
            "section.11",
            "TRADITIONAL-COMMON",
        )

    return items
