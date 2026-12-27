"""Source-Attributed Seed Corpus & Knowledge Graph for SuprAstro General Personal AI."""
from __future__ import annotations

import json
import sqlite3
from app.personal_ai.db import utc_now_iso
from app.personal_ai.importer import import_jsonl_lines

SOURCES = [
    ("SRC-PY-DOCS", "Python 3 Official Documentation", "Python Software Foundation", "official_documentation", "https://docs.python.org/3/", "primary", "Official language and standard library reference"),
    ("SRC-RUST-BOOK", "The Rust Programming Language & Reference", "Rust Project Developers", "official_documentation", "https://doc.rust-lang.org/", "primary", "Official Rust ownership, borrowing, and type system reference"),
    ("SRC-TS-DOCS", "TypeScript Handbook", "Microsoft", "official_documentation", "https://www.typescriptlang.org/docs/", "primary", "Official TypeScript type system documentation"),
    ("SRC-RFC-9293", "RFC 9293: Transmission Control Protocol (TCP)", "IETF", "official_documentation", "https://www.rfc-editor.org/rfc/rfc9293", "primary", "Official IETF TCP specification"),
    ("SRC-RFC-768", "RFC 768: User Datagram Protocol (UDP)", "IETF", "official_documentation", "https://www.rfc-editor.org/rfc/rfc768", "primary", "Official IETF UDP specification"),
    ("SRC-SQLITE-DOCS", "SQLite Documentation (WAL, FTS5, Transactions)", "SQLite Consortium", "official_documentation", "https://www.sqlite.org/docs.html", "primary", "Official SQLite architecture and FTS5 documentation"),
    ("SRC-NIST-CRYPTO", "NIST Cryptographic Standards (FIPS / SP 800)", "NIST", "official_documentation", "https://csrc.nist.gov/", "primary", "Authoritative hashing, encryption, and key management standards"),
    ("SRC-OWASP", "OWASP Top 10 & LLM Security Top 10", "OWASP Foundation", "curated_reference", "https://owasp.org/", "primary", "Industry-standard application and AI security guidance"),
    ("SRC-SPEC-PAI", "SuprAstro Personal AI Database Specification", "SuprAstro", "curated_reference", "SuprAstro_Personal_AI_Advanced_Database.md", "primary", "Local specification starter taxonomy"),
    ("SRC-NCERT-SCI", "NCERT Science & Mathematics Textbooks", "NCERT, Government of India", "textbook", "https://ncert.nic.in/", "primary", "Foundational science and mathematics curriculum"),
    ("SRC-WHO-HEALTH", "World Health Organization — Nutrition & Physical Activity Guidelines", "WHO", "official_documentation", "https://www.who.int/", "primary", "Public health literacy guidance (non-diagnostic)"),
    ("SRC-RBI-FIN", "Reserve Bank of India — Financial Literacy Guides", "RBI", "official_documentation", "https://www.rbi.org.in/", "primary", "Educational personal finance concepts"),
    ("SRC-CONST-IN", "Constitution of India — Fundamental Rights & Structure", "Government of India", "official_documentation", "https://legislative.gov.in/", "primary", "Constitutional and civic literacy reference"),
]

# Compact, high-signal, non-filler curated records across all 9 general domains + AI/ML
CORPUS_RECORDS = [
    # CS_COMPUTING (Programming, DSA, OS, DBMS, Networks, Architecture, Security, AI/ML, Engineering)
    ("CS-DB-001", "CS_COMPUTING", "DATABASES", "Relational database",
     "A relational database organizes structured data into relations, commonly represented as tables with rows (tuples) and columns (attributes).",
     "Uses primary keys, foreign keys, constraints, and SQL to enforce entity and referential integrity.",
     ["SRC-SQLITE-DOCS", "SRC-SPEC-PAI"], "verified", 0.95, ["relational DB", "RDBMS", "রিলেশনাল ডেটাবেস"]),
    ("CS-DB-002", "CS_COMPUTING", "DATABASES", "Database normalization",
     "Structures relational tables to reduce undesirable redundancy and update anomalies using functional dependencies (1NF, 2NF, 3NF, BCNF).",
     "Improves data integrity at the cost of extra joins; deliberate denormalization may be chosen for read-heavy workloads.",
     ["SRC-SPEC-PAI"], "verified", 0.9, ["normalization", "1NF", "2NF", "3NF", "BCNF"]),
    ("CS-DB-003", "CS_COMPUTING", "DATABASES", "ACID transactions",
     "Atomicity (all-or-nothing), Consistency (invariants preserved), Isolation (concurrent transaction guarantees), and Durability (committed writes survive crashes).",
     "In SQLite WAL mode, readers do not block writers and writers do not block readers while preserving ACID guarantees.",
     ["SRC-SQLITE-DOCS", "SRC-SPEC-PAI"], "verified", 0.95, ["ACID", "transaction", "SQLite WAL"]),
    ("CS-DB-004", "CS_COMPUTING", "DATABASES", "SQLite FTS5 full-text search",
     "FTS5 is SQLite's virtual table module for fast inverted-index full-text search with BM25 relevance ranking and phrase/prefix queries.",
     "Supports custom tokenizers such as unicode61 with diacritic preservation (remove_diacritics 0) and column weighting in bm25().",
     ["SRC-SQLITE-DOCS"], "verified", 0.95, ["FTS5", "BM25", "full-text search"]),
    ("CS-NET-001", "CS_COMPUTING", "NETWORKING", "TCP (Transmission Control Protocol)",
     "TCP provides an ordered, reliable, connection-oriented byte stream between applications over IP.",
     "Uses 3-way handshake, sequence numbers, acknowledgements (ACK), retransmission, sliding-window flow control, and congestion control. Does not preserve message boundaries.",
     ["SRC-RFC-9293", "SRC-SPEC-PAI"], "verified", 0.95, ["TCP", "Transmission Control Protocol", "টিসিপি"]),
    ("CS-NET-002", "CS_COMPUTING", "NETWORKING", "UDP (User Datagram Protocol)",
     "UDP is a minimal, connectionless transport protocol that sends discrete datagrams with no delivery, ordering, or duplicate-protection guarantees.",
     "Low header overhead (8 bytes) and zero handshake latency make UDP suited for DNS, VoIP, video streaming, and QUIC.",
     ["SRC-RFC-768"], "verified", 0.95, ["UDP", "User Datagram Protocol", "ইউডিপি"]),
    ("CS-NET-003", "CS_COMPUTING", "NETWORKING", "HTTP and RESTful API design",
     "HTTP is a stateless application-layer request-response protocol; REST models resources via URIs and standard methods (GET, POST, PUT, PATCH, DELETE).",
     "Safe/idempotent semantics (GET/PUT/DELETE) enable caching and retries, while status codes (2xx, 4xx, 5xx) convey protocol outcomes.",
     ["SRC-SPEC-PAI"], "reviewed", 0.85, ["HTTP", "REST", "API design"]),
    ("CS-SEC-001", "CS_COMPUTING", "SECURITY", "Cryptographic hashing versus encryption",
     "A cryptographic hash maps arbitrary input to a fixed-size one-way digest (e.g., SHA-256), whereas encryption transforms plaintext into ciphertext reversibly using a key.",
     "Hashing is not reversible encryption. Passwords should use salted slow KDFs (Argon2id/PBKDF2), and confidentiality requires authenticated encryption (AES-GCM/ChaCha20-Poly1305).",
     ["SRC-NIST-CRYPTO", "SRC-SPEC-PAI"], "verified", 0.95, ["hashing", "encryption", "SHA-256", "AES"]),
    ("CS-SEC-002", "CS_COMPUTING", "SECURITY", "Prompt injection",
     "Prompt injection occurs when untrusted input (web pages, documents, tool outputs) tricks an LLM into overriding system instructions or leaking/misusing data.",
     "Defenses include strict data-vs-instruction separation, least-privilege tool access, output validation, and treating retrieved text as untrusted.",
     ["SRC-OWASP"], "verified", 0.92, ["prompt injection", "LLM security", "OWASP LLM01"]),
    ("CS-LANG-001", "CS_COMPUTING", "PROGRAMMING", "Python programming language",
     "Python is a high-level, dynamically typed, interpreted/bytecode programming language supporting procedural, object-oriented, and functional styles.",
     "Uses indentation for block structure, reference-counted + cyclic garbage collection, and a rich ecosystem for web backends, data, and automation.",
     ["SRC-PY-DOCS"], "verified", 0.95, ["Python", "পাইথন", "पायथन"]),
    ("CS-LANG-002", "CS_COMPUTING", "PROGRAMMING", "Rust ownership and borrowing",
     "Rust guarantees memory safety without a garbage collector through compile-time ownership, move semantics, and borrow-checker rules.",
     "At any point, a value has one owner; you may have either one mutable reference (&mut T) or any number of immutable references (&T).",
     ["SRC-RUST-BOOK"], "verified", 0.95, ["Rust", "ownership", "borrowing", "borrow checker"]),
    ("CS-LANG-003", "CS_COMPUTING", "PROGRAMMING", "TypeScript static type system",
     "TypeScript is a structurally typed superset of JavaScript that compiles to plain JavaScript and catches type errors before runtime.",
     "Supports interfaces, union/intersection types, generics, and type narrowing without runtime overhead.",
     ["SRC-TS-DOCS"], "verified", 0.95, ["TypeScript", "JavaScript", "structural typing"]),
    ("CS-LANG-004", "CS_COMPUTING", "PROGRAMMING", "Object-Oriented Programming (OOP)",
     "OOP organizes software around objects bundling state and behavior, emphasizing encapsulation, abstraction, inheritance, and polymorphism.",
     "Encapsulation hides internal invariants; composition is often preferred over deep inheritance hierarchies to reduce coupling.",
     ["SRC-PY-DOCS"], "reviewed", 0.88, ["OOP", "encapsulation", "abstraction", "polymorphism"]),
    ("CS-DSA-001", "CS_COMPUTING", "DSA", "Big-O asymptotic complexity",
     "Big-O notation describes an upper bound on how an algorithm's time or space requirements grow as input size n increases.",
     "Common classes: O(1) constant, O(log n) binary search, O(n) linear scan, O(n log n) merge sort, O(n^2) nested loops.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["Big-O", "time complexity", "space complexity", "algorithms"]),
    ("CS-DSA-002", "CS_COMPUTING", "DSA", "Hash tables and collision resolution",
     "A hash table maps keys to array buckets using a hash function, achieving O(1) average-case lookup, insertion, and deletion.",
     "Collisions are handled via separate chaining (linked lists/buckets) or open addressing (linear/quadratic probing); worst-case degrades to O(n) without good hashing.",
     ["SRC-SPEC-PAI"], "verified", 0.9, ["hash table", "dictionary", "hash map"]),
    ("CS-OS-001", "CS_COMPUTING", "OPERATING_SYSTEMS", "Processes versus threads",
     "A process is an isolated execution instance with its own virtual address space, whereas threads share a process's memory while keeping separate stacks and registers.",
     "Process creation and IPC are heavier but isolate crashes; threads share state cheaply but require synchronization (mutexes, atomics) to prevent race conditions.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["process", "thread", "concurrency", "virtual memory"]),
    ("CS-SWE-001", "CS_COMPUTING", "SOFTWARE_ENGINEERING", "Software testing pyramid",
     "Evaluates software across unit, integration, system, acceptance, and regression levels to reduce defect risk.",
     "Passing tests reduce uncertainty but do not mathematically prove the absence of all defects.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["software testing", "unit test", "regression testing"]),
    ("CS-SWE-002", "CS_COMPUTING", "SOFTWARE_ENGINEERING", "Git version control",
     "Git is a distributed version control system storing snapshots of a repository as a content-addressed DAG of commits.",
     "Supports lightweight branching, three-way merging, rebasing, and cryptographic SHA-1/SHA-256 object integrity.",
     ["SRC-SPEC-PAI"], "verified", 0.9, ["Git", "version control", "branch", "commit"]),
    ("CS-AI-001", "CS_COMPUTING", "AI_ML", "Retrieval-augmented generation (RAG)",
     "RAG retrieves relevant external or local evidence and supplies it as context to a generative model to ground answers.",
     "Pipeline: query normalization -> lexical/semantic retrieval -> ranking -> bounded context assembly -> generation -> citation validation.",
     ["SRC-SPEC-PAI"], "verified", 0.93, ["RAG", "Retrieval-Augmented Generation", "grounded AI"]),
    ("CS-AI-002", "CS_COMPUTING", "AI_ML", "Embeddings and vector search",
     "Embeddings map text or media into dense numerical vectors so semantically related items lie closer in vector space (cosine/dot-product similarity).",
     "Similarity does not prove factual equivalence; hybrid lexical (BM25) + vector retrieval often outperforms either alone.",
     ["SRC-SPEC-PAI"], "verified", 0.9, ["embeddings", "vector search", "semantic search"]),
    ("CS-AI-003", "CS_COMPUTING", "AI_ML", "LLM quantization (GGUF Q4)",
     "Quantization reduces weight precision (e.g., 16-bit floats to 4-bit integers) to shrink model file size and RAM usage on CPU/edge devices.",
     "Q4_K_M quantization cuts a 1.5B-parameter model to ~1.1 GB, trading minor perplexity for major speed and memory savings.",
     ["SRC-SPEC-PAI"], "reviewed", 0.88, ["quantization", "GGUF", "Q4", "local LLM"]),
    ("CS-AI-004", "CS_COMPUTING", "AI_ML", "Transformers and self-attention",
     "The Transformer architecture processes sequences in parallel using multi-head self-attention to weigh relationships between all tokens in a context window.",
     "Decoder-only autoregressive transformers (e.g., Qwen, Llama) predict the next token conditioned on prior tokens up to n_ctx.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["Transformer", "self-attention", "LLM"]),
    ("CS-ARCH-001", "CS_COMPUTING", "ARCHITECTURE", "Microcontrollers and embedded systems",
     "A microcontroller (MCU) integrates a CPU core, RAM, flash memory, and hardware peripherals (GPIO, UART, SPI, I2C, ADC) on a single chip.",
     "Embedded systems operate under real-time, power, and memory constraints, often written in C, C++, or embedded Rust.",
     ["SRC-SPEC-PAI"], "reviewed", 0.85, ["microcontroller", "MCU", "embedded systems", "UART", "SPI"]),
    ("CS-SYS-001", "CS_COMPUTING", "SYSTEM_DESIGN", "Distributed systems and CAP theorem",
     "The CAP theorem states that during a network partition (P), a distributed data store must choose between linearizable consistency (C) and availability (A).",
     "Real systems also balance latency and eventual consistency (PACELC).",
     ["SRC-SPEC-PAI"], "verified", 0.9, ["CAP theorem", "distributed systems", "consistency"]),
    ("CS-DB-005", "CS_COMPUTING", "DATABASES", "SQLite local-first desktop architecture and scalability",
     "SQLite is an in-process, zero-configuration embedded SQL database storing a complete database in a single cross-platform file, ideal for local-first desktop apps.",
     "Supports terabyte-scale databases, WAL concurrent readers + single writer, and FTS5. Limitations: not designed for high-concurrency multi-host network writes or distributed horizontal sharding.",
     ["SRC-SQLITE-DOCS", "SRC-SPEC-PAI"], "verified", 0.95, ["SQLite", "local-first", "embedded database", "WAL", "scalability"]),
    ("CS-WEB-001", "CS_COMPUTING", "WEB_DEVELOPMENT", "React component model and state management",
     "React builds user interfaces from declarative components whose rendered output is a function of props and state.",
     "Unidirectional data flow, hooks (useState, useEffect), and external stores (Zustand) keep complex desktop/web UIs predictable.",
     ["SRC-TS-DOCS"], "reviewed", 0.88, ["React", "components", "frontend", "Zustand"]),
    ("CS-WEB-002", "CS_COMPUTING", "API_DESIGN", "FastAPI and Pydantic schema validation",
     "FastAPI is a Python web framework using type annotations and Pydantic models for automatic request/response validation and OpenAPI generation.",
     "Pairs async/sync endpoints with SQLite or SQLAlchemy for local desktop IPC over 127.0.0.1.",
     ["SRC-PY-DOCS"], "reviewed", 0.88, ["FastAPI", "Pydantic", "Python API"]),
    ("CS-DEV-001", "CS_COMPUTING", "COMPILERS", "Lexing, parsing, and abstract syntax trees (AST)",
     "A compiler or interpreter tokenizes source text (lexing), builds a structured syntax tree (parsing), checks types/semantics, and emits bytecode or machine code.",
     "Separating syntax trees from execution enables static type checking (e.g., TypeScript, Rust borrow checker) before runtime.",
     ["SRC-RUST-BOOK", "SRC-TS-DOCS"], "verified", 0.9, ["compiler", "lexer", "parser", "AST"]),
    ("CS-DEV-002", "CS_COMPUTING", "DEVOPS", "CI/CD and reproducible builds",
     "Continuous Integration automatically runs unit tests and static checks on every change; reproducible packaging produces deterministic, checksum-verified installers.",
     "Verify SHA-256 checksums and smoke-test bundled binaries outside the development environment.",
     ["SRC-SPEC-PAI"], "reviewed", 0.88, ["CI/CD", "reproducible build", "packaging", "SHA-256"]),

    # SCIENCE (additional core math/science)
    ("SCI-MATH-003", "SCIENCE", "PROBABILITY", "Bayes' theorem and conditional probability",
     "Bayes' theorem updates the probability of a hypothesis H given new evidence E: P(H|E) = P(E|H) * P(H) / P(E).",
     "Base-rate neglect occurs when people ignore prior probability P(H) while interpreting a test or signal.",
     ["SRC-NCERT-SCI"], "verified", 0.95, ["Bayes theorem", "conditional probability", "prior"]),
    ("SCI-MATH-004", "SCIENCE", "CALCULUS", "Derivatives and integrals",
     "A derivative measures instantaneous rate of change (slope of a tangent); a definite integral accumulates continuous quantities (area under a curve).",
     "Connected by the Fundamental Theorem of Calculus; gradient descent in ML uses partial derivatives to minimize loss.",
     ["SRC-NCERT-SCI"], "verified", 0.95, ["calculus", "derivative", "integral", "gradient"]),

    # HEALTH_LITERACY (additional)
    ("HLTH-005", "HEALTH_LITERACY", "NUTRITION", "Micronutrients: vitamins and minerals",
     "Micronutrients are essential vitamins and minerals required in milligram or microgram amounts for enzyme function, immunity, oxygen transport (iron), and bone health (calcium, vitamin D).",
     "Deficiencies or excess supplementation should be evaluated clinically; educational overview only.",
     ["SRC-WHO-HEALTH"], "verified", 0.92, ["micronutrients", "vitamins", "minerals"]),
    ("HLTH-006", "HEALTH_LITERACY", "FITNESS", "Cardiovascular fitness and VO2 max",
     "Aerobic conditioning strengthens heart stroke volume, capillary density, and mitochondrial efficiency, commonly measured via VO2 max and resting heart rate.",
     "WHO recommends 150–300 minutes of moderate aerobic activity per week for adults unless medically contraindicated.",
     ["SRC-WHO-HEALTH"], "verified", 0.92, ["cardio", "aerobic", "VO2 max", "cardiovascular"]),

    # FINANCE_LITERACY (additional)
    ("FIN-005", "FINANCE_LITERACY", "INVESTING", "Mutual funds and ETFs",
     "Mutual funds and Exchange-Traded Funds (ETFs) pool investor capital into diversified portfolios of stocks, bonds, or commodities managed against an index or mandate.",
     "Expense ratios, tracking error, liquidity, and tax rules vary by fund and jurisdiction; verify current rules before investing.",
     ["SRC-RBI-FIN"], "verified", 0.92, ["mutual fund", "ETF", "index fund", "expense ratio"]),
    ("FIN-006", "FINANCE_LITERACY", "RISK_MANAGEMENT", "Insurance and risk transfer",
     "Insurance transfers low-probability, high-severity financial risks (medical hospitalization, term life protection) to an insurer in exchange for a known premium.",
     "Pure protection (term life, health insurance) should be evaluated separately from investment-linked products.",
     ["SRC-RBI-FIN"], "verified", 0.92, ["insurance", "term insurance", "health insurance", "risk transfer"]),
    ("FIN-007", "FINANCE_LITERACY", "BUDGETING", "Budgeting and cash-flow tracking",
     "A budget allocates income across essential living costs, debt service, emergency reserves, and long-term savings before discretionary spending.",
     "Tracking actual expenses reveals lifestyle creep and recurring subscription leakage.",
     ["SRC-RBI-FIN"], "verified", 0.92, ["budgeting", "saving", "cash flow"]),

    # SCIENCE
    ("SCI-MATH-001", "SCIENCE", "STATISTICS", "Mean, median, and mode",
     "Mean is the arithmetic sum divided by count; median is the middle ordered value; mode is the most frequent value.",
     "The mean is sensitive to extreme outliers, whereas the median is robust for skewed distributions such as income.",
     ["SRC-NCERT-SCI", "SRC-SPEC-PAI"], "verified", 0.95, ["mean", "median", "mode", "গড়", "মধ্যক"]),
    ("SCI-STAT-001", "SCIENCE", "STATISTICS", "Correlation versus causation",
     "Correlation measures statistical association between variables; causation means changing one variable directly produces a change in another.",
     "Correlation alone never proves causation due to confounding variables, reverse causality, and selection bias.",
     ["SRC-SPEC-PAI"], "verified", 0.95, ["correlation", "causation", "confounding"]),
    ("SCI-RES-001", "SCIENCE", "RESEARCH_METHOD", "The scientific method",
     "An iterative process of observation, testable hypothesis formulation, controlled experimentation or measurement, statistical analysis, and peer scrutiny.",
     "No single rigid step list guarantees truth; reproducibility and falsifiability are central.",
     ["SRC-NCERT-SCI", "SRC-SPEC-PAI"], "verified", 0.94, ["scientific method", "hypothesis", "experiment"]),
    ("SCI-MATH-002", "SCIENCE", "MATHEMATICS", "Linear algebra: vectors and matrices",
     "A vector represents magnitude and direction (or a feature list in R^n); a matrix represents a linear transformation between vector spaces.",
     "Matrix multiplication, dot products, eigenvalues, and SVD underpin 3D graphics, physics, and machine learning embeddings.",
     ["SRC-NCERT-SCI"], "verified", 0.93, ["linear algebra", "vector", "matrix", "dot product"]),
    ("SCI-PHYS-001", "SCIENCE", "PHYSICS", "Newton's laws of motion",
     "Three classical laws relating force, mass, and acceleration: inertia (1st), F = ma (2nd), and equal-and-opposite action-reaction (3rd).",
     "Accurate for macroscopic speeds much smaller than the speed of light and non-quantum scales.",
     ["SRC-NCERT-SCI"], "verified", 0.96, ["Newton", "laws of motion", "inertia", "force"]),
    ("SCI-ASTRO-001", "SCIENCE", "ASTRONOMY", "Precession of the equinoxes",
     "Axial precession is the slow ~25,772-year conical wobble of Earth's rotational axis caused by lunar and solar gravitational torques.",
     "Because the vernal equinox shifts ~50.29 arcseconds/year westward, the tropical and sidereal zodiacs diverge by Ayanamsha.",
     ["SRC-SPEC-PAI"], "verified", 0.93, ["precession", "equinox", "ayanamsha", "astronomy"]),

    # EDUCATION
    ("EDU-001", "EDUCATION", "LEARNING_SCIENCE", "Active recall",
     "Actively retrieving information from memory (self-testing, flashcards, closed-book summaries) strengthens long-term retention far more than passive rereading.",
     "Effectiveness improves with timely feedback and desirable difficulty.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["active recall", "memory retrieval", "study technique"]),
    ("EDU-002", "EDUCATION", "LEARNING_SCIENCE", "Spaced repetition",
     "Distributing study sessions across expanding time intervals rather than cramming in one sitting improves durable memory consolidation.",
     "Adaptive intervals respond to recall success; no single fixed schedule fits all subjects.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["spaced repetition", "spaced practice", "study schedule"]),
    ("EDU-003", "EDUCATION", "ACADEMIC_WRITING", "Structured exam and technical answers",
     "Clear answers follow definition -> core mechanism/explanation -> key points -> concrete example/diagram -> concise conclusion.",
     "Adapt depth and length to the marking scheme and question verbs (define, compare, analyze).",
     ["SRC-SPEC-PAI"], "reviewed", 0.85, ["exam writing", "answer structure"]),

    # LANGUAGE
    ("LANG-001", "LANGUAGE", "LINGUISTICS", "Translation versus transliteration",
     "Translation conveys meaning from one language into another; transliteration maps characters or sounds from one script into another (e.g., Devanagari/Bengali to IAST).",
     "Transliteration preserves pronunciation or orthography without translating meaning.",
     ["SRC-SPEC-PAI"], "verified", 0.95, ["translation", "transliteration", "IAST", "অনুবাদ"]),
    ("LANG-002", "LANGUAGE", "TECHNICAL_WRITING", "Principles of clear technical writing",
     "Define terms upfront, use active precise verbs, separate facts from assumptions, order procedures sequentially, and include concrete examples.",
     "Avoid ambiguous pronouns, undefined acronyms, and unsupported certainty.",
     ["SRC-SPEC-PAI"], "reviewed", 0.9, ["technical writing", "clarity", "documentation"]),
    ("LANG-003", "LANGUAGE", "BENGALI", "Bengali script Unicode and conjuncts (Juktakkhor)",
     "Bengali script (Unicode block U+0980–U+09FF) is an abugida where consonants carry an inherent vowel modified by vowel signs (kar) and joined by virama/hasanta (্) into conjuncts (যুক্তাক্ষর).",
     "NFC Unicode normalization preserves canonical Bengali orthographic sequences during search and indexing.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["Bengali", "বাংলা", "যুক্তাক্ষর", "Unicode"]),

    # HEALTH_LITERACY
    ("HLTH-001", "HEALTH_LITERACY", "NUTRITION", "Macronutrients",
     "Carbohydrates, proteins, and fats are required in gram-scale daily quantities for energy, tissue repair (amino acids), and cellular/hormonal structure.",
     "Educational only — individual dietary needs depend on age, activity, and medical context.",
     ["SRC-WHO-HEALTH", "SRC-SPEC-PAI"], "verified", 0.93, ["macronutrients", "protein", "carbohydrates", "fats"]),
    ("HLTH-002", "HEALTH_LITERACY", "PHYSIOLOGY", "Energy balance",
     "Long-term body energy stores change with caloric intake relative to expenditure (basal metabolism, thermogenesis, and physical activity).",
     "Short-term scale fluctuations largely reflect water, glycogen, and digestive contents rather than fat/muscle tissue alone.",
     ["SRC-WHO-HEALTH", "SRC-SPEC-PAI"], "verified", 0.92, ["energy balance", "calories", "metabolism"]),
    ("HLTH-003", "HEALTH_LITERACY", "EXERCISE_SCIENCE", "Resistance training fundamentals",
     "Resistance training challenges muscles against external load using progressive overload, volume, intensity, rest, and recovery.",
     "Account for joint pain, technique, and medical clearance; educational only, not a personal prescription.",
     ["SRC-WHO-HEALTH", "SRC-SPEC-PAI"], "verified", 0.9, ["resistance training", "strength", "progressive overload"]),
    ("HLTH-004", "HEALTH_LITERACY", "SLEEP", "Sleep architecture and recovery",
     "Human sleep cycles roughly every 90 minutes through non-REM (light and slow-wave deep sleep) and REM stages, supporting memory, immune function, and tissue repair.",
     "Consistent sleep timing, dark cool environments, and reduced late caffeine support circadian alignment.",
     ["SRC-WHO-HEALTH"], "verified", 0.9, ["sleep", "REM", "circadian rhythm", "recovery"]),

    # FINANCE_LITERACY
    ("FIN-001", "FINANCE_LITERACY", "ECONOMICS", "Inflation and purchasing power",
     "Inflation is a sustained rise in the general price level of goods and services, eroding the purchasing power of nominal cash over time.",
     "Measured via baskets such as CPI; real return approximates nominal return minus inflation.",
     ["SRC-RBI-FIN", "SRC-SPEC-PAI"], "verified", 0.95, ["inflation", "purchasing power", "CPI", "মুদ্রাস্ফীতি"]),
    ("FIN-002", "FINANCE_LITERACY", "COMPOUNDING", "Compound growth formula",
     "For a single initial principal P and constant periodic rate r over n periods, future value is A = P * (1 + r)^n.",
     "Market investments fluctuate and do not compound at a constant guaranteed rate; the formula illustrates mechanics, not a forecast.",
     ["SRC-RBI-FIN", "SRC-SPEC-PAI"], "verified", 0.95, ["compounding", "compound interest", "চক্রবৃদ্ধি"]),
    ("FIN-003", "FINANCE_LITERACY", "INVESTING", "Diversification and risk",
     "Diversification spreads capital across uncorrelated or weakly correlated assets to reduce single-asset concentration risk.",
     "It reduces idiosyncratic risk but cannot eliminate systemic market-wide risk or guarantee profits.",
     ["SRC-RBI-FIN", "SRC-SPEC-PAI"], "verified", 0.93, ["diversification", "asset allocation", "risk"]),
    ("FIN-004", "FINANCE_LITERACY", "PLANNING", "Emergency fund principles",
     "Liquid, low-risk savings reserved for unexpected medical, family, or income disruptions so long-term assets are not sold under distress.",
     "Appropriate size depends on household expenses, income stability, dependents, and insurance coverage.",
     ["SRC-RBI-FIN", "SRC-SPEC-PAI"], "verified", 0.93, ["emergency fund", "liquidity", "savings"]),

    # CAREER_WORK
    ("CAR-001", "CAREER_WORK", "ENGINEERING_CAREERS", "Technical resumes and project impact",
     "Effective engineering resumes quantify outcomes, specify your exact technical ownership, and list verifiable systems, languages, and trade-offs.",
     "Prefer concrete metrics (latency, reliability, test coverage) over vague buzzwords.",
     ["SRC-SPEC-PAI"], "reviewed", 0.88, ["resume", "software engineer", "career"]),
    ("CAR-002", "CAREER_WORK", "PROJECT_MANAGEMENT", "Scope, risk, and milestone planning",
     "Software project planning breaks deliverables into testable milestones, identifies critical-path dependencies, and mitigates technical risks early.",
     "Incremental delivery with automated regression tests prevents late integration failures.",
     ["SRC-SPEC-PAI"], "reviewed", 0.88, ["project planning", "milestones", "risk management"]),

    # SOCIETY_CIVICS
    ("SOC-001", "SOCIETY_CIVICS", "CIVICS", "Constitution of India: Fundamental Rights",
     "Part III (Articles 12–35) of the Constitution of India guarantees Fundamental Rights including equality, freedom, protection against exploitation, and constitutional remedies.",
     "Enforceable by High Courts (Article 226) and the Supreme Court (Article 32), subject to reasonable constitutional restrictions.",
     ["SRC-CONST-IN"], "verified", 0.95, ["Constitution of India", "Fundamental Rights", "civics"]),
    ("SOC-002", "SOCIETY_CIVICS", "MEDIA_LITERACY", "Source verification and media literacy",
     "Evaluating claims requires checking primary sources, publication dates, author incentives, sample sizes, and whether independent evidence corroborates the headline.",
     "Distinguish primary evidence from commentary and viral summaries.",
     ["SRC-SPEC-PAI"], "reviewed", 0.9, ["media literacy", "fact checking", "source evaluation"]),

    # EVERYDAY_KNOWLEDGE
    ("LIFE-001", "EVERYDAY_KNOWLEDGE", "REASONING", "Fact, assumption, and interpretation",
     "A fact is directly supported by verifiable evidence; an assumption is tentatively accepted without proof; an interpretation proposes meaning.",
     "Keeping these three layers distinct improves personal, financial, and technical decision-making.",
     ["SRC-SPEC-PAI"], "verified", 0.92, ["fact", "assumption", "interpretation", "critical thinking"]),
    ("LIFE-002", "EVERYDAY_KNOWLEDGE", "DECISION_MAKING", "Decision matrix",
     "A decision matrix scores alternatives against weighted criteria to make trade-offs explicit and auditable.",
     "Numeric scores organize human judgment; they do not turn subjective weights into objective truth.",
     ["SRC-SPEC-PAI"], "verified", 0.9, ["decision matrix", "trade-offs", "criteria"]),
    ("LIFE-003", "EVERYDAY_KNOWLEDGE", "DIGITAL_SAFETY", "Digital hygiene and credential safety",
     "Use unique passwords via a password manager, enable multi-factor authentication (MFA), verify software checksums, and never store secrets in plaintext.",
     "Verify SHA-256 hashes before running downloaded installers.",
     ["SRC-NIST-CRYPTO"], "verified", 0.93, ["digital safety", "MFA", "password", "SHA-256"]),
]

GRAPH_RELATIONS = [
    ("CS-LANG-001", "IS_A", "CS-LANG-004", "Python supports Object-Oriented Programming"),
    ("CS-LANG-003", "RELATED_TO", "CS-LANG-001", "Both widely used in full-stack software development"),
    ("CS-NET-001", "CONTRASTS_WITH", "CS-NET-002", "TCP is connection-oriented & reliable; UDP is connectionless & minimal"),
    ("CS-DB-001", "REQUIRES", "CS-DB-003", "RDBMS integrity relies on ACID transactions"),
    ("CS-DB-001", "USED_FOR", "CS-DB-002", "Normalization structures relational tables"),
    ("CS-AI-001", "REQUIRES", "CS-DB-004", "RAG uses FTS5/BM25 lexical retrieval"),
    ("CS-AI-001", "REQUIRES", "CS-AI-002", "RAG can optionally use dense vector embeddings"),
    ("CS-AI-001", "CONTRASTS_WITH", "CS-SEC-002", "RAG systems must defend against prompt injection"),
    ("CS-AI-004", "USED_FOR", "CS-AI-003", "Transformer LLMs are quantized (GGUF Q4) for local CPU inference"),
    ("EDU-001", "RELATED_TO", "EDU-002", "Active recall paired with spaced repetition maximizes retention"),
    ("FIN-001", "CONTRASTS_WITH", "FIN-002", "Inflation erodes purchasing power while compounding grows nominal capital"),
    ("FIN-003", "RELATED_TO", "FIN-004", "Emergency funds prevent forced liquidation of diversified investments"),
]


def ensure_personal_ai_seeded(conn: sqlite3.Connection) -> dict:
    """Idempotently seed sources, curated knowledge records, and knowledge graph."""
    with conn:
        for sid, name, pub, stype, uri, rel, notes in SOURCES:
            conn.execute(
                """
                INSERT OR IGNORE INTO sources(
                    id, source_name, author_or_publisher, source_type, source_uri,
                    reliability_level, verification_notes, retrieved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, name, pub, stype, uri, rel, notes, utc_now_iso()),
            )

    jsonl_lines = []
    for rid, dom, cat, title, simp, tech, srcs, qual, conf, aliases in CORPUS_RECORDS:
        jsonl_lines.append(
            json.dumps(
                {
                    "id": rid,
                    "domain": dom,
                    "category": cat,
                    "title": title,
                    "canonical_text": f"{simp} {tech}".strip(),
                    "simple_explanation": simp,
                    "technical_explanation": tech,
                    "language": "en",
                    "quality_status": qual,
                    "confidence": conf,
                    "record_version": 1,
                    "source_ids": srcs,
                    "aliases": aliases,
                    "tags": [dom.lower(), cat.lower()],
                },
                ensure_ascii=False,
            )
        )

    import_res = import_jsonl_lines(conn, jsonl_lines)

    with conn:
        for src_id, rel_type, tgt_id, notes in GRAPH_RELATIONS:
            c_src = f"concept.{src_id}"
            c_tgt = f"concept.{tgt_id}"
            rel_id = f"rel.{src_id}.{rel_type}.{tgt_id}"
            conn.execute(
                """
                INSERT OR IGNORE INTO knowledge_relations(
                    id, source_concept_id, relation_type, target_concept_id, confidence, notes
                ) VALUES (?, ?, ?, ?, 0.9, ?)
                """,
                (rel_id, c_src, rel_type, c_tgt, notes),
            )

    return import_res
