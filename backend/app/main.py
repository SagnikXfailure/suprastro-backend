"""FastAPI Application Entrypoint for Bharat Jyotisha."""
from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api import assistant, auth, charts, knowledge, panchanga, personal_ai, regional, system
from app.astronomy.ephemeris import validate_ephemeris_startup
from app.config import APP_VERSION, AUTH_TOKEN, WEB_MODE, WEB_ORIGINS
from app.db.database import engine
from app.db.migrations import run_migrations
from app.engines.local_ai import AI_RUNTIME
from app.engines.varga import sync_varga_implementation_status
from app.importer.bengal_seed import ensure_bengal_knowledge_seeded
from app.importer.knowledge_expansion import ensure_knowledge_expansion
from app.importer.service import ensure_baseline_imported
from app.personal_ai.corpus_seed import ensure_personal_ai_seeded
from app.personal_ai.db import connect_personal_ai, run_personal_ai_migrations


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_ephemeris_startup()
    run_migrations(engine)
    with Session(engine) as session:
        ensure_baseline_imported(session)
        ensure_bengal_knowledge_seeded(session)
        ensure_knowledge_expansion(session)
        sync_varga_implementation_status(session)
    run_personal_ai_migrations()
    pai_conn = connect_personal_ai()
    try:
        ensure_personal_ai_seeded(pai_conn)
    finally:
        pai_conn.close()
    yield
    AI_RUNTIME.unload_model()


app = FastAPI(
    title="Bharat Jyotisha API",
    version=APP_VERSION,
    description="Local-first Indian Jyotisha Knowledge Base & Astronomical Calculation Engine",
    lifespan=lifespan,
)

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    *(WEB_ORIGINS if WEB_MODE else []),
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Bharat-Jyotisha-Token"],
)

_WEB_BLOCKED_EXACT = {
    "/api/assistant/load",
    "/api/assistant/unload",
    "/api/assistant/configure",
    "/api/assistant/cancel",
    "/api/knowledge/import/txt",
}


def _is_blocked_in_web_mode(method: str, path: str) -> bool:
    if path in _WEB_BLOCKED_EXACT:
        return True
    if path.startswith("/api/knowledge/entries") and method in {"POST", "PUT", "DELETE"}:
        return True
    if path.startswith("/api/personal-ai/") and method in {"POST", "PUT", "DELETE"}:
        return path != "/api/personal-ai/ask"
    return False


@app.middleware("http")
async def verify_session_token(request: Request, call_next):
    if WEB_MODE and request.method != "OPTIONS" and _is_blocked_in_web_mode(request.method, request.url.path):
        return JSONResponse(
            status_code=403,
            content={"detail": "Endpoint disabled in public web mode for privacy and host safety."},
        )
    if AUTH_TOKEN and request.method != "OPTIONS" and request.url.path != "/api/system/health":
        header_tok = request.headers.get("X-Bharat-Jyotisha-Token")
        query_tok = request.query_params.get("token")
        if header_tok != AUTH_TOKEN and query_tok != AUTH_TOKEN:
            return JSONResponse(status_code=401, content={"detail": "Unauthorized local session"})
    return await call_next(request)


app.include_router(auth.router)
app.include_router(knowledge.router)
app.include_router(charts.router)
app.include_router(panchanga.router)
app.include_router(system.router)
app.include_router(regional.router, prefix="/api")
app.include_router(assistant.router)
app.include_router(personal_ai.router)


@app.get("/health")
def container_health():
    from app.db.database import SessionLocal
    with SessionLocal() as db:
        res = system.health(db)
        if res.get("status") != "ok":
            return JSONResponse(status_code=503, content=res)
        return res
