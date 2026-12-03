from datetime import datetime, timezone
from uuid import uuid4

import pytest
from app.api import resume
from app.api.activity import ReadingInterval, log_reading
from app.api.bookmarks import BookmarkUpdate, save_bookmark
from app.core.identity import active_user
from sqlalchemy import select
from app.models.entities import Paragraph, ReadingProgress, User
from app.services.article_import import import_article


@pytest.mark.asyncio
async def test_resumes_legacy_visits_and_ignores_delayed_older_device_updates(db, monkeypatch):
    async def book(path, **args):
        if path.endswith("contents"):
            return {"book": {"title": "War and Peace", "authors": ["Tolstoy"]},
                    "sections": [{"section_no": 7, "title": "Chapter VIII"}]}
        return {"blocks": [{"body": "The room was quiet."}]}
    monkeypatch.setattr(resume, "library_get", book)
    db.add(User(id="reader-a", username="reader-a"))
    db.commit()
    actor = active_user.set("reader-a")
    try:
        assert await resume.last_visit(db) == {"visit": None}
        loc = dict(kind="book", id="2600", version_id="edition", section=7, block_no=12, title="saved title")
        when = datetime(2025, 3, 2, tzinfo=timezone.utc)
        log_reading(ReadingInterval(event_id=uuid4(), seconds=10, ended_at=when, location=loc), db)
        assert (await resume.last_visit(db))["visit"]["location"]["block_no"] == 12
        save_bookmark("book", "2600", BookmarkUpdate(event_id=uuid4(), base_revision=0,
                      read_at_ms=1741000000000, location={**loc, "block_no": 18}), db)
        save_bookmark("book", "42", BookmarkUpdate(event_id=uuid4(), base_revision=0,
                      read_at_ms=1740999999999, location={**loc, "id": "42"}), db)
        # The browser may finish flushing the previous article after opening a long book.
        old, _ = import_article(db, "reader-a", {"title": "An earlier article", "content": "An old reading."})
        first = db.scalar(select(Paragraph).where(Paragraph.version_id == old.current_version_id))
        db.add(ReadingProgress(user_id="reader-a", article_id=old.id, version_id=first.version_id,
                               current_paragraph_id=first.id))
        db.commit()
        card = (await resume.last_visit(db))["visit"]
        assert (card["chapter"], card["location"]["block_no"], card["location"]["id"]) == ("Chapter VIII", 18, "2600")
        assert card["location"]["title"] == "War and Peace" and card["excerpt"] == "The room was quiet."
        assert card["cover_url"].endswith("/2600")
        other = active_user.set("other-reader")
        try:
            assert await resume.last_visit(db) == {"visit": None}
        finally:
            active_user.reset(other)
    finally:
        active_user.reset(actor)
