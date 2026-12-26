"""project facts get an embedding, to pick the relevant ones when there are many (FR-6, FR-11)

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-26

"""
from typing import Sequence, Union

import sqlalchemy as sa
from pgvector.sqlalchemy import VECTOR

from alembic import op

revision: str = "0021"
down_revision: Union[str, Sequence[str], None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # empty until a project has so many facts that they have to be chosen from
    op.add_column("project_facts", sa.Column("embedding", VECTOR(768), nullable=True))


def downgrade() -> None:
    op.drop_column("project_facts", "embedding")
