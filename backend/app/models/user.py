"""The users table (SDD 5.2 data dictionary; FR-1, FR-2, FR-7, FR-25)."""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('User', 'Administrator')", name="role_valid"),
        CheckConstraint("status IN ('Active', 'Deactivated')", name="status_valid"),
    )

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # Unique: "Email already used" at registration (SDD 6.1). Login looks users up by email.
    email: Mapped[str] = mapped_column(String(150), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))  # never the plain password (BR-9)
    role: Mapped[str] = mapped_column(String(20), server_default="User")
    status: Mapped[str] = mapped_column(String(20), server_default="Active")
    # B7: the on/off switch for automatic memory collection (FR-5, FR-7).
    auto_memory: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    # Login lock: 5 failed logins in a row lock the account for 15 minutes (SDD 6.1).
    failed_attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Sessions (decisions A79): every token carries the version it was made with. Adding 1 here
    # ends ALL sessions of the user at once ("log out of all devices", a password change).
    token_version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # for the admin list
    # "Member since" on the Account page.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RevokedToken(Base):
    """One signed-out session: its token id stays here until the token would have expired anyway.

    Logging out of one device must not end the other devices, so it cannot only bump the version.
    """

    __tablename__ = "revoked_tokens"
    __table_args__ = (Index("ix_revoked_tokens_expires_at", "expires_at"),)

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginThrottle(Base):
    """Failed logins for an email that has NO usable account (decisions A80).

    Without it, "locked" would only ever be answered for emails that exist, and anyone could use
    that to find out which emails are registered. The email is stored only as a hash.
    """

    __tablename__ = "login_throttle"
    __table_args__ = (Index("ix_login_throttle_updated_at", "updated_at"),)

    email_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
