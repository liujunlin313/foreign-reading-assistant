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
