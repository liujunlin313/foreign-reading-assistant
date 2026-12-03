"""Account private credentials, expiring sessions and one-time challenges."""
from sqlalchemy import ForeignKey, Index, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AccountCredential(Base):
    __tablename__ = "account_credentials"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    verified_email: Mapped[str | None] = mapped_column(String(254), unique=True)


class AccountAvatar(Base):
    __tablename__ = "account_avatars"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    choice: Mapped[str] = mapped_column(String(64))
    # Standalone installs and portable private backups keep the sanitized thumbnail here.
    thumbnail: Mapped[bytes | None] = mapped_column(LargeBinary)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("account_credentials.user_id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[int] = mapped_column(Integer, index=True)


class AccountChallenge(Base):
    __tablename__ = "account_challenges"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    digest: Mapped[str] = mapped_column(String(180))
    expires_at: Mapped[int] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class RequestBudget(Base):
    __tablename__ = "account_request_budgets"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[int] = mapped_column(Integer, index=True)


class LoginEvent(Base):
    __tablename__ = "account_login_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    occurred_at: Mapped[int] = mapped_column(Integer, index=True)
    ip: Mapped[str] = mapped_column(String(64))
    device: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(16))
    __table_args__ = (Index("ix_account_login_events_user_time", "user_id", "occurred_at", "id"),)


class AdminTicket(Base):
    __tablename__ = "local_admin_tickets"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(12))
    expires_at: Mapped[int] = mapped_column(Integer)
