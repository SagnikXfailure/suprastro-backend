"""Relational SQLite schema for Bharat Jyotisha (Knowledge Base + Horoscope Engine)."""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserAccount(Base):
    __tablename__ = "users"

    id = Column(String(128), primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    preferences_json = Column(JSON, default=dict, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    profiles = relationship("BirthProfile", back_populates="owner", cascade="all, delete-orphan")
    charts = relationship("SavedChart", back_populates="owner", cascade="all, delete-orphan")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String(128), primary_key=True)
    user_id = Column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SchemaMigration(Base):
    __tablename__ = "schema_migrations"

    version = Column(String(64), primary_key=True)
    description = Column(String(255), nullable=False)
    applied_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Layer A: Original Knowledge Documents & Sections
# ---------------------------------------------------------------------------


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id = Column(String(128), primary_key=True)
    title = Column(String(255), nullable=False)
    filename = Column(String(255), nullable=False)
    version = Column(String(64), nullable=False)
    encoding = Column(String(32), default="utf-8", nullable=False)
    sha256 = Column(String(64), nullable=False, unique=True)
    raw_text = Column(Text, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)
    imported_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    sections = relationship("KnowledgeSection", back_populates="document", cascade="all, delete-orphan")


class KnowledgeSection(Base):
    __tablename__ = "knowledge_sections"

    id = Column(String(128), primary_key=True)
    document_id = Column(String(128), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False)
    section_number = Column(Integer, nullable=False)
    title = Column(String(255), nullable=False)
    raw_content = Column(Text, nullable=False)
    unparsed_content = Column(Text, default="", nullable=False)
    parsed_summary_json = Column(JSON, default=dict, nullable=False)
    version = Column(String(64), default="1.0", nullable=False)

    document = relationship("KnowledgeDocument", back_populates="sections")


class KnowledgeImportHistory(Base):
    __tablename__ = "knowledge_import_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(String(128), ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True)
    filename = Column(String(255), nullable=False)
    version = Column(String(64), nullable=False)
    sha256 = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)  # success, skipped_duplicate, failed
    counts_json = Column(JSON, default=dict, nullable=False)
    validation_errors_json = Column(JSON, default=list, nullable=False)
    imported_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Reference Taxonomies: Confidence, Sources, Domains, Schools, Texts
# ---------------------------------------------------------------------------


class ConfidenceClassification(Base):
    __tablename__ = "confidence_classifications"

    code = Column(String(64), primary_key=True)
    label = Column(String(128), nullable=False)
    description = Column(Text, nullable=False)
    is_verified_default = Column(Boolean, default=True, nullable=False)
    version = Column(String(64), default="1.0", nullable=False)


class SourceReference(Base):
    __tablename__ = "source_references"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="reference", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), default="", nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    authors = Column(String(255), default="Not specified", nullable=False)
    publication = Column(String(255), default="Not specified", nullable=False)
    url = Column(String(512), default="", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), nullable=True)
    confidence_code = Column(String(64), default="HISTORICAL", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class JyotishaDomain(Base):
    __tablename__ = "jyotisha_domains"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="domain", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), default="", nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="HISTORICAL", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class AstrologySchool(Base):
    __tablename__ = "astrology_schools"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="school", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), default="", nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    default_ayanamsa = Column(String(64), default="lahiri", nullable=False)
    default_node_model = Column(String(32), default="true", nullable=False)
    default_house_system = Column(String(64), default="whole_sign", nullable=False)
    default_dasha = Column(String(64), default="vimshottari", nullable=False)
    school_id = Column(String(128), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class HistoricalText(Base):
    __tablename__ = "historical_texts"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="historical_text", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), default="", nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    author = Column(String(255), default="Not specified", nullable=False)
    period = Column(String(255), default="Not specified", nullable=False)
    scope = Column(Text, default="", nullable=False)
    notes = Column(Text, default="", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="HISTORICAL", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# Layer B: Structured Jyotisha Core Entities
# ---------------------------------------------------------------------------


class Rashi(Base):
    __tablename__ = "rashis"

    id = Column(String(128), primary_key=True)
    order = Column(Integer, nullable=False, unique=True)
    category = Column(String(64), default="rashi", nullable=False)
    sanskrit_name = Column(String(255), nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    start_longitude = Column(Float, nullable=False)
    end_longitude = Column(Float, nullable=False)
    element = Column(String(64), nullable=False)
    modality = Column(String(128), nullable=False)
    ruler = Column(String(128), nullable=False)
    ruler_graha_id = Column(String(128), nullable=True)
    keywords = Column(Text, default="", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class Nakshatra(Base):
    __tablename__ = "nakshatras"

    id = Column(String(128), primary_key=True)
    order = Column(Integer, nullable=False)
    category = Column(String(64), default="nakshatra", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    deity = Column(String(255), default="", nullable=False)
    vimshottari_lord = Column(String(128), default="", nullable=False)
    symbol = Column(String(255), default="", nullable=False)
    start_longitude = Column(Float, nullable=True)
    end_longitude = Column(Float, nullable=True)
    pada_count = Column(Integer, default=4, nullable=False)
    is_optional_28th = Column(Boolean, default=False, nullable=False)
    gana = Column(String(64), default="Not specified", nullable=False)
    yoni = Column(String(64), default="Not specified", nullable=False)
    nadi = Column(String(64), default="Not specified", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class Graha(Base):
    __tablename__ = "grahas"

    id = Column(String(128), primary_key=True)
    order = Column(Integer, nullable=False)
    category = Column(String(64), default="graha", nullable=False)
    sanskrit_name = Column(String(255), nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    astronomical_class = Column(String(128), nullable=False)
    weekday = Column(String(128), default="", nullable=False)
    natural_status = Column(Text, default="", nullable=False)
    own_signs_json = Column(JSON, default=list, nullable=False)
    exaltation = Column(String(255), default="", nullable=False)
    debilitation = Column(String(255), default="", nullable=False)
    is_disputed_node = Column(Boolean, default=False, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class Bhava(Base):
    __tablename__ = "bhavas"

    id = Column(String(128), primary_key=True)
    number = Column(Integer, nullable=False, unique=True)
    category = Column(String(64), default="bhava", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    significations_json = Column(JSON, default=list, nullable=False)
    house_groups_json = Column(JSON, default=list, nullable=False)  # kendra, trikona, upachaya, dusthana, maraka
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class DivisionalChart(Base):
    __tablename__ = "divisional_charts"

    id = Column(String(128), primary_key=True)
    code = Column(String(16), nullable=False, unique=True)  # D1..D60
    division_factor = Column(Integer, nullable=False)
    category = Column(String(64), default="divisional_chart", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    reference_available = Column(Boolean, default=True, nullable=False)
    algorithm_verified = Column(Boolean, default=False, nullable=False)
    calculation_implemented = Column(Boolean, default=False, nullable=False)
    calculation_tested = Column(Boolean, default=False, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class PlanetaryAspect(Base):
    __tablename__ = "planetary_aspects"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="aspect", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    aspect_type = Column(String(64), nullable=False)  # graha_drishti, rashi_drishti
    rules_json = Column(JSON, default=dict, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class PlanetaryDignity(Base):
    __tablename__ = "planetary_dignities"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="dignity", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    dignity_type = Column(String(64), nullable=False)  # uccha, nica, svaksetra, etc.
    rules_json = Column(JSON, default=dict, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class PlanetaryRelationship(Base):
    __tablename__ = "planetary_relationships"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="planetary_relationship", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    graha_id = Column(String(128), ForeignKey("grahas.id", ondelete="CASCADE"), nullable=True)
    related_graha_id = Column(String(128), ForeignKey("grahas.id", ondelete="CASCADE"), nullable=True)
    relationship_type = Column(String(64), nullable=False)  # friend, neutral, enemy, compound
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class YogaDefinition(Base):
    __tablename__ = "yoga_definitions"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="yoga", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    formation_requirements = Column(Text, default="", nullable=False)
    conditions_json = Column(JSON, default=dict, nullable=False)
    exceptions_json = Column(JSON, default=list, nullable=False)
    cancellation_rules_json = Column(JSON, default=list, nullable=False)
    algorithm_status = Column(String(64), default="reference_only", nullable=False)  # reference_only, verified_implemented
    is_auto_detection_enabled = Column(Boolean, default=False, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class DashaSystem(Base):
    __tablename__ = "dasha_systems"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="dasha", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    cycle_years = Column(Float, nullable=True)
    sequence_json = Column(JSON, default=list, nullable=False)
    algorithm_status = Column(String(64), default="reference_only", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class PanchangaElement(Base):
    __tablename__ = "panchanga_elements"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="panchanga", nullable=False)
    element_type = Column(String(64), nullable=False)  # vara, tithi, nakshatra, yoga, karana, calendar_system
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    formula = Column(Text, default="", nullable=False)
    items_json = Column(JSON, default=list, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="COMPUTATIONAL", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class AstronomicalRule(Base):
    __tablename__ = "astronomical_rules"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="astronomical_rule", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    formula = Column(Text, default="", nullable=False)
    parameters_json = Column(JSON, default=dict, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="COMPUTATIONAL", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class InterpretationRule(Base):
    __tablename__ = "interpretation_rules"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="interpretation_rule", nullable=False)
    domain = Column(String(64), default="jataka", nullable=False)  # personality, career, marriage, muhurta, prashna, glossary
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    conditions_json = Column(JSON, default=dict, nullable=False)
    exceptions_json = Column(JSON, default=list, nullable=False)
    is_verified_rule = Column(Boolean, default=True, nullable=False)
    is_disputed = Column(Boolean, default=False, nullable=False)
    is_incomplete = Column(Boolean, default=False, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class RemedialTradition(Base):
    __tablename__ = "remedial_traditions"

    id = Column(String(128), primary_key=True)
    category = Column(String(64), default="remedial_tradition", nullable=False)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    remedy_type = Column(String(64), default="cultural_practice", nullable=False)
    ethical_disclaimer = Column(Text, default="", nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    source_reference_id = Column(String(128), ForeignKey("source_references.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="SCHOOL-SPECIFIC", nullable=False)
    section_id = Column(String(128), ForeignKey("knowledge_sections.id", ondelete="SET NULL"), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)


class CalculationConfiguration(Base):
    __tablename__ = "calculation_configurations"

    id = Column(String(128), primary_key=True)
    owner_user_id = Column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(128), nullable=False)
    ephemeris_name = Column(String(64), default="Swiss Ephemeris", nullable=False)
    ephemeris_version = Column(String(64), default="2.10.3", nullable=False)
    zodiac_type = Column(String(32), default="sidereal", nullable=False)
    ayanamsa_id = Column(String(64), default="lahiri", nullable=False)
    node_model = Column(String(32), default="true", nullable=False)
    house_system = Column(String(64), default="whole_sign", nullable=False)
    dasha_year_length = Column(Float, default=365.2425, nullable=False)
    include_abhijit = Column(Boolean, default=False, nullable=False)
    school_id = Column(String(128), ForeignKey("astrology_schools.id", ondelete="SET NULL"), nullable=True)
    sunrise_convention = Column(String(64), default="apparent_center", nullable=False)
    is_default = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class KnowledgeRelationship(Base):
    __tablename__ = "knowledge_relationships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_id = Column(String(128), nullable=False)
    source_type = Column(String(64), nullable=False)
    target_id = Column(String(128), nullable=False)
    target_type = Column(String(64), nullable=False)
    relation_type = Column(String(64), nullable=False)
    notes = Column(Text, default="", nullable=False)

    __table_args__ = (
        UniqueConstraint("source_id", "target_id", "relation_type", name="uq_knowledge_rel"),
    )


class KnowledgeEntry(Base):
    """Unified searchable catalog pointing to all structured knowledge records."""
    __tablename__ = "knowledge_entries"

    id = Column(String(128), primary_key=True)
    entity_table = Column(String(64), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    sanskrit_name = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), default="", nullable=False)
    english_name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    keywords = Column(Text, default="", nullable=False)
    school_id = Column(String(128), nullable=True, index=True)
    source_reference_id = Column(String(128), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False, index=True)
    section_id = Column(String(128), nullable=True)
    version = Column(String(64), default="1.0", nullable=False)
    raw_content = Column(Text, default="", nullable=False)
    extra_json = Column(JSON, default=dict, nullable=False)
    is_protected_original = Column(Boolean, default=True, nullable=False)
    is_disputed = Column(Boolean, default=False, nullable=False)
    is_incomplete = Column(Boolean, default=False, nullable=False)
    source_category = Column(String(64), default="traditional_practice", nullable=False, index=True)
    verification_status = Column(String(64), default="VERIFIED", nullable=False, index=True)
    region_code = Column(String(64), default="pan_indian", nullable=False, index=True)
    language_code = Column(String(16), default="en", nullable=False, index=True)
    simple_explanation = Column(Text, default="", nullable=False)
    technical_explanation = Column(Text, default="", nullable=False)
    source_citation = Column(Text, default="", nullable=False)
    content_hash = Column(String(64), default="", nullable=False)
    review_date = Column(String(32), default="", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class KnowledgeRevision(Base):
    """Audit trail for administrative edits to knowledge records."""
    __tablename__ = "knowledge_revisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entry_id = Column(String(128), ForeignKey("knowledge_entries.id", ondelete="CASCADE"), nullable=False)
    previous_version = Column(String(64), nullable=False)
    new_version = Column(String(64), nullable=False)
    changed_by = Column(String(128), default="admin", nullable=False)
    change_reason = Column(Text, default="", nullable=False)
    previous_snapshot_json = Column(JSON, nullable=False)
    new_snapshot_json = Column(JSON, nullable=False)
    changed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# User Birth Profiles, Generated Charts, Dashas & Interpretations
# ---------------------------------------------------------------------------


class BirthProfile(Base):
    __tablename__ = "birth_profiles"

    id = Column(String(128), primary_key=True)
    owner_user_id = Column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    full_name = Column(String(255), nullable=False)
    birth_date = Column(String(32), nullable=False)  # YYYY-MM-DD (optionally encrypted)
    birth_time = Column(String(32), nullable=False)  # HH:MM:SS (optionally encrypted)
    city = Column(String(128), nullable=False)
    country = Column(String(128), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    timezone_id = Column(String(128), nullable=False)
    time_accuracy = Column(String(64), default="exact", nullable=False)  # exact, rounded, recalled, certificate, rectified
    notes = Column(Text, default="", nullable=False)
    is_encrypted = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    owner = relationship("UserAccount", back_populates="profiles")
    charts = relationship("SavedChart", back_populates="profile", cascade="all, delete-orphan")


class SavedChart(Base):
    __tablename__ = "saved_charts"

    id = Column(String(128), primary_key=True)
    owner_user_id = Column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    profile_id = Column(String(128), ForeignKey("birth_profiles.id", ondelete="CASCADE"), nullable=True)
    chart_type = Column(String(32), default="natal", nullable=False)  # natal, prashna, muhurta
    birth_datetime_local = Column(String(64), nullable=False)
    birth_datetime_utc = Column(String(64), nullable=False)
    timezone_id = Column(String(128), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    calculation_config_id = Column(String(128), ForeignKey("calculation_configurations.id", ondelete="SET NULL"), nullable=True)
    config_snapshot_json = Column(JSON, default=dict, nullable=False)
    ascendant_tropical = Column(Float, nullable=False)
    ascendant_sidereal = Column(Float, nullable=False)
    ascendant_rashi_id = Column(String(128), nullable=False)
    ayanamsa_value = Column(Float, nullable=False)
    chart_payload_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("UserAccount", back_populates="charts")
    profile = relationship("BirthProfile", back_populates="charts")
    placements = relationship("ChartPlacement", back_populates="chart", cascade="all, delete-orphan")


class ChartPlacement(Base):
    __tablename__ = "chart_placements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chart_id = Column(String(128), ForeignKey("saved_charts.id", ondelete="CASCADE"), nullable=False)
    object_id = Column(String(64), nullable=False)
    tropical_longitude = Column(Float, nullable=False)
    sidereal_longitude = Column(Float, nullable=False)
    rashi_id = Column(String(128), nullable=False)
    degree_in_rashi = Column(Float, nullable=False)
    nakshatra_id = Column(String(128), nullable=False)
    pada = Column(Integer, nullable=False)
    retrograde = Column(Boolean, default=False, nullable=False)
    speed = Column(Float, default=0.0, nullable=False)
    bhava_number = Column(Integer, nullable=False)
    dignity = Column(String(64), default="neutral", nullable=False)

    chart = relationship("SavedChart", back_populates="placements")


# ==============================================================================
# REGIONAL JYOTISHA ARCHITECTURE (Extensible: Bengal first, Tamil/Kerala/Odia later)
# ==============================================================================


class RegionalTradition(Base):
    __tablename__ = "regional_traditions"

    id = Column(String(128), primary_key=True)  # e.g. region.bengal, region.bengal.west_bengal
    parent_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="SET NULL"), nullable=True)
    region_code = Column(String(64), nullable=False)  # bengal, tamil, kerala, etc.
    name_local = Column(String(255), nullable=False)  # বাংলার জ্যোতিষ
    name_english = Column(String(255), nullable=False)  # Bengal Jyotisha
    description = Column(Text, default="", nullable=False)
    simple_explanation_local = Column(Text, default="", nullable=False)
    simple_explanation_en = Column(Text, default="", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class RegionalSource(Base):
    __tablename__ = "regional_sources"

    id = Column(String(128), primary_key=True)
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    priority_tier = Column(Integer, default=1, nullable=False)  # 1=Govt, 2=Authenticated Panjika, 3=Historical, 4=Academic...
    title = Column(String(512), nullable=False)
    author_or_publisher = Column(String(255), default="Not specified", nullable=False)
    edition = Column(String(128), default="Not specified", nullable=False)
    publication_date = Column(String(64), default="Not specified", nullable=False)
    chapter_or_page = Column(String(128), default="Not specified", nullable=False)
    url_or_citation = Column(String(512), default="", nullable=False)
    verification_status = Column(String(64), default="VERIFIED-SOURCE", nullable=False)
    notes = Column(Text, default="", nullable=False)


class RegionalCalendarProfile(Base):
    __tablename__ = "regional_calendar_profiles"

    id = Column(String(128), primary_key=True)  # e.g. region.bengal.calendar.traditional_pac
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    name_local = Column(String(255), nullable=False)
    name_english = Column(String(255), nullable=False)
    era_name = Column(String(128), default="Bangabda", nullable=False)
    sankranti_rule = Column(Text, nullable=False)
    months_json = Column(JSON, default=list, nullable=False)
    special_cases_note = Column(Text, default="", nullable=False)
    is_implemented = Column(Boolean, default=False, nullable=False)
    source_id = Column(String(128), ForeignKey("regional_sources.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="HISTORICAL", nullable=False)


class RegionalPanjikaSystem(Base):
    __tablename__ = "regional_panjika_systems"

    id = Column(String(128), primary_key=True)
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    system_name = Column(String(255), nullable=False)
    original_terminology = Column(String(255), default="", nullable=False)
    calculation_model = Column(String(128), nullable=False)  # surya_siddhanta, drik_swieph, etc.
    ayanamsa = Column(String(128), nullable=False)
    reference_meridian = Column(String(128), nullable=False)
    sunrise_convention = Column(String(255), nullable=False)
    tithi_method = Column(String(255), nullable=False)
    nakshatra_method = Column(String(255), nullable=False)
    solar_month_convention = Column(String(255), nullable=False)
    regional_applicability = Column(Text, default="", nullable=False)
    simple_explanation_local = Column(Text, default="", nullable=False)
    traditional_method_local = Column(Text, default="", nullable=False)
    calculation_details_local = Column(Text, default="", nullable=False)
    source_id = Column(String(128), ForeignKey("regional_sources.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="SCHOOL-SPECIFIC", nullable=False)


class RegionalObservance(Base):
    __tablename__ = "regional_observances"

    id = Column(String(128), primary_key=True)
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    name_english = Column(String(255), nullable=False)
    name_local = Column(String(255), nullable=False)
    description_en = Column(Text, default="", nullable=False)
    description_local = Column(Text, default="", nullable=False)
    relevant_tithi = Column(String(128), default="Not specified", nullable=False)
    calendar_convention = Column(String(64), default="Lunisolar", nullable=False)  # Solar, Lunar, Lunisolar
    regional_applicability = Column(String(255), default="Bengal", nullable=False)
    observance_rule = Column(Text, default="", nullable=False)
    calculation_status = Column(String(64), default="reference_only", nullable=False)  # reference_only, rule_documented
    source_id = Column(String(128), ForeignKey("regional_sources.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="TRADITIONAL-COMMON", nullable=False)


class RegionalMuhurtaRule(Base):
    __tablename__ = "regional_muhurta_rules"

    id = Column(String(128), primary_key=True)
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    ceremony_name_en = Column(String(255), nullable=False)
    ceremony_name_local = Column(String(255), nullable=False)
    traditional_criteria_en = Column(Text, default="", nullable=False)
    traditional_criteria_local = Column(Text, default="", nullable=False)
    calculation_status = Column(String(64), default="reference_only", nullable=False)
    unavailable_reason = Column(Text, default="", nullable=False)
    source_id = Column(String(128), ForeignKey("regional_sources.id", ondelete="SET NULL"), nullable=True)
    confidence_code = Column(String(64), default="SCHOOL-SPECIFIC", nullable=False)


class RegionalTerminology(Base):
    __tablename__ = "regional_terminology"

    id = Column(String(128), primary_key=True)
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    term_local = Column(String(255), nullable=False)
    sanskrit_original = Column(String(255), default="", nullable=False)
    transliteration = Column(String(255), default="", nullable=False)
    simple_meaning_local = Column(Text, default="", nullable=False)
    english_meaning = Column(Text, default="", nullable=False)
    technical_explanation = Column(Text, default="", nullable=False)
    source_id = Column(String(128), ForeignKey("regional_sources.id", ondelete="SET NULL"), nullable=True)


class RegionalCalculationConfiguration(Base):
    __tablename__ = "regional_calculation_configurations"

    id = Column(String(128), primary_key=True)
    tradition_id = Column(String(128), ForeignKey("regional_traditions.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    panjika_system_id = Column(String(128), ForeignKey("regional_panjika_systems.id", ondelete="SET NULL"), nullable=True)
    calendar_profile_id = Column(String(128), ForeignKey("regional_calendar_profiles.id", ondelete="SET NULL"), nullable=True)
    ayanamsa_id = Column(String(64), default="lahiri", nullable=False)
    reference_latitude = Column(Float, default=22.5726, nullable=False)  # Kolkata
    reference_longitude = Column(Float, default=88.3639, nullable=False)
    timezone_id = Column(String(64), default="Asia/Kolkata", nullable=False)
    is_default = Column(Boolean, default=False, nullable=False)
