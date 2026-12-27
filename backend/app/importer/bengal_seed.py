"""Idempotent source-attributed seed data for Bengal Jyotisha (বাংলার জ্যোতিষ)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import (
    RegionalCalculationConfiguration,
    RegionalCalendarProfile,
    RegionalMuhurtaRule,
    RegionalObservance,
    RegionalPanjikaSystem,
    RegionalSource,
    RegionalTerminology,
    RegionalTradition,
)

BENGAL_MONTHS = [
    {"order": 1, "bengali": "বৈশাখ", "transliteration": "Baiśākha", "sanskrit": "Vaiśākha", "solar_rashi": "Meṣa (Aries)"},
    {"order": 2, "bengali": "জ্যৈষ্ঠ", "transliteration": "Jyaiṣṭha", "sanskrit": "Jyeṣṭha", "solar_rashi": "Vṛṣabha (Taurus)"},
    {"order": 3, "bengali": "আষাঢ়", "transliteration": "Āṣāṛha", "sanskrit": "Āṣāḍha", "solar_rashi": "Mithuna (Gemini)"},
    {"order": 4, "bengali": "শ্রাবণ", "transliteration": "Śrābaṇa", "sanskrit": "Śrāvaṇa", "solar_rashi": "Karka (Cancer)"},
    {"order": 5, "bengali": "ভাদ্র", "transliteration": "Bhādra", "sanskrit": "Bhādrapada", "solar_rashi": "Siṃha (Leo)"},
    {"order": 6, "bengali": "আশ্বিন", "transliteration": "Āśvina", "sanskrit": "Āśvina", "solar_rashi": "Kanyā (Virgo)"},
    {"order": 7, "bengali": "কার্তিক", "transliteration": "Kārtika", "sanskrit": "Kārttika", "solar_rashi": "Tulā (Libra)"},
    {"order": 8, "bengali": "অগ্রহায়ণ", "transliteration": "Agrahāyaṇa", "sanskrit": "Mārgaśīrṣa", "solar_rashi": "Vṛścika (Scorpio)"},
    {"order": 9, "bengali": "পৌষ", "transliteration": "Pauṣa", "sanskrit": "Pauṣa", "solar_rashi": "Dhanu (Sagittarius)"},
    {"order": 10, "bengali": "মাঘ", "transliteration": "Māgha", "sanskrit": "Māgha", "solar_rashi": "Makara (Capricorn)"},
    {"order": 11, "bengali": "ফাল্গুন", "transliteration": "Phālguna", "sanskrit": "Phālguna", "solar_rashi": "Kumbha (Aquarius)"},
    {"order": 12, "bengali": "চৈত্র", "transliteration": "Caitra", "sanskrit": "Caitra", "solar_rashi": "Mīna (Pisces)"},
]


def _upsert(session: Session, model_cls, row_id: str, **kwargs):
    obj = session.get(model_cls, row_id)
    if obj is None:
        obj = model_cls(id=row_id, **kwargs)
        session.add(obj)
    else:
        for k, v in kwargs.items():
            setattr(obj, k, v)
    return obj


def ensure_bengal_knowledge_seeded(session: Session) -> None:
    """Idempotently seed Bengal Jyotisha traditions, sources, Panjika systems, observances, and glossary."""
    _upsert(
        session,
        RegionalTradition,
        "region.bengal",
        parent_id=None,
        region_code="bengal",
        name_local="বাংলার জ্যোতিষ",
        name_english="Bengal Jyotisha",
        description="Regional astronomical, Panjika, solar-calendar (Bangabda), and cultural Jyotisha traditions of Bengal.",
        simple_explanation_local="বাংলার জ্যোতিষ বলতে বঙ্গাব্দ, বাংলার পঞ্জিকা, সংক্রান্তি-ভিত্তিক সৌর মাস এবং বাংলার নিজস্ব তিথি-পার্বণ ও মুহূর্ত প্রথাকে বোঝায়।",
        simple_explanation_en="Bengal Jyotisha encompasses Bangabda, Bengali Panjika almanac systems, Sankranti-based solar months, and Bengal's regional festival and Muhurta conventions.",
        is_active=True,
    )
    _upsert(
        session,
        RegionalTradition,
        "region.bengal.west_bengal",
        parent_id="region.bengal",
        region_code="bengal",
        name_local="পশ্চিমবঙ্গ পঞ্জিকা ঐতিহ্য",
        name_english="West Bengal Panjika Tradition",
        description="Traditional Surya Siddhanta and modern Drik/Visuddha Siddhanta Panjika traditions practiced in West Bengal.",
        simple_explanation_local="পশ্চিমবঙ্গে সূর্যসিদ্ধান্ত ও দৃক্‌-সিদ্ধান্ত (বিশুদ্ধ সিদ্ধান্ত) — এই দুই প্রধান ধারায় পঞ্জিকা গণনা প্রচলিত।",
        simple_explanation_en="West Bengal observes both traditional Surya Siddhanta almanacs and modern Drik-based (Visuddha Siddhanta) Panjika calculations.",
        is_active=True,
    )

    sources = [
        dict(
            id="src.bengal.pac_indian_calendar",
            tradition_id="region.bengal",
            priority_tier=1,
            title="Indian Calendar — Positional Astronomy Centre (India Meteorological Department)",
            author_or_publisher="Positional Astronomy Centre, Kolkata (Government of India)",
            edition="Official Reference Document",
            publication_date="Not specified",
            chapter_or_page="Bengal Solar Calendar Rules",
            url_or_citation="https://www.packolkata.gov.in/INDIAN_CALADAR_PAC.pdf",
            verification_status="VERIFIED-GOVT-SOURCE",
            notes="Documents the Bengal solar-month-start rule relative to sunrise, midnight, and Sankranti.",
        ),
        dict(
            id="src.bengal.rkmvu_panjika_reader",
            tradition_id="region.bengal",
            priority_tier=4,
            title="Panjika Reader — Astronomical & Traditional Almanac Notes",
            author_or_publisher="Ramakrishna Mission Vivekananda Educational and Research Institute (RKMVU)",
            edition="Academic Online Resource",
            publication_date="Not specified",
            chapter_or_page="Not specified",
            url_or_citation="https://cs.rkmvu.ac.in/~tamal/jyotisha/panjika/",
            verification_status="VERIFIED-ACADEMIC",
            notes="Explains Danda/Pala/Vipala sunrise-relative Panjika reading and Indian calendar conventions.",
        ),
        dict(
            id="src.bengal.amarpanjika_methodology",
            tradition_id="region.bengal",
            priority_tier=6,
            title="Bengali Panjika Methodology Reference",
            author_or_publisher="Amarpanjika",
            edition="Online Methodology Note",
            publication_date="Not specified",
            chapter_or_page="Not specified",
            url_or_citation="https://amarpanjika.com/en/methodology/",
            verification_status="DOCUMENTED-REGIONAL",
            notes="Summarizes Drik/Lahiri calculation parameters for Bengali Panjika outputs.",
        ),
        dict(
            id="src.bengal.asiatic_society_context",
            tradition_id="region.bengal",
            priority_tier=4,
            title="Historical & Cultural Scholarship on Bengal Almanac Traditions",
            author_or_publisher="The Asiatic Society, Kolkata",
            edition="Institutional Archive Context",
            publication_date="Not specified",
            chapter_or_page="Not specified",
            url_or_citation="https://www.asiaticsocietykolkata.org/",
            verification_status="ACADEMIC-CONTEXT",
            notes="Scholarly context for Bengali astronomical manuscripts and regional Panchanga history.",
        ),
        dict(
            id="src.bengal.visuddha_siddhanta_tradition",
            tradition_id="region.bengal.west_bengal",
            priority_tier=2,
            title="Viśuddha Siddhānta Pañjikā (Drik-Siddhānta Reform Tradition, est. 1890)",
            author_or_publisher="Madhab Chandra Chattopadhyay & successors",
            edition="Traditional Drik Reform Lineage",
            publication_date="1890 onwards",
            chapter_or_page="Not specified",
            url_or_citation="Documented Bengali Drik-ganita Panjika tradition",
            verification_status="DOCUMENTED-TRADITION",
            notes="Uses modern observational/Drik planetary longitudes with Chitrapaksha/Lahiri-aligned sidereal zodiac.",
        ),
        dict(
            id="src.bengal.surya_siddhanta_panjika",
            tradition_id="region.bengal.west_bengal",
            priority_tier=2,
            title="Sūrya Siddhānta-based Bengali Pañjikā Tradition (Gupta Press / Madan Gupta lineage)",
            author_or_publisher="Traditional Bengali Panjika Publishers",
            edition="Traditional Siddhanta Lineage",
            publication_date="19th century onwards",
            chapter_or_page="Not specified",
            url_or_citation="Documented traditional Surya Siddhanta Panjika convention",
            verification_status="DOCUMENTED-TRADITION",
            notes="Uses classical Surya Siddhanta mean/true equations rather than modern Drik ephemeris.",
        ),
    ]
    for s in sources:
        _upsert(session, RegionalSource, s.pop("id"), **s)

    _upsert(
        session,
        RegionalCalendarProfile,
        "region.bengal.calendar.traditional_pac",
        tradition_id="region.bengal",
        name_local="সনাতন বাংলা সৌর বর্ষপঞ্জি (বঙ্গাব্দ)",
        name_english="Traditional Bengali Solar Calendar (Bangabda)",
        era_name="Bangabda (বঙ্গাব্দ)",
        sankranti_rule=(
            "Government of India PAC Bengal rule: If Sankranti (solar ingress into a Rashi) occurs between sunrise "
            "and midnight, the new Bengali solar month begins on the following civil day; if Sankranti occurs after "
            "midnight (before next sunrise), the new month begins on the next following day (with documented special cases)."
        ),
        months_json=BENGAL_MONTHS,
        special_cases_note="Distinct from the revised Bangladeshi civil Bangla calendar; special edge cases near midnight/sunrise require explicit rule verification.",
        is_implemented=True,
        source_id="src.bengal.pac_indian_calendar",
        confidence_code="HISTORICAL",
    )
    _upsert(
        session,
        RegionalCalendarProfile,
        "region.bengal.calendar.bangladesh_civil",
        tradition_id="region.bengal",
        name_local="বাংলাদেশ সংশোধিত বাংলা পঞ্জিকা (রেফারেন্স)",
        name_english="Revised Bangladeshi Civil Bangla Calendar (Reference Profile)",
        era_name="Bangabda (Civil Revised)",
        sankranti_rule="Fixed month-length civil reform (31 days for Baishakh–Ashwin/Bhadra, 30 days later, Falgun 29/30).",
        months_json=BENGAL_MONTHS,
        special_cases_note="Kept strictly separate from the astronomical Sankranti-based traditional Bengali calendar. Not used for traditional West Bengal Panjika calculations.",
        is_implemented=False,
        source_id="src.bengal.pac_indian_calendar",
        confidence_code="MODERN-ADAPTATION",
    )

    _upsert(
        session,
        RegionalPanjikaSystem,
        "panjika.bengal.drik_visuddha",
        tradition_id="region.bengal.west_bengal",
        system_name="Viśuddha Siddhānta / Drik-Gaṇita Bengali Pañjikā",
        original_terminology="বিশুদ্ধ সিদ্ধান্ত / দৃক্‌-সিদ্ধান্ত পঞ্জিকা",
        calculation_model="drik_swieph",
        ayanamsa="Lahiri / Chitrapaksha (24° at J2000 reference)",
        reference_meridian="Kolkata (88.3639° E, 22.5726° N) / Local IST",
        sunrise_convention="Apparent/center-disc local sunrise (Swiss Ephemeris)",
        tithi_method="True sidereal Moon–Sun elongation (12° per Tithi) using Drik longitudes",
        nakshatra_method="True sidereal Moon longitude (13°20′ per Nakshatra)",
        solar_month_convention="Bengal PAC Sankranti sunrise/midnight rule with Drik solar ingress",
        regional_applicability="Widely used across Bengal and Government of India Positional Astronomy Centre calendars.",
        simple_explanation_local="আধুনিক জ্যোতির্বিজ্ঞানের (দৃক্‌-সিদ্ধান্ত) সাহায্যে সূর্য, চাঁদ ও গ্রহের প্রকৃত অবস্থান ধরে এই পঞ্জিকা তৈরি হয়।",
        traditional_method_local="১৮৯০ সালে মাধবচন্দ্র চট্টোপাধ্যায় প্রমুখের হাত ধরে বাংলায় বিশুদ্ধ সিদ্ধান্ত পঞ্জিকার প্রচলন হয়। এতে গ্রহণ, সূর্যোদয় ও তিথির প্রকৃত জ্যোতির্বৈজ্ঞানিক সময় মেলে।",
        calculation_details_local="Swiss Ephemeris FLG_SWIEPH + Lahiri Ayanamsa + Kolkata (22.5726° N, 88.3639° E) বা ব্যবহারকারীর নির্বাচিত স্থানের সূর্যোদয়।",
        source_id="src.bengal.visuddha_siddhanta_tradition",
        confidence_code="SCHOOL-SPECIFIC",
    )
    _upsert(
        session,
        RegionalPanjikaSystem,
        "panjika.bengal.surya_siddhanta",
        tradition_id="region.bengal.west_bengal",
        system_name="Sūrya Siddhānta Bengali Pañjikā Tradition",
        original_terminology="সূর্যসিদ্ধান্ত মতের পঞ্জিকা (গুপ্তপ্রেস / মদন গুপ্ত ধারা)",
        calculation_model="surya_siddhanta_reference",
        ayanamsa="Surya Siddhanta traditional ayanamsa (non-Drik)",
        reference_meridian="Traditional Ujjain / Kolkata Panjika tables",
        sunrise_convention="Traditional Siddhantic sunrise definition",
        tithi_method="Classical Surya Siddhanta mean/true epicyclic equations (can differ from Drik by minutes to hours)",
        nakshatra_method="Classical Surya Siddhanta lunar longitude",
        solar_month_convention="Surya Siddhanta Sankranti with Bengal sunrise/midnight rule",
        regional_applicability="Followed by many traditional Bengali households for ritual & festival dates; differs from Drik Panjikas on boundary days.",
        simple_explanation_local="প্রাচীন সূর্যসিদ্ধান্ত গ্রন্থের গাণিতিক নিয়ম অনুসারে তৈরি ঐতিহ্যবাহী বাংলা পঞ্জিকা। বহু পরিবারে পূজা-পার্বণে এই মত মানা হয়।",
        traditional_method_local="সূর্যসিদ্ধান্ত মতে গ্রহের গতি ও তিথির সমাপ্তিকাল আধুনিক দৃক্‌-সিদ্ধান্ত থেকে কিছুটা আলাদা হতে পারে। তাই একই উৎসবের তারিখ দুই পঞ্জিকায় ভিন্ন হতে দেখা যায়।",
        calculation_details_local="বর্তমানে SuprAstro-তে এই ধারার পদ্ধতিগত বিবরণ সংরক্ষিত আছে; স্বয়ংক্রিয় সূর্যসিদ্ধান্ত ইঞ্জিন পৃথকভাবে চিহ্নিত ও দৃক্‌-সিদ্ধান্তের সাথে মিশ্রিত নয়।",
        source_id="src.bengal.surya_siddhanta_panjika",
        confidence_code="SCHOOL-SPECIFIC",
    )

    observances = [
        ("obs.bengal.poila_boishakh", "Poila Boishakh (Bengali New Year)", "পহেলা বৈশাখ (নববর্ষ)", "First day of Baiśākha (Bangabda new year).", "বাংলার নববর্ষ ও বৈশাখ মাসের প্রথম দিন।", "Not specified (Solar)", "Solar", "Bengal", "Begins on 1 Baiśākha following Meṣa Saṅkrānti under the Bengal sunrise/midnight rule.", "rule_documented"),
        ("obs.bengal.mahalaya", "Mahalaya", "মহালয়া", "Amavasya of Ashvina Pitru Paksha, heralding Devi Paksha.", "আশ্বিন কৃষ্ণ অমাবস্যা, দেবীপক্ষের সূচনা।", "Āśvina Kṛṣṇa Amāvāsyā", "Lunisolar", "Bengal", "Observed on Amavasya preceding Śukla Pratipadā of Devi Paksha.", "rule_documented"),
        ("obs.bengal.durga_puja", "Durga Puja (Mahasaptami–Vijayadashami)", "দুর্গাপূজা", "Autumnal Sharadiya Durga Puja in Ashvina Shukla Paksha.", "আশ্বিন শুক্লপক্ষে শারদীয়া দুর্গোৎসব।", "Āśvina Śukla Ṣaṣṭhī–Daśamī", "Lunisolar", "Bengal", "Tithi-at-sunrise / Aparahna/Sandhikshan rules differ between Surya Siddhanta and Drik Panjikas.", "rule_documented"),
        ("obs.bengal.lakshmi_puja", "Kojagari Lakshmi Puja", "কোজাগরী লক্ষ্মীপূজা", "Full-moon night worship of Goddess Lakshmi after Vijayadashami.", "আশ্বিন শুক্ল পূর্ণিমায় নিশীথ কালে কোজাগরী লক্ষ্মীপূজা।", "Āśvina Śukla Pūrṇimā", "Lunisolar", "Bengal", "Observed on Ashvina Purnima covering midnight/Nishitha.", "rule_documented"),
        ("obs.bengal.kali_puja", "Kali Puja (Dipannita Amavasya)", "কালীপূজা (দীপান্বিতা)", "Midnight worship of Goddess Kali on Kartika Amavasya.", "কার্তিক অমাবস্যার নিশীথে শ্যামাপূজা ও দীপাবলি।", "Kārtika Amāvāsyā", "Lunisolar", "Bengal", "Observed on Amavasya prevailing at Nishitha (midnight).", "rule_documented"),
        ("obs.bengal.saraswati_puja", "Saraswati Puja (Vasant Panchami)", "সরস্বতী পূজা (শ্রীপঞ্চমী)", "Magha Shukla Panchami worship of Goddess Saraswati.", "মাঘ শুক্ল পঞ্চমীতে বাগ্‌দেবীর আরাধনা।", "Māgha Śukla Pañcamī", "Lunisolar", "Bengal", "Observed when Panchami covers Purvahna (morning).", "rule_documented"),
        ("obs.bengal.dol_jatra", "Dol Jatra", "দোলযাত্রা", "Phalguna Purnima festival of colors in Bengal.", "ফাল্গুনী পূর্ণিমায় দোল উৎসব।", "Phālguna Pūrṇimā", "Lunisolar", "Bengal", "Observed on Phalguna Purnima.", "rule_documented"),
        ("obs.bengal.rath_yatra", "Rath Yatra", "রথযাত্রা", "Ashadha Shukla Dwitiya chariot festival.", "আষাঢ় শুক্ল দ্বিতীয়া তিথিতে রথযাত্রা।", "Āṣāḍha Śukla Dvitīyā", "Lunisolar", "Bengal & Eastern India", "Observed on Ashadha Shukla Dwitiya.", "rule_documented"),
        ("obs.bengal.jamai_shashthi", "Jamai Shashthi", "জামাই ষষ্ঠী", "Jyaishtha Shukla Shashthi family observance in Bengal.", "জ্যৈষ্ঠ শুক্ল ষষ্ঠীতে বাংলার পারিবারিক উৎসব।", "Jyaiṣṭha Śukla Ṣaṣṭhī", "Lunisolar", "Bengal", "Observed on Jyaishtha Shukla Shashthi.", "rule_documented"),
        ("obs.bengal.bhai_phonta", "Bhai Phonta", "ভাইফোঁটা", "Kartika Shukla Dwitiya observance celebrating sibling bond.", "কার্তিক শুক্ল দ্বিতীয়ায় ভ্রাতৃদ্বিতীয়া।", "Kārtika Śukla Dvitīyā", "Lunisolar", "Bengal", "Observed on Kartika Shukla Dwitiya.", "rule_documented"),
        ("obs.bengal.ekadashi", "Ekadashi Vrata", "একাদশী ব্রত", "Eleventh lunar day fasting observance in Shukla and Krishna Paksha.", "শুক্ল ও কৃষ্ণ পক্ষের একাদশী তিথিতে উপবাস ব্রত।", "Ekādaśī (11th Tithi)", "Lunisolar", "Pan-Indian / Bengal", "Smarta and Vaishnava/Gaudiya Ekadashi rules differ on Arunodaya Dashami Viddha.", "rule_documented"),
        ("obs.bengal.purnima", "Purnima", "পূর্ণিমা", "Full Moon lunar day (15th Shukla Tithi).", "শুক্ল পক্ষের পঞ্চদশ তিথি (পূর্ণ চন্দ্র)।", "Pūrṇimā (15th Tithi)", "Lunisolar", "Universal", "Ends at 180° Moon–Sun elongation.", "rule_documented"),
        ("obs.bengal.amavasya", "Amavasya", "অমাবস্যা", "New Moon lunar day (30th Krishna Tithi).", "কৃষ্ণ পক্ষের শেষ তিথি (অমাবস্যা)।", "Amāvāsyā (30th Tithi)", "Lunisolar", "Universal", "Ends at 0°/360° Moon–Sun conjunction.", "rule_documented"),
    ]
    for oid, en, bn, desc_en, desc_bn, tithi, conv, reg, rule, status in observances:
        _upsert(
            session,
            RegionalObservance,
            oid,
            tradition_id="region.bengal",
            name_english=en,
            name_local=bn,
            description_en=desc_en,
            description_local=desc_bn,
            relevant_tithi=tithi,
            calendar_convention=conv,
            regional_applicability=reg,
            observance_rule=rule,
            calculation_status=status,
            source_id="src.bengal.pac_indian_calendar",
            confidence_code="TRADITIONAL-COMMON",
        )

    muhurtas = [
        ("muhurta.bengal.bibaha", "Bibaha (Marriage)", "বিবাহ", "Considers auspicious solar months (excluding Chaitra, Bhadra, Ashvina, Pausha in many Bengal traditions), shuddha Lagna, Tara/Chandra shuddhi, and Ashtakoota/Gana-Nadi matching.", "বাংলা মতে সাধারণত চৈত্র, ভাদ্র, আশ্বিন ও পৌষ মাস বর্জন করে বৈশাখ, জ্যৈষ্ঠ, আষাঢ়, শ্রাবণ, কার্তিক, অগ্রহায়ণ, মাঘ ও ফাল্গুন মাসে শুদ্ধ লগ্ন ও নক্ষত্রে বিবাহ নির্ধারিত হয়।", "reference_only", "Full printed Panjika auspicious-date tables depend on family Panjika lineage (Surya Siddhanta vs Visuddha Siddhanta)."),
        ("muhurta.bengal.annaprashan", "Annaprashan (First Rice Ceremony)", "অন্নপ্রাশন", "Traditionally performed in even months (6th or 8th) for boys and odd months (5th or 7th) for girls on auspicious Vara, Tithi, and Nakshatra.", "পুত্র সন্তানের ৬ষ্ঠ বা ৮ম মাসে এবং কন্যা সন্তানের ৫ম বা ৭ম মাসে শুভ বার, তিথি ও নক্ষত্রে অন্নপ্রাশন প্রশস্ত।", "reference_only", "Requires family Panjika school selection."),
        ("muhurta.bengal.namkaran", "Namkaran (Naming Ceremony)", "নামকরণ", "Traditionally performed after birth impurity period (Asaucha) on auspicious Nakshatra and weekday.", "অশৌচান্তে শুভ নক্ষত্র, তিথি ও বারে শিশুর নামকরণ সংস্কার।", "reference_only", "Requires family Panjika school selection."),
        ("muhurta.bengal.griha_pravesh", "Griha Pravesh (Housewarming)", "গৃহপ্রবেশ", "Considers Vastu/solar position (Uttarayan preferred), Sthira Lagna, and auspicious Tithi/Nakshatra.", "উত্তরায়ণ, স্থির লগ্ন ও শুভ তিথি-নক্ষত্র বিচার করে গৃহপ্রবেশ নির্ধারণ করা হয়।", "reference_only", "Requires family Panjika school selection."),
        ("muhurta.bengal.upanayan", "Upanayan (Sacred Thread Ceremony)", "উপনয়ন", "Traditionally observed during Uttarayana (Magha–Ashadha) on auspicious Shukla Paksha Tithi and Guru-bala.", "উত্তরায়ণে শুক্লপক্ষে গুরু-বল ও শুভ তিথি-নক্ষত্রে উপনয়ন সংস্কার।", "reference_only", "Requires family Panjika school selection."),
    ]
    for mid, en, bn, crit_en, crit_bn, status, reason in muhurtas:
        _upsert(
            session,
            RegionalMuhurtaRule,
            mid,
            tradition_id="region.bengal.west_bengal",
            ceremony_name_en=en,
            ceremony_name_local=bn,
            traditional_criteria_en=crit_en,
            traditional_criteria_local=crit_bn,
            calculation_status=status,
            unavailable_reason=reason,
            source_id="src.bengal.visuddha_siddhanta_tradition",
            confidence_code="SCHOOL-SPECIFIC",
        )

    glossary = [
        ("term.bengal.rashi", "রাশি", "राशि", "Rāśi", "আকাশের ১২টি সমান ভাগের একটি ভাগ বা রাশিচক্রের ঘর।", "Zodiac sign (30° division of the sidereal ecliptic).", "12 Rashis from Meṣa to Mīna, each spanning 30°.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.janmarashi", "জন্মরাশি", "जन्मराशि", "Janmarāśi", "জন্মের সময় চাঁদ যে রাশিতে অবস্থান করছিল।", "Natal Moon sign.", "Determines Moon-sign transit (Gochara) and Ashtakoota matching.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.nakshatra", "নক্ষত্র", "नक्षत्र", "Nakṣatra", "আকাশের ২৭টি তারামণ্ডল বা চন্দ্রের পথের ২৭টি ভাগ।", "Lunar mansion (13°20′ division).", "27 equal divisions of the 360° sidereal ecliptic.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.janmanakshatra", "জন্মনক্ষত্র", "जन्मनक्षत्र", "Janmanakṣatra", "জন্মের সময় চাঁদ যে নক্ষত্রে অবস্থান করছিল।", "Birth star (natal Moon's Nakshatra).", "Sets the starting Vimshottari Dasha lord and balance.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.lagna", "লগ্ন", "लग्न", "Lagna", "জন্মের সময় পূর্ব দিগন্তে যে রাশি উদিত হচ্ছিল।", "Ascendant / Rising sign.", "Defines the 1st Bhava (house) in a horoscope.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.graha", "গ্রহ", "ग्रह", "Graha", "জ্যোতিষে ব্যবহৃত সূর্য, চন্দ্র, পাঁচটি গ্রহ এবং রাহু-কেতু।", "Nine classical celestial influencers (Navagraha).", "Includes Sun, Moon, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.bhava", "ভাব", "भाव", "Bhāva", "কুণ্ডলীর ১২টি ঘর, যা জীবনের বিভিন্ন ক্ষেত্র বোঝায়।", "Astrological house (1–12).", "Evaluated via Whole Sign or Sripati house systems.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.tithi", "তিথি", "तिथि", "Tithi", "সূর্য ও চাঁদের কৌণিক দূরত্ব অনুযায়ী চান্দ্র দিন।", "Lunar day (12° Moon–Sun elongation).", "30 Tithis per lunar month (15 Shukla, 15 Krishna).", "src.bengal.pac_indian_calendar"),
        ("term.bengal.vara", "বার", "वार", "Vāra", "সপ্তাহের সাত দিন (রবি থেকে শনি), সূর্যোদয় থেকে গণনা।", "Weekday (sunrise to sunrise in traditional Panjika).", "Attributed to the 7 visible Grahas.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.yoga", "যোগ", "योग", "Yoga", "সূর্য ও চাঁদের দ্রাঘিমাংশের যোগফল থেকে প্রাপ্ত ২৭টি যোগ।", "Lunisolar Yoga (13°20′ of Sun + Moon).", "One of the five Panchanga limbs.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.karana", "করণ", "करण", "Karaṇa", "তিথির অর্ধেক ভাগ (৬° চন্দ্র-সূর্য ব্যবধান)।", "Half of a Tithi (6° elongation).", "60 Karanas per lunar month across 11 Karana names.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.panjika", "পঞ্জিকা", "पञ्जिका", "Pañjikā", "দৈনিক তিথি, নক্ষত্র, সূর্যোদয়, উৎসব ও শুভ সময়ের বাংলা বর্ষপঞ্জি।", "Traditional Bengali almanac / ephemeris.", "Combines astronomical timings with regional ritual conventions.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.sankranti", "সংক্রান্তি", "संक्रान्ति", "Saṅkrānti", "সূর্যের এক রাশি থেকে পরবর্তী রাশিতে প্রবেশের মুহূর্ত।", "Solar ingress into the next Rashi.", "Determines the start of each Bengali solar month.", "src.bengal.pac_indian_calendar"),
        ("term.bengal.dasha", "দশা", "दशा", "Daśā", "গ্রহের প্রভাবকাল বা জীবনের বিভিন্ন পর্যায়ের সময়-গণনা।", "Planetary period system.", "Vimshottari (120-year cycle) is the primary standard.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.mahadasha", "মহাদশা", "महादशा", "Mahādaśā", "প্রধান দীর্ঘমেয়াদী গ্রহের দশা।", "Major planetary period.", "First-level period in Vimshottari Dasha.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.antardasha", "অন্তর্দশা", "अन्तर्दशा", "Antardaśā", "মহাদশার ভেতরের উপ-দশা।", "Sub-period inside a Mahadasha.", "Second-level timing division.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.shubha_lagna", "শুভ লগ্ন", "शुभ लग्न", "Śubha Lagna", "বিবাহ বা শুভ কাজের জন্য নির্ধারিত অনুকূল সময় ও লগ্ন।", "Auspicious rising sign window for ceremonies.", "Selected according to regional Muhurta rules.", "src.bengal.visuddha_siddhanta_tradition"),
        ("term.bengal.danda", "দণ্ড", "दण्ड", "Daṇḍa", "প্রাচীন পঞ্জিকার সময় একক; ১ দণ্ড = ২৪ মিনিট (দিনে ৬০ দণ্ড)।", "Traditional Panjika time unit (24 minutes; 60 Dandas = 1 day).", "Measured from local sunrise in printed Bengali Panjikas.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.pala", "পল", "पल", "Pala", "১ দণ্ডের ৬০ ভাগের ১ ভাগ; ১ পল = ২৪ সেকেন্ড।", "1/60th of a Danda (24 seconds).", "Used for fine Tithi/Nakshatra ending times in printed Panjikas.", "src.bengal.rkmvu_panjika_reader"),
        ("term.bengal.vipala", "বিপল", "विपल", "Vipala", "১ পলের ৬০ ভাগের ১ ভাগ; ১ বিপল = ০.৪ সেকেন্ড।", "1/60th of a Pala (0.4 seconds).", "Finest classical subdivision in Panjika tables.", "src.bengal.rkmvu_panjika_reader"),
    ]
    for tid, bn, skt, tr, sim_bn, en, tech, src in glossary:
        _upsert(
            session,
            RegionalTerminology,
            tid,
            tradition_id="region.bengal",
            term_local=bn,
            sanskrit_original=skt,
            transliteration=tr,
            simple_meaning_local=sim_bn,
            english_meaning=en,
            technical_explanation=tech,
            source_id=src,
        )

    _upsert(
        session,
        RegionalCalculationConfiguration,
        "region.bengal.config.drik_kolkata",
        tradition_id="region.bengal",
        name="Bengal Drik / Viśuddha Siddhānta (Kolkata, Lahiri)",
        panjika_system_id="panjika.bengal.drik_visuddha",
        calendar_profile_id="region.bengal.calendar.traditional_pac",
        ayanamsa_id="lahiri",
        reference_latitude=22.5726,
        reference_longitude=88.3639,
        timezone_id="Asia/Kolkata",
        is_default=True,
    )
    session.commit()
