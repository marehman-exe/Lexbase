import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from core.config import settings
from core.limiter import limiter
from core.providers import resolve_provider_name
from core.security import require_role
from db.session import get_db
from models.orm import (
    ChatHistory,
    Document,
    DocumentStatus,
    QueryLog,
    ResearchChat,
    ResearchMessage,
    ResearchPassage,
    User,
    UserRole,
)
from repositories.document_repo import DocumentRepository, _require_firm_id
from repositories.search_repo import SearchRepository
from services.embedding_service import embed_query
from services.generation_service import build_extractive_summary, generate_answer
from services.query_guard import is_off_topic
from services.research_chat_service import standalone_search_query

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/research/chats", tags=["research-chats"])
_CHAT_ROLES = (UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL)
_GENERATE_ROLES = (UserRole.LAWYER, UserRole.ASSOCIATE)
_MAX_PASSAGES = 10
_CHAT_SEARCH_LIMIT = 30

_CHAT_SEARCH_SQL = """
WITH search_terms AS (
    SELECT websearch_to_tsquery('simple', :query) AS terms
),
message_matches AS (
    SELECT
        c.id AS chat_id,
        c.title,
        m.id AS message_id,
        NULL::uuid AS passage_id,
        m.role AS message_role,
        CASE
            WHEN m.role = 'assistant' THEN (
                SELECT question.content
                FROM research_messages question
                WHERE question.id = m.reply_to_message_id
                  AND question.role = 'user'
            )
            ELSE (
                SELECT answer.content
                FROM research_messages answer
                WHERE answer.chat_id = m.chat_id
                  AND answer.reply_to_message_id = m.id
                  AND answer.role = 'assistant'
                ORDER BY answer.sequence DESC
                LIMIT 1
            )
        END AS context,
        CASE WHEN m.role = 'assistant' THEN 'user' ELSE 'assistant' END AS context_role,
        m.standalone_query,
        m.content,
        m.created_at AS matched_at,
        c.updated_at,
        'message'::text AS match_type,
        ts_rank(m.content_search, search_terms.terms) AS relevance
    FROM research_chats c
    JOIN research_messages m ON m.chat_id = c.id
    CROSS JOIN search_terms
    WHERE c.firm_id = :firm_id
      AND c.owner_user_id = :owner_user_id
      AND m.content_search @@ search_terms.terms
    ORDER BY relevance DESC, m.created_at DESC, m.id
    LIMIT :result_limit
),
passage_matches AS (
    SELECT
        c.id AS chat_id,
        c.title,
        m.id AS message_id,
        p.id AS passage_id,
        'assistant'::text AS message_role,
        question.content AS context,
        'user'::text AS context_role,
        NULL::text AS standalone_query,
        p.text AS content,
        p.created_at AS matched_at,
        c.updated_at,
        'passage'::text AS match_type,
        ts_rank(p.content_search, search_terms.terms) AS relevance
    FROM research_chats c
    JOIN research_messages m ON m.chat_id = c.id
    JOIN research_passages p ON p.message_id = m.id
    JOIN documents d ON d.id = p.document_id
    LEFT JOIN research_messages question
        ON question.id = m.reply_to_message_id AND question.role = 'user'
    CROSS JOIN search_terms
    WHERE c.firm_id = :firm_id
      AND c.owner_user_id = :owner_user_id
      AND d.firm_id = :firm_id
      AND d.status = 'ready'
      AND p.content_search @@ search_terms.terms
    ORDER BY relevance DESC, p.created_at DESC, p.id
    LIMIT :result_limit
),
title_matches AS (
    SELECT
        c.id AS chat_id,
        c.title,
        NULL::uuid AS message_id,
        NULL::uuid AS passage_id,
        NULL::text AS message_role,
        NULL::text AS context,
        NULL::text AS context_role,
        NULL::text AS standalone_query,
        first_question.content AS content,
        c.updated_at AS matched_at,
        c.updated_at,
        'title'::text AS match_type,
        ts_rank(c.title_search, search_terms.terms) AS relevance
    FROM research_chats c
    CROSS JOIN search_terms
    LEFT JOIN LATERAL (
        SELECT m.content
        FROM research_messages m
        WHERE m.chat_id = c.id AND m.role = 'user'
        ORDER BY m.sequence ASC
        LIMIT 1
    ) first_question ON TRUE
    WHERE c.firm_id = :firm_id
      AND c.owner_user_id = :owner_user_id
      AND c.title_search @@ search_terms.terms
      AND NOT EXISTS (
          SELECT 1
          FROM research_messages m
          CROSS JOIN search_terms message_terms
          WHERE m.chat_id = c.id
            AND m.content_search @@ message_terms.terms
      )
      AND NOT EXISTS (
          SELECT 1
          FROM research_passages p
          JOIN research_messages m ON m.id = p.message_id
          JOIN documents d ON d.id = p.document_id
          CROSS JOIN search_terms passage_terms
          WHERE m.chat_id = c.id
            AND d.firm_id = :firm_id
            AND d.status = 'ready'
            AND p.content_search @@ passage_terms.terms
      )
    ORDER BY relevance DESC, c.updated_at DESC, c.id
    LIMIT :result_limit
),
all_matches AS (
    SELECT * FROM message_matches
    UNION ALL
    SELECT * FROM passage_matches
    UNION ALL
    SELECT * FROM title_matches
)
SELECT
    chat_id,
    title,
    message_id,
    passage_id,
    message_role,
    context,
    context_role,
    standalone_query,
    content,
    matched_at,
    updated_at,
    match_type
FROM all_matches
ORDER BY relevance DESC, matched_at DESC, chat_id, message_id NULLS LAST, passage_id NULLS LAST
LIMIT :result_limit
"""


class CreateChatRequest(BaseModel):
    first_message: str = Field(..., min_length=1, max_length=500)
    scope_document_id: uuid.UUID | None = None


class CreateMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=500)


class UpdateChatRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    pinned: bool | None = None
    scope_document_id: uuid.UUID | None = None


class BranchChatRequest(BaseModel):
    source_message_id: uuid.UUID
    source_passage_id: uuid.UUID | None = None


class GenerateTurnRequest(BaseModel):
    provider: str | None = None


def _owned_chat(
    db: Session,
    chat_id: uuid.UUID,
    current_user: User,
    *,
    lock: bool = False,
) -> ResearchChat:
    firm_id = _require_firm_id(current_user.firm_id)
    query = db.query(ResearchChat).filter(
        ResearchChat.id == chat_id,
        ResearchChat.firm_id == firm_id,
        ResearchChat.owner_user_id == current_user.id,
    )
    if lock:
        query = query.with_for_update()
    chat = query.first()
    if chat is None:
        raise HTTPException(status_code=404, detail="Research chat not found")
    return chat


def _validate_scope(
    db: Session,
    firm_id: uuid.UUID,
    document_id: uuid.UUID | None,
) -> tuple[Document | None, str | None]:
    if document_id is None:
        return None, None
    document = DocumentRepository(db).get_document(firm_id, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Scoped document not found")
    if document.status != DocumentStatus.READY:
        raise HTTPException(status_code=409, detail="Scoped document is not ready")
    return document, document.original_filename


def _effective_provider(provider_hint: str | None) -> str:
    hint = (provider_hint or "").lower().strip()
    if hint == "online":
        requested_provider = settings.llm_provider
    elif hint == "local":
        requested_provider = "ollama"
    elif hint in ("groq", "openrouter", "ollama"):
        requested_provider = hint
    elif not hint:
        requested_provider = None
    else:
        raise HTTPException(status_code=400, detail="Unsupported LLM provider selection")

    try:
        return resolve_provider_name(requested_provider)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _chat_summary(db: Session, chat: ResearchChat) -> dict:
    first_message = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.role == "user",
        )
        .order_by(ResearchMessage.sequence.asc())
        .first()
    )
    return {
        "id": str(chat.id),
        "title": chat.title,
        "pinned": chat.pinned,
        "scope_document_id": str(chat.scope_document_id) if chat.scope_document_id else None,
        "scope_document_name": chat.scope_document_name,
        "parent_chat_id": str(chat.parent_chat_id) if chat.parent_chat_id else None,
        "parent_message_id": str(chat.parent_message_id) if chat.parent_message_id else None,
        "parent_title_snapshot": chat.parent_title_snapshot,
        "first_message": first_message.content if first_message else None,
        "created_at": chat.created_at.isoformat(),
        "updated_at": chat.updated_at.isoformat(),
    }


def _passage_dict(row: ResearchPassage) -> dict:
    return {
        "id": str(row.id),
        "document_id": str(row.document_id),
        "chunk_id": str(row.chunk_id) if row.chunk_id else None,
        "filename": row.filename,
        "page_number": row.page_number,
        "text": row.text,
        "score": row.score,
    }


def _message_dict(db: Session, message: ResearchMessage, firm_id: uuid.UUID) -> dict:
    passage_rows = (
        db.query(ResearchPassage)
        .join(Document, Document.id == ResearchPassage.document_id)
        .filter(
            ResearchPassage.message_id == message.id,
            Document.firm_id == firm_id,
            Document.status == DocumentStatus.READY,
        )
        .order_by(ResearchPassage.score.desc(), ResearchPassage.page_number.asc())
        .all()
    )
    passages_by_key = {
        (
            str(row.document_id),
            row.page_number,
            row.text,
        ): row
        for row in passage_rows
    }
    generation_snapshot = message.generation_snapshot
    cited_passages = (
        generation_snapshot.get("passages", [])
        if isinstance(generation_snapshot, dict)
        else []
    )
    answer_passages = []
    if isinstance(cited_passages, list):
        for cited in cited_passages:
            if not isinstance(cited, dict):
                continue
            row = passages_by_key.get(
                (
                    str(cited.get("document_id", "")),
                    cited.get("page_number"),
                    cited.get("text"),
                )
            )
            if row is not None:
                answer_passages.append(_passage_dict(row))
    return {
        "id": str(message.id),
        "sequence": message.sequence,
        "role": message.role,
        "content": message.content,
        "standalone_query": message.standalone_query,
        "status": message.status,
        "reply_to_message_id": str(message.reply_to_message_id) if message.reply_to_message_id else None,
        "created_at": message.created_at.isoformat(),
        "passages": [_passage_dict(row) for row in passage_rows],
        "answer_passages": answer_passages,
    }


def _chat_detail(db: Session, chat: ResearchChat) -> dict:
    firm_id = _require_firm_id(chat.firm_id)
    messages = (
        db.query(ResearchMessage)
        .filter(ResearchMessage.chat_id == chat.id)
        .order_by(ResearchMessage.sequence.asc())
        .all()
    )
    scope_exists = True
    if chat.scope_document_id:
        scope_exists = (
            db.query(Document.id)
            .filter(
                Document.id == chat.scope_document_id,
                Document.firm_id == firm_id,
                Document.status == DocumentStatus.READY,
            )
            .first()
            is not None
        )
    return {
        "chat": {**_chat_summary(db, chat), "scope_available": scope_exists},
        "messages": [_message_dict(db, message, firm_id) for message in messages],
    }


def _next_sequence(db: Session, chat_id: uuid.UUID) -> int:
    current = (
        db.query(func.max(ResearchMessage.sequence))
        .filter(ResearchMessage.chat_id == chat_id)
        .scalar()
    )
    return int(current or 0) + 1


def _new_user_message(db: Session, chat: ResearchChat, content: str) -> ResearchMessage:
    message = ResearchMessage(
        id=uuid.uuid4(),
        chat_id=chat.id,
        sequence=_next_sequence(db, chat.id),
        role="user",
        content=content.strip(),
        status="pending",
    )
    db.add(message)
    chat.updated_at = datetime.now(timezone.utc)
    db.flush()
    return message


def _ordered_messages(db: Session, chat_id: uuid.UUID) -> list[ResearchMessage]:
    return (
        db.query(ResearchMessage)
        .filter(ResearchMessage.chat_id == chat_id)
        .order_by(ResearchMessage.sequence.asc())
        .all()
    )


def _require_prior_turns_complete(
    db: Session,
    chat: ResearchChat,
    user_message: ResearchMessage,
) -> None:
    incomplete = (
        db.query(ResearchMessage.id)
        .filter(
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.sequence < user_message.sequence,
            ResearchMessage.status != "complete",
        )
        .first()
    )
    if incomplete is not None:
        raise HTTPException(
            status_code=409,
            detail="Complete or retry the previous turn before continuing this chat",
        )


def _copy_messages(
    db: Session,
    source_chat: ResearchChat,
    target_chat: ResearchChat,
    through_sequence: int | None = None,
) -> dict[uuid.UUID, uuid.UUID]:
    source_messages = _ordered_messages(db, source_chat.id)
    if through_sequence is not None:
        source_messages = [item for item in source_messages if item.sequence <= through_sequence]
    message_ids = {item.id: uuid.uuid4() for item in source_messages}

    for new_sequence, source in enumerate(source_messages, start=1):
        cloned = ResearchMessage(
            id=message_ids[source.id],
            chat_id=target_chat.id,
            sequence=new_sequence,
            role=source.role,
            content=source.content,
            standalone_query=source.standalone_query,
            status=source.status,
            reply_to_message_id=message_ids.get(source.reply_to_message_id),
            search_snapshot=source.search_snapshot,
            generation_snapshot=source.generation_snapshot,
            created_at=source.created_at,
        )
        db.add(cloned)

        source_passages = (
            db.query(ResearchPassage)
            .join(Document, Document.id == ResearchPassage.document_id)
            .filter(
                ResearchPassage.message_id == source.id,
                Document.firm_id == source_chat.firm_id,
                Document.status == DocumentStatus.READY,
            )
            .all()
        )
        for passage in source_passages:
            db.add(
                ResearchPassage(
                    id=uuid.uuid4(),
                    message_id=cloned.id,
                    document_id=passage.document_id,
                    chunk_id=passage.chunk_id,
                    filename=passage.filename,
                    page_number=passage.page_number,
                    text=passage.text,
                    score=passage.score,
                )
            )
    return message_ids


@router.get("")
def list_chats(
    sort: Literal["recent", "newest", "oldest", "name"] = Query(default="recent"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    firm_id = _require_firm_id(current_user.firm_id)
    query = db.query(ResearchChat).filter(
        ResearchChat.firm_id == firm_id,
        ResearchChat.owner_user_id == current_user.id,
    )
    sort_columns = {
        "recent": ResearchChat.updated_at.desc(),
        "newest": ResearchChat.created_at.desc(),
        "oldest": ResearchChat.created_at.asc(),
        "name": func.lower(ResearchChat.title).asc(),
    }
    chats = query.order_by(
        ResearchChat.pinned.desc(),
        sort_columns[sort],
        ResearchChat.id.asc(),
    ).all()
    return [_chat_summary(db, chat) for chat in chats]


@router.post("", status_code=201)
def create_chat(
    body: CreateChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    firm_id = _require_firm_id(current_user.firm_id)
    document, document_name = _validate_scope(db, firm_id, body.scope_document_id)
    content = body.first_message.strip()
    if not content:
        raise HTTPException(status_code=422, detail="First message cannot be empty")
    chat = ResearchChat(
        id=uuid.uuid4(),
        firm_id=firm_id,
        owner_user_id=current_user.id,
        title=(content[:197] + "...") if len(content) > 200 else content,
        scope_document_id=document.id if document else None,
        scope_document_name=document_name,
    )
    db.add(chat)
    db.flush()
    message = _new_user_message(db, chat, content)
    db.commit()
    db.refresh(chat)
    db.refresh(message)
    return {"chat": _chat_summary(db, chat), "message": _message_dict(db, message, firm_id)}


@router.get("/library")
def search_document_library(
    q: str = Query(default="", max_length=255),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    firm_id = _require_firm_id(current_user.firm_id)
    query = db.query(Document).filter(
        Document.firm_id == firm_id,
        Document.status == DocumentStatus.READY,
    )
    if q.strip():
        query = query.filter(Document.original_filename.ilike(f"%{q.strip()}%"))
    documents = query.order_by(Document.original_filename.asc()).limit(100).all()
    return [
        {
            "id": str(document.id),
            "filename": document.original_filename,
            "page_count": document.page_count,
            "created_at": document.created_at.isoformat(),
        }
        for document in documents
    ]


def _chat_search_snippet(value: str | None, query: str, limit: int = 320) -> str:
    content = " ".join((value or "").split())
    if len(content) <= limit:
        return content

    terms = re.findall(r"[\w'-]+", query, flags=re.UNICODE)
    matches = [
        position
        for term in terms
        if (position := content.casefold().find(term.casefold())) >= 0
    ]
    start = max(0, (min(matches) if matches else 0) - limit // 4)
    end = min(len(content), start + limit)
    snippet = content[start:end].strip()
    return f"{'...' if start else ''}{snippet}{'...' if end < len(content) else ''}"


@router.get("/search")
def search_chats(
    q: str = Query(..., min_length=1, max_length=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    query = q.strip()
    if not query:
        return {"results": []}

    firm_id = _require_firm_id(current_user.firm_id)
    rows = db.execute(
        text(_CHAT_SEARCH_SQL),
        {
            "query": query,
            "firm_id": str(firm_id),
            "owner_user_id": str(current_user.id),
            "result_limit": _CHAT_SEARCH_LIMIT,
        },
    ).mappings().all()

    def isoformat(value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    return {
        "results": [
            {
                "chat_id": str(row["chat_id"]),
                "title": row["title"],
                "message_id": str(row["message_id"]) if row["message_id"] else None,
                "passage_id": str(row["passage_id"]) if row["passage_id"] else None,
                "message_role": row["message_role"],
                "context_role": row["context_role"],
                "standalone_query": row["standalone_query"],
                "snippet": _chat_search_snippet(row["content"], query),
                "context": _chat_search_snippet(row["context"], query, limit=180),
                "match_type": row["match_type"],
                "matched_at": isoformat(row["matched_at"]),
                "updated_at": isoformat(row["updated_at"]),
            }
            for row in rows
        ]
    }


@router.get("/{chat_id}")
def get_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    return _chat_detail(db, _owned_chat(db, chat_id, current_user))


@router.post("/{chat_id}/messages", status_code=201)
def create_message(
    chat_id: uuid.UUID,
    body: CreateMessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    chat = _owned_chat(db, chat_id, current_user, lock=True)
    _validate_scope(db, chat.firm_id, chat.scope_document_id)
    content = body.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="Message cannot be empty")
    message = _new_user_message(db, chat, content)
    db.commit()
    db.refresh(message)
    return _message_dict(db, message, chat.firm_id)


async def _process_user_message(
    db: Session,
    chat: ResearchChat,
    user_message: ResearchMessage,
    current_user: User,
    provider: str | None,
    response_message: ResearchMessage | None = None,
) -> ResearchMessage:
    started = time.monotonic()
    prior_messages = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.sequence < user_message.sequence,
        )
        .order_by(ResearchMessage.sequence.desc())
        .limit(8)
        .all()
    )[::-1]
    standalone_query = standalone_search_query(user_message.content or "", prior_messages)

    raw_results: list[dict] = []
    too_short = len(standalone_query.split()) < settings.min_query_words
    off_topic, _ = is_off_topic(standalone_query)
    if not too_short and not off_topic:
        document_id = None
        if chat.scope_document_id:
            document, _ = _validate_scope(db, chat.firm_id, chat.scope_document_id)
            document_id = document.id if document else None
        raw_results = SearchRepository(db).hybrid_search(
            firm_id=chat.firm_id,
            query_vector=embed_query(standalone_query),
            query_text=standalone_query,
            top_n=_MAX_PASSAGES,
            relevance_floor=settings.relevance_floor,
            document_id=document_id,
        )

    retrieved_passages = [
        {
            "text": row["text"],
            "filename": row["filename"],
            "page_number": row["page_number"],
            "document_id": str(row["document_id"]),
            "chunk_id": str(row["chunk_id"]),
        }
        for row in raw_results
    ]
    search_snapshot = {
        "query": standalone_query,
        "original_query": user_message.content,
        "total": len(retrieved_passages),
        "no_results": not retrieved_passages,
        "results": [
            {
                **passage,
                "score": round(float(raw_results[index].get("similarity", 0.0)) * 100, 1),
            }
            for index, passage in enumerate(retrieved_passages)
        ],
    }

    generation_snapshot = None
    answer = None
    refused = not retrieved_passages
    did_generate = False
    effective_provider = ""
    if current_user.role in _GENERATE_ROLES and retrieved_passages:
        effective_provider = _effective_provider(provider)
        did_generate = effective_provider != "disabled"
        passages_for_answer = retrieved_passages[:5]
        if effective_provider == "disabled":
            answer = build_extractive_summary(standalone_query, passages_for_answer)
            fallback = True
            refused = answer.startswith("The provided documents do not contain sufficient information")
        else:
            generated = await generate_answer(
                standalone_query,
                passages_for_answer,
                provider_override=effective_provider,
            )
            answer = generated["answer"]
            fallback = generated["fallback"]
            refused = generated["refused"]
        generation_snapshot = {
            "answer": answer,
            "refused": refused,
            "fallback": fallback,
            "provider_used": effective_provider,
            "passages": passages_for_answer,
        }

    if response_message is None:
        response_message = ResearchMessage(
            id=uuid.uuid4(),
            chat_id=chat.id,
            sequence=_next_sequence(db, chat.id),
            role="assistant",
        )
        db.add(response_message)
    else:
        db.query(ResearchPassage).filter(
            ResearchPassage.message_id == response_message.id
        ).delete(synchronize_session=False)

    response_message.content = answer
    response_message.standalone_query = standalone_query
    response_message.status = "complete"
    response_message.reply_to_message_id = user_message.id
    response_message.search_snapshot = search_snapshot
    response_message.generation_snapshot = generation_snapshot

    for index, row in enumerate(raw_results):
        db.add(
            ResearchPassage(
                id=uuid.uuid4(),
                message_id=response_message.id,
                document_id=row["document_id"],
                chunk_id=row["chunk_id"],
                filename=row["filename"],
                page_number=row["page_number"],
                text=row["text"],
                score=float(row.get("similarity", 0.0)) * 100,
            )
        )

    user_message.status = "complete"
    chat.updated_at = datetime.now(timezone.utc)
    db.add(
        QueryLog(
            firm_id=chat.firm_id,
            user_id=current_user.id,
            query_text=standalone_query,
            result_count=len(retrieved_passages),
            top_score=float(raw_results[0].get("similarity", 0.0)) if raw_results else None,
            generation_ran=did_generate,
            was_refused=refused,
            refusal_reason="no passages above relevance floor" if not retrieved_passages else None,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
    )
    db.commit()
    db.refresh(response_message)
    return response_message


@router.post("/{chat_id}/messages/{message_id}/run")
@limiter.limit("10/minute")
async def run_message(
    request: Request,
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    body: GenerateTurnRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    chat = _owned_chat(db, chat_id, current_user, lock=True)
    user_message = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.id == message_id,
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.role == "user",
        )
        .first()
    )
    if user_message is None:
        raise HTTPException(status_code=404, detail="User message not found")
    if user_message.status == "processing":
        raise HTTPException(status_code=409, detail="This research turn is already processing")
    _require_prior_turns_complete(db, chat, user_message)
    existing_response = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.reply_to_message_id == user_message.id,
            ResearchMessage.role == "assistant",
        )
        .order_by(ResearchMessage.sequence.desc())
        .first()
    )
    if existing_response and existing_response.status == "complete":
        return _message_dict(db, existing_response, chat.firm_id)
    if existing_response and existing_response.status == "processing":
        raise HTTPException(status_code=409, detail="This response is already processing")
    if chat.scope_document_id:
        _validate_scope(db, chat.firm_id, chat.scope_document_id)
    user_message.status = "processing"
    db.commit()
    try:
        response_message = await _process_user_message(
            db,
            chat,
            user_message,
            current_user,
            body.provider,
            existing_response,
        )
    except Exception:
        db.rollback()
        user_message.status = "failed"
        if existing_response:
            existing_response.status = "failed"
        db.commit()
        raise
    return _message_dict(db, response_message, chat.firm_id)


@router.patch("/{chat_id}")
def update_chat(
    chat_id: uuid.UUID,
    body: UpdateChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    chat = _owned_chat(db, chat_id, current_user, lock=True)
    if "title" in body.model_fields_set:
        title = (body.title or "").strip()
        if not title:
            raise HTTPException(status_code=422, detail="Chat title cannot be empty")
        chat.title = title[:200]
    if body.pinned is not None:
        chat.pinned = body.pinned
    if "scope_document_id" in body.model_fields_set:
        document, document_name = _validate_scope(
            db,
            chat.firm_id,
            body.scope_document_id,
        )
        chat.scope_document_id = document.id if document else None
        chat.scope_document_name = document_name
    chat.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(chat)
    return _chat_summary(db, chat)


@router.delete("/{chat_id}", status_code=204)
def delete_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    chat = _owned_chat(db, chat_id, current_user, lock=True)
    db.delete(chat)
    db.commit()
    return Response(status_code=204)


@router.post("/{chat_id}/branches", status_code=201)
def branch_chat(
    chat_id: uuid.UUID,
    body: BranchChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    parent = _owned_chat(db, chat_id, current_user)
    source_message = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.id == body.source_message_id,
            ResearchMessage.chat_id == parent.id,
            ResearchMessage.role == "assistant",
        )
        .first()
    )
    if source_message is None:
        raise HTTPException(status_code=404, detail="Source response not found")
    if source_message.status != "complete":
        raise HTTPException(status_code=409, detail="Only completed responses can be branched")

    source_passage = None
    scope_document_id = parent.scope_document_id
    scope_document_name = parent.scope_document_name
    if body.source_passage_id:
        source_passage = (
            db.query(ResearchPassage)
            .join(Document, Document.id == ResearchPassage.document_id)
            .filter(
                ResearchPassage.id == body.source_passage_id,
                ResearchPassage.message_id == source_message.id,
                Document.firm_id == parent.firm_id,
                Document.status == DocumentStatus.READY,
            )
            .first()
        )
        if source_passage is None:
            raise HTTPException(status_code=404, detail="Source passage not found")
        source_document = DocumentRepository(db).get_document(
            parent.firm_id,
            source_passage.document_id,
        )
        if source_document is None or source_document.status != DocumentStatus.READY:
            raise HTTPException(status_code=409, detail="Source document is no longer ready")
        scope_document_id = source_document.id
        scope_document_name = source_document.original_filename

    branch = ResearchChat(
        id=uuid.uuid4(),
        firm_id=parent.firm_id,
        owner_user_id=parent.owner_user_id,
        title=f"Branch: {parent.title}"[:200],
        scope_document_id=scope_document_id,
        scope_document_name=scope_document_name,
        parent_chat_id=parent.id,
        parent_message_id=source_message.id,
        source_passage_id=source_passage.id if source_passage else None,
        parent_title_snapshot=parent.title,
    )
    db.add(branch)
    db.flush()
    _copy_messages(db, parent, branch, source_message.sequence)
    db.commit()
    db.refresh(branch)
    return _chat_detail(db, branch)


@router.post("/{chat_id}/duplicate", status_code=201)
def duplicate_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    source = _owned_chat(db, chat_id, current_user)
    duplicate = ResearchChat(
        id=uuid.uuid4(),
        firm_id=source.firm_id,
        owner_user_id=source.owner_user_id,
        title=f"Copy of {source.title}"[:200],
        scope_document_id=source.scope_document_id,
        scope_document_name=source.scope_document_name,
    )
    db.add(duplicate)
    db.flush()
    _copy_messages(db, source, duplicate)
    db.commit()
    db.refresh(duplicate)
    return _chat_detail(db, duplicate)


@router.post("/{chat_id}/messages/{message_id}/regenerate")
@limiter.limit("10/minute")
async def regenerate_response(
    request: Request,
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    body: GenerateTurnRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_GENERATE_ROLES)),
):
    chat = _owned_chat(db, chat_id, current_user, lock=True)
    response_message = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.id == message_id,
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.role == "assistant",
        )
        .first()
    )
    if response_message is None or response_message.reply_to_message_id is None:
        raise HTTPException(status_code=404, detail="Response not found")
    if response_message.status == "processing":
        raise HTTPException(status_code=409, detail="This response is already processing")
    user_message = (
        db.query(ResearchMessage)
        .filter(
            ResearchMessage.id == response_message.reply_to_message_id,
            ResearchMessage.chat_id == chat.id,
            ResearchMessage.role == "user",
        )
        .first()
    )
    if user_message is None:
        raise HTTPException(status_code=404, detail="Source question not found")
    if chat.scope_document_id:
        _validate_scope(db, chat.firm_id, chat.scope_document_id)
    response_message.status = "processing"
    db.commit()
    try:
        updated = await _process_user_message(
            db,
            chat,
            user_message,
            current_user,
            body.provider,
            response_message,
        )
    except Exception:
        db.rollback()
        response_message.status = "failed"
        db.commit()
        raise
    return _message_dict(db, updated, chat.firm_id)


@router.get("/{chat_id}/export", response_class=PlainTextResponse)
def export_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*_CHAT_ROLES)),
):
    chat = _owned_chat(db, chat_id, current_user)
    detail = _chat_detail(db, chat)
    lines = [f"# {chat.title}", ""]
    if chat.parent_title_snapshot:
        lines.extend([f"Branched from: {chat.parent_title_snapshot}", ""])
    if chat.scope_document_name:
        lines.extend([f"Document scope: {chat.scope_document_name}", ""])
    for message in detail["messages"]:
        if message["role"] == "user":
            lines.extend([f"## Research question", message["content"] or "", ""])
            continue
        if message["content"]:
            lines.extend(["## Answer", message["content"], ""])
        for passage in message["passages"]:
            lines.extend(
                [
                    f"> {passage['filename']}, p.{passage['page_number']}",
                    f"> {passage['text']}",
                    "",
                ]
            )
    return PlainTextResponse(
        "\n".join(lines),
        headers={"Content-Disposition": f'attachment; filename="{chat.id}.md"'},
    )
