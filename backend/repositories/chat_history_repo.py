# chat_history_repo.py — read/write operations for the chat_history table

# uuid for typing ID parameters
import uuid
# json for serialising and deserialising the stored response blobs
import json
# datetime utilities for the 7-day cutoff calculation
from datetime import datetime, timezone, timedelta

# SQLAlchemy Session type
from sqlalchemy.orm import Session

# BaseRepository provides the shared db session attribute
from repositories.base import BaseRepository
# ORM models for legacy history and ready documents
from models.orm import ChatHistory, Document, DocumentStatus


def _hide_unavailable_passages(
    payload: dict | None,
    available_document_ids: set[str],
) -> dict | None:
    if payload is None:
        return None

    safe_payload = dict(payload)
    for key in ("results", "passages"):
        passages = safe_payload.get(key)
        if isinstance(passages, list):
            safe_payload[key] = [
                passage
                for passage in passages
                if isinstance(passage, dict)
                and str(passage.get("document_id", "")) in available_document_ids
            ]
            if key == "results" and "total" in safe_payload:
                safe_payload["total"] = len(safe_payload[key])
                safe_payload["no_results"] = not safe_payload[key]
    return safe_payload


class ChatHistoryRepository(BaseRepository):

    # Insert a new history record after a search (generate_resp is null until patched)
    def create(
        self,
        firm_id: uuid.UUID,
        user_id: uuid.UUID,
        query_text: str,
        search_resp: dict | None,
        generate_resp: dict | None = None,
    ) -> ChatHistory:
        """
        Persist a new chat history row.
        search_resp and generate_resp are stored as JSON text so no extra
        Postgres JSON column is needed — Text handles cross-provider portability.
        """
        entry = ChatHistory(
            firm_id=firm_id,
            user_id=user_id,
            query_text=query_text,
            search_resp=json.dumps(search_resp) if search_resp is not None else None,
            generate_resp=json.dumps(generate_resp) if generate_resp is not None else None,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    # Patch an existing row with the generate response once generation completes
    def set_generate_resp(
        self,
        record_id: uuid.UUID,
        firm_id: uuid.UUID,
        user_id: uuid.UUID,
        generate_resp: dict,
    ) -> None:
        """
        Update only the generate_resp column for a record that already exists.
        Scoped to firm_id and user_id to prevent cross-tenant or cross-user writes.
        """
        entry = (
            self.db.query(ChatHistory)
            .filter(
                ChatHistory.id == record_id,
                ChatHistory.firm_id == firm_id,
                ChatHistory.user_id == user_id,
            )
            .first()
        )
        if entry:
            entry.generate_resp = json.dumps(generate_resp)
            self.db.commit()

    # Return chat history rows for this user from the last 7 days, newest first
    def get_recent(
        self,
        firm_id: uuid.UUID,
        user_id: uuid.UUID,
        days: int = 7,
        limit: int = 100,
    ) -> list[dict]:
        """
        Fetch the most recent `limit` rows within the past `days` days for a user.
        Returns plain dicts with search_resp and generate_resp already decoded.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        rows = (
            self.db.query(ChatHistory)
            .filter(
                ChatHistory.firm_id == firm_id,
                ChatHistory.user_id == user_id,
                ChatHistory.created_at >= cutoff,
            )
            .order_by(ChatHistory.created_at.desc())
            .limit(limit)
            .all()
        )
        available_document_ids = {
            str(document_id)
            for (document_id,) in self.db.query(Document.id)
            .filter(
                Document.firm_id == firm_id,
                Document.status == DocumentStatus.READY,
            )
            .all()
        }
        return [
            {
                "id":            str(row.id),
                "query_text":    row.query_text,
                "search_resp": _hide_unavailable_passages(
                    json.loads(row.search_resp) if row.search_resp else None,
                    available_document_ids,
                ),
                "generate_resp": _hide_unavailable_passages(
                    json.loads(row.generate_resp) if row.generate_resp else None,
                    available_document_ids,
                ),
                "created_at":    row.created_at.isoformat(),
            }
            for row in rows
        ]
