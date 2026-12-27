"""Idempotent knowledge-base importer with validation and audit logging."""
from __future__ import annotations

from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from app.config import KNOWLEDGE_TXT_PATH
from app.db.models import (
    AstrologySchool,
    AstronomicalRule,
    Bhava,
    ConfidenceClassification,
    DashaSystem,
    DivisionalChart,
    Graha,
    HistoricalText,
    InterpretationRule,
    JyotishaDomain,
    KnowledgeDocument,
    KnowledgeEntry,
    KnowledgeImportHistory,
    KnowledgeRelationship,
    KnowledgeSection,
    Nakshatra,
    PanchangaElement,
    PlanetaryAspect,
    PlanetaryDignity,
    PlanetaryRelationship,
    Rashi,
    RemedialTradition,
    SourceReference,
    YogaDefinition,
)
from app.importer.parser import ParsedKnowledgeDocument, parse_knowledge_txt


def _upsert_entry(
    session: Session,
    *,
    entry_id: str,
    entity_table: str,
    category: str,
    sanskrit_name: str,
    transliteration: str,
    english_name: str,
    description: str,
    keywords: str,
    school_id: str | None,
    source_reference_id: str | None,
    confidence_code: str,
    section_id: str | None,
    version: str,
    raw_content: str,
    extra_json: dict[str, Any] | None = None,
    allow_overwrite_protected: bool = False,
) -> None:
    existing = session.get(KnowledgeEntry, entry_id)
    if existing and not existing.is_protected_original and not allow_overwrite_protected:
        # Protect admin-modified/verified rules from silent overwrite
        return

    is_disputed = "DISPUTED" in (confidence_code or "")
    if existing:
        existing.entity_table = entity_table
        existing.category = category
        existing.sanskrit_name = sanskrit_name
        existing.transliteration = transliteration
        existing.english_name = english_name
        existing.description = description
        existing.keywords = keywords
        existing.school_id = school_id
        existing.source_reference_id = source_reference_id
        existing.confidence_code = confidence_code
        existing.section_id = section_id
        existing.version = version
        existing.raw_content = raw_content
        existing.extra_json = extra_json or {}
        existing.is_disputed = is_disputed
    else:
        session.add(
            KnowledgeEntry(
                id=entry_id,
                entity_table=entity_table,
                category=category,
                sanskrit_name=sanskrit_name,
                transliteration=transliteration,
                english_name=english_name,
                description=description,
                keywords=keywords,
                school_id=school_id,
                source_reference_id=source_reference_id,
                confidence_code=confidence_code,
                section_id=section_id,
                version=version,
                raw_content=raw_content,
                extra_json=extra_json or {},
                is_protected_original=True,
                is_disputed=is_disputed,
            )
        )


def _add_relationship(
    session: Session,
    source_id: str,
    source_type: str,
    target_id: str,
    target_type: str,
    relation_type: str,
    notes: str = "",
) -> None:
    exists = (
        session.query(KnowledgeRelationship)
        .filter_by(source_id=source_id, target_id=target_id, relation_type=relation_type)
        .first()
    )
    if not exists:
        session.add(
            KnowledgeRelationship(
                source_id=source_id,
                source_type=source_type,
                target_id=target_id,
                target_type=target_type,
                relation_type=relation_type,
                notes=notes,
            )
        )


def _parse_deg(val: str) -> float:
    import re
    m = re.search(r"(-?\d+(?:\.\d+)?)", val or "")
    return float(m.group(1)) if m else 0.0


def _ensure_confidence(session: Session, code: str) -> None:
    primary = code.split(";")[0].strip()
    if primary and not session.get(ConfidenceClassification, primary):
        session.add(
            ConfidenceClassification(
                code=primary,
                label=primary.replace("-", " ").title(),
                description=f"Imported confidence label: {primary}",
                is_verified_default="DISPUTED" not in primary,
            )
        )


def import_knowledge_text(
    session: Session,
    raw_text: str,
    filename: str = "Indian_Jyotisha_Knowledge_Base_v1.txt",
    force: bool = False,
) -> dict[str, Any]:
    """Parse and idempotently import a UTF-8 knowledge TXT into the database."""
    parsed: ParsedKnowledgeDocument = parse_knowledge_txt(raw_text)
    doc_id = f"doc.jyotisha_kb_v{parsed.version}"

    existing_doc = session.query(KnowledgeDocument).filter_by(sha256=parsed.sha256).first()
    if existing_doc and not force:
        counts = {
            "sections": session.query(KnowledgeSection).count(),
            "explicit_records": len(parsed.records),
            "rashis": session.query(Rashi).count(),
            "nakshatras_standard": session.query(Nakshatra).filter_by(is_optional_28th=False).count(),
            "nakshatras_total": session.query(Nakshatra).count(),
            "grahas": session.query(Graha).count(),
            "bhavas": session.query(Bhava).count(),
            "divisional_charts": session.query(DivisionalChart).count(),
            "yogas": session.query(YogaDefinition).count(),
            "dasha_systems": session.query(DashaSystem).count(),
            "panchanga_elements": session.query(PanchangaElement).count(),
            "total_entries": session.query(KnowledgeEntry).count(),
        }
        session.add(
            KnowledgeImportHistory(
                document_id=existing_doc.id,
                filename=filename,
                version=parsed.version,
                sha256=parsed.sha256,
                status="skipped_duplicate",
                counts_json=counts,
                validation_errors_json=[],
            )
        )
        session.commit()
        return {"status": "skipped_duplicate", "document_id": existing_doc.id, "counts": counts, "validation_errors": []}

    if not existing_doc:
        doc = session.get(KnowledgeDocument, doc_id)
        if doc:
            doc.raw_text = parsed.raw_text
            doc.sha256 = parsed.sha256
            doc.version = parsed.version
            doc.filename = filename
        else:
            session.add(
                KnowledgeDocument(
                    id=doc_id,
                    title=parsed.title,
                    filename=filename,
                    version=parsed.version,
                    encoding=parsed.encoding,
                    sha256=parsed.sha256,
                    raw_text=parsed.raw_text,
                    metadata_json={"created": parsed.created},
                )
            )

    # 1. Sections
    for sec in parsed.sections:
        sec_id = f"section.{sec.section_number:02d}"
        existing_sec = session.get(KnowledgeSection, sec_id)
        if existing_sec:
            existing_sec.raw_content = sec.raw_content
            existing_sec.unparsed_content = sec.unparsed_content
            existing_sec.title = sec.title
        else:
            session.add(
                KnowledgeSection(
                    id=sec_id,
                    document_id=doc_id,
                    section_number=sec.section_number,
                    title=sec.title,
                    raw_content=sec.raw_content,
                    unparsed_content=sec.unparsed_content,
                    parsed_summary_json={"record_count": len(sec.records)},
                    version=parsed.version,
                )
            )

    # 2. References first (so other records can point to them if needed)
    for ref in parsed.references:
        if not session.get(SourceReference, ref["id"]):
            session.add(
                SourceReference(
                    id=ref["id"],
                    english_name=ref["english_name"],
                    description=ref["description"],
                    url=ref["url"],
                    confidence_code=ref["confidence_code"],
                    section_id=ref["section_id"],
                    version=parsed.version,
                    raw_content=ref["raw_content"],
                )
            )
        _upsert_entry(
            session,
            entry_id=ref["id"],
            entity_table="source_references",
            category="reference",
            sanskrit_name="",
            transliteration=ref["english_name"],
            english_name=ref["english_name"],
            description=ref["description"],
            keywords=f"reference bibliography {ref['url']}",
            school_id=None,
            source_reference_id=ref["id"],
            confidence_code=ref["confidence_code"],
            section_id=ref["section_id"],
            version=parsed.version,
            raw_content=ref["raw_content"],
            extra_json={"url": ref["url"]},
        )

    # 3. [RECORD] blocks: domains, schools, historical_texts, rashis, grahas
    for rec in parsed.records:
        rid = rec["id"]
        rtype = rec.get("type", "")
        conf = rec.get("confidence", "TRADITIONAL-COMMON")
        _ensure_confidence(session, conf)
        sec_id = rec["_section_id"]
        raw = rec["_raw_content"]
        extra = rec.get("_extra", {})

        if rtype == "domain":
            obj = session.get(JyotishaDomain, rid) or JyotishaDomain(id=rid)
            obj.transliteration = rec.get("name", "")
            obj.english_name = rec.get("name_en", rec.get("name", ""))
            obj.description = rec.get("summary", "")
            obj.confidence_code = conf
            obj.section_id = sec_id
            obj.version = parsed.version
            obj.raw_content = raw
            obj.extra_json = extra
            session.merge(obj)
            _upsert_entry(
                session, entry_id=rid, entity_table="jyotisha_domains", category="domain",
                sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
                description=obj.description, keywords=f"domain {obj.transliteration} {obj.english_name}",
                school_id=None, source_reference_id=None, confidence_code=conf, section_id=sec_id,
                version=parsed.version, raw_content=raw, extra_json=extra,
            )

        elif rtype == "school":
            obj = session.get(AstrologySchool, rid) or AstrologySchool(id=rid)
            obj.transliteration = rec.get("name", "")
            obj.english_name = rec.get("name", "")
            obj.description = rec.get("summary", "")
            obj.confidence_code = conf
            obj.section_id = sec_id
            obj.version = parsed.version
            obj.raw_content = raw
            obj.extra_json = extra
            if rid == "school.jaimini":
                obj.default_dasha = "chara"
            session.merge(obj)
            _upsert_entry(
                session, entry_id=rid, entity_table="astrology_schools", category="school",
                sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
                description=obj.description, keywords=f"school tradition {obj.transliteration}",
                school_id=rid, source_reference_id=None, confidence_code=conf, section_id=sec_id,
                version=parsed.version, raw_content=raw, extra_json=extra,
            )

        elif rtype == "historical_text":
            obj = session.get(HistoricalText, rid) or HistoricalText(id=rid)
            obj.transliteration = rec.get("name", "")
            obj.english_name = rec.get("name", "")
            obj.author = rec.get("author", rec.get("attribution", "Not specified"))
            obj.period = rec.get("period", "Not specified")
            obj.scope = rec.get("scope", "")
            obj.notes = rec.get("notes", "")
            obj.description = f"{obj.scope} {obj.notes}".strip()
            obj.confidence_code = conf
            obj.section_id = sec_id
            obj.version = parsed.version
            obj.raw_content = raw
            obj.extra_json = extra
            session.merge(obj)
            _upsert_entry(
                session, entry_id=rid, entity_table="historical_texts", category="historical_text",
                sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
                description=obj.description, keywords=f"text {obj.author} {obj.period} {obj.transliteration}",
                school_id=None, source_reference_id=None, confidence_code=conf, section_id=sec_id,
                version=parsed.version, raw_content=raw, extra_json={"author": obj.author, "period": obj.period, **extra},
            )

        elif rtype == "rashi":
            obj = session.get(Rashi, rid) or Rashi(id=rid)
            obj.order = int(rec.get("order", 0))
            obj.sanskrit_name = rec.get("sanskrit", "")
            obj.transliteration = rec.get("transliteration", "")
            obj.english_name = rec.get("english", "")
            obj.start_longitude = _parse_deg(rec.get("start_longitude", "0"))
            obj.end_longitude = _parse_deg(rec.get("end_longitude", "30"))
            obj.modality = rec.get("modality", "")
            obj.element = rec.get("element", "")
            obj.ruler = rec.get("ruler", "")
            obj.keywords = rec.get("traditional_keywords", "")
            obj.description = f"{obj.english_name} ({obj.transliteration}) — Element: {obj.element}, Modality: {obj.modality}, Ruler: {obj.ruler}. Keywords: {obj.keywords}"
            obj.confidence_code = conf
            obj.section_id = sec_id
            obj.version = parsed.version
            obj.raw_content = raw
            obj.extra_json = extra
            session.merge(obj)
            _upsert_entry(
                session, entry_id=rid, entity_table="rashis", category="rashi",
                sanskrit_name=obj.sanskrit_name, transliteration=obj.transliteration, english_name=obj.english_name,
                description=obj.description, keywords=f"rashi sign {obj.element} {obj.modality} {obj.ruler} {obj.keywords}",
                school_id="school.parashari", source_reference_id=None, confidence_code=conf, section_id=sec_id,
                version=parsed.version, raw_content=raw, extra_json={"order": obj.order, "start": obj.start_longitude, "end": obj.end_longitude, **extra},
            )

        elif rtype == "graha":
            graha_order_map = {
                "graha.surya": 1, "graha.chandra": 2, "graha.mangala": 3,
                "graha.budha": 4, "graha.guru": 5, "graha.shukra": 6,
                "graha.shani": 7, "graha.rahu": 8, "graha.ketu": 9,
            }
            own_raw = rec.get("own_signs", rec.get("own_sign", ""))
            own_list = [s.strip() for s in own_raw.split(";") if s.strip()] if own_raw else []
            obj = session.get(Graha, rid) or Graha(id=rid)
            obj.order = graha_order_map.get(rid, 99)
            obj.sanskrit_name = rec.get("sanskrit", "")
            obj.transliteration = rec.get("name", "")
            obj.english_name = rec.get("english", "")
            obj.astronomical_class = rec.get("class", "")
            obj.weekday = rec.get("weekday", "")
            obj.natural_status = rec.get("natural_status", "")
            obj.description = rec.get("traditional_signification", "")
            obj.own_signs_json = own_list
            obj.exaltation = rec.get("exaltation", "")
            obj.debilitation = rec.get("debilitation", "")
            obj.is_disputed_node = rid in {"graha.rahu", "graha.ketu"}
            obj.confidence_code = conf
            obj.section_id = sec_id
            obj.version = parsed.version
            obj.raw_content = raw
            obj.extra_json = extra
            session.merge(obj)
            _upsert_entry(
                session, entry_id=rid, entity_table="grahas", category="navagraha",
                sanskrit_name=obj.sanskrit_name, transliteration=obj.transliteration, english_name=obj.english_name,
                description=obj.description, keywords=f"graha planet {obj.astronomical_class} {obj.weekday} {obj.natural_status}",
                school_id="school.parashari" if not obj.is_disputed_node else None,
                source_reference_id=None, confidence_code=conf, section_id=sec_id,
                version=parsed.version, raw_content=raw, extra_json={"own_signs": own_list, "exaltation": obj.exaltation, "debilitation": obj.debilitation, **extra},
            )

    # 4. Nakshatras
    for nak in parsed.nakshatras:
        obj = session.get(Nakshatra, nak["id"]) or Nakshatra(id=nak["id"])
        obj.order = nak["order"]
        obj.transliteration = nak["transliteration"]
        obj.english_name = nak["english_name"]
        obj.deity = nak["deity"]
        obj.vimshottari_lord = nak["vimshottari_lord"]
        obj.symbol = nak["symbol"]
        obj.start_longitude = nak["start_longitude"]
        obj.end_longitude = nak["end_longitude"]
        obj.pada_count = nak["pada_count"]
        obj.is_optional_28th = nak["is_optional_28th"]
        obj.description = nak.get("description", f"Deity: {nak['deity']}. Vimshottari Lord: {nak['vimshottari_lord']}. Symbol: {nak['symbol']}.")
        obj.confidence_code = nak["confidence_code"]
        obj.section_id = nak["section_id"]
        obj.version = parsed.version
        obj.raw_content = nak["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=nak["id"], entity_table="nakshatras", category="nakshatra",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"nakshatra {obj.deity} {obj.vimshottari_lord} {obj.symbol}",
            school_id="school.parashari", source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
            extra_json={"order": obj.order, "lord": obj.vimshottari_lord, "optional_28th": obj.is_optional_28th},
        )

    # 5. Bhavas
    for bh in parsed.bhavas:
        obj = session.get(Bhava, bh["id"]) or Bhava(id=bh["id"])
        obj.number = bh["number"]
        obj.transliteration = bh["transliteration"]
        obj.english_name = bh["english_name"]
        obj.description = bh["description"]
        obj.significations_json = bh["significations"]
        obj.house_groups_json = bh["house_groups"]
        obj.confidence_code = bh["confidence_code"]
        obj.section_id = bh["section_id"]
        obj.version = parsed.version
        obj.raw_content = bh["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=bh["id"], entity_table="bhavas", category="bhava",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"bhava house {obj.number} {' '.join(obj.house_groups_json)}",
            school_id="school.parashari", source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
            extra_json={"number": obj.number, "groups": obj.house_groups_json},
        )

    # 6. Divisional Charts (Shodashavarga)
    for vc in parsed.divisional_charts:
        obj = session.get(DivisionalChart, vc["id"]) or DivisionalChart(id=vc["id"])
        obj.code = vc["code"]
        obj.division_factor = vc["division_factor"]
        obj.transliteration = vc["transliteration"]
        obj.english_name = vc["english_name"]
        obj.description = vc["description"]
        obj.reference_available = True
        obj.confidence_code = vc["confidence_code"]
        obj.section_id = vc["section_id"]
        obj.version = parsed.version
        obj.raw_content = vc["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=vc["id"], entity_table="divisional_charts", category="divisional_chart",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"varga divisional {obj.code} {obj.transliteration}",
            school_id="school.parashari", source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
            extra_json={"code": obj.code, "factor": obj.division_factor},
        )

    # 7. Aspects
    for asp in parsed.aspects:
        obj = session.get(PlanetaryAspect, asp["id"]) or PlanetaryAspect(id=asp["id"])
        obj.transliteration = asp["transliteration"]
        obj.english_name = asp["english_name"]
        obj.description = asp["description"]
        obj.aspect_type = asp["aspect_type"]
        obj.rules_json = asp["rules_json"]
        obj.school_id = asp.get("school_id")
        obj.confidence_code = asp["confidence_code"]
        obj.section_id = asp["section_id"]
        obj.version = parsed.version
        obj.raw_content = asp["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=asp["id"], entity_table="planetary_aspects", category="planetary_relationship",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"drishti aspect {obj.aspect_type}",
            school_id=obj.school_id, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 8. Dignities
    for dig in parsed.dignities:
        obj = session.get(PlanetaryDignity, dig["id"]) or PlanetaryDignity(id=dig["id"])
        obj.transliteration = dig["transliteration"]
        obj.english_name = dig["english_name"]
        obj.description = dig["description"]
        obj.dignity_type = dig["dignity_type"]
        obj.confidence_code = dig["confidence_code"]
        obj.section_id = dig["section_id"]
        obj.version = parsed.version
        obj.raw_content = dig["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=dig["id"], entity_table="planetary_dignities", category="planetary_dignity",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"dignity strength {obj.transliteration}",
            school_id="school.parashari", source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 9. Yogas
    for yg in parsed.yogas:
        obj = session.get(YogaDefinition, yg["id"]) or YogaDefinition(id=yg["id"])
        obj.transliteration = yg["transliteration"]
        obj.english_name = yg["english_name"]
        obj.description = yg["description"]
        obj.formation_requirements = yg["description"]
        obj.school_id = "school.parashari"
        obj.confidence_code = yg["confidence_code"]
        obj.section_id = yg["section_id"]
        obj.version = parsed.version
        obj.raw_content = yg["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=yg["id"], entity_table="yoga_definitions", category="yoga",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"yoga combination {obj.transliteration}",
            school_id="school.parashari", source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 10. Dasha Systems
    for ds in parsed.dasha_systems:
        obj = session.get(DashaSystem, ds["id"]) or DashaSystem(id=ds["id"])
        obj.transliteration = ds["transliteration"]
        obj.english_name = ds["english_name"]
        obj.description = ds["description"]
        obj.cycle_years = ds["cycle_years"]
        obj.sequence_json = ds["sequence_json"]
        obj.algorithm_status = ds["algorithm_status"]
        obj.school_id = ds.get("school_id")
        obj.confidence_code = ds["confidence_code"]
        obj.section_id = ds["section_id"]
        obj.version = parsed.version
        obj.raw_content = ds["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=ds["id"], entity_table="dasha_systems", category="dasha",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"dasha timing {obj.transliteration}",
            school_id=obj.school_id, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 11. Panchanga Elements
    for pe in parsed.panchanga_elements:
        obj = session.get(PanchangaElement, pe["id"]) or PanchangaElement(id=pe["id"])
        obj.element_type = pe["element_type"]
        obj.transliteration = pe["transliteration"]
        obj.english_name = pe["english_name"]
        obj.description = pe["description"]
        obj.formula = pe["formula"]
        obj.confidence_code = pe["confidence_code"]
        obj.section_id = pe["section_id"]
        obj.version = parsed.version
        obj.raw_content = pe["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=pe["id"], entity_table="panchanga_elements", category="panchanga",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"panchanga {obj.element_type} {obj.formula}",
            school_id=None, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 12. Astronomical Rules
    for ar in parsed.astronomical_rules:
        obj = session.get(AstronomicalRule, ar["id"]) or AstronomicalRule(id=ar["id"])
        obj.transliteration = ar["transliteration"]
        obj.english_name = ar["english_name"]
        obj.description = ar["description"]
        obj.formula = ar["formula"]
        obj.confidence_code = ar["confidence_code"]
        obj.section_id = ar["section_id"]
        obj.version = parsed.version
        obj.raw_content = ar["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=ar["id"], entity_table="astronomical_rules", category="astronomical_rule",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"astronomy calculation {obj.english_name}",
            school_id=None, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 13. Module Rules (Muhurta, Prashna, Varshaphala, Gochara, Naming)
    for mr in parsed.module_rules:
        obj = session.get(InterpretationRule, mr["id"]) or InterpretationRule(id=mr["id"])
        obj.domain = mr["domain"]
        obj.category = mr["domain"]
        obj.transliteration = mr["transliteration"]
        obj.english_name = mr["english_name"]
        obj.description = mr["description"]
        obj.confidence_code = mr["confidence_code"]
        obj.section_id = mr["section_id"]
        obj.version = parsed.version
        obj.raw_content = mr["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=mr["id"], entity_table="interpretation_rules", category=mr["domain"],
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"{mr['domain']} {obj.english_name}",
            school_id=None, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 14. Remedial Traditions
    for rem in parsed.remedies:
        obj = session.get(RemedialTradition, rem["id"]) or RemedialTradition(id=rem["id"])
        obj.transliteration = rem["transliteration"]
        obj.english_name = rem["english_name"]
        obj.description = rem["description"]
        obj.ethical_disclaimer = rem["ethical_disclaimer"]
        obj.confidence_code = rem["confidence_code"]
        obj.section_id = rem["section_id"]
        obj.version = parsed.version
        obj.raw_content = rem["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=rem["id"], entity_table="remedial_traditions", category="remedial_tradition",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords="remedy gemstone mantra ethical",
            school_id=None, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 15. Glossary
    for gl in parsed.glossary:
        obj = session.get(InterpretationRule, gl["id"]) or InterpretationRule(id=gl["id"])
        obj.category = "glossary"
        obj.domain = "glossary"
        obj.transliteration = gl["transliteration"]
        obj.english_name = gl["english_name"]
        obj.description = gl["description"]
        obj.confidence_code = gl["confidence_code"]
        obj.section_id = gl["section_id"]
        obj.version = parsed.version
        obj.raw_content = gl["raw_content"]
        session.merge(obj)
        _upsert_entry(
            session, entry_id=gl["id"], entity_table="interpretation_rules", category="glossary",
            sanskrit_name="", transliteration=obj.transliteration, english_name=obj.english_name,
            description=obj.description, keywords=f"glossary {obj.transliteration}",
            school_id=None, source_reference_id=None, confidence_code=obj.confidence_code,
            section_id=obj.section_id, version=parsed.version, raw_content=obj.raw_content,
        )

    # 16. Link Rashi -> Ruler Graha relationships
    ruler_map = {
        "Mars": "graha.mangala", "Venus": "graha.shukra", "Mercury": "graha.budha",
        "Moon": "graha.chandra", "Sun": "graha.surya", "Jupiter": "graha.guru",
        "Saturn": "graha.shani",
    }
    session.flush()
    for rashi in session.query(Rashi).all():
        for eng, gid in ruler_map.items():
            if eng in rashi.ruler:
                rashi.ruler_graha_id = gid
                _add_relationship(session, rashi.id, "rashi", gid, "graha", "ruled_by", f"{rashi.english_name} is ruled by {eng}")
                break

    # 17. Validate baseline counts
    counts = {
        "sections": session.query(KnowledgeSection).count(),
        "explicit_records": len(parsed.records),
        "rashis": session.query(Rashi).count(),
        "nakshatras_standard": session.query(Nakshatra).filter_by(is_optional_28th=False).count(),
        "nakshatras_total": session.query(Nakshatra).count(),
        "grahas": session.query(Graha).count(),
        "bhavas": session.query(Bhava).count(),
        "divisional_charts": session.query(DivisionalChart).count(),
        "yogas": session.query(YogaDefinition).count(),
        "dasha_systems": session.query(DashaSystem).count(),
        "panchanga_elements": session.query(PanchangaElement).count(),
        "total_entries": session.query(KnowledgeEntry).count(),
    }

    expected = {
        "explicit_records": 45,
        "rashis": 12,
        "nakshatras_standard": 27,
        "grahas": 9,
        "bhavas": 12,
        "sections": 21,
    }
    validation_errors: list[str] = []
    for k, exp in expected.items():
        if counts.get(k) != exp:
            validation_errors.append(f"Expected {k}={exp}, got {counts.get(k)}")

    session.add(
        KnowledgeImportHistory(
            document_id=doc_id,
            filename=filename,
            version=parsed.version,
            sha256=parsed.sha256,
            status="success" if not validation_errors else "validation_warning",
            counts_json=counts,
            validation_errors_json=validation_errors,
        )
    )
    session.commit()
    return {
        "status": "success" if not validation_errors else "validation_warning",
        "document_id": doc_id,
        "counts": counts,
        "validation_errors": validation_errors,
    }


def ensure_baseline_imported(session: Session, txt_path: Path = KNOWLEDGE_TXT_PATH) -> dict[str, Any] | None:
    """Import the foundational TXT file if no knowledge document has been imported yet."""
    if session.query(KnowledgeDocument).count() > 0:
        return None
    if not txt_path.exists():
        return {"status": "missing_file", "path": str(txt_path)}
    raw_text = txt_path.read_text(encoding="utf-8")
    return import_knowledge_text(session, raw_text, filename=txt_path.name)
