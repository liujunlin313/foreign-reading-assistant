"""Shared publications and their provenance; learning data stays in the account tables."""
from sqlalchemy import ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PublicArticle(Base):
    __tablename__ = "public_articles"
    article_id: Mapped[str] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40))
    language: Mapped[str] = mapped_column(String(16))
    external_id: Mapped[str] = mapped_column(String(128))
    translation_group: Mapped[str | None] = mapped_column(String(200), index=True)
    __table_args__ = (UniqueConstraint("provider", "language", "external_id"),)


class PublicRevision(Base):
    __tablename__ = "public_revisions"
    version_id: Mapped[str] = mapped_column(ForeignKey("article_versions.id", ondelete="CASCADE"), primary_key=True)
    attribution: Mapped[dict] = mapped_column(JSON)
    retrieved_at: Mapped[str] = mapped_column(String(40))


class CatalogJob(Base):
    __tablename__ = "catalog_jobs"
    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    language: Mapped[str] = mapped_column(String(16), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    next_run: Mapped[int] = mapped_column(Integer, default=0)
    lease_token: Mapped[str | None] = mapped_column(String(36))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_success: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSON)
