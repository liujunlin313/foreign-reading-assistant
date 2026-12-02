import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.models.base import Base
from app.models.catalog import CatalogJob
from app.models.entities import Article, ArticleVersion
from app.services import catalog_jobs, debian_news, plos
from app.services.catalog_archive import export_file, load_file
from app.services.publication import publish


def paper(lang="en", title="DebConf opens", body="2024\n\nReaders meet at an international community conference to exchange ideas."):
    return {"title": title, "language": lang, "content": body, "source_name": debian_news.NAME,
            "source_url": f"{debian_news.WEB}2024/20240210.{lang}.html", "source_type": "web", "author": "Debian Project",
            "category": "Debian News", "published_at": "2024-02-10", "copyright_status": "attributed",
            "license_name": debian_news.PERMISSION}


def add(db, **kwargs):
    article, _ = publish(db, debian_news.SOURCE, "20240210", paper(**kwargs))
    db.commit()
    return article


def test_public_reads_private_saves_and_old_passages(db, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setitem(main.app.dependency_overrides, get_db, lambda: db)
    article = add(db)
    aid, old = article.id, article.current_version_id
    translated = add(db, lang="fr", title="Ouverture de DebConf", body="La conférence réunit les participants.")
    with TestClient(main.app) as guest, TestClient(main.app) as alice, TestClient(main.app) as bob:
        for name, client in [("alice", alice), ("bobby", bob)]:
            assert client.post("/api/v1/auth/register", json={"username": name, "password": "demo-password-17"}).status_code == 201
        assert alice.get("/api/v1/articles").json() == []
        filtered = guest.get("/api/v1/catalog", params={"language":"en","provider":"debian-news","topic":"community"}).json()
        assert filtered["total"] == 1 and filtered["items"][0]["summary"].startswith("Readers meet")
        assert guest.get("/api/v1/catalog", params={"topic":"climate"}).json()["total"] == 0
        editions = guest.get(f"/api/v1/articles/{aid}/translations").json()["items"]
        assert {item["article_id"] for item in editions} == {aid, translated.id}
        article_url = f"/api/v1/articles/{aid}/content"
        para = guest.get(article_url).json()["paragraphs"][1]
        for client, topic in [(alice, "my-alice"), (bob, "my-bob")]:
            assert client.put(f"/api/v1/shelf/article/{aid}", json={"title":"DebConf", "topic":topic}).is_success
            assert client.get("/api/v1/shelf").json()["items"][0]["topic"] == topic
            assert client.get("/api/v1/articles").json()[0]["id"] == aid
        assert guest.get("/api/v1/shelf").status_code == 401
        assert alice.delete(f"/api/v1/shelf/article/{aid}").is_success and bob.get("/api/v1/shelf").json()["items"]
        loc = {"kind":"article","id":aid,"version_id":old,"title":"DebConf","paragraph_id":para["id"],"block_no":1}
        mark = alice.put(f"/api/v1/sync/bookmarks/article/{aid}",json={"event_id":str(uuid4()),"base_revision":0,"location":loc})
        assert mark.is_success and bob.get(f"/api/v1/sync/bookmarks/article/{aid}").json()["location"] is None
        saved = alice.post("/api/v1/vocabulary/passages",json={**loc,"section":0,"start":0,"end":7,"term":"Readers",
                                                               "text":para["content"]})
        assert saved.status_code == 201 and not bob.get("/api/v1/vocabulary").json()
        add(db, title="Updated heading", body="An updated edition of the conference report.")
        assert guest.get(article_url).json()["title"] == "Updated heading"
        old_text = alice.get(article_url,params={"version":old}).json()
        assert old_text["title"] == "DebConf opens" and old_text["paragraphs"][1]["id"] == para["id"]
        assert alice.put(f"/api/v1/reading/{aid}/progress",json={"version_id":old,"current_paragraph_id":para["id"]}).is_success
        private = alice.post("/api/v1/articles",json={"title":"Private diary","content":"Only my account should see this text."}).json()["id"]
        assert guest.get(f"/api/v1/articles/{private}/content").status_code == 404
        assert bob.get(f"/api/v1/articles/{private}/content").status_code == 404
        assert guest.get("/api/v1/catalog",params={"q":"Private diary"}).json()["total"] == 0


def test_portable_versions_roundtrip_and_corrupt_import(db, tmp_path):
    article = add(db)
    old = article.current_version_id
    new = add(db, body="The edition has been revised.")
    archive = tmp_path / "public.jsonl"
    assert export_file(db, archive) == 2
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    target = sessionmaker(bind=engine)
    with target.begin() as dest:
        assert load_file(dest, archive) == {"created":1,"updated":1,"duplicate":0}
        assert load_file(dest, archive)["duplicate"] == 2
        assert dest.get(Article, article.id).current_version_id == new.current_version_id
        assert dest.get(ArticleVersion,old).paragraphs[1].id == db.get(ArticleVersion,old).paragraphs[1].id
    records = archive.read_text(encoding="utf-8").splitlines()
    bad = json.loads(records[-1])
    bad["content"] = "Invalid checksum"
    archive.write_text(records[0] + "\n" + json.dumps(bad),encoding="utf-8")
    with pytest.raises(ValueError,match="校验"):
        with target.begin() as dest:
            load_file(dest,archive)
    engine.dispose()


def test_collection_job_retry_and_dedup(db, monkeypatch):
    with db.begin():
        catalog_jobs.initialize(db)
    factory = sessionmaker(db.get_bind())
    monkeypatch.setattr(catalog_jobs.editions,"search",lambda *args: [{"id":"20240210"}])
    def unavailable(*args, **kwargs):
        raise ValueError("temporary publisher failure")
    monkeypatch.setattr(catalog_jobs.editions,"download",unavailable)
    key = ("debian-news","en")
    assert catalog_jobs.process(*key,1,3600,session_factory=factory) == "retry"
    assert catalog_jobs.process(*key,1,3600,session_factory=factory) == "scheduled"
    with factory.begin() as s:
        assert s.get(CatalogJob,key).attempts == 1
        catalog_jobs.retry(s,*key)
    monkeypatch.setattr(catalog_jobs.editions,"download",lambda *args, **kwargs: paper())
    assert catalog_jobs.process(*key,1,3600,session_factory=factory) == "ready"
    with factory.begin() as s:
        catalog_jobs.retry(s,*key)
    assert catalog_jobs.process(*key,1,3600,session_factory=factory) == "ready"
    with factory.begin() as s:
        assert s.get(CatalogJob,key).result["duplicate"] == 1
        assert len(s.scalars(select(ArticleVersion)).all()) == 1


def test_ineligible_edition_does_not_block_next_publication(db, monkeypatch):
    with db.begin():
        catalog_jobs.initialize(db)
    factory = sessionmaker(db.get_bind())
    monkeypatch.setattr(catalog_jobs.editions, "search", lambda *args: [{"id": "PMC1"}, {"id": "PMC2"}])

    def download(provider, language, article_id, **kwargs):
        if article_id == "PMC1":
            raise plos.IneligibleArticle("unverified license")
        return {**paper(), "source_url": plos.source_url(article_id), "source_name": "PLOS Climate",
                "license_name": "https://creativecommons.org/licenses/by/4.0/"}

    monkeypatch.setattr(catalog_jobs.editions, "download", download)
    key = ("plos-climate", "en")
    assert catalog_jobs.process(*key, 2, 3600, session_factory=factory) == "ready"
    with factory.begin() as s:
        outcome = s.get(CatalogJob, key).result
        assert outcome["created"] == 1 and outcome["skipped"] == {"PMC1": "unverified license"}
        assert s.scalar(select(Article)).source_url == plos.source_url("PMC2")
