"""Add conversation history.

Revision ID: 6e9c2a4b7d10
Revises: d444996bc941
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6e9c2a4b7d10"
down_revision: str | None = "d444996bc941"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "user",
                "assistant",
                name="message_role",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("position > 0", name="positive_position"),
        sa.CheckConstraint(
            "length(trim(content)) > 0",
            name="nonempty_content",
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "position"),
    )

    op.create_table(
        "conversation_citations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.CheckConstraint("position > 0", name="positive_position"),
        sa.CheckConstraint(
            "chunk_index >= 0",
            name="nonnegative_chunk_index",
        ),
        sa.CheckConstraint("page_number > 0", name="positive_page_number"),
        sa.CheckConstraint("length(trim(text)) > 0", name="nonempty_text"),
        sa.ForeignKeyConstraint(["message_id"], ["conversation_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", "position"),
    )


def downgrade() -> None:
    op.drop_table("conversation_citations")
    op.drop_table("conversation_messages")
