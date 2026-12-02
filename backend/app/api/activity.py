"""Idempotent reading intervals recorded in the reader's local civil time."""
import calendar
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.api.routes import ensure_user
from app.core.config import settings
from app.core.identity import current_user_id
from app.core.database import get_db
from app.services.catalog_access import can_read
from app.models.entities import Article, ArticleVersion, StudyRecord

router = APIRouter(tags=["learning"])


class ReadingLocation(BaseModel):
    kind: Literal["book", "article"]
    id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=500)
    version_id: str = Field(min_length=1, max_length=128)
    paragraph_id: str | None = Field(default=None, max_length=64)
    section: int = Field(default=0, ge=0)
    block_no: int = Field(default=0, ge=0)


class ReadingInterval(BaseModel):
    event_id: UUID
    ended_at: datetime
    seconds: int = Field(ge=0, le=60)
    completed: bool = False
    location: ReadingLocation

    @model_validator(mode="after")
    def check_interval(self):
        if self.ended_at.utcoffset() is None:
            raise ValueError("ended_at must contain the local UTC offset")
        if not self.seconds and not self.completed:
            raise ValueError("empty reading interval")
        if self.ended_at > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise ValueError("event is in the future")
        return self


@router.post("/learning/events")
def log_reading(payload: ReadingInterval, db: Session = Depends(get_db)):
    ensure_user(db)
    loc = payload.location
    if loc.kind == "article":
        article = db.get(Article, loc.id)
        version = db.get(ArticleVersion, loc.version_id)
        if not can_read(db, article, current_user_id()) or not version or version.article_id != article.id:
            raise HTTPException(404, "找不到对应的文章版本")
    end = payload.ended_at.replace(microsecond=0)
    metadata = {"local_end": end.isoformat(), "seconds": payload.seconds, "completed": payload.completed,
                "location": loc.model_dump()}
    result = db.execute(insert(StudyRecord).values(
        id=str(payload.event_id), user_id=current_user_id(),
        article_id=loc.id if loc.kind == "article" else None, event_type="reading_interval",
        created_at=end.astimezone(timezone.utc), metadata_json=metadata).on_conflict_do_nothing(index_elements=["id"]))
    db.commit()
    return {"saved": True, "new": bool(result.rowcount)}


def _seconds(intervals):
    total, prev_end = 0, float("-inf")
    for start, end in sorted(intervals):
        total += max(0, end - max(start, prev_end))
        prev_end = max(end, prev_end)
    return int(total)


@router.get("/learning/calendar")
def learning_calendar(month: str = Query(pattern=r"^[0-9]{4}-[0-9]{2}$"), db: Session = Depends(get_db)):
    try:
        first = date.fromisoformat(month + "-01")
        after = first + timedelta(days=calendar.monthrange(first.year, first.month)[1])
    except (ValueError, OverflowError):
        raise HTTPException(422, "月份无效")
    # UTC differs from the recorded local date, and an interval may cross midnight.
    begin = datetime.combine(first, datetime.min.time(), timezone.utc) - timedelta(days=1)
    stop = datetime.combine(after, datetime.min.time(), timezone.utc) + timedelta(days=1)
    events = db.scalars(select(StudyRecord).where(
        StudyRecord.event_type == "reading_interval", StudyRecord.user_id == current_user_id(),
        StudyRecord.created_at >= begin, StudyRecord.created_at < stop).order_by(StudyRecord.created_at)).all()
    days = {}
    for event in events:
        data = event.metadata_json
        end = datetime.fromisoformat(data["local_end"])
        start = end - timedelta(seconds=data["seconds"])
        midnight = end.replace(hour=0, minute=0, second=0, microsecond=0)
        pieces = [(start, end)] if start >= midnight else [(start, midnight), (midnight, end)]
        for left, right in pieces:
            key = left.date().isoformat()
            completed = data["completed"] and left.date() == end.date()
            if not key.startswith(month) or (right <= left and not completed):
                continue
            day = days.setdefault(key, {"intervals": [], "materials": {}})
            loc = data["location"]
            material = day["materials"].setdefault((loc["kind"], loc["id"]), {"intervals": [], "completed": False})
            span = (left.timestamp(), right.timestamp())
            material["intervals"].append(span)
            day["intervals"].append(span)
            material["location"] = loc
            material["completed"] |= completed
    rows = []
    for key, day in sorted(days.items()):
        materials = [{"seconds": _seconds(item["intervals"]), "completed": item["completed"], "location": item["location"]}
                     for item in day["materials"].values()]
        rows.append({"date": key, "seconds": _seconds(day["intervals"]), "materials": materials})
    return {"month": month, "days": rows}

