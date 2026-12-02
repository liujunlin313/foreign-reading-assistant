from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.api.wordbook import sources
from app.core.identity import current_user_id
from app.core.database import get_db
from app.models.entities import ReviewRecord, Vocabulary

router = APIRouter(prefix="/learning/reviews", tags=["learning"])


@router.get("/today")
def today(limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(Vocabulary).where(
        Vocabulary.user_id == current_user_id(),
        or_(Vocabulary.next_review_at <= now,
            Vocabulary.next_review_at.is_(None) & (Vocabulary.mastery_level < 5)))
        .order_by(Vocabulary.next_review_at.asc(), Vocabulary.created_at, Vocabulary.id).limit(limit))
    items = []
    for word in rows:
        origins = sources(word.id, db)
        location = origins[0] if origins else None
        items.append({"id": word.id, "term": word.term, "language": word.language, "definition_language":word.definition_language, "lemma":word.lemma, "definition": word.base_definition,
                      "context": location.get("context") if location else None, "location": location})
    return {"items": items}


class Feedback(BaseModel):
    id: str
    event_id: UUID
    rating: Literal["again", "hard", "good"]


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
        return {"next_review_at": previous.next_review_at.replace(tzinfo=timezone.utc), "duplicate": True}
    word = db.get(Vocabulary, feedback.id)
    now = datetime.now(timezone.utc)
    old = word.review_interval or 0
    if feedback.rating == "again":
        interval, delay = 0, timedelta(minutes=10)
        word.mastery_level = max(0, word.mastery_level - 1)
        word.repetition_count = 0
    else:
        interval = (max(1, round(old * 1.2)) if feedback.rating == "hard"
                    else max(old + 1, round(old * word.ease_factor)))
        interval = min(365, interval)
        delay = timedelta(days=interval)
        word.repetition_count += 1
        if feedback.rating == "good":
            word.mastery_level = min(5, word.mastery_level + 1)
    word.review_interval = interval
    word.last_review_at, word.next_review_at = now, now + delay
    word.status = "mastered" if word.mastery_level == 5 else "learning"
    db.add(ReviewRecord(id=event_id, user_id=user, vocabulary_id=word.id, old_interval=old,
                        new_interval=interval, reviewed_at=now, next_review_at=now + delay, rating=rating))
    db.commit()
    return {"next_review_at": now + delay, "duplicate": False}
