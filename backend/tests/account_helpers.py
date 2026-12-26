"""A fully populated fake user: one row in EVERY table that can belong to a user.

It reads the table list from the models, so a table added later is filled in too, and the
delete-account test fails if the new table is not cleaned up."""

import re
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, Numeric, String, Text, insert, select
from sqlalchemy.dialects.postgresql import JSONB

import app.models  # noqa: F401  (loads every model)
from app.db.base import Base

# the user itself, a table that holds no user, and the system's own logs (numbers only, decisions on
# admin): these stay when an account is deleted
NOT_USER_TABLES = {"users", "login_throttle", "admin_actions", "job_runs", "error_events"}


def _allowed_values(table) -> dict[str, str]:
    """From CHECK (col IN ('a', 'b')) take the first allowed value of col."""
    found = {}
    for constraint in table.constraints:
        text = str(getattr(constraint, "sqltext", ""))
        for column, values in re.findall(r"(\w+) IN \(([^)]*)\)", text):
            found.setdefault(column, re.findall(r"'([^']*)'", values)[0])
    return found


def _value_for(column):
    kind = column.type
    if hasattr(kind, "dim"):  # a pgvector column
        return [0.01] * kind.dim
    if isinstance(kind, JSONB):
        return {}
    if isinstance(kind, Boolean):
        return False
    if isinstance(kind, DateTime):
        return datetime.now(timezone.utc)
    if isinstance(kind, Date):
        return date.today()
    if isinstance(kind, (Float, Numeric)):
        return 0.5
    if isinstance(kind, Integer):
        return 1
    if isinstance(kind, (String, Text)):
        return "x"
    raise AssertionError(f"populate_user does not know the type of {column.table.name}.{column.name}")


def populate_user(db, user_id: int) -> set[str]:
    """Insert one row in every table for this user. Returns the names of the tables filled."""
    made: dict[tuple[str, str], object] = {}  # (table, column) -> value of the row we inserted
    filled: set[str] = set()
    for table in Base.metadata.sorted_tables:
        if table.name in NOT_USER_TABLES:
            continue
        allowed = _allowed_values(table)
        values = {}
        for column in table.columns:
            if column.foreign_keys:
                target = next(iter(column.foreign_keys)).column
                values[column.name] = user_id if target.table.name == "users" else made[(target.table.name, target.name)]
            elif column.name in allowed:
                values[column.name] = allowed[column.name]
            elif column.server_default is not None or column.nullable or column.autoincrement is True:
                continue
            elif column.primary_key and isinstance(column.type, Integer):
                continue
            else:
                values[column.name] = _value_for(column)
        # real unique names where it matters (hashes, file names)
        for name in ("file_hash", "content_hash", "normalized_name", "name", "email_hash", "jti", "token_hash"):
            if name in values and isinstance(values[name], str):
                values[name] = f"{table.name}-{user_id}"
        row = db.execute(insert(table).values(**values).returning(*table.columns)).one()
        for column in table.columns:
            made[(table.name, column.name)] = row._mapping[column.name]
        filled.add(table.name)
    db.commit()
    return filled


def user_tables() -> list:
    return [t for t in Base.metadata.sorted_tables if t.name not in NOT_USER_TABLES]


def rows_for(db, user_id: int) -> dict[str, int]:
    """How many rows each table has for this user (tables without user_id: the whole table)."""
    from sqlalchemy import func

    counts = {}
    for table in user_tables():
        query = select(func.count()).select_from(table)
        if "user_id" in table.columns:
            query = query.where(table.c.user_id == user_id)
        counts[table.name] = db.scalar(query)
    return counts
