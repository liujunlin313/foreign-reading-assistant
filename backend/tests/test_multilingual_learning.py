from app.services.article_import import import_article
from app.models.entities import User
from app.core.identity import current_user_id
from app.api.insights import insights
from app.api.concordance import concordance
from reading_terms import spans
import pytest


@pytest.mark.asyncio
async def test_cjk_segments_sentence_offsets_and_recommendation(db):
    uid = current_user_id()
    db.add(User(id=uid, username="reading-test")); db.commit()
    a, _ = import_article(db, uid, {"title":"都市", "language":"ja", "content":"都市の鉄道。都市の電車！"})
    cv = a.versions[0]
    assert cv.sentence_count == 2 and cv.word_count > 2
    assert a.difficulty_detail["method"] == "script_length_v1"
    info = await insights("article", a.id, cv.id, db)
    term = next(row for row in info["keywords"] if row["term"] == "都市")
    assert term["count"] == 2 and term["start"] == 0
    hits = await concordance("article", a.id, "都市", cv.id, 0, 3, db)
    assert len(hits["matches"]) == 2
    assert all(w == "प्रकाश" for w, _, _ in spans("प्रकाश प्रकाश"))


def test_rank_owned_articles_using_only_same_language_evidence(db):
    from sqlalchemy import select
    from app.api.insights import recommendations
    from app.api.wordbook import Passage, save_passage
    from app.models.entities import Vocabulary
    from app.schemas.learning import VocabularyRead
    from reading_terms import vocabulary_key

    owner = current_user_id()
    db.add_all([User(id=owner, username="reader-lang"), User(id="other", username="other-reader")])
    db.commit()
    text = "Gift Winter Wind. Übersetzen wir das!"
    de, _ = import_article(db, owner, {"title":"Deutsch", "language":"de", "content":text})
    en, _ = import_article(db, owner, {"title":"English", "language":"en", "content":"Gift giving is fun."})
    import_article(db, "other", {"title":"Private", "language":"de", "content":text})
    for article in [de, en]:
        edition = article.versions[0]
        para = edition.paragraphs[0]
        save_passage(Passage(kind="article", id=article.id, version_id=edition.id, title=article.title,
                             block_no=0, paragraph_id=para.id, start=0, end=4,
                             text=para.content, term="Gift"), db)
    words = db.scalars(select(Vocabulary).where(Vocabulary.term == "Gift")).all()
    assert {w.language for w in words} == {"en", "de"}
    assert {VocabularyRead.model_validate(w, from_attributes=True).normalized_term for w in words} == {"gift"}
    for w in words:
        w.mastery_level = 5
    for term in ("Winter", "Wind"):
        db.add(Vocabulary(user_id=owner, term=term, normalized_term=vocabulary_key(term, "de"), mastery_level=4))
    db.commit()
    result = recommendations(target=2, language="de", db=db)
    assert result["candidate_count"] == 1
    entry = result["items"][0]
    assert entry["id"] == de.id and entry["familiarity"] == 1
    assert entry["personal_difficulty_level"] == max(1, de.difficulty_level - 1)
    assert de.versions[0].sentence_count == 2
    assert recommendations(target=2, language="en", db=db)["items"][0]["personal_difficulty_level"] is None
