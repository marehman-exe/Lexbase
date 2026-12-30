# generate.py — POST /generate: role-checked, grounded generation endpoint

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.config import settings
from core.limiter import limiter
from core.providers import resolve_provider_name
from core.security import require_role
from db.session import get_db
from models.orm import QueryLog, User, UserRole
from repositories.search_repo import SearchRepository
from services.embedding_service import embed_query
from services.generation_service import build_extractive_summary, generate_answer
from services.query_guard import is_off_topic

router = APIRouter(prefix="/generate", tags=["generate"])

_MAX_QUERY_LEN = 500

DISCLAIMER = (
    "⚠️ This summary is a research aid generated from your uploaded documents. "
    "It is not legal advice. Verify all citations before relying on this output."
)


class GenerateRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=_MAX_QUERY_LEN)
    provider: str | None = None


class GenerateResponse(BaseModel):
    answer: str | None
    refused: bool
    fallback: bool
    disclaimer: str
    passages: list[dict]
    provider_used: str = ""


@router.post("", response_model=GenerateResponse)
@limiter.limit("10/minute")
async def generate(
    request: Request,
    body: GenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(
        UserRole.LAWYER, UserRole.ASSOCIATE,
    )),
):
    """
    Embed query -> hybrid search -> generate grounded answer -> validate citations.
    Paralegal and Super Admin are refused at the dependency level.
    """
    start = time.monotonic()
    query_text = body.query.strip()

    if len(query_text.split()) < settings.min_query_words:
        return GenerateResponse(
            answer=None,
            refused=True,
            fallback=False,
            disclaimer=DISCLAIMER,
            passages=[],
        )

    off_topic, _ = is_off_topic(query_text)
    if off_topic:
        return GenerateResponse(
            answer=None,
            refused=True,
            fallback=False,
            disclaimer=DISCLAIMER,
            passages=[],
        )

    _provider_hint = (body.provider or "").lower().strip()
    if _provider_hint == "online":
        requested_provider = settings.llm_provider
    elif _provider_hint == "local":
        requested_provider = "ollama"
    elif _provider_hint in ("groq", "openrouter", "ollama"):
        requested_provider = _provider_hint
    elif not _provider_hint:
        requested_provider = None
    else:
        raise HTTPException(status_code=400, detail="Unsupported LLM provider selection")

    try:
        effective_provider = resolve_provider_name(requested_provider)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    query_vector = embed_query(query_text)
    repo = SearchRepository(db)
    raw_results = repo.hybrid_search(
        firm_id=current_user.firm_id,
        query_vector=query_vector,
        query_text=query_text,
        top_n=10,
        relevance_floor=settings.relevance_floor,
    )

    if not raw_results:
        latency_ms = int((time.monotonic() - start) * 1000)
        log = QueryLog(
            firm_id=current_user.firm_id,
            user_id=current_user.id,
            query_text=query_text,
            result_count=0,
            top_score=None,
            generation_ran=False,
            was_refused=True,
            refusal_reason="no passages above relevance floor",
            latency_ms=latency_ms,
        )
        db.add(log)
        db.commit()
        return GenerateResponse(
            answer=None,
            refused=True,
            fallback=False,
            disclaimer=DISCLAIMER,
            passages=[],
            provider_used=effective_provider,
        )

    passages = [
        {
            "text": r["text"],
            "filename": r["filename"],
            "page_number": r["page_number"],
            "document_id": str(r["document_id"]),
            "chunk_id": str(r["chunk_id"]),
        }
        for r in raw_results[:5]
    ]

    if effective_provider == "disabled":
        return GenerateResponse(
            answer=build_extractive_summary(query_text, passages),
            refused=False,
            fallback=True,
            disclaimer="⚠️ AI generation is disabled. This source-excerpt summary is not AI-generated.",
            passages=passages,
            provider_used="disabled",
        )

    result = await generate_answer(query_text, passages, provider_override=effective_provider)
    latency_ms = int((time.monotonic() - start) * 1000)

    log = QueryLog(
        firm_id=current_user.firm_id,
        user_id=current_user.id,
        query_text=query_text,
        result_count=len(passages),
        top_score=float(raw_results[0].get("similarity", 0)) if raw_results else None,
        generation_ran=True,
        was_refused=result["refused"],
        refusal_reason=(
            "model_refused"
            if result["refused"]
            else ("generation_fallback" if result["fallback"] else None)
        ),
        latency_ms=latency_ms,
    )
    db.add(log)
    db.commit()

    return GenerateResponse(
        answer=result["answer"],
        refused=result["refused"],
        fallback=result["fallback"],
        disclaimer=(
            "⚠️ This is a source-excerpt summary, not an AI-generated answer. "
            "It is not legal advice. Verify all citations before relying on it."
            if result["fallback"]
            else DISCLAIMER
        ),
        passages=passages,
        provider_used=effective_provider,
    )
