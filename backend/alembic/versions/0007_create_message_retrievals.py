"""create message retrievals

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: remember the sources of each knowledge base reply."""
    op.create_table(
        "message_retrievals",
        sa.Column("message_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("entity_ids", postgresql.JSONB(), nullable=False),
        sa.Column("relation_ids", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"], ["messages.message_id"],
            name=op.f("fk_message_retrievals_message_id_messages"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("message_id", name=op.f("pk_message_retrievals")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("message_retrievals")
