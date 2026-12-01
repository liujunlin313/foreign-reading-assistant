from app.models.entities import User, Article, ArticleVersion, Paragraph
import hashlib

def test_core_article_persistence(db):
    user = User(id="u1", username="tester")
    db.add(user); db.flush()
    text = "A first paragraph."
    digest = hashlib.sha256(text.encode()).hexdigest()
    article = Article(user_id=user.id, title="Test", status="ready", content_hash=digest)
    db.add(article); db.flush()
    version = ArticleVersion(article_id=article.id, version_number=1, content_hash=digest,
                             plain_text=text, word_count=3)
    db.add(version); db.flush()
    article.current_version_id = version.id
    para = Paragraph(version_id=version.id, paragraph_index=0, content=text,
                     char_start=0, char_end=len(text), content_hash=digest)
    db.add(para); db.commit()
    assert db.get(Article, article.id).title == "Test"
    assert db.get(Paragraph, para.id).char_end == len(text)
