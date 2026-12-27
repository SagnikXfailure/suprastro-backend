"""Multi-format parser for Indian_Jyotisha_Knowledge_Base_v1.txt."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedSection:
    section_number: int
    title: str
    raw_content: str
    unparsed_content: str = ""
    records: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ParsedKnowledgeDocument:
    title: str
    version: str
    encoding: str
    created: str
    sha256: str
    raw_text: str
    sections: list[ParsedSection]
    records: list[dict[str, Any]]
    nakshatras: list[dict[str, Any]]
    bhavas: list[dict[str, Any]]
    divisional_charts: list[dict[str, Any]]
    aspects: list[dict[str, Any]]
    dignities: list[dict[str, Any]]
    yogas: list[dict[str, Any]]
    dasha_systems: list[dict[str, Any]]
    panchanga_elements: list[dict[str, Any]]
    astronomical_rules: list[dict[str, Any]]
    module_rules: list[dict[str, Any]]
    remedies: list[dict[str, Any]]
    glossary: list[dict[str, Any]]
    references: list[dict[str, Any]]


def _slug(text: str) -> str:
    s = text.lower()
    replacements = {
        "ā": "a", "ī": "i", "ū": "u", "ṛ": "r", "ṝ": "r", "ṅ": "n", "ñ": "n",
        "ṭ": "t", "ḍ": "d", "ṇ": "n", "ś": "s", "ṣ": "s", "ṃ": "m", "ḥ": "h",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s


def _parse_degree(val: str) -> float:
    m = re.search(r"(-?\d+(?:\.\d+)?)", val)
    return float(m.group(1)) if m else 0.0


def _parse_record_blocks(text: str, section_id: str) -> tuple[list[dict[str, Any]], str]:
    records: list[dict[str, Any]] = []
    pattern = re.compile(r"\[RECORD\]\r?\n(.*?)\r?\n\[/RECORD\]", re.DOTALL)
    for match in pattern.finditer(text):
        block = match.group(1)
        rec: dict[str, Any] = {
            "_section_id": section_id,
            "_raw_content": match.group(0),
            "_extra": {},
        }
        known_keys = {
            "id", "type", "order", "name", "name_en", "sanskrit", "transliteration",
            "english", "summary", "confidence", "attribution", "author", "period",
            "scope", "notes", "start_longitude", "end_longitude", "modality",
            "element", "ruler", "traditional_keywords", "class", "weekday",
            "natural_status", "traditional_signification", "own_sign", "own_signs",
            "exaltation", "debilitation",
        }
        for line in block.splitlines():
            stripped = line.strip()
            if not stripped or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            value = value.strip()
            if key in known_keys:
                rec[key] = value
            else:
                rec["_extra"][key] = value
        records.append(rec)
    remaining = pattern.sub("", text).strip()
    return records, remaining


def _parse_nakshatras(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    span = 360.0 / 27.0
    row_re = re.compile(r"^(\d{2})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*$", re.M)
    for m in row_re.finditer(section_text):
        order = int(m.group(1))
        name = m.group(2).strip()
        deity = m.group(3).strip()
        lord = m.group(4).strip()
        symbol = m.group(5).strip()
        items.append({
            "id": f"nakshatra.{_slug(name)}",
            "order": order,
            "transliteration": name,
            "english_name": name,
            "deity": deity,
            "vimshottari_lord": lord,
            "symbol": symbol,
            "start_longitude": round((order - 1) * span, 6),
            "end_longitude": round(order * span, 6),
            "pada_count": 4,
            "is_optional_28th": False,
            "section_id": section_id,
            "confidence_code": "TRADITIONAL-COMMON",
            "raw_content": m.group(0),
        })
    # Optional 28th Nakshatra: Abhijit
    abh_re = re.search(r"OPTIONAL 28TH NAKṢATRA\r?\n(Abhijit:.+)", section_text)
    if abh_re:
        items.append({
            "id": "nakshatra.abhijit",
            "order": 28,
            "transliteration": "Abhijit",
            "english_name": "Abhijit (Optional 28th)",
            "deity": "Not specified",
            "vimshottari_lord": "Not specified",
            "symbol": "Not specified",
            "start_longitude": None,
            "end_longitude": None,
            "pada_count": 4,
            "is_optional_28th": True,
            "description": abh_re.group(1).strip(),
            "section_id": section_id,
            "confidence_code": "SCHOOL-SPECIFIC",
            "raw_content": abh_re.group(0),
        })
    return items


def _parse_bhavas(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    kendras = {1, 4, 7, 10}
    trikonas = {1, 5, 9}
    upachayas = {3, 6, 10, 11}
    dusthanas = {6, 8, 12}
    marakas = {2, 7}

    row_re = re.compile(r"^(\d{2})\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*$", re.M)
    for m in row_re.finditer(section_text):
        num = int(m.group(1))
        name = m.group(2).strip()
        topics_raw = m.group(3).strip().rstrip(".")
        topics = [t.strip() for t in topics_raw.split(";") if t.strip()]
        groups = []
        if num in kendras:
            groups.append("kendra")
        if num in trikonas:
            groups.append("trikona")
        if num in upachayas:
            groups.append("upachaya")
        if num in dusthanas:
            groups.append("dusthana")
        if num in marakas:
            groups.append("maraka")

        items.append({
            "id": f"bhava.{num:02d}",
            "number": num,
            "transliteration": name,
            "english_name": f"House {num} ({name})",
            "description": m.group(3).strip(),
            "significations": topics,
            "house_groups": groups,
            "section_id": section_id,
            "confidence_code": "TRADITIONAL-COMMON",
            "raw_content": m.group(0),
        })
    return items


def _parse_divisional_charts(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    row_re = re.compile(r"^\d+\.\s+(D(\d+))\s+(.+?)\s*$", re.M)
    for m in row_re.finditer(section_text):
        code = m.group(1).strip()
        factor = int(m.group(2))
        name = m.group(3).strip()
        items.append({
            "id": f"varga.{code.lower()}",
            "code": code,
            "division_factor": factor,
            "transliteration": name,
            "english_name": f"{code} — {name}",
            "description": f"Shodashavarga division {code} ({name}).",
            "section_id": section_id,
            "confidence_code": "TRADITIONAL-COMMON",
            "raw_content": m.group(0),
        })
    return items


def _parse_aspects(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    parashari = re.search(r"COMMON PARĀŚARĪ GRAHA ASPECT RULE\r?\n(.*?)\r?\n\r?\nJAIMINI", section_text, re.S)
    if parashari:
        items.append({
            "id": "aspect.parashari_graha_drishti",
            "transliteration": "Parāśarī Graha Dṛṣṭi",
            "english_name": "Parashari Planetary Aspects",
            "description": parashari.group(1).strip(),
            "aspect_type": "graha_drishti",
            "school_id": "school.parashari",
            "rules_json": {
                "default_houses": [7],
                "special": {"graha.mangala": [4, 8], "graha.guru": [5, 9], "graha.shani": [3, 10]},
                "nodes": "configurable",
            },
            "section_id": section_id,
            "confidence_code": "TRADITIONAL-COMMON",
            "raw_content": parashari.group(0),
        })
    jaimini = re.search(r"JAIMINI RĀŚI DṚṢṬI \(COMMON SUMMARY\)\r?\n(.*)", section_text, re.S)
    if jaimini:
        items.append({
            "id": "aspect.jaimini_rashi_drishti",
            "transliteration": "Jaimini Rāśi Dṛṣṭi",
            "english_name": "Jaimini Sign Aspects",
            "description": jaimini.group(1).strip(),
            "aspect_type": "rashi_drishti",
            "school_id": "school.jaimini",
            "rules_json": {
                "movable_aspects": "fixed_except_adjacent",
                "fixed_aspects": "movable_except_adjacent",
                "dual_aspects": "other_dual",
            },
            "section_id": section_id,
            "confidence_code": "SCHOOL-SPECIFIC",
            "raw_content": jaimini.group(0),
        })
    return items


def _parse_dignities(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    bullet_re = re.compile(r"^- ([^:]+):\s*(.+)$", re.M)
    for m in bullet_re.finditer(section_text):
        term = m.group(1).strip()
        desc = m.group(2).strip()
        if any(k in term.lower() for k in ["natural nature", "functional nature", "planet may", "do not label"]):
            continue
        items.append({
            "id": f"dignity.{_slug(term)}",
            "transliteration": term,
            "english_name": term,
            "description": desc,
            "dignity_type": _slug(term),
            "section_id": section_id,
            "confidence_code": "TRADITIONAL-COMMON",
            "raw_content": m.group(0),
        })
    for block_title, did in [("SHADBALA", "dignity.shadbala"), ("AṢṬAKAVARGA", "dignity.ashtakavarga")]:
        m = re.search(rf"{block_title}\r?\n(.*?)(?:\r?\n\r?\n|$)", section_text, re.S)
        if m:
            items.append({
                "id": did,
                "transliteration": block_title.title(),
                "english_name": block_title.title(),
                "description": m.group(1).strip(),
                "dignity_type": _slug(block_title),
                "section_id": section_id,
                "confidence_code": "TRADITIONAL-COMMON",
                "raw_content": m.group(0),
            })
    return items


def _parse_yogas(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    bullet_re = re.compile(r"^- ([^:]+):\s*(.+)$", re.M)
    for m in bullet_re.finditer(section_text):
        name = m.group(1).strip()
        desc = m.group(2).strip()
        items.append({
            "id": f"yoga.{_slug(name)}",
            "transliteration": name,
            "english_name": name,
            "description": desc,
            "section_id": section_id,
            "confidence_code": "TRADITIONAL-COMMON" if "Doṣa" not in name else "SCHOOL-SPECIFIC",
            "raw_content": m.group(0),
        })
    return items


def _parse_dashas(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    vim_seq = [
        {"lord": "Ketu", "years": 7},
        {"lord": "Venus", "years": 20},
        {"lord": "Sun", "years": 6},
        {"lord": "Moon", "years": 10},
        {"lord": "Mars", "years": 7},
        {"lord": "Rahu", "years": 18},
        {"lord": "Jupiter", "years": 16},
        {"lord": "Saturn", "years": 19},
        {"lord": "Mercury", "years": 17},
    ]
    vim_m = re.search(r"VIMŚOTTARĪ DAŚĀ.*?(?=OTHER DAŚĀ FAMILIES)", section_text, re.S)
    items.append({
        "id": "dasha.vimshottari",
        "transliteration": "Viṃśottarī Daśā",
        "english_name": "Vimshottari Dasha (120-Year Cycle)",
        "description": vim_m.group(0).strip() if vim_m else "120-year nakshatra-based dasha system.",
        "cycle_years": 120.0,
        "sequence_json": vim_seq,
        "algorithm_status": "verified_implemented",
        "school_id": "school.parashari",
        "section_id": section_id,
        "confidence_code": "TRADITIONAL-COMMON",
        "raw_content": vim_m.group(0).strip() if vim_m else "",
    })
    other_m = re.search(r"OTHER DAŚĀ FAMILIES.*?\r?\n(.*?)\r?\n\r?\n", section_text, re.S)
    if other_m:
        for line in other_m.group(1).splitlines():
            line = line.strip()
            if not line.startswith("- "):
                continue
            name = line[2:].strip()
            items.append({
                "id": f"dasha.{_slug(name)}",
                "transliteration": name,
                "english_name": name,
                "description": f"{name} — separately versioned dasha system.",
                "cycle_years": None,
                "sequence_json": [],
                "algorithm_status": "reference_only",
                "school_id": "school.jaimini" if "Chara" in name or "Nārāyaṇa" in name else None,
                "section_id": section_id,
                "confidence_code": "SCHOOL-SPECIFIC",
                "raw_content": line,
            })
    return items


def _parse_panchanga(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    block_re = re.compile(r"^(\d)\.\s+([^\r\n]+)\r?\n(.*?)(?=\r?\n\r?\n(?:\d\.|REGIONAL)|$)", re.M | re.S)
    for m in block_re.finditer(section_text):
        title = m.group(2).strip()
        body = m.group(3).strip()
        formula_m = re.search(r"Formula:\s*(.+)", body)
        items.append({
            "id": f"panchanga.{_slug(title.split('(')[0])}",
            "element_type": _slug(title.split("(")[0]),
            "transliteration": title,
            "english_name": title,
            "description": body,
            "formula": formula_m.group(1).strip() if formula_m else "",
            "section_id": section_id,
            "confidence_code": "COMPUTATIONAL",
            "raw_content": m.group(0),
        })
    return items


def _parse_astronomical_rules(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    sub_re = re.compile(r"^([A-ZĀĪŪṚṢŚṆṬḌṂḤ0-9 /]+)\r?\n(.*?)(?=\r?\n\r?\n[A-ZĀĪŪṚṢŚṆṬḌṂḤ]|$)", re.M | re.S)
    for m in sub_re.finditer(section_text):
        title = m.group(1).strip()
        body = m.group(2).strip()
        items.append({
            "id": f"astro_rule.{_slug(title)}",
            "transliteration": title.title(),
            "english_name": title.title(),
            "description": body,
            "formula": body if "=" in body else "",
            "section_id": section_id,
            "confidence_code": "COMPUTATIONAL",
            "raw_content": m.group(0),
        })
    return items


def _parse_module_rules(section_text: str, section_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rules: list[dict[str, Any]] = []
    remedies: list[dict[str, Any]] = []
    sub_re = re.compile(r"^([A-ZĀĪŪṚṢŚṆṬḌṂḤ /]+MODULE)\r?\n(.*?)(?=\r?\n\r?\n[A-ZĀĪŪṚṢŚṆṬḌṂḤ]|$)", re.M | re.S)
    for m in sub_re.finditer(section_text):
        title = m.group(1).strip()
        body = m.group(2).strip()
        if "REMEDY" in title:
            remedies.append({
                "id": f"remedy.{_slug(title)}",
                "transliteration": title.title(),
                "english_name": title.title(),
                "description": body,
                "ethical_disclaimer": "Traditional cultural/religious practice; never guarantees outcomes or replaces medical/legal/financial advice.",
                "section_id": section_id,
                "confidence_code": "SCHOOL-SPECIFIC",
                "raw_content": m.group(0),
            })
        else:
            domain = "muhurta" if "MUHŪRTA" in title else ("prashna" if "PRAŚNA" in title else "jataka")
            rules.append({
                "id": f"module.{_slug(title)}",
                "domain": domain,
                "transliteration": title.title(),
                "english_name": title.title(),
                "description": body,
                "section_id": section_id,
                "confidence_code": "TRADITIONAL-COMMON",
                "raw_content": m.group(0),
            })
    return rules, remedies


def _parse_glossary(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for line in section_text.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        term, definition = line.split(":", 1)
        term = term.strip()
        definition = definition.strip()
        items.append({
            "id": f"glossary.{_slug(term)}",
            "transliteration": term,
            "english_name": term,
            "description": definition,
            "section_id": section_id,
            "confidence_code": "HISTORICAL",
            "raw_content": line,
        })
    return items


def _parse_references(section_text: str, section_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    ref_re = re.compile(r"^(\d+)\.\s+(.+?)\r?\n\s*(https?://\S+)", re.M)
    for m in ref_re.finditer(section_text):
        num = int(m.group(1))
        desc = m.group(2).strip()
        url = m.group(3).strip()
        items.append({
            "id": f"ref.{num:02d}",
            "english_name": desc[:140],
            "description": desc,
            "url": url,
            "section_id": section_id,
            "confidence_code": "HISTORICAL",
            "raw_content": m.group(0),
        })
    return items


def parse_knowledge_txt(raw_text: str) -> ParsedKnowledgeDocument:
    """Parse the full UTF-8 knowledge base TXT into structured sections and entities."""
    sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    version_m = re.search(r"^Version:\s*(.+)$", raw_text, re.M)
    created_m = re.search(r"^Created:\s*(.+)$", raw_text, re.M)
    version = version_m.group(1).strip() if version_m else "1.0"
    created = created_m.group(1).strip() if created_m else "Not specified"

    header_re = re.compile(r"^={10,}\r?\n(\d+)\.\s+(.+?)\r?\n={10,}\r?\n", re.M)
    matches = list(header_re.finditer(raw_text))

    sections: list[ParsedSection] = []
    all_records: list[dict[str, Any]] = []
    nakshatras: list[dict[str, Any]] = []
    bhavas: list[dict[str, Any]] = []
    divisional_charts: list[dict[str, Any]] = []
    aspects: list[dict[str, Any]] = []
    dignities: list[dict[str, Any]] = []
    yogas: list[dict[str, Any]] = []
    dasha_systems: list[dict[str, Any]] = []
    panchanga_elements: list[dict[str, Any]] = []
    astronomical_rules: list[dict[str, Any]] = []
    module_rules: list[dict[str, Any]] = []
    remedies: list[dict[str, Any]] = []
    glossary: list[dict[str, Any]] = []
    references: list[dict[str, Any]] = []

    for idx, m in enumerate(matches):
        sec_num = int(m.group(1))
        sec_title = m.group(2).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
        body = raw_text[start:end].strip()
        sec_id = f"section.{sec_num:02d}"

        recs, remaining = _parse_record_blocks(body, sec_id)
        all_records.extend(recs)

        if sec_num == 4:
            nakshatras = _parse_nakshatras(body, sec_id)
        elif sec_num == 6:
            bhavas = _parse_bhavas(body, sec_id)
        elif sec_num == 7:
            divisional_charts = _parse_divisional_charts(body, sec_id)
        elif sec_num == 8:
            aspects = _parse_aspects(body, sec_id)
        elif sec_num == 9:
            dignities = _parse_dignities(body, sec_id)
        elif sec_num == 10:
            yogas = _parse_yogas(body, sec_id)
        elif sec_num == 11:
            dasha_systems = _parse_dashas(body, sec_id)
        elif sec_num == 12:
            panchanga_elements = _parse_panchanga(body, sec_id)
        elif sec_num == 13:
            astronomical_rules = _parse_astronomical_rules(body, sec_id)
        elif sec_num == 14:
            module_rules, remedies = _parse_module_rules(body, sec_id)
        elif sec_num == 18:
            glossary = _parse_glossary(body, sec_id)
        elif sec_num == 19:
            references = _parse_references(body, sec_id)

        sections.append(
            ParsedSection(
                section_number=sec_num,
                title=sec_title,
                raw_content=body,
                unparsed_content=remaining,
                records=recs,
            )
        )

    return ParsedKnowledgeDocument(
        title="INDIAN JYOTISHA KNOWLEDGE BASE",
        version=version,
        encoding="utf-8",
        created=created,
        sha256=sha256,
        raw_text=raw_text,
        sections=sections,
        records=all_records,
        nakshatras=nakshatras,
        bhavas=bhavas,
        divisional_charts=divisional_charts,
        aspects=aspects,
        dignities=dignities,
        yogas=yogas,
        dasha_systems=dasha_systems,
        panchanga_elements=panchanga_elements,
        astronomical_rules=astronomical_rules,
        module_rules=module_rules,
        remedies=remedies,
        glossary=glossary,
        references=references,
    )
