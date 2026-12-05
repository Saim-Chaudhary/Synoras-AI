"""graph view: fuzzy name search, and remember an answer's closest entities

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05

pg_trgm is PostgreSQL's own extension for "similar spelling" search.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: Union[str, Sequence[str], None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.add_column(
        "message_retrievals",
        sa.Column("seed_ids", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("message_retrievals", "seed_ids")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
