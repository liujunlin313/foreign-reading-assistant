from uuid import uuid4
from datetime import datetime, timedelta, timezone
import pytest
from fastapi import HTTPException
from app.api import reviews
from app.core.identity import current_user_id
from app.models.entities import User, Vocabulary, ReviewRecord


def test_repeated_feedback_is_idempotent_and_stays_private(db):
    user = current_user_id()
    db.add_all([User(id=user, username="reviewer"), User(id="private-test", username="another")])
    db.commit()
    word = Vocabulary(user_id=user, term="river", normalized_term="river")
    other = Vocabulary(user_id="private-test", term="lake", normalized_term="lake")
    db.add_all([word, other]); db.commit()
    assert [s["term"] for s in reviews.today(10, db)["items"]] == ["river"]
    event = reviews.Feedback(id=word.id, rating="good", event_id=uuid4())
    next_date = reviews.submit(event, db)["next_review_at"]
    assert next_date.date() == datetime.now(timezone.utc).date() + timedelta(days=1)
    assert next_date.hour == next_date.minute == 0
    assert reviews.submit(event, db)["duplicate"] is True
    assert db.query(ReviewRecord).count() == 1
    assert reviews.today(10, db)["items"] == []
    with pytest.raises(HTTPException) as refused:
        reviews.submit(reviews.Feedback(id=other.id, rating="good", event_id=uuid4()), db)
    assert refused.value.status_code == 404


def test_natural_days_graduation_and_relearning(db,monkeypatch):
    from app.api.routes import list_vocabulary
    from app.api.wordbook import AskedWord, save_asked_word
    payload = AskedWord(term="river", event_id=uuid4(), definition="河流", definition_language="zh")
    card = save_asked_word(payload, db)
    start = datetime(2026, 12, 1, 14, 59, tzinfo=timezone.utc)  # 23:59 in Tokyo
    now = start
    monkeypatch.setattr(reviews, "review_now", lambda: now)
    def rate(rating, key=None):
        return reviews.submit(reviews.Feedback(id=card["id"], event_id=uuid4(), rating=rating,
                              schedule_key=key, timezone_name="Asia/Tokyo", utc_offset_minutes=540),db)
    for index, gap in enumerate((1,1,4,8,15)):
        assert [row["id"] for row in reviews.today(10,db)["items"]] == [card["id"]]
        if index == 1:
            # A second device reconnects tomorrow with yesterday's unanswered copy.
            assert rate("good","new")["duplicate"]
        result = rate("good")
        assert not result["mastered"] and rate("good")["duplicate"]
        due = result["next_review_at"]
        assert due == now.replace(hour=15,minute=0) + timedelta(days=gap-(1 if index==0 else 0))
        now = due
    final = rate("good")
    assert final["mastered"] and final["next_review_at"] is None
    assert list_vocabulary(db) == [] and reviews.today(10, db)["items"] == []
    assert save_asked_word(payload,db)["inactive"]
    assert save_asked_word(payload.model_copy(update={"event_id":uuid4()}), db)["id"] == card["id"]
    assert len(list_vocabulary(db)) == 1
    rate("again")
    assert db.get(Vocabulary,card["id"]).repetition_count == 0
