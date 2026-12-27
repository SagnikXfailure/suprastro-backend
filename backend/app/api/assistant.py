"""Knowledge Assistant, Grounded RAG, and Lazy Local AI Management API."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.engines.local_ai import AI_RUNTIME, answer_question_grounded

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class AskRequest(BaseModel):
    question: str
    mode: str = "simple"
    region_code: str = ""
    use_ai: bool = False


class AIConfigRequest(BaseModel):
    enabled: bool | None = None
    threads: int | None = None
    context_size: int | None = None
    filename: str | None = None


@router.get("/status")
def assistant_status():
    return AI_RUNTIME.get_status()


@router.post("/configure")
def configure_ai(req: AIConfigRequest):
    return AI_RUNTIME.configure(enabled=req.enabled, threads=req.threads, context_size=req.context_size)


@router.post("/load")
def load_ai_model(req: AIConfigRequest):
    return AI_RUNTIME.load_model(filename=req.filename)


@router.post("/unload")
def unload_ai_model():
    return AI_RUNTIME.unload_model()


@router.post("/cancel")
def cancel_ai_inference():
    return AI_RUNTIME.cancel_inference()


@router.post("/ask")
def ask_assistant(req: AskRequest, db: Session = Depends(get_db)):
    return answer_question_grounded(
        db,
        question=req.question,
        mode=req.mode,
        region_code=req.region_code,
        use_ai=req.use_ai,
    )
