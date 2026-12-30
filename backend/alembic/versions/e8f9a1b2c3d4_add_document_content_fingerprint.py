"""add document content fingerprints

Revision ID: e8f9a1b2c3d4
Revises: c4d5e6f7a8b9
Create Date: 2026-12-30 15:37:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e8f9a1b2c3d4"
down_revision: Union[str, None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("content_fingerprint", sa.String(length=64), nullable=True),
    )
    op.create_unique_constraint(
        "uq_documents_firm_content_fingerprint",
        "documents",
        ["firm_id", "content_fingerprint"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_documents_firm_content_fingerprint",
        "documents",
        type_="unique",
    )
    op.drop_column("documents", "content_fingerprint")
