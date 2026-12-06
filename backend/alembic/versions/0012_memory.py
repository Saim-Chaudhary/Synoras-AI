"""memory: memories, versions, conflicts, re-check log, message_memories

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-06

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import VECTOR


# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: Union[str, Sequence[str], None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: long-term memory (decisions A47 to A55)."""
    op.create_table(
        "memories",
        sa.Column("memory_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("type", sa.String(length=10), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("confidence", sa.Float(), server_default="1", nullable=False),
        sa.Column("last_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("source_chat_id", sa.Integer(), nullable=True),
        sa.Column("source_message_id", sa.Integer(), nullable=True),
        sa.Column("embedding", VECTOR(768), nullable=False),
        sa.CheckConstraint("type IN ('stable', 'slow', 'fast')", name=op.f("ck_memories_type_valid")),
        sa.CheckConstraint("status IN ('active', 'needs_check', 'archived')", name=op.f("ck_memories_status_valid")),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name=op.f("ck_memories_confidence_range")),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], name=op.f("fk_memories_user_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_chat_id"], ["chats.chat_id"], name=op.f("fk_memories_source_chat_id_chats"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_message_id"], ["messages.message_id"], name=op.f("fk_memories_source_message_id_messages"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("memory_id", name=op.f("pk_memories")),
    )
    op.create_index("ix_memories_user_id_status", "memories", ["user_id", "status"])
    op.create_index(
        "ix_memories_embedding", "memories", ["embedding"],
        postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_table(
        "memory_versions",
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("memory_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("type", sa.String(length=10), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=30), nullable=False),
        sa.CheckConstraint(
            "reason IN ('created', 'edited', 'confirmed', 'conflict_resolved', 'restored')",
            name=op.f("ck_memory_versions_reason_valid"),
        ),
        sa.ForeignKeyConstraint(["memory_id"], ["memories.memory_id"], name=op.f("fk_memory_versions_memory_id_memories"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("version_id", name=op.f("pk_memory_versions")),
    )
    op.create_index("ix_memory_versions_memory_id", "memory_versions", ["memory_id"])
    op.create_table(
        "memory_conflicts",
        sa.Column("conflict_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("existing_memory_id", sa.Integer(), nullable=False),
        sa.Column("new_text", sa.Text(), nullable=False),
        sa.Column("new_type", sa.String(length=10), nullable=False),
        sa.Column("new_category", sa.String(length=50), nullable=False),
        sa.Column("source_chat_id", sa.Integer(), nullable=True),
        sa.Column("source_message_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("resolution", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'resolved')", name=op.f("ck_memory_conflicts_status_valid")),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution IN ('keep_old', 'use_new', 'keep_both')",
            name=op.f("ck_memory_conflicts_resolution_valid"),
        ),
        sa.CheckConstraint("new_type IN ('stable', 'slow', 'fast')", name=op.f("ck_memory_conflicts_new_type_valid")),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], name=op.f("fk_memory_conflicts_user_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["existing_memory_id"], ["memories.memory_id"], name=op.f("fk_memory_conflicts_existing_memory_id_memories"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_chat_id"], ["chats.chat_id"], name=op.f("fk_memory_conflicts_source_chat_id_chats"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_message_id"], ["messages.message_id"], name=op.f("fk_memory_conflicts_source_message_id_messages"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("conflict_id", name=op.f("pk_memory_conflicts")),
    )
    op.create_index("ix_memory_conflicts_user_id_status", "memory_conflicts", ["user_id", "status"])
    op.create_table(
        "memory_rechecks",
        sa.Column("chat_id", sa.Integer(), nullable=False),
        sa.Column("memory_id", sa.Integer(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.chat_id"], name=op.f("fk_memory_rechecks_chat_id_chats"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["memory_id"], ["memories.memory_id"], name=op.f("fk_memory_rechecks_memory_id_memories"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("chat_id", "memory_id", name=op.f("pk_memory_rechecks")),
    )
    op.create_table(
        "message_memories",
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("memory_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["messages.message_id"], name=op.f("fk_message_memories_message_id_messages"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["memory_id"], ["memories.memory_id"], name=op.f("fk_message_memories_memory_id_memories"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("message_id", "memory_id", name=op.f("pk_message_memories")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("message_memories")
    op.drop_table("memory_rechecks")
    op.drop_table("memory_conflicts")
    op.drop_table("memory_versions")
    op.drop_table("memories")
