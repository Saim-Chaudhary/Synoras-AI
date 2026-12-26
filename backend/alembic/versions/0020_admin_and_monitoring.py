"""admin and monitoring: last login, reset tokens, admin log, job runs, error events (FR-25, FR-26)

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-25

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: Union[str, Sequence[str], None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.text("now()")


def _time(name: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **kwargs)


def upgrade() -> None:
    op.add_column("users", _time("last_login_at", nullable=True))
    op.create_table(
        "password_reset_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        _time("created_at", server_default=NOW, nullable=False),
        _time("expires_at", nullable=False),
        _time("used_at", nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE",
                                name=op.f("fk_password_reset_tokens_user_id_users")),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_password_reset_tokens")),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_table(
        "admin_actions",
        sa.Column("action_id", sa.Integer(), nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=True),
        sa.Column("target_user_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        _time("created_at", server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("action_id", name=op.f("pk_admin_actions")),
    )
    op.create_table(
        "job_runs",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.String(length=100), nullable=False),
        sa.Column("task_name", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        _time("started_at", nullable=False),
        sa.Column("seconds", sa.Float(), nullable=True),
        sa.Column("error", sa.String(length=200), nullable=True),
        sa.PrimaryKeyConstraint("job_id", name=op.f("pk_job_runs")),
    )
    op.create_index("ix_job_runs_task_id", "job_runs", ["task_id"])
    op.create_table(
        "error_events",
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("message", sa.String(length=200), nullable=False),
        _time("created_at", server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("event_id", name=op.f("pk_error_events")),
    )


def downgrade() -> None:
    op.drop_table("error_events")
    op.drop_index("ix_job_runs_task_id", table_name="job_runs")
    op.drop_table("job_runs")
    op.drop_table("admin_actions")
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
    op.drop_column("users", "last_login_at")
