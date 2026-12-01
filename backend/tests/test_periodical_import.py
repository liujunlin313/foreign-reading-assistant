import time

import pytest
from fastapi import HTTPException

from app.api import periodicals as api
from app.core.config import settings
from app.models.entities import Article, ArticleVersion, PeriodicalTask
from app.services import plos


def test_acquire_retry_and_revisions(db, monkeypatch):
    calls = []
    body = {"content": "Solar energy powers this device."}

    def download(source_id):
        calls.append(source_id)
        if len(calls) == 1:
            raise plos.SourceError("source unavailable")
        return {**body, "title": "Solar cells", "source_url": plos.source_url(source_id),
                "license_name": "CC BY 4.0", "copyright_status": "open_access",
                "source_name": plos.JOURNAL, "source_type": "web"}

    monkeypatch.setattr(plos, "download", download)
    with pytest.raises(HTTPException, match="source unavailable"):
        api.acquire(api.Selection(id="PMC42"), db)
    failed = api.task_status("PMC42", db)
    assert failed["status"] == "failed" and failed["retryable"]
    first = api.retry("PMC42", db)
    assert first["status"] == "created" and first["attempts"] == 2
    duplicate = api.acquire_url(plos.source_url("PMC42"), db)
    assert duplicate["status"] == "duplicate" and duplicate["article_id"] == first["article_id"]
    body["content"] = "Solar cells can be recycled."
    updated = api.acquire(api.Selection(id="PMC42"), db)
    assert updated["status"] == "updated"
    assert db.query(ArticleVersion).count() == 2
    assert db.query(Article).one().copyright_status == "open_access"


def test_source_lease_prevents_duplicate_work_and_allows_crash_recovery(db, monkeypatch):
    monkeypatch.setattr(plos, "download", lambda _: {
        "title": "Eclipse", "content": "April eclipse.", "source_url": plos.source_url("PMC8")})
    api.acquire(api.Selection(id="PMC8"), db)
    task = db.get(PeriodicalTask, (settings.default_user_id, "PMC8"))
    task.lease_until = int(time.time()) + 90
    task.status = "fetching"
    db.commit()
    with pytest.raises(HTTPException) as busy:
        api.acquire(api.Selection(id="PMC8"), db)
    assert busy.value.status_code == 409
    task.lease_until = 0
    db.commit()
    assert api.task_status("PMC8", db)["retryable"]
    assert api.retry("PMC8", db)["status"] == "duplicate"


def test_unrecognized_url_rejected_before_network(db, monkeypatch):
    def unexpected(*args):
        pytest.fail("Unexpected network call")
    monkeypatch.setattr(plos, "download", unexpected)
    with pytest.raises(HTTPException) as error:
        api.acquire_url("https://example.com/articles/PMC42", db)
    assert error.value.status_code == 422



def test_reopen_saved_article_without_contacting_publisher(db, monkeypatch):
    monkeypatch.setattr(plos, "download", lambda source_id: {
        "title": "Coastal birds", "content": "Birds rest on the shore.", "source_name": plos.JOURNAL,
        "source_url": plos.source_url(source_id)})
    first = api.acquire(api.Selection(id="PMC42", prefer_local=True), db)
    monkeypatch.setattr(plos, "download", lambda _: pytest.fail("cached reads require no network"))
    reopened = api.acquire(api.Selection(id="PMC42", prefer_local=True), db)
    assert reopened["status"] == "local" and reopened["article_id"] == first["article_id"]
    assert db.query(ArticleVersion).count() == 1
