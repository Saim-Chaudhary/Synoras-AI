"""token counts on subtasks, and the "report" kind (FR-23, FR-24)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-25

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0019"
down_revision: Union[str, Sequence[str], None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("subtasks", sa.Column("tokens_in", sa.Integer(), nullable=True))
    op.add_column("subtasks", sa.Column("tokens_out", sa.Integer(), nullable=True))
    op.add_column("subtasks", sa.Column("tokens_estimated", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.drop_constraint(op.f("ck_subtasks_kind_valid"), "subtasks", type_="check")
    op.create_check_constraint(op.f("ck_subtasks_kind_valid"), "subtasks",
                               "kind IN ('reply', 'title', 'search_query', 'report')")


def downgrade() -> None:
    op.execute("DELETE FROM subtasks WHERE kind = 'report'")
    op.drop_constraint(op.f("ck_subtasks_kind_valid"), "subtasks", type_="check")
    op.create_check_constraint(op.f("ck_subtasks_kind_valid"), "subtasks", "kind IN ('reply', 'title', 'search_query')")
    op.drop_column("subtasks", "tokens_estimated")
    op.drop_column("subtasks", "tokens_out")
    op.drop_column("subtasks", "tokens_in")
