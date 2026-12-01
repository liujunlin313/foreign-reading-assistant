from datetime import datetime
from uuid import uuid4

from app.api.activity import ReadingInterval, learning_calendar, log_reading


def event(end, seconds, block, **kwargs):
    return ReadingInterval(event_id=uuid4(), ended_at=datetime.fromisoformat(end), seconds=seconds,
                           location={"kind":"book","id":"2600","version_id":"one","title":"War and Peace",
                                     "section":38,"block_no":block}, **kwargs)


def test_retries_overlapping_tabs_and_midnight(db):
    first = event("2025-10-01T00:00:10+09:00", 30, 2)
    assert log_reading(first, db)["new"]
    assert not log_reading(first, db)["new"]
    log_reading(event("2025-10-01T00:00:30+09:00", 25, 3, completed=True), db)
    assert learning_calendar("2025-09", db)["days"][0]["seconds"] == 20
    day, = learning_calendar("2025-10", db)["days"]
    assert day["seconds"] == 30 and day["date"] == "2025-10-01"
    book, = day["materials"]
    assert book["completed"] and book["location"]["block_no"] == 3

