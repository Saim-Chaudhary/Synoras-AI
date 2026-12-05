"""A per-user lock inside the database.

"Check, then write" is not safe when two things happen at once (two uploads, or a delete while
the graph job is saving). Taking this lock first makes them wait for each other. PostgreSQL
releases it by itself when the transaction ends (commit or rollback).
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

# Any fixed number: it keeps these locks apart from other advisory locks.
_KNOWLEDGE_BASE = 4101


def lock_knowledge_base(db: Session, user_id: int) -> None:
    """Wait until nobody else is changing this user's documents or graph."""
    db.execute(select(func.pg_advisory_xact_lock(_KNOWLEDGE_BASE, user_id)))
