import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import agent_routes
from app.core.config import settings
from app.core.database import get_db
from app.core.identity import current_user_id
from app.models.catalog import PublicArticle
from app.models.entities import AgentTask, User
from app.services.article_import import import_article
from app.services.practice_recommendation import requested_band


@pytest.mark.parametrize(("message", "expected"), [
    ("给我推荐一篇英文四级水平的文章", 2), ("推荐一篇大学英语六级文章", 3),
    ("给我找一篇英语专业四级文章", 4), ("推荐一篇TEM-4的文章", 4),
    ("Recommend a TEM-8 article", 5), ("解释文中推荐的四级文章", None),
    ("给我推荐一篇日语四级文章", None),
])
def test_recognize_reading_request(message, expected):
    assert requested_band(message) == expected


@pytest.fixture
def assistant(db, trusted_reader_http, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setitem(main.app.dependency_overrides, get_db, lambda: db)
    db.add_all([User(id=current_user_id(), username="reader"), User(id="second", username="another")])
    db.commit()
    with TestClient(main.app) as client:
        yield client


def article(db, owner, title, level):
    item, _ = import_article(db, owner, {"title": title, "content": f"{title}. A short sample."})
    item.difficulty_level = level
    db.commit()
    return item


def test_recommend_real_visible_edition_even_with_a_passage_and_no_model(assistant, db, monkeypatch):
    monkeypatch.setattr(settings, "deepseek_api_key", "")
    actor = current_user_id()
    nearest = article(db, actor, "My language notes", 3)
    foreign_private = article(db, "second", "Someone else's private writing", 2)
    request = {"message": "给我推荐一篇英文四级水平的文章", "passage": {
        "kind": "article", "id": nearest.id, "version": nearest.current_version_id,
    }}
    first = assistant.post("/api/v1/assistant/ask", json=request).json()
    assert "没有四级" in first["answer"] and "六级" in first["answer"]
    assert first["materials"][0]["id"] == nearest.id
    public = article(db, "second", "A public community report", 2)
    db.add(PublicArticle(article_id=public.id, provider="demo", language="en", external_id="report"))
    public.updated_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
    db.commit()
    found = assistant.post("/api/v1/assistant/ask", json=request).json()
    item, = found["materials"]
    assert (item["id"], item["version_id"], item["difficulty_level"]) == (public.id, public.current_version_id, 2)
    assert item["id"] != foreign_private.id
    original = assistant.get(f"/api/v1/articles/{item['id']}/content", params={"version": item["version_id"]})
    assert original.is_success and original.json()["paragraphs"]
    request["message"] = "这段原文是什么意思？"
    explanation = assistant.post("/api/v1/assistant/ask", json=request).json()
    assert explanation["mode"] == "source_only" and explanation["citations"][0]["id"] == nearest.id
    assert not db.scalars(select(AgentTask)).all()


def test_general_chat_timeout_returns_retryable_response_and_finishes_task(assistant, db, monkeypatch):
    monkeypatch.setattr(settings, "deepseek_api_key", "test")
    monkeypatch.setattr(agent_routes, "CHAT_DEADLINE", 0.02)

    async def slow_model(*args, **kwargs):
        await asyncio.sleep(10)

    monkeypatch.setattr(agent_routes.DeepSeekClient, "chat", slow_model)
    result = assistant.post("/api/v1/assistant/ask", json={"message": "怎样练习英语？"})
    assert result.status_code == 504 and "重新发送" in result.json()["detail"]
    assert db.scalars(select(AgentTask)).one().status == "failed"
