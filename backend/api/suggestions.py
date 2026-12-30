# suggestions.py — GET /suggestions: return keyphrases for the current firm

# Import FastAPI tools for routing and dependency injection
import re
from uuid import UUID

from fastapi import APIRouter, Depends
# Import Pydantic for defining the response data shape
from pydantic import BaseModel
# Import the SQLAlchemy session type for database operations
from sqlalchemy.orm import Session

# Import the role-checking dependency to restrict access by user role
from core.security import require_role
# Import the database session dependency
from db.session import get_db
# Import ORM models used in the query and role check
from models.orm import Chunk, Document, DocumentStatus, SuggestedQuery, User, UserRole
from services.suggestion_service import _question_for_phrase, _questions_from_document

# Create the suggestions router — all routes here will be prefixed with /suggestions
router = APIRouter(prefix="/suggestions", tags=["suggestions"])

# Maximum number of suggestion chips returned to the client in one request
_MAX_RESULTS = 12
_FALLBACK_CHUNK_LIMIT = 500


def _suggestion_key(question: str) -> str:
    normalized = re.sub(
        r"\bcrp\s+\d{1,5}/\d{2,4}\b",
        "crp citation",
        question.casefold(),
    )
    return normalized


# Shape of a single suggestion item returned in the response list
class SuggestionOut(BaseModel):
    query_text: str


# Suggestions endpoint — returns up to 12 questions grounded in indexed firm documents
@router.get("", response_model=list[SuggestionOut])
def get_suggestions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(
        UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL,
        # SUPER_ADMIN excluded — no firm, no knowledge base
    )),
):
    """
    Return up to 12 distinct questions extracted from this firm's indexed
    documents. Stored questions are ordered by recency, with indexed text used
    to fill gaps for older documents that predate suggestion generation.
    Results are scoped strictly to the current user's firm_id from the JWT.

    Legacy stored phrases are converted to concise questions when possible;
    numeric/OCR noise and topics without enough context are excluded.
    """
    # Fetch more rows than needed so filtering still leaves enough valid suggestions
    rows = (
        db.query(SuggestedQuery.query_text)
        .filter(SuggestedQuery.firm_id == current_user.firm_id)
        .order_by(SuggestedQuery.created_at.desc())
        .limit(_MAX_RESULTS * 16)   # allow template deduplication to retain variety
        .all()
    )

    # Deduplicate while preserving order (case-insensitive).
    # Also filter out phrases that would fail the search guard:
    #   • fewer than 3 words  → "Query too short"
    #   • off-topic domain    → search returns no_results immediately
    # Track which phrases we have already added (lowercased) to avoid duplicates
    seen: set[str] = set()
    result: list[SuggestionOut] = []
    for (text,) in rows:
        # Stop once we have collected enough suggestions to show
        if len(result) >= _MAX_RESULTS:
            break
        question = _question_for_phrase(text)
        if not question:
            continue
        # Skip duplicate phrases that already appear in the result list
        key = _suggestion_key(question)
        if key not in seen:
            seen.add(key)
            result.append(SuggestionOut(query_text=question))

    if len(result) < 4:
        # Older indexed documents may predate persisted suggestion generation.
        # Derive only questions supported by their firm-scoped indexed text.
        chunk_rows = (
            db.query(Chunk.document_id, Chunk.text)
            .join(Document, Chunk.document_id == Document.id)
            .filter(
                Document.firm_id == current_user.firm_id,
                Document.status == DocumentStatus.READY,
            )
            .order_by(
                Document.created_at.desc(),
                Chunk.document_id.asc(),
                Chunk.chunk_index.asc(),
            )
            .limit(_FALLBACK_CHUNK_LIMIT)
            .all()
        )
        texts_by_document: dict[UUID, list[str]] = {}
        for document_id, text in chunk_rows:
            texts_by_document.setdefault(document_id, []).append(text)

        for texts in texts_by_document.values():
            for question in _questions_from_document(texts, []):
                key = _suggestion_key(question)
                if key not in seen:
                    seen.add(key)
                    result.append(SuggestionOut(query_text=question))
                    if len(result) >= _MAX_RESULTS:
                        break
            if len(result) >= _MAX_RESULTS:
                break

    return result
