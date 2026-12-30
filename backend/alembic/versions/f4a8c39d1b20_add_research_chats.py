"""Add durable multi-turn research chats and backfill legacy history.

Revision ID: f4a8c39d1b20
Revises: e8f9a1b2c3d4
Create Date: 2026-12-30
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f4a8c39d1b20"
down_revision: Union[str, None] = "e8f9a1b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _decode_json(value: str | None) -> object | None:
    if value is None:
        return None
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {"legacy_raw_value": value}


def upgrade() -> None:
    op.create_table(
        "research_chats",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "firm_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("firms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("scope_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scope_document_name", sa.String(255), nullable=True),
        sa.Column(
            "parent_chat_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_chats.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("parent_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_passage_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("parent_title_snapshot", sa.String(200), nullable=True),
        sa.Column("legacy_history_id", postgresql.UUID(as_uuid=True), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_research_chats_owner_activity",
        "research_chats",
        ["firm_id", "owner_user_id", "updated_at"],
    )
    op.create_index("ix_research_chats_parent", "research_chats", ["parent_chat_id"])

    op.create_table(
        "research_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "chat_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_chats.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("standalone_query", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), server_default="complete", nullable=False),
        sa.Column(
            "reply_to_message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "revision_of_message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("search_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("generation_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("chat_id", "sequence", name="uq_research_messages_chat_sequence"),
    )
    op.create_index(
        "ix_research_messages_chat_sequence",
        "research_messages",
        ["chat_id", "sequence"],
    )
    op.create_index("ix_research_messages_reply", "research_messages", ["reply_to_message_id"])

    op.create_table(
        "research_passages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("chunks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("score", sa.Float(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_research_passages_message", "research_passages", ["message_id"])
    op.create_index("ix_research_passages_document", "research_passages", ["document_id"])

    op.create_foreign_key(
        "fk_research_chats_parent_message",
        "research_chats",
        "research_messages",
        ["parent_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_research_chats_source_passage",
        "research_chats",
        "research_passages",
        ["source_passage_id"],
        ["id"],
        ondelete="SET NULL",
    )

    bind = op.get_bind()
    legacy_rows = bind.execute(
        sa.text(
            "SELECT id, firm_id, user_id, query_text, search_resp, generate_resp, created_at "
            "FROM chat_history ORDER BY created_at, id"
        )
    ).mappings()
    document_firms = {
        row["id"]: row["firm_id"]
        for row in bind.execute(sa.text("SELECT id, firm_id FROM documents")).mappings()
    }
    chats = sa.table(
        "research_chats",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("firm_id", postgresql.UUID(as_uuid=True)),
        sa.column("owner_user_id", postgresql.UUID(as_uuid=True)),
        sa.column("title", sa.String()),
        sa.column("legacy_history_id", postgresql.UUID(as_uuid=True)),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    messages = sa.table(
        "research_messages",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("chat_id", postgresql.UUID(as_uuid=True)),
        sa.column("sequence", sa.Integer()),
        sa.column("role", sa.String()),
        sa.column("content", sa.Text()),
        sa.column("standalone_query", sa.Text()),
        sa.column("search_snapshot", postgresql.JSONB(astext_type=sa.Text())),
        sa.column("generation_snapshot", postgresql.JSONB(astext_type=sa.Text())),
        sa.column("reply_to_message_id", postgresql.UUID(as_uuid=True)),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    passages = sa.table(
        "research_passages",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("message_id", postgresql.UUID(as_uuid=True)),
        sa.column("document_id", postgresql.UUID(as_uuid=True)),
        sa.column("filename", sa.String()),
        sa.column("page_number", sa.Integer()),
        sa.column("text", sa.Text()),
        sa.column("score", sa.Float()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )

    for row in legacy_rows:
        chat_id = uuid.uuid4()
        user_message_id = uuid.uuid4()
        response_message_id = uuid.uuid4()
        created_at = row["created_at"]
        query = row["query_text"]
        search_snapshot = _decode_json(row["search_resp"])
        generation_snapshot = _decode_json(row["generate_resp"])

        bind.execute(
            chats.insert().values(
                id=chat_id,
                firm_id=row["firm_id"],
                owner_user_id=row["user_id"],
                title=(query[:197] + "...") if len(query) > 200 else query,
                legacy_history_id=row["id"],
                created_at=created_at,
                updated_at=created_at,
            )
        )
        bind.execute(
            messages.insert().values(
                id=user_message_id,
                chat_id=chat_id,
                sequence=1,
                role="user",
                content=query,
                created_at=created_at,
            )
        )
        answer = (
            generation_snapshot.get("answer")
            if isinstance(generation_snapshot, dict)
            else None
        )
        bind.execute(
            messages.insert().values(
                id=response_message_id,
                chat_id=chat_id,
                sequence=2,
                role="assistant",
                content=answer if isinstance(answer, str) else None,
                standalone_query=query,
                search_snapshot=search_snapshot,
                generation_snapshot=generation_snapshot,
                reply_to_message_id=user_message_id,
                created_at=created_at,
            )
        )

        source_passages = None
        if isinstance(generation_snapshot, dict):
            source_passages = generation_snapshot.get("passages")
        if not isinstance(source_passages, list) and isinstance(search_snapshot, dict):
            source_passages = search_snapshot.get("results")
        if not isinstance(source_passages, list):
            continue

        for passage in source_passages:
            if not isinstance(passage, dict):
                continue
            try:
                document_id = uuid.UUID(str(passage.get("document_id")))
            except (TypeError, ValueError):
                continue
            text_value = passage.get("text")
            if (
                document_firms.get(document_id) != row["firm_id"]
                or not isinstance(text_value, str)
            ):
                continue
            try:
                page_number = max(1, int(passage.get("page_number", 1)))
                score = float(passage.get("score", 0))
            except (TypeError, ValueError):
                page_number, score = 1, 0.0
            bind.execute(
                passages.insert().values(
                    id=uuid.uuid4(),
                    message_id=response_message_id,
                    document_id=document_id,
                    filename=str(passage.get("filename") or "Document")[:255],
                    page_number=page_number,
                    text=text_value,
                    score=score,
                    created_at=created_at,
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT count(*) FROM research_chats")).scalar_one():
        raise RuntimeError(
            "Research chat data cannot be downgraded without losing multi-turn history."
        )
    op.drop_constraint("fk_research_chats_source_passage", "research_chats", type_="foreignkey")
    op.drop_constraint("fk_research_chats_parent_message", "research_chats", type_="foreignkey")
    op.drop_index("ix_research_passages_document", table_name="research_passages")
    op.drop_index("ix_research_passages_message", table_name="research_passages")
    op.drop_table("research_passages")
    op.drop_index("ix_research_messages_reply", table_name="research_messages")
    op.drop_index("ix_research_messages_chat_sequence", table_name="research_messages")
    op.drop_table("research_messages")
    op.drop_index("ix_research_chats_parent", table_name="research_chats")
    op.drop_index("ix_research_chats_owner_activity", table_name="research_chats")
    op.drop_table("research_chats")
