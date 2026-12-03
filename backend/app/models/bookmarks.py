"""Account-scoped anchors with compare-and-set revisions and event receipts."""
from sqlalchemy import ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class Bookmark(Base):
    __tablename__ = "reader_bookmarks"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    material_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    location: Mapped[dict] = mapped_column(JSON)


class BookmarkReceipt(Base):
    __tablename__ = "bookmark_receipts"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    payload_digest: Mapped[str] = mapped_column(String(64))


class LastRead(Base):
    __tablename__ = "reader_last_read"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    read_at_ms: Mapped[int] = mapped_column(Integer)
    location: Mapped[dict] = mapped_column(JSON)
