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
    assert next_date > datetime.now(timezone.utc) + timedelta(hours=23)
    assert reviews.submit(event, db)["duplicate"] is True
    assert db.query(ReviewRecord).count() == 1
    assert reviews.today(10, db)["items"] == []
    with pytest.raises(HTTPException) as refused:
        reviews.submit(reviews.Feedback(id=other.id, rating="good", event_id=uuid4()), db)
    assert refused.value.status_code == 404
