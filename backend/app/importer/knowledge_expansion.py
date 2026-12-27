"""Idempotent, source-attributed Jyotisha Knowledge Expansion & Provenance Seeder."""
from __future__ import annotations

import hashlib
import json
from sqlalchemy.orm import Session

from app.db.models import HistoricalText, KnowledgeEntry, SourceReference


def _hash_payload(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _upsert_source_ref(session: Session, ref_id: str, citation: str, notes: str) -> None:
    obj = session.get(SourceReference, ref_id)
    if obj is None:
        session.add(
            SourceReference(
                id=ref_id,
                transliteration=citation,
                english_name=citation,
                description=notes,
                url=notes if notes.startswith("http") else "",
                confidence_code="HISTORICAL",
            )
        )
    else:
        obj.transliteration = citation
        obj.english_name = citation
        obj.description = notes
        if notes.startswith("http"):
            obj.url = notes


def _upsert_historical_text(session: Session, item: dict) -> None:
    tid = item["id"]
    obj = session.get(HistoricalText, tid)
    if obj is None:
        obj = HistoricalText(
            id=tid,
            sanskrit_name=item.get("sanskrit_name", ""),
            transliteration=item["transliteration"],
            english_name=item["english_name"],
            description=item["description"],
            author=item.get("author", "Not specified"),
            period=item.get("period", "Not specified"),
            scope=item.get("subject", ""),
            notes=item.get("notes", ""),
            source_reference_id=item.get("source_reference_id"),
            confidence_code=item.get("confidence_code", "HISTORICAL"),
            extra_json=item.get("extra_json", {}),
        )
        session.add(obj)
    else:
        obj.sanskrit_name = item.get("sanskrit_name", "")
        obj.transliteration = item["transliteration"]
        obj.english_name = item["english_name"]
        obj.description = item["description"]
        obj.author = item.get("author", "Not specified")
        obj.period = item.get("period", "Not specified")
        obj.scope = item.get("subject", "")
        obj.notes = item.get("notes", "")
        obj.extra_json = item.get("extra_json", {})


def _upsert_knowledge_entry(session: Session, item: dict) -> bool:
    """Idempotent content-hash-aware upsert into knowledge_entries. Returns True if inserted/updated."""
    eid = item["id"]
    c_hash = _hash_payload(item)
    existing = session.get(KnowledgeEntry, eid)
    if existing is not None and existing.content_hash == c_hash:
        return False

    if existing is None:
        existing = KnowledgeEntry(
            id=eid,
            entity_table=item.get("entity_table", "knowledge_expansion"),
            category=item["category"],
            sanskrit_name=item.get("sanskrit_name", ""),
            transliteration=item.get("transliteration", ""),
            english_name=item["english_name"],
            description=item["description"],
            keywords=item.get("keywords", ""),
            school_id=item.get("school_id"),
            source_reference_id=item.get("source_reference_id"),
            confidence_code=item.get("confidence_code", "TRADITIONAL-COMMON"),
            section_id=item.get("section_id"),
            version=item.get("version", "2.0"),
            raw_content=item.get("raw_content", item["description"]),
            extra_json=item.get("extra_json", {}),
            is_protected_original=False,
            is_disputed=item.get("is_disputed", False),
            is_incomplete=item.get("is_incomplete", False),
            source_category=item.get("source_category", "traditional_practice"),
            verification_status=item.get("verification_status", "VERIFIED"),
            region_code=item.get("region_code", "pan_indian"),
            language_code=item.get("language_code", "en"),
            simple_explanation=item.get("simple_explanation", ""),
            technical_explanation=item.get("technical_explanation", ""),
            source_citation=item.get("source_citation", ""),
            content_hash=c_hash,
            review_date="2026-12-26",
        )
        session.add(existing)
    else:
        existing.category = item["category"]
        existing.sanskrit_name = item.get("sanskrit_name", "")
        existing.transliteration = item.get("transliteration", "")
        existing.english_name = item["english_name"]
        existing.description = item["description"]
        existing.keywords = item.get("keywords", "")
        existing.school_id = item.get("school_id")
        existing.source_reference_id = item.get("source_reference_id")
        existing.confidence_code = item.get("confidence_code", "TRADITIONAL-COMMON")
        existing.raw_content = item.get("raw_content", item["description"])
        existing.extra_json = item.get("extra_json", {})
        existing.is_disputed = item.get("is_disputed", False)
        existing.is_incomplete = item.get("is_incomplete", False)
        existing.source_category = item.get("source_category", "traditional_practice")
        existing.verification_status = item.get("verification_status", "VERIFIED")
        existing.region_code = item.get("region_code", "pan_indian")
        existing.language_code = item.get("language_code", "en")
        existing.simple_explanation = item.get("simple_explanation", "")
        existing.technical_explanation = item.get("technical_explanation", "")
        existing.source_citation = item.get("source_citation", "")
        existing.content_hash = c_hash
        existing.review_date = "2026-12-26"
    return True


def ensure_knowledge_expansion(session: Session) -> int:
    """Seed expanded classical literature, core Jyotisha, yoga/dasha, and Bengal records idempotently."""
    sources = [
        ("src.bphs", "Brihat Parashara Hora Shastra (Traditional Parashari Lineage)", "Primary classical Hora text; chapter/verse numbers vary across recensions."),
        ("src.brihat_jataka", "Varahamihira — Brihat Jataka (c. 6th century CE)", "Primary classical Hora text."),
        ("src.saravali", "Kalyana Varma — Saravali", "Classical Hora text."),
        ("src.phaladeepika", "Mantreswara — Phaladeepika", "Classical Hora text."),
        ("src.jataka_parijata", "Vaidyanatha Dikshita — Jataka Parijata", "Classical Hora text."),
        ("src.uttara_kalamrita", "Kalidasa (attributed) — Uttara Kalamrita", "Classical Hora text; authorship attribution debated."),
        ("src.hora_sara", "Prithuyasas — Hora Sara", "Classical Hora text."),
        ("src.laghu_parashari", "Laghu Parashari (Udu Dasha Pradeepika)", "Classical Vimshottari/lordship primer."),
        ("src.jaimini_sutras", "Jaimini Upadesa Sutras", "Primary Jaimini system text."),
        ("src.surya_siddhanta", "Surya Siddhanta", "Classical astronomical Siddhanta treatise."),
        ("src.vedanga_jyotisha", "Lagadha — Vedanga Jyotisha", "Earliest Indian calendrical astronomy text."),
        ("src.siddhanta_shiromani", "Bhaskara II — Siddhanta Shiromani (1150 CE)", "Classical astronomical and mathematical treatise."),
        ("src.muhurta_chintamani", "Rama Daivajna — Muhurta Chintamani (1600 CE)", "Classical electional astrology and Ashtakoota reference."),
        ("src.pac_bengal", "Positional Astronomy Centre, Kolkata — Indian Calendar (Govt. of India)", "https://www.packolkata.gov.in/INDIAN_CALADAR_PAC.pdf"),
    ]
    for sid, cit, notes in sources:
        _upsert_source_ref(session, sid, cit, notes)

    classical_texts = [
        dict(
            id="text.bphs",
            sanskrit_name="बृहत्पाराशरहोराशास्त्रम्",
            transliteration="Bṛhat Parāśara Horā Śāstra",
            english_name="Brihat Parashara Hora Shastra (BPHS)",
            author="Traditionally attributed to Sage Parāśara",
            period="Compiled in layers; extant recensions date roughly 7th–8th century CE or later",
            subject="Foundational Hora Jyotisha: Rashis, Grahas, Vargas, Shadbala, Yogas, Dashas, Ashtakavarga",
            description="Primary encyclopaedic treatise of Parāśarī Jyotiṣa. Full Sanskrit text is not reproduced; bibliographic reference only.",
            notes="Copyright status: Public domain classical text; modern translations remain copyrighted by respective publishers.",
            source_reference_id="src.bphs",
            confidence_code="TEXTUAL-HISTORY-DISPUTED",
            extra_json={"copyright_status": "Public domain (modern translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.brihat_jataka",
            sanskrit_name="बृहज्जातकम्",
            transliteration="Bṛhat Jātaka",
            english_name="Brihat Jataka",
            author="Varāhamihira",
            period="6th century CE",
            subject="Concise classical natal astrology (Horā), planetary strengths, Ashtakavarga, longevity, and yogas",
            description="Authoritative classical Sanskrit work on natal horoscopy by Varāhamihira. Bibliographic reference only.",
            source_reference_id="src.brihat_jataka",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.saravali",
            sanskrit_name="सारावली",
            transliteration="Sārāvalī",
            english_name="Saravali",
            author="Kalyāṇa Varma",
            period="c. 8th–9th century CE",
            subject="Natal astrology, planetary combinations, Dashas, and house results",
            description="Classical compendium synthesizing earlier Hora traditions. Bibliographic reference only.",
            source_reference_id="src.saravali",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.phaladeepika",
            sanskrit_name="फलदीपिका",
            transliteration="Phaladīpikā",
            english_name="Phaladeepika",
            author="Mantreśvara",
            period="c. 13th–16th century CE",
            subject="Planetary dignities, house results, Pancha Mahapurusha and Raja Yogas, transits, Dashas",
            description="Widely cited South Indian classical manual on predictive Horā. Bibliographic reference only.",
            source_reference_id="src.phaladeepika",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.jataka_parijata",
            sanskrit_name="जातकपारिजातम्",
            transliteration="Jātaka Pārijāta",
            english_name="Jataka Parijata",
            author="Vaidyanātha Dīkṣita",
            period="c. 14th–15th century CE",
            subject="Comprehensive Horā treatise covering vargas, yogas, dashas, and longevity",
            description="Major classical synthesis of natal astrology rules. Bibliographic reference only.",
            source_reference_id="src.jataka_parijata",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.uttara_kalamrita",
            sanskrit_name="उत्तरकालामृतम्",
            transliteration="Uttara Kālāmṛta",
            english_name="Uttara Kalamrita",
            author="Attributed to Kālidāsa (authorship debated)",
            period="c. 17th century CE (estimated)",
            subject="House significations, special yogas, planetary strengths, and Dasha interpretation",
            description="Influential later classical treatise noted for expanded Bhava karakatvas. Bibliographic reference only.",
            source_reference_id="src.uttara_kalamrita",
            confidence_code="TEXTUAL-HISTORY-DISPUTED",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.hora_sara",
            sanskrit_name="होरासारः",
            transliteration="Horā Sāra",
            english_name="Hora Sara",
            author="Pṛthuyaśas (son of Varāhamihira)",
            period="c. 6th–7th century CE",
            subject="Natal horoscopy, planetary combinations, and Dashas",
            description="Classical treatise continuing the Varāhamihira tradition. Bibliographic reference only.",
            source_reference_id="src.hora_sara",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.laghu_parashari",
            sanskrit_name="लघुपाराशरी",
            transliteration="Laghu Pārāśarī",
            english_name="Laghu Parashari (Udu Dasha Pradeepika)",
            author="Anonymous (Parāśarī lineage)",
            period="c. 15th–17th century CE (estimated)",
            subject="Functional benefic/malefic lordship, Maraka principles, and Vimshottari Dasha rules",
            description="Concise foundational manual on house lordship and Vimshottari Dasha results. Bibliographic reference only.",
            source_reference_id="src.laghu_parashari",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.jaimini_sutras",
            sanskrit_name="जैमिन्युपदेशसूत्राणि",
            transliteration="Jaimini Upadeśa Sūtra",
            english_name="Jaimini Upadesa Sutras",
            author="Sage Jaimini",
            period="Uncertain; classical sutra stratum",
            subject="Rashi Drishti, Chara Karakas, Pada/Arudha Lagna, and Rashi-based Dashas",
            description="Foundational sutra text of the Jaimini Jyotisha school. Bibliographic reference only.",
            source_reference_id="src.jaimini_sutras",
            confidence_code="SCHOOL-SPECIFIC",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.surya_siddhanta",
            sanskrit_name="सूर्यसिद्धान्तः",
            transliteration="Sūrya Siddhānta",
            english_name="Surya Siddhanta",
            author="Traditional / Revised Siddhānta redaction",
            period="Early centuries CE; extant recension c. 5th–10th century CE",
            subject="Astronomical planetary motions, eclipses, trigonometry, and calendrical calculations",
            description="Primary Siddhānta astronomical treatise underlying traditional Surya Siddhanta Panjikas. Bibliographic reference only.",
            source_reference_id="src.surya_siddhanta",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.vedanga_jyotisha",
            sanskrit_name="वेदाङ्गज्योतिषम्",
            transliteration="Vedāṅga Jyotiṣa",
            english_name="Vedanga Jyotisha",
            author="Lagadha",
            period="c. 1st millennium BCE (debated dating)",
            subject="Vedic calendrical astronomy, 5-year Yuga, Tithis, Nakshatras, and solstices",
            description="Earliest extant Indian astronomical manual, serving sacrificial calendrical timing. Bibliographic reference only.",
            source_reference_id="src.vedanga_jyotisha",
            confidence_code="TEXTUAL-HISTORY-DISPUTED",
            extra_json={"copyright_status": "Public domain", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.siddhanta_shiromani",
            sanskrit_name="सिद्धान्तशिरोमणिः",
            transliteration="Siddhānta Śiromaṇi",
            english_name="Siddhanta Shiromani",
            author="Bhāskarācārya (Bhāskara II)",
            period="1150 CE",
            subject="Mathematics (Līlāvatī, Bījagaṇita) and planetary astronomy (Gaṇitādhyāya, Golādhyāya)",
            description="Landmark Indian astronomical and mathematical masterpiece. Bibliographic reference only.",
            source_reference_id="src.siddhanta_shiromani",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
        dict(
            id="text.muhurta_chintamani",
            sanskrit_name="मुहूर्तचिन्तामणिः",
            transliteration="Muhūrta Cintāmaṇi",
            english_name="Muhurta Chintamani",
            author="Rāma Daivajña",
            period="1600 CE",
            subject="Electional astrology (Muhūrta), marriage compatibility (Ashtakoota), and ceremonial timing",
            description="Standard classical authority for Muhūrta and North Indian Ashtakoota matching matrices. Bibliographic reference only.",
            source_reference_id="src.muhurta_chintamani",
            confidence_code="HISTORICAL",
            extra_json={"copyright_status": "Public domain (translations copyrighted)", "verification_status": "BIBLIOGRAPHY-ONLY"},
        ),
    ]
    for ct in classical_texts:
        _upsert_historical_text(session, ct)

    expanded_entries: list[dict] = []

    # Mirror all 13 classical texts into searchable knowledge_entries
    for ct in classical_texts:
        expanded_entries.append({
            "id": f"kb.{ct['id']}",
            "entity_table": "historical_texts",
            "category": "classical_literature",
            "sanskrit_name": ct["sanskrit_name"],
            "transliteration": ct["transliteration"],
            "english_name": ct["english_name"],
            "description": f"{ct['description']} Author: {ct['author']}. Period: {ct['period']}. Subject: {ct['subject']}.",
            "keywords": f"{ct['english_name']} {ct['transliteration']} {ct['author']} classical text literature",
            "source_reference_id": ct["source_reference_id"],
            "confidence_code": ct["confidence_code"],
            "source_category": "primary_classical",
            "verification_status": "BIBLIOGRAPHY-ONLY",
            "region_code": "pan_indian",
            "language_code": "en",
            "simple_explanation": f"{ct['english_name']} is a classical Indian Jyotisha text attributed to {ct['author']}, covering {ct['subject']}.",
            "technical_explanation": f"Period: {ct['period']}. {ct['notes'] if 'notes' in ct else ''}",
            "source_citation": f"{ct['english_name']} — {ct['author']}",
        })

    # Core Jyotisha + Interpretative + Regional + Yoga + Dasha entries
    core_items = [
        {
            "id": "kb.core.jyotisha_triad",
            "category": "core_jyotisha",
            "sanskrit_name": "सिद्धान्त-होरा-संहिता",
            "transliteration": "Siddhānta · Horā · Saṃhitā",
            "english_name": "Three Branches of Jyotisha (Skandhatraya)",
            "description": "Classical Jyotisha comprises three branches: Siddhānta (mathematical astronomy), Horā (natal and predictive horoscopy), and Saṃhitā (mundane omens, weather, and calendrics).",
            "keywords": "jyotisha vedanga siddhanta hora samhita branches astronomy",
            "source_reference_id": "src.vedanga_jyotisha",
            "confidence_code": "HISTORICAL",
            "source_category": "primary_classical",
            "verification_status": "VERIFIED",
            "simple_explanation": "Indian Jyotisha has three main parts: mathematical astronomy (Siddhānta), birth chart reading (Horā), and broader natural/calendrical cycles (Saṃhitā).",
            "technical_explanation": "Varāhamihira and classical commentators group Jyotiṣa into Gaṇita/Siddhānta, Horā/Jātaka, and Saṃhitā.",
            "source_citation": "Classical Jyotiṣa Skandhatraya tradition",
        },
        {
            "id": "kb.core.sidereal_ayanamsha",
            "category": "astronomical_rule",
            "sanskrit_name": "निरयण-अयनांशः",
            "transliteration": "Nirayaṇa & Ayanāṃśa",
            "english_name": "Sidereal Zodiac and Ayanamsha Systems",
            "description": "Vedic astrology uses the Nirayaṇa (sidereal) zodiac anchored to fixed stars, obtained by subtracting Ayanāṃśa (precession offset) from the Sāyana (tropical) longitude. Lahiri/Chitrapaksha is the Indian Government standard.",
            "keywords": "ayanamsha ayanamsa lahiri chitrapaksha raman krishnamurti sidereal tropical nirayana sayana",
            "source_reference_id": "src.pac_bengal",
            "confidence_code": "COMPUTATIONAL",
            "source_category": "government_reference",
            "verification_status": "VERIFIED",
            "simple_explanation": "Ayanāṃśa is the angular difference between the seasonal (tropical) zodiac and the star-aligned (sidereal) zodiac used in Indian birth charts.",
            "technical_explanation": "SuprAstro computes Ayanāṃśa via Swiss Ephemeris modes (Lahiri, Raman, KP, Fagan-Bradley, Yukteshwar, True Citra, True Pushya).",
            "source_citation": "Positional Astronomy Centre, Kolkata / Swiss Ephemeris",
        },
        {
            "id": "kb.core.d1_vs_d9",
            "category": "divisional_chart",
            "sanskrit_name": "राशि-नवांश-भेदः",
            "transliteration": "Rāśi (D1) vs. Navāṃśa (D9)",
            "english_name": "Difference Between D1 (Rashi) and D9 (Navamsha)",
            "description": "D1 (Rashi) shows the primary sky map at birth (30° signs). D9 (Navamsha) divides each 30° sign into nine 3°20′ parts (1/9th), used to assess planetary strength, Dharma, and partnership.",
            "keywords": "d1 d9 navamsha navamsa rashi divisional chart difference varga",
            "source_reference_id": "src.bphs",
            "confidence_code": "TRADITIONAL-COMMON",
            "source_category": "primary_classical",
            "verification_status": "VERIFIED",
            "simple_explanation": "D1 is your main birth chart showing where planets sit in the 12 signs. D9 (Navamsha) zooms in 9x to show deeper planetary strength and relationship themes.",
            "technical_explanation": "Parāśari D9 starts from Aries (Fire signs), Capricorn (Earth), Libra (Air), and Cancer (Water). A planet in the same sign in D1 and D9 is Vargottama.",
            "source_citation": "Bṛhat Parāśara Horā Śāstra (Varga division principles)",
        },
        {
            "id": "kb.interp.saturn_7th_house",
            "category": "interpretation_principle",
            "sanskrit_name": "सप्तमभावस्थ-शनिः",
            "transliteration": "Saptama Bhāvastha Śani",
            "english_name": "Saturn (Shani) in the Seventh House (Saptama Bhava)",
            "description": "In traditional Horā, Saturn (Śani) in the 7th house (partnerships, marriage, contracts) is associated with seriousness, delayed or mature commitment, endurance, and responsibility in partnerships. Effects depend heavily on sign dignity, Lagna lordship, aspects, and D9.",
            "keywords": "saturn shani seventh 7th house bhava saptama marriage partnership সপ্তম ঘরে শনি सातवें भाव में शनि",
            "source_reference_id": "src.phaladeepika",
            "confidence_code": "TRADITIONAL-COMMON",
            "source_category": "primary_classical",
            "verification_status": "VERIFIED",
            "simple_explanation": "Saturn in the 7th house traditionally signifies a cautious, steady, and responsible approach to marriage and long-term partnerships, often favoring maturity and patience.",
            "technical_explanation": "Śani gains Digbala (directional strength) in the 7th house. Evaluation must weigh sign placement (e.g., Libra/Capricorn/Aquarius vs Aries), functional nature for the Lagna, Jupiter/Venus aspects, and Navāṃśa.",
            "source_citation": "Classical Horā texts (Phaladīpikā / Bṛhat Jātaka / BPHS general principles)",
        },
        {
            "id": "kb.core.ashtakoota_overview",
            "category": "matching",
            "sanskrit_name": "अष्टकूट-मिलनम्",
            "transliteration": "Aṣṭakūṭa Milan",
            "english_name": "Ashtakoota Compatibility Matching (36 Points)",
            "description": "North Indian traditional compatibility system evaluating 8 Kūṭas based on the Moon's Rāśi and Nakṣatra: Varṇa (1), Vaśya (2), Tārā (3), Yoni (4), Graha Maitrī (5), Gaṇa (6), Bhakūṭa (7), and Nāḍī (8).",
            "keywords": "ashtakoota matching compatibility guna milan 36 points varna vashya tara yoni gana bhakoot nadi",
            "source_reference_id": "src.muhurta_chintamani",
            "confidence_code": "TRADITIONAL-COMMON",
            "source_category": "primary_classical",
            "verification_status": "VERIFIED",
            "simple_explanation": "Ashtakoota compares two birth charts across 8 harmony factors totaling 36 points, using each person's Moon sign and birth star.",
            "technical_explanation": "18+ points is a common traditional threshold, alongside Nāḍī/Bhakūṭa exception rules and full-chart synthesis. Implemented in SuprAstro's Matching engine.",
            "source_citation": "Muhūrta Cintāmaṇi",
        },
        {
            "id": "kb.core.neechabhanga",
            "category": "yoga_reference",
            "sanskrit_name": "नीचभङ्ग-राजयोगः",
            "transliteration": "Nīcabhaṅga Rāja Yoga",
            "english_name": "Neechabhanga Raja Yoga (Cancellation of Debilitation)",
            "description": "A debilitated planet's weakness can be modified or cancelled when specific classical conditions hold, such as the dispositor or exaltation lord of that sign occupying a Kendra from Lagna or Moon.",
            "keywords": "neechabhanga debilitation cancellation raja yoga kendra dispositor",
            "source_reference_id": "src.phaladeepika",
            "confidence_code": "TRADITIONAL-COMMON",
            "source_category": "primary_classical",
            "verification_status": "VERIFIED",
            "simple_explanation": "Even if a planet is in a weak (debilitated) sign, other strong planetary placements in the chart can cancel that weakness and turn it into resilience.",
            "technical_explanation": "Conditions include: (1) debilitation sign lord in Kendra from Lagna/Moon, (2) exaltation lord of that sign in Kendra, or (3) mutual aspect/aspect by own sign lord.",
            "source_citation": "Phaladīpikā / Classical Horā Yoga traditions",
        },
        {
            "id": "kb.dasha.additional_systems",
            "category": "dasha",
            "sanskrit_name": "अष्टोत्तरी-कालचक्र-चरदशा",
            "transliteration": "Aṣṭottarī · Kālacakra · Cara Daśā",
            "english_name": "Ashtottari, Kalachakra, and Chara Dasha Systems (Reference)",
            "description": "Alongside Viṃśottarī (120 years) and Yoginī (36 years), Jyotiṣa documents Aṣṭottarī (108-year conditional Nakṣatra Daśā), Kālacakra (sensitive to Navāṃśa/Nakṣatra pāda), and Jaimini Cara Daśā (Rāśi-based).",
            "keywords": "ashtottari kalachakra chara dasha vimshottari yogini jaimini timing",
            "source_reference_id": "src.jaimini_sutras",
            "confidence_code": "SCHOOL-SPECIFIC",
            "source_category": "primary_classical",
            "verification_status": "REFERENCE-ONLY",
            "simple_explanation": "Beyond the standard 120-year Vimshottari timeline, astrologers also use specialized systems like Ashtottari (108 years) and Jaimini Chara Dasha.",
            "technical_explanation": "SuprAstro currently implements Viṃśottarī and Yoginī calculations; Aṣṭottarī, Kālacakra, and Cara Daśā are documented here as reference systems.",
            "source_citation": "Bṛhat Parāśara Horā Śāstra & Jaimini Upadeśa Sūtra",
        },
        # Bengal Jyotisha searchable entries in knowledge_entries (region_code="bengal")
        {
            "id": "kb.bengal.bangabda",
            "category": "bengal_jyotisha",
            "sanskrit_name": "बङ्गाब्दः",
            "transliteration": "Baṅgābda (Bengali San)",
            "english_name": "Bangabda and Bengali Solar Calendar",
            "description": "Bangabda (বঙ্গাব্দ) is the traditional solar era of Bengal with 12 solar months from Baiśākha (বৈশাখ) to Caitra (চৈত্র). Traditional West Bengal Panjikas determine month start by solar Saṅkrānti using the PAC sunrise/midnight rule, distinct from the revised fixed-length Bangladeshi civil calendar.",
            "keywords": "bangabda bengali calendar solar month sankranti poila boishakh বঙ্গাব্দ বাংলা পঞ্জিকা বৈশাখ সংক্রান্তি",
            "source_reference_id": "src.pac_bengal",
            "confidence_code": "HISTORICAL",
            "source_category": "government_reference",
            "verification_status": "VERIFIED",
            "region_code": "bengal",
            "language_code": "bn",
            "simple_explanation": "Bangabda is the traditional Bengali calendar year. Each Bengali month begins after the Sun enters a new zodiac sign (Saṅkrānti) based on sunrise and midnight.",
            "technical_explanation": "PAC Bengal Rule: Saṅkrānti between sunrise and midnight starts the month next civil day; after midnight starts the day after that. Gregorian year - 593 (on/after Poila Boishakh).",
            "source_citation": "Positional Astronomy Centre, Kolkata (Indian Calendar)",
        },
        {
            "id": "kb.bengal.panjika_differences",
            "category": "bengal_jyotisha",
            "sanskrit_name": "पञ्जिका-मतभेदः",
            "transliteration": "Sūrya Siddhānta vs. Viśuddha Siddhānta Pañjikā",
            "english_name": "Why Two Bengali Panjikas Differ (Surya Siddhanta vs. Visuddha Siddhanta / Drik)",
            "description": "Bengali households follow either Sūrya Siddhānta-based Panjikas (e.g., Gupta Press / Madan Gupta lineage) or Drik-based Viśuddha Siddhānta Panjikas (reformed in 1890). Because Sūrya Siddhānta uses classical mean/epicyclic equations while Drik uses modern observational ephemerides, Tithi ending times and festival dates can differ on boundary days.",
            "keywords": "bengali panjika difference surya siddhanta visuddha siddhanta drik gupta press বাংলা পঞ্জিকা সূর্যসিদ্ধান্ত বিশুদ্ধ সিদ্ধান্ত দৃক",
            "source_reference_id": "src.pac_bengal",
            "confidence_code": "SCHOOL-SPECIFIC",
            "source_category": "academic_secondary",
            "verification_status": "VERIFIED",
            "region_code": "bengal",
            "language_code": "bn",
            "simple_explanation": "Two Bengali Panjikas can show different festival dates because one uses ancient Sūrya Siddhānta equations while the other (Viśuddha Siddhānta) uses modern astronomical positions.",
            "technical_explanation": "Both systems are valid within their respective traditions; neither should be labelled 'wrong' simply for differing from the other. SuprAstro uses Drik (Swiss Ephemeris FLG_SWIEPH) for live calculations.",
            "source_citation": "PAC Kolkata & Viśuddha Siddhānta / Sūrya Siddhānta Panjika traditions",
        },
        {
            "id": "kb.bengal.durga_puja_observances",
            "category": "bengal_jyotisha",
            "sanskrit_name": "दुर्गापूजा-महाष्टमी-सन्धिपूजा",
            "transliteration": "Bengali Festivals & Vrata Conventions",
            "english_name": "Bengali Regional Observances (Durga Puja, Mahalaya, Kali Puja, Poila Boishakh)",
            "description": "Major Bengal observances include Poila Boishakh (1 Baiśākha), Mahalaya (Āśvina Kṛṣṇa Amāvāsyā), Durga Puja (Āśvina Śukla Ṣaṣṭhī–Daśamī), Kojagari Lakshmi Puja (Āśvina Pūrṇimā), Kali Puja (Kārtika Amāvāsyā), and Saraswati Puja (Māgha Śukla Pañcamī). Exact dates depend on sunrise/midnight/Sandhikṣaṇa Tithi rules.",
            "keywords": "durga puja mahalaya kali puja lakshmi puja saraswati puja poila boishakh দুর্গাপূজা মহালয়া কালীপূজা পহেলা বৈশাখ",
            "source_reference_id": "src.pac_bengal",
            "confidence_code": "TRADITIONAL-COMMON",
            "source_category": "traditional_practice",
            "verification_status": "RULE-DOCUMENTED",
            "region_code": "bengal",
            "language_code": "bn",
            "simple_explanation": "Bengali festivals follow lunar Tithis (for Durga Puja, Kali Puja, Saraswati Puja) or solar Sankranti (Poila Boishakh), so their Gregorian dates shift each year.",
            "technical_explanation": "Sandhi Puja spans the final 24 minutes of Mahāṣṭamī and first 24 minutes of Mahānavamī. Kali Puja and Kojagari Lakshmi Puja require Niśītha (midnight) Tithi prevalence.",
            "source_citation": "Regional Bengal Panjika Conventions & PAC Reference",
        },
    ]
    expanded_entries.extend(core_items)

    changed = 0
    for item in expanded_entries:
        if _upsert_knowledge_entry(session, item):
            changed += 1
    session.commit()
    return changed
