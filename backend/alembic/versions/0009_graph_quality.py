"""graph quality: importance, linked relations, per-mention descriptions, safe rebuild

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05

Only adds columns, and computes the importance of existing entities. No row is added or removed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("graph_entities", sa.Column("importance", sa.Float(), server_default="0", nullable=False))
    op.add_column("graph_relations", sa.Column("linked", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("graph_entity_chunks", sa.Column("description", sa.Text(), server_default="", nullable=False))
    op.add_column("document_chunks", sa.Column("pending_extraction", postgresql.JSONB(none_as_null=True), nullable=True))
    op.add_column("documents", sa.Column("graph_built_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("""
        UPDATE graph_entities e SET importance =
            (SELECT count(*) FROM graph_entity_chunks c WHERE c.entity_id = e.entity_id)
          + (SELECT count(*) FROM graph_relations r WHERE r.source_entity_id = e.entity_id)
          + (SELECT count(*) FROM graph_relations r WHERE r.target_entity_id = e.entity_id)
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("documents", "graph_built_at")
    op.drop_column("document_chunks", "pending_extraction")
    op.drop_column("graph_entity_chunks", "description")
    op.drop_column("graph_relations", "linked")
    op.drop_column("graph_entities", "importance")
