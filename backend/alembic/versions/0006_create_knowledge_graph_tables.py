"""create the knowledge graph tables

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import VECTOR


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _fk(table: str, column: str, other: str, other_column: str, ondelete: str = "CASCADE"):
    return sa.ForeignKeyConstraint(
        [column], [f"{other}.{other_column}"], name=op.f(f"fk_{table}_{column}_{other}"), ondelete=ondelete
    )


def _created_at():
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    """Upgrade schema: graph status on documents, and the entity, relation, link and log tables."""
    op.add_column("documents", sa.Column("graph_status", sa.String(length=20), nullable=True))
    op.add_column("documents", sa.Column("graph_error", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_documents_graph_status_valid"), "documents",
        "graph_status IN ('Pending', 'Extracting', 'Ready', 'Failed')",
    )
    op.add_column("document_chunks", sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "graph_entities",
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("embedding", VECTOR(768), nullable=True),
        _created_at(),
        _fk("graph_entities", "user_id", "users", "user_id"),
        _fk("graph_entities", "project_id", "projects", "project_id"),
        sa.PrimaryKeyConstraint("entity_id", name=op.f("pk_graph_entities")),
    )
    op.create_index(
        "uq_graph_entities_owner_name_type", "graph_entities",
        ["user_id", "project_id", "normalized_name", "entity_type"], unique=True, postgresql_nulls_not_distinct=True,
    )

    op.create_table(
        "graph_relations",
        sa.Column("relation_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("source_entity_id", sa.Integer(), nullable=False),
        sa.Column("target_entity_id", sa.Integer(), nullable=False),
        sa.Column("relation_type", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        _created_at(),
        _fk("graph_relations", "user_id", "users", "user_id"),
        _fk("graph_relations", "project_id", "projects", "project_id"),
        _fk("graph_relations", "source_entity_id", "graph_entities", "entity_id"),
        _fk("graph_relations", "target_entity_id", "graph_entities", "entity_id"),
        sa.PrimaryKeyConstraint("relation_id", name=op.f("pk_graph_relations")),
    )
    op.create_index(
        "uq_graph_relations_ends_type", "graph_relations",
        ["source_entity_id", "target_entity_id", "relation_type"], unique=True,
    )
    op.create_index("ix_graph_relations_target_entity_id", "graph_relations", ["target_entity_id"])
    op.create_index("ix_graph_relations_user_id", "graph_relations", ["user_id"])

    for table, key, parent in (
        ("graph_entity_chunks", "entity_id", "graph_entities"),
        ("graph_relation_chunks", "relation_id", "graph_relations"),
    ):
        op.create_table(
            table,
            sa.Column(key, sa.Integer(), nullable=False),
            sa.Column("chunk_id", sa.Integer(), nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=False),
            _fk(table, key, parent, key),
            _fk(table, "chunk_id", "document_chunks", "chunk_id"),
            _fk(table, "document_id", "documents", "document_id"),
            sa.PrimaryKeyConstraint(key, "chunk_id", name=op.f(f"pk_{table}")),
        )
        op.create_index(f"ix_{table}_chunk_id", table, ["chunk_id"])
        op.create_index(f"ix_{table}_document_id", table, ["document_id"])

    op.create_table(
        "graph_extraction_log",
        sa.Column("log_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("chunk_id", sa.Integer(), nullable=True),
        sa.Column("complexity", sa.String(length=10), nullable=False),
        sa.Column("model_used", sa.String(length=100), nullable=False),
        sa.Column("response_time", sa.Float(), nullable=False),
        sa.Column("cost", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        _created_at(),
        _fk("graph_extraction_log", "user_id", "users", "user_id"),
        _fk("graph_extraction_log", "document_id", "documents", "document_id", "SET NULL"),
        _fk("graph_extraction_log", "chunk_id", "document_chunks", "chunk_id", "SET NULL"),
        sa.PrimaryKeyConstraint("log_id", name=op.f("pk_graph_extraction_log")),
    )
    op.create_index("ix_graph_extraction_log_document_id", "graph_extraction_log", ["document_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("graph_extraction_log")
    op.drop_table("graph_relation_chunks")
    op.drop_table("graph_entity_chunks")
    op.drop_table("graph_relations")
    op.drop_table("graph_entities")
    op.drop_column("document_chunks", "extracted_at")
    op.drop_constraint(op.f("ck_documents_graph_status_valid"), "documents", type_="check")
    op.drop_column("documents", "graph_error")
    op.drop_column("documents", "graph_status")
