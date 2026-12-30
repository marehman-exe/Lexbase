"""Add indexed full-text search for saved research chats."""

from typing import Sequence, Union

from alembic import op

revision: str = "a7d39e210c55"
down_revision: Union[str, None] = "f4a8c39d1b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE research_chats
        ADD COLUMN title_search tsvector
        GENERATED ALWAYS AS (to_tsvector('simple', coalesce(title, ''))) STORED
    """)
    op.execute("""
        CREATE INDEX ix_research_chats_title_search
        ON research_chats USING gin (title_search)
    """)
    op.execute("""
        ALTER TABLE research_messages
        ADD COLUMN content_search tsvector
        GENERATED ALWAYS AS (
            to_tsvector('simple', coalesce(content, '') || ' ' || coalesce(standalone_query, ''))
        ) STORED
    """)
    op.execute("""
        CREATE INDEX ix_research_messages_content_search
        ON research_messages USING gin (content_search)
    """)
    op.execute("""
        ALTER TABLE research_passages
        ADD COLUMN content_search tsvector
        GENERATED ALWAYS AS (to_tsvector('simple', coalesce(text, ''))) STORED
    """)
    op.execute("""
        CREATE INDEX ix_research_passages_content_search
        ON research_passages USING gin (content_search)
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_research_passages_content_search")
    op.execute("ALTER TABLE research_passages DROP COLUMN IF EXISTS content_search")
    op.execute("DROP INDEX IF EXISTS ix_research_messages_content_search")
    op.execute("ALTER TABLE research_messages DROP COLUMN IF EXISTS content_search")
    op.execute("DROP INDEX IF EXISTS ix_research_chats_title_search")
    op.execute("ALTER TABLE research_chats DROP COLUMN IF EXISTS title_search")
