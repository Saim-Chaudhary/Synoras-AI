"""create collections, and give documents a collection and a file hash

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05

Existing documents are kept: they start in no collection ("Unsorted"), and their hash is read
from the file on disk. A file that cannot be read keeps an empty hash; the migration goes on.
Nothing about chunks or the graph is touched.
"""
import hashlib
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.config import get_settings


# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def backfill_file_hashes(connection, upload_dir: Path) -> tuple[int, int]:
    """Fill documents.file_hash from the files. Returns (hashed, left empty)."""
    rows = connection.execute(sa.text("SELECT document_id, file_path FROM documents WHERE file_hash IS NULL")).all()
    hashed = 0
    for document_id, file_path in rows:
        try:
            digest = hashlib.sha256((upload_dir / file_path).read_bytes()).hexdigest()
        except OSError as error:
            print(f"0008: no hash for document {document_id} ({type(error).__name__}); left empty")
            continue
        connection.execute(
            sa.text("UPDATE documents SET file_hash = :digest WHERE document_id = :id"),
            {"digest": digest, "id": document_id},
        )
        hashed += 1
    return hashed, len(rows) - hashed


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "collections",
        sa.Column("collection_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.user_id"], name=op.f("fk_collections_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("collection_id", name=op.f("pk_collections")),
    )
    op.create_index(
        "uq_collections_user_id_lower_name", "collections", ["user_id", sa.literal_column("lower(name)")], unique=True
    )
    op.add_column("documents", sa.Column("collection_id", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("file_hash", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        op.f("fk_documents_collection_id_collections"), "documents", "collections",
        ["collection_id"], ["collection_id"], ondelete="SET NULL",
    )
    op.create_index("ix_documents_collection_id", "documents", ["collection_id"])
    # not unique: two identical files uploaded before this migration must not stop it
    op.create_index("ix_documents_user_id_file_hash", "documents", ["user_id", "file_hash"])

    backfill_file_hashes(op.get_bind(), get_settings().upload_dir)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_documents_user_id_file_hash", table_name="documents")
    op.drop_index("ix_documents_collection_id", table_name="documents")
    op.drop_constraint(op.f("fk_documents_collection_id_collections"), "documents", type_="foreignkey")
    op.drop_column("documents", "file_hash")
    op.drop_column("documents", "collection_id")
    op.drop_index("uq_collections_user_id_lower_name", table_name="collections")
    op.drop_table("collections")
