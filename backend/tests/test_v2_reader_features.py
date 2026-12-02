from fastapi.testclient import TestClient

def test_v2_reader_progress_and_sentence_payload(db, monkeypatch, trusted_reader_http):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    from app.core.database import get_db
    main.app.dependency_overrides[get_db] = lambda: db
    from app.models.entities import User
    from app.services.article_import import import_article
    from app.core.config import settings
    user = db.get(User, settings.default_user_id)
    if user is None:
        db.add(User(id=settings.default_user_id, username="local")); db.commit()
    article, _ = import_article(db, settings.default_user_id, {
        "title": "Reader Feature Test", "content": "First sentence. Second sentence.\n\nAnother paragraph.",
        "source_type": "upload", "category": "technology"
    })
    with TestClient(main.app) as client:
        listed = client.get("/api/v1/articles?title=Reader&category=technology")
        assert listed.status_code == 200 and any(a["id"] == article.id for a in listed.json())
        content = client.get(f"/api/v1/articles/{article.id}/content").json()
        assert content["paragraphs"][0]["sentences"]
        progress = client.put(f"/api/v1/reading/{article.id}/progress", json={
            "scroll_offset": 120, "reading_percent": 35, "current_paragraph_id": content["paragraphs"][0]["id"]
        })
        assert progress.status_code == 200 and progress.json()["saved"]
        restored = client.get(f"/api/v1/reading/{article.id}/progress").json()
        assert restored["reading_percent"] == 35
        assert client.post(f"/api/v1/articles/{article.id}/notes", json={"title":"Note","content":"A key idea."}).status_code == 404
        assert client.get(f"/api/v1/articles/{article.id}/notes").status_code == 404
        sentence = content["paragraphs"][0]["sentences"][0]
        vocab = client.post("/api/v1/vocabulary", json={
            "term": "First", "article_id": article.id, "version_id": content["version_id"],
            "sentence_id": sentence["id"], "context_text": sentence["content"]
        })
        assert vocab.status_code == 201 and vocab.json()["persisted"] is True
    main.app.dependency_overrides.clear()
