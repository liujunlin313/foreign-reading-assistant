import pytest
from sqlalchemy import text
from app.models.entities import User, ArticleVersion, Paragraph, Sentence
from app.services.article_import import import_article
from app.agent.service_stubs import build_services
from app.core.config import settings

@pytest.fixture
def article_user(db):
    user = User(id=settings.default_user_id, username="article-tester")
    db.add(user); db.commit()
    return user

def test_import_normalizes_versions_and_offsets(db, article_user):
    payload = {"title":"Climate", "content":"Dr. Smith noted 3.14 degrees. \"It matters!\"\n\nA second paragraph? Yes.", "source_url":"https://example.test/a"}
    article, state = import_article(db, article_user.id, payload)
    assert state == "created"
    version = db.get(ArticleVersion, article.current_version_id)
    paras = db.query(Paragraph).filter_by(version_id=version.id).order_by(Paragraph.paragraph_index).all()
    assert len(paras) == 2
    assert all(version.plain_text[p.char_start:p.char_end] == p.content for p in paras)
    sentences = db.query(Sentence).filter(Sentence.paragraph_id == paras[0].id).order_by(Sentence.sentence_index).all()
    assert [s.content for s in sentences] == ["Dr. Smith noted 3.14 degrees.", '"It matters!"']
    assert all(version.plain_text[s.char_start:s.char_end] == s.content for s in sentences)

def test_dedupe_and_updated_content_keep_history(db, article_user):
    base = {"title":"Same title", "source_url":"https://example.test/story", "content":"Original text."}
    a, status = import_article(db, article_user.id, base)
    again, duplicate = import_article(db, article_user.id, {**base, "title":"Other title"})
    assert duplicate == "duplicate" and again.id == a.id
    other, status = import_article(db, article_user.id, {"title":"Unrelated", "content":"Original text."})
    assert status == "created" and other.id != a.id
    updated, status = import_article(db, article_user.id, {**base, "content":"Updated text."})
    assert status == "updated" and updated.id == a.id
    assert db.query(ArticleVersion).filter_by(article_id=a.id).count() == 2

def test_empty_text_rejected(db, article_user):
    with pytest.raises(ValueError): import_article(db, article_user.id, {"title":"Empty", "content":" \n \t"})

def test_fts_and_agent_reads_real_article(db, article_user):
    article, _ = import_article(db, article_user.id, {"title":"Ocean report", "content":"Researchers discovered bioluminescent plankton."})
    db.execute(text("CREATE VIRTUAL TABLE paragraph_fts USING fts5(paragraph_id UNINDEXED, article_id UNINDEXED, version_id UNINDEXED, section_title, content, tokenize='unicode61')"))
    db.execute(text("INSERT INTO paragraph_fts SELECT p.id, av.article_id, av.id, '', p.content FROM paragraphs p JOIN article_versions av ON av.id=p.version_id")); db.commit()
    services = build_services(db)
    results = services["search_articles"]("bioluminescent")
    assert results["articles"][0]["id"] == article.id
    content = services["get_article_content"](article.id)
    assert content["title"] == "Ocean report" and "bioluminescent" in content["paragraphs"][0]["content"]


from io import BytesIO
from docx import Document
from fastapi.testclient import TestClient

def test_docx_upload_extracts_and_imports_article(db, monkeypatch, trusted_reader_http):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    from app.core.database import get_db
    main.app.dependency_overrides[get_db] = lambda: db
    from app.models.entities import User
    from app.core.config import settings
    if db.get(User, settings.default_user_id) is None:
        db.add(User(id=settings.default_user_id, username="local")); db.commit()
    doc = Document()
    doc.add_paragraph("Artificial intelligence is changing scientific research.")
    doc.add_paragraph("Researchers use new tools to explore complex questions.")
    stream = BytesIO()
    doc.save(stream)
    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/articles/upload?filename=AI%20Research.docx",
            content=stream.getvalue(),
            headers={"Content-Type":"application/octet-stream"}
        )
        assert response.status_code == 201, response.text
        article = response.json()
        assert article["title"] == "AI Research"
        content = client.get(f"/api/v1/articles/{article['id']}/content").json()
        assert len(content["paragraphs"]) == 2
        assert content["paragraphs"][0]["sentences"]
    main.app.dependency_overrides.clear()


def test_pdf_upload_extracts_and_imports_article(db, monkeypatch, trusted_reader_http):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    from app.core.database import get_db
    main.app.dependency_overrides[get_db] = lambda: db
    from app.models.entities import User
    from app.core.config import settings
    from reportlab.pdfgen import canvas
    if db.get(User, settings.default_user_id) is None:
        db.add(User(id=settings.default_user_id, username="local")); db.commit()
    stream = BytesIO()
    pdf = canvas.Canvas(stream)
    pdf.drawString(72, 760, "Climate research depends on reliable evidence.")
    pdf.save()
    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/articles/upload?filename=Climate%20Research.pdf",
            content=stream.getvalue(),
            headers={"Content-Type":"application/octet-stream"}
        )
        assert response.status_code == 201, response.text
        article = response.json()
        assert article["title"] == "Climate Research"
        content = client.get(f"/api/v1/articles/{article['id']}/content").json()
        assert "Climate research" in content["paragraphs"][0]["content"]
    main.app.dependency_overrides.clear()


def test_search_distinguishes_an_empty_result_from_a_title_match(db, article_user):
    from app.api.routes import search_articles
    db.execute(text("CREATE VIRTUAL TABLE paragraph_fts USING fts5(article_id UNINDEXED, version_id UNINDEXED, content)"))
    article, _ = import_article(db, article_user.id, {"title":"Urban trees", "content":"Shade cools the street."})
    db.execute(text("INSERT INTO paragraph_fts VALUES (:a, :v, 'Shade cools the street.')"),
               {"a":article.id, "v":article.current_version_id})
    assert search_articles("missing", db=db)["total"] == 0
    assert search_articles("trees", db=db)["articles"][0]["id"] == article.id
    assert search_articles("shade", db=db)["articles"][0]["paragraphs"] == ["Shade cools the street."]


@pytest.mark.asyncio
async def test_contexts_pin_the_second_occurrence_and_the_original_version(db, article_user):
    from app.api.concordance import concordance
    from app.api.routes import article_content
    payload = {"title":"Rivers", "source_url":"https://example.test/rivers", "content":"Bank banking bank. A river bank."}
    article, _ = import_article(db, article_user.id, payload)
    old = article.current_version_id
    import_article(db, article_user.id, {**payload, "content":"The text changed."})
    hit = await concordance("article", article.id, "bank", old, 1, 1, db)
    assert hit["frequency"] == 3 and hit["next_offset"] == 2
    match = hit["matches"][0]
    assert match["start"] == 13 and match["end"] == 17
    assert article_content(article.id, db, old)["paragraphs"][0]["id"] == match["paragraph_id"]


def test_article_difficulty_changes_with_sentence_complexity(db, article_user):
    from app.api.routes import list_articles
    easy, _ = import_article(db, article_user.id, {"title":"Cats", "content":"Cats run. Dogs sit."})
    hard, _ = import_article(db, article_user.id, {"title":"Research", "content":
        "Interdisciplinary investigations characterize methodological limitations throughout experimental observations."})
    assert easy.difficulty_level == 1 < hard.difficulty_level
    assert [a.id for a in list_articles(db=db, difficulty_min=hard.difficulty_level)] == [hard.id]
