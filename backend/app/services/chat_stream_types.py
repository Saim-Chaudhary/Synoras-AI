"""Shared type names, kept apart so that modules can import them without importing each other."""

from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy.orm import Session

# "Something that opens a new database session": SessionLocal, or the test session.
SessionFactory = Callable[[], AbstractContextManager[Session]]
