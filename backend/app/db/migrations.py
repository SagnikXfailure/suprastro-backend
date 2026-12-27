"""Versioned database migrations and SQLite FTS5 setup."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.config import BACKUPS_DIR
from app.db.database import Base
from app.db.models import CalculationConfiguration, ConfidenceClassification, SchemaMigration


def _backup_sqlite_before_migration(engine: Engine) -> None:
    if engine.url.drivername != "sqlite" or not engine.url.database or engine.url.database == ":memory:":
        return
    db_file = Path(engine.url.database)
    if db_file.exists() and db_file.stat().st_size > 0:
        BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_path = BACKUPS_DIR / f"{db_file.stem}_pre_migration_{ts}.db"
        if not backup_path.exists():
            shutil.copy2(db_file, backup_path)


MIGRATIONS = [
    ("001_initial_schema", "Create core knowledge, profile, chart, and configuration tables"),
    ("002_knowledge_fts5", "Create FTS5 full-text search virtual table and sync triggers for knowledge_entries"),
    ("003_seed_defaults", "Seed baseline confidence classifications and default calculation configuration"),
    ("004_regional_jyotisha", "Add extensible regional Jyotisha tables for Bengal and future regional traditions"),
    ("005_knowledge_intelligence", "Add provenance columns to knowledge_entries and weighted FTS5 v2 index"),
    ("006_multi_user_web", "Add multi-user ownership columns and web authentication tables"),
]


def run_migrations(engine: Engine) -> list[str]:
    """Run all pending migrations idempotently and return newly applied version IDs."""
    _backup_sqlite_before_migration(engine)
    Base.metadata.create_all(bind=engine)
    applied_now: list[str] = []

    with Session(engine) as session:
        existing = {row.version for row in session.query(SchemaMigration).all()}

        if "001_initial_schema" not in existing:
            session.add(
                SchemaMigration(
                    version="001_initial_schema",
                    description=MIGRATIONS[0][1],
                )
            )
            applied_now.append("001_initial_schema")

        if "002_knowledge_fts5" not in existing:
            if engine.url.drivername == "sqlite":
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            """
                            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                                id UNINDEXED,
                                category UNINDEXED,
                                sanskrit_name,
                                transliteration,
                                english_name,
                                description,
                                keywords,
                                raw_content
                            );
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            CREATE TRIGGER IF NOT EXISTS knowledge_entries_ai AFTER INSERT ON knowledge_entries BEGIN
                                INSERT INTO knowledge_fts(id, category, sanskrit_name, transliteration, english_name, description, keywords, raw_content)
                                VALUES (new.id, new.category, new.sanskrit_name, new.transliteration, new.english_name, new.description, new.keywords, new.raw_content);
                            END;
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            CREATE TRIGGER IF NOT EXISTS knowledge_entries_ad AFTER DELETE ON knowledge_entries BEGIN
                                DELETE FROM knowledge_fts WHERE id = old.id;
                            END;
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            CREATE TRIGGER IF NOT EXISTS knowledge_entries_au AFTER UPDATE ON knowledge_entries BEGIN
                                DELETE FROM knowledge_fts WHERE id = old.id;
                                INSERT INTO knowledge_fts(id, category, sanskrit_name, transliteration, english_name, description, keywords, raw_content)
                                VALUES (new.id, new.category, new.sanskrit_name, new.transliteration, new.english_name, new.description, new.keywords, new.raw_content);
                            END;
                            """
                        )
                    )
            session.add(
                SchemaMigration(
                    version="002_knowledge_fts5",
                    description=MIGRATIONS[1][1],
                )
            )
            applied_now.append("002_knowledge_fts5")

        if "003_seed_defaults" not in existing:
            defaults = [
                ("HISTORICAL", "Historical", "Supported by historical/textual scholarship or an identifiable primary text.", True),
                ("COMPUTATIONAL", "Computational", "Mathematical/astronomical quantity with a reproducible definition.", True),
                ("TRADITIONAL-COMMON", "Traditional (Common)", "Common in a major Jyotisha school, but not universal.", True),
                ("SCHOOL-SPECIFIC", "School-Specific", "Valid only within a named lineage, text, or calculation convention.", True),
                ("DISPUTED", "Disputed", "Significant disagreements exist between authorities or modern practitioners.", False),
                ("MODERN-ADAPTATION", "Modern Adaptation", "A later or contemporary extension; do not project onto all historical sources.", False),
                ("TEXTUAL-HISTORY-DISPUTED", "Textual History Disputed", "Textual transmission, recensions, or dating are complex/debated.", False),
            ]
            for code, label, desc, verified in defaults:
                if not session.get(ConfidenceClassification, code):
                    session.add(
                        ConfidenceClassification(
                            code=code,
                            label=label,
                            description=desc,
                            is_verified_default=verified,
                        )
                    )

            if not session.get(CalculationConfiguration, "config.default_parashari"):
                session.add(
                    CalculationConfiguration(
                        id="config.default_parashari",
                        name="Standard Parāśarī (Lahiri / True Node / Whole Sign)",
                        ephemeris_name="Swiss Ephemeris",
                        ephemeris_version="2.10.3",
                        zodiac_type="sidereal",
                        ayanamsa_id="lahiri",
                        node_model="true",
                        house_system="whole_sign",
                        dasha_year_length=365.2425,
                        include_abhijit=False,
                        sunrise_convention="apparent_center",
                        is_default=True,
                    )
                )

            session.add(
                SchemaMigration(
                    version="003_seed_defaults",
                    description=MIGRATIONS[2][1],
                )
            )
            applied_now.append("003_seed_defaults")

        if "004_regional_jyotisha" not in existing:
            session.add(
                SchemaMigration(
                    version="004_regional_jyotisha",
                    description=MIGRATIONS[3][1],
                )
            )
            applied_now.append("004_regional_jyotisha")

        if "005_knowledge_intelligence" not in existing:
            if engine.url.drivername == "sqlite":
                cols = {r[1] for r in session.execute(text("PRAGMA table_info(knowledge_entries)")).fetchall()}
                add_cols = [
                    ("source_category", "VARCHAR(64) NOT NULL DEFAULT 'traditional_practice'"),
                    ("verification_status", "VARCHAR(64) NOT NULL DEFAULT 'VERIFIED'"),
                    ("region_code", "VARCHAR(64) NOT NULL DEFAULT 'pan_indian'"),
                    ("language_code", "VARCHAR(16) NOT NULL DEFAULT 'en'"),
                    ("simple_explanation", "TEXT NOT NULL DEFAULT ''"),
                    ("technical_explanation", "TEXT NOT NULL DEFAULT ''"),
                    ("source_citation", "TEXT NOT NULL DEFAULT ''"),
                    ("content_hash", "VARCHAR(64) NOT NULL DEFAULT ''"),
                    ("review_date", "VARCHAR(32) NOT NULL DEFAULT ''"),
                ]
                for col_name, col_def in add_cols:
                    if col_name not in cols:
                        session.execute(text(f"ALTER TABLE knowledge_entries ADD COLUMN {col_name} {col_def}"))

                session.execute(
                    text(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts_v2 USING fts5(
                            id UNINDEXED,
                            category UNINDEXED,
                            region_code UNINDEXED,
                            language_code UNINDEXED,
                            english_name,
                            transliteration,
                            sanskrit_name,
                            keywords,
                            simple_explanation,
                            technical_explanation,
                            description,
                            raw_content
                        );
                        """
                    )
                )
                session.execute(
                    text(
                        """
                        CREATE TRIGGER IF NOT EXISTS knowledge_entries_v2_ai AFTER INSERT ON knowledge_entries BEGIN
                            INSERT INTO knowledge_fts_v2(id, category, region_code, language_code, english_name, transliteration, sanskrit_name, keywords, simple_explanation, technical_explanation, description, raw_content)
                            VALUES (new.id, new.category, new.region_code, new.language_code, new.english_name, new.transliteration, new.sanskrit_name, new.keywords, new.simple_explanation, new.technical_explanation, new.description, new.raw_content);
                        END;
                        """
                    )
                )
                session.execute(
                    text(
                        """
                        CREATE TRIGGER IF NOT EXISTS knowledge_entries_v2_ad AFTER DELETE ON knowledge_entries BEGIN
                            DELETE FROM knowledge_fts_v2 WHERE id = old.id;
                        END;
                        """
                    )
                )
                session.execute(
                    text(
                        """
                        CREATE TRIGGER IF NOT EXISTS knowledge_entries_v2_au AFTER UPDATE ON knowledge_entries BEGIN
                            DELETE FROM knowledge_fts_v2 WHERE id = old.id;
                            INSERT INTO knowledge_fts_v2(id, category, region_code, language_code, english_name, transliteration, sanskrit_name, keywords, simple_explanation, technical_explanation, description, raw_content)
                            VALUES (new.id, new.category, new.region_code, new.language_code, new.english_name, new.transliteration, new.sanskrit_name, new.keywords, new.simple_explanation, new.technical_explanation, new.description, new.raw_content);
                        END;
                        """
                    )
                )
                session.execute(text("DELETE FROM knowledge_fts_v2;"))
                session.execute(
                    text(
                        """
                        INSERT INTO knowledge_fts_v2(id, category, region_code, language_code, english_name, transliteration, sanskrit_name, keywords, simple_explanation, technical_explanation, description, raw_content)
                        SELECT id, category, region_code, language_code, english_name, transliteration, sanskrit_name, keywords, simple_explanation, technical_explanation, description, raw_content
                        FROM knowledge_entries;
                        """
                    )
                )
            session.add(
                SchemaMigration(
                    version="005_knowledge_intelligence",
                    description=MIGRATIONS[4][1],
                )
            )
            applied_now.append("005_knowledge_intelligence")

        if "006_multi_user_web" not in existing:
            if engine.url.drivername == "sqlite":
                for tbl in ("birth_profiles", "saved_charts", "calculation_configurations"):
                    tcols = {r[1] for r in session.execute(text(f"PRAGMA table_info({tbl})")).fetchall()}
                    if "owner_user_id" not in tcols:
                        session.execute(text(f"ALTER TABLE {tbl} ADD COLUMN owner_user_id VARCHAR(128)"))
            session.add(
                SchemaMigration(
                    version="006_multi_user_web",
                    description=MIGRATIONS[5][1],
                )
            )
            applied_now.append("006_multi_user_web")

        session.commit()

    return applied_now
