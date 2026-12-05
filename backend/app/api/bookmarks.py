"""Optimistic concurrency for reading locations shared by a user's devices."""
import json
import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session
from app.api.activity import ReadingLocation
from app.api.routes import verify_source
from app.core.database import get_db
from app.services.catalog_access import can_read
from app.core.identity import current_user_id, digest
from app.models.bookmarks import Bookmark, BookmarkReceipt, LastRead
from app.models.entities import Article, Paragraph, ReadingProgress

router = APIRouter(prefix="/sync/bookmarks", tags=["reading"])
Kind = Literal["book", "article"]


class BookmarkUpdate(BaseModel):
    event_id: UUID
    base_revision: int = Field(ge=0, le=2147483647)
    location: ReadingLocation
    read_at_ms: int | None = Field(default=None, gt=0)


@router.get("/{kind}/{material_id}")
def bookmark(kind: Kind, material_id: str, db: Session = Depends(get_db)):
    user_id = current_user_id()
    row = db.get(Bookmark, (user_id, kind, material_id))
    if row:
        return {"revision": row.revision, "location": row.location}
    if kind == "article":
        progress = db.scalar(select(ReadingProgress).where(ReadingProgress.user_id == user_id,
                                                            ReadingProgress.article_id == material_id))
        if progress and progress.current_paragraph_id:
            article = db.get(Article, material_id)
            paragraph = db.get(Paragraph, progress.current_paragraph_id)
            if can_read(db, article, user_id) and paragraph and paragraph.version_id == progress.version_id:
                return {"revision": 0, "location": {
                    "kind": kind, "id": material_id, "version_id": progress.version_id, "title": article.title,
                    "section": 0, "block_no": paragraph.paragraph_index, "paragraph_id": paragraph.id}}
    return {"revision": 0, "location": None}


@router.put("/{kind}/{material_id}")
def save_bookmark(kind: Kind, material_id: str, payload: BookmarkUpdate, db: Session = Depends(get_db)):
    location = payload.location
    if kind != location.kind or material_id != location.id:
        raise HTTPException(422, "书签与材料不一致")
    if kind == "article":
        verify_source(db, material_id, location.version_id, location.paragraph_id)
    elif not material_id.isascii() or not material_id.isdigit() or len(material_id) > 10:
        raise HTTPException(422, "书号格式无效")
    user_id = current_user_id()
    value = location.model_dump()
    fingerprint = digest(json.dumps([payload.base_revision, value], sort_keys=True, ensure_ascii=False))
    event_key = str(payload.event_id)
    receipt = db.execute(insert(BookmarkReceipt).values(user_id=user_id, event_id=event_key,
                         payload_digest=fingerprint).on_conflict_do_nothing())
    if not receipt.rowcount:
        previous = db.get(BookmarkReceipt, (user_id, event_key))
        if previous.payload_digest != fingerprint:
            raise HTTPException(422, "同一阅读事件包含不同内容")
        return bookmark(kind, material_id, db)

    identity = {"user_id": user_id, "kind": kind, "material_id": material_id}
    if payload.base_revision == 0:
        saved = db.execute(insert(Bookmark).values(**identity, revision=1, location=value)
                           .on_conflict_do_nothing())
    else:
        saved = db.execute(update(Bookmark).where(Bookmark.user_id == user_id, Bookmark.kind == kind,
                           Bookmark.material_id == material_id, Bookmark.revision == payload.base_revision)
                           .values(revision=Bookmark.revision + 1, location=value))
    revision = payload.base_revision + 1
    if not saved.rowcount:
        current = bookmark(kind, material_id, db)
        anchor = current["location"] or {}
        same_place = all(anchor.get(key) == value[key]
                         for key in ("version_id", "section", "block_no", "paragraph_id"))
        if current["revision"] <= payload.base_revision or not same_place:
            db.rollback()
            raise HTTPException(409, current)
        # Another device already saved this position. Acknowledge this event
        # without creating a new revision or asking the reader to choose.
        revision, value = current["revision"], anchor
    now = time.time_ns() // 1_000_000
    recorded = min(payload.read_at_ms or now, now)
    recent = insert(LastRead).values(user_id=user_id, read_at_ms=recorded, location=value)
    db.execute(recent.on_conflict_do_update(index_elements=["user_id"],
               set_={"read_at_ms": recorded, "location": value}, where=LastRead.read_at_ms <= recorded))
    db.commit()
    return {"revision": revision, "location": value}
