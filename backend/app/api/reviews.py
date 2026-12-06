"""按读者的本地自然日排期，并防止跨端重试对同一张卡重复评分。"""

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.api.wordbook import sources
from app.core.identity import current_user_id
from app.core.database import get_db
from app.models.entities import ReviewRecord, Vocabulary

router = APIRouter(prefix="/learning/reviews", tags=["learning"])


def schedule_key(word):
    return word.last_review_at.replace(tzinfo=timezone.utc).isoformat() if word.last_review_at else "new"


@router.get("/today")
def today(limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    now = review_now()
    rows = db.scalars(select(Vocabulary).where(
        Vocabulary.user_id == current_user_id(), Vocabulary.status != 'mastered',
        or_(Vocabulary.next_review_at <= now,
            Vocabulary.next_review_at.is_(None) & (Vocabulary.mastery_level < 5)))
        .order_by(Vocabulary.next_review_at.asc(), Vocabulary.created_at, Vocabulary.id).limit(limit))
    items = []
    for word in rows:
        origins = sources(word.id, db)
        location = origins[0] if origins else None
        definition = (location or {}).get("ai_definition") or word.base_definition
        items.append({"id": word.id, "term": word.term, "language": word.language, "definition_language":word.definition_language, "lemma":word.lemma, "definition": definition,
                      "context": location.get("context") if location else None, "location": location,
                      "schedule_key":schedule_key(word)})
    return {"items": items}


class Feedback(BaseModel):
    id: str
    event_id: UUID
    rating: Literal["again", "hard", "good"]
    schedule_key: str | None = Field(default=None, max_length=64)
    timezone_name: str | None = Field(default=None, max_length=64)
    utc_offset_minutes: int = Field(default=0, ge=-720, le=840)


# Successful reviews fall on days 1, 2, 3, 7, 15 and 30 if completed on time.
GAPS = (1, 1, 4, 8, 15)


def review_now():
    return datetime.now(timezone.utc)


def next_midnight(now, days, feedback):
    """按浏览器时区先确定到期的本地日期，再换算为 UTC 保存。"""
    zone = timezone(timedelta(minutes=feedback.utc_offset_minutes))
    if feedback.timezone_name:
        try:
            zone = ZoneInfo(feedback.timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    date = now.astimezone(zone).date() + timedelta(days=days)
    return datetime.combine(date, datetime.min.time(), zone).astimezone(timezone.utc)


@router.post("/submit")
def submit(feedback: Feedback, db: Session = Depends(get_db)):
    user = current_user_id()
    # Acquire a SQLite write lock before deduplication and interval calculation.
    changed = db.execute(update(Vocabulary).where(Vocabulary.id == feedback.id, Vocabulary.user_id == user)
                         .values(repetition_count=Vocabulary.repetition_count))
    if changed.rowcount != 1:
        raise HTTPException(404, "生词不存在")
    event_id = str(feedback.event_id)
    rating = {"again": 0, "hard": 3, "good": 5}[feedback.rating]
    previous = db.get(ReviewRecord, event_id)
    if previous:
        if (previous.user_id, previous.vocabulary_id, previous.rating) != (user, feedback.id, rating):
            raise HTTPException(409, "该复习事件已用于其他反馈")
        graduated = previous.new_interval == 0 and previous.rating == 5
        return {"next_review_at": None if graduated else previous.next_review_at.replace(tzinfo=timezone.utc),
                "mastered": graduated, "duplicate": True}
    word = db.get(Vocabulary, feedback.id)
    now = review_now()
    due = word.next_review_at and word.next_review_at.replace(tzinfo=timezone.utc)
    stale_card = feedback.schedule_key is not None and feedback.schedule_key != schedule_key(word)
    if stale_card or word.status == "mastered" or (due and now < due):
        db.rollback()
        return {"next_review_at": due, "mastered": word.status == "mastered", "duplicate": True}
    old = word.review_interval or 0
    if feedback.rating == "good":
        word.repetition_count = min(len(GAPS)+1, word.repetition_count+1)
    elif feedback.rating == "again":
        word.repetition_count = 0
    else:
        word.repetition_count = min(len(GAPS)-1, max(0,word.repetition_count-1))
    graduated = word.repetition_count > len(GAPS)
    word.mastery_level = 5 if graduated else min(4, word.repetition_count)
    interval = 1
    if graduated:
        interval = 0
    elif feedback.rating == "good":
        interval = GAPS[word.repetition_count-1]
    due = None if graduated else next_midnight(now, interval, feedback)
    word.review_interval = interval
    word.last_review_at, word.next_review_at = now, due
    word.status = "mastered" if graduated else "learning"
    db.add(ReviewRecord(id=event_id, user_id=user, vocabulary_id=word.id, old_interval=old,
                        new_interval=interval, reviewed_at=now, next_review_at=due or now, rating=rating))
    db.commit()
    return {"next_review_at": due, "mastered": graduated, "duplicate": False}
