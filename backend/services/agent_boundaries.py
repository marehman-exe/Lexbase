"""
Trusted backend boundaries for future LangChain / LangGraph / Deep Agents workflows.

Design principles:
- Authorization and firm_id tenant scoping live strictly in server-side Python,
  never in agent prompts or model-supplied arguments.
- Agents receive narrow, typed tools (search, document metadata, citation lookup),
  never raw SQLAlchemy sessions, DB credentials, S3 keys/buckets, shell, or IAM creds.
- Every retrieved passage and tool output is marked untrusted data.
- Step, tool-call, token, cost, and time budgets are enforced per execution context.
- Consequential actions (uploads, deletes, user management, external sharing)
  require explicit human approval outside the autonomous loop.
"""

from dataclasses import dataclass, field
import time
import uuid

from sqlalchemy.orm import Session

from core.config import settings
from core.security import is_user_and_firm_active
from models.orm import QueryLog, User, UserRole
from repositories.document_repo import DocumentRepository
from repositories.search_repo import SearchRepository
from services.embedding_service import embed_query
from services.query_guard import is_off_topic


class AgentBoundaryViolation(PermissionError):
    """Raised when an agent context violates RBAC, firm isolation, or approval policy."""


class AgentBudgetExceeded(RuntimeError):
    """Raised when an agent execution exceeds configured step, call, time, or cost limits."""


@dataclass(frozen=True)
class AgentBudget:
    max_steps: int = 8
    max_tool_calls: int = 12
    max_tokens: int = 12_000
    max_cost_usd: float = 0.25
    max_duration_seconds: float = 30.0
    max_retries: int = 1


@dataclass
class AgentExecutionContext:
    """Server-constructed execution context derived from a verified JWT + DB user."""

    user_id: uuid.UUID
    firm_id: uuid.UUID | None
    role: UserRole
    trace_id: str
    budget: AgentBudget = field(default_factory=AgentBudget)
    steps_used: int = 0
    tool_calls_used: int = 0
    tokens_used: int = 0
    estimated_cost_usd: float = 0.0
    started_at: float = field(default_factory=time.monotonic)

    def consume_tool_call(self, estimated_tokens: int = 0, estimated_cost_usd: float = 0.0) -> None:
        elapsed = time.monotonic() - self.started_at
        if elapsed > self.budget.max_duration_seconds:
            raise AgentBudgetExceeded("Agent execution exceeded time budget")
        if self.tool_calls_used + 1 > self.budget.max_tool_calls:
            raise AgentBudgetExceeded("Agent execution exceeded tool-call budget")
        if self.tokens_used + estimated_tokens > self.budget.max_tokens:
            raise AgentBudgetExceeded("Agent execution exceeded token budget")
        if self.estimated_cost_usd + estimated_cost_usd > self.budget.max_cost_usd:
            raise AgentBudgetExceeded("Agent execution exceeded cost budget")
        self.tool_calls_used += 1
        self.tokens_used += estimated_tokens
        self.estimated_cost_usd += estimated_cost_usd

    def consume_step(self) -> None:
        if self.steps_used + 1 > self.budget.max_steps:
            raise AgentBudgetExceeded("Agent execution exceeded step budget")
        self.steps_used += 1


def _require_firm_agent_access(
    db: Session,
    ctx: AgentExecutionContext,
    allowed_roles: set[UserRole],
) -> User:
    if ctx.firm_id is None:
        raise AgentBoundaryViolation("Firm context is required for agent data tools")
    if ctx.role not in allowed_roles:
        raise AgentBoundaryViolation(f"Role '{ctx.role.value}' is not permitted to invoke this tool")

    user = db.query(User).filter(User.id == ctx.user_id, User.firm_id == ctx.firm_id).first()
    if not user or not is_user_and_firm_active(db, user):
        raise AgentBoundaryViolation("Authenticated user or firm is inactive")
    return user


def require_human_approval(action_name: str, approved_by_human: bool) -> None:
    """Gate consequential side effects behind explicit human confirmation."""
    if not approved_by_human:
        raise AgentBoundaryViolation(
            f"Action '{action_name}' requires explicit human approval before execution"
        )


def tool_search_firm_passages(
    db: Session,
    ctx: AgentExecutionContext,
    query: str,
    top_n: int = 5,
) -> dict:
    """
    Narrow agent tool: search only the authenticated firm's indexed chunks.
    Returns untrusted passage payloads and writes an audit record.
    """
    user = _require_firm_agent_access(
        db,
        ctx,
        {UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL},
    )
    ctx.consume_tool_call()

    cleaned_query = (query or "").strip()[:500]
    if len(cleaned_query.split()) < settings.min_query_words:
        return {"passages": [], "refused": True, "reason": "query_too_short", "untrusted_content": True}

    off_topic, reason = is_off_topic(cleaned_query)
    if off_topic:
        return {"passages": [], "refused": True, "reason": reason, "untrusted_content": True}

    capped_n = max(1, min(int(top_n), 10))
    query_vector = embed_query(cleaned_query)
    repo = SearchRepository(db)
    results = repo.hybrid_search(
        firm_id=ctx.firm_id,
        query_vector=query_vector,
        query_text=cleaned_query,
        top_n=capped_n,
        relevance_floor=settings.relevance_floor,
    )

    db.add(
        QueryLog(
            firm_id=ctx.firm_id,
            user_id=user.id,
            query_text=f"[agent:{ctx.trace_id}] {cleaned_query}",
            result_count=len(results),
            top_score=float(results[0].get("similarity", 0.0)) if results else None,
            generation_ran=False,
            was_refused=len(results) == 0,
            refusal_reason="below relevance floor" if not results else None,
            latency_ms=0,
        )
    )
    db.commit()

    return {
        "untrusted_content": True,
        "passages": [
            {
                "document_id": str(r["document_id"]),
                "chunk_id": str(r["chunk_id"]),
                "filename": r["filename"],
                "page_number": int(r["page_number"]),
                "text": r["text"],
                "score": round(float(r.get("similarity", 0.0)) * 100, 1),
            }
            for r in results
        ],
    }


def tool_list_firm_documents(db: Session, ctx: AgentExecutionContext) -> dict:
    """Narrow agent tool: list sanitized document metadata for the authenticated firm."""
    _require_firm_agent_access(
        db,
        ctx,
        {UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL},
    )
    ctx.consume_tool_call()

    repo = DocumentRepository(db)
    docs = repo.list_documents(ctx.firm_id)
    return {
        "untrusted_content": True,
        "documents": [
            {
                "document_id": str(d.id),
                "filename": d.original_filename,
                "page_count": d.page_count,
                "status": d.status.value,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
    }


def tool_lookup_passage_citation(
    db: Session,
    ctx: AgentExecutionContext,
    document_id: uuid.UUID,
    page_number: int,
) -> dict:
    """Narrow agent tool: look up a specific page's citation metadata within the caller's firm."""
    _require_firm_agent_access(
        db,
        ctx,
        {UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL},
    )
    ctx.consume_tool_call()

    repo = DocumentRepository(db)
    doc = repo.get_document(ctx.firm_id, document_id)
    if not doc:
        return {"found": False, "untrusted_content": True}

    return {
        "found": True,
        "untrusted_content": True,
        "citation": {
            "document_id": str(doc.id),
            "filename": doc.original_filename,
            "page_number": int(page_number),
            "status": doc.status.value,
        },
    }
