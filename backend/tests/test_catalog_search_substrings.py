from app.api.routes import search_articles
from app.core.identity import current_user_id
from app.models.entities import User
from app.services.article_import import import_article


def test_global_cjk_search_matches_raw_passage_in_own_current_version(db):
    uid = current_user_id()
    db.add_all([User(id=uid, username="reader-search"), User(id="neighbour", username="neighbour")])
    db.commit()
    raw = "城市公共交通正在改善，氣候變遷也很重要。"
    article, _ = import_article(db, uid, {"title":"观察", "content":raw, "language":"zh"})
    import_article(db, "neighbour", {"title":"别人的日记", "content":raw, "language":"zh"})
    import_article(db, uid, {"title":"東京", "content":"電車で公共交通を利用する。", "language":"ja"})
    for term in ("公共交通", "气候"):
        response = search_articles(term, db=db, language="zh")
        assert [r["id"] for r in response["articles"]] == [article.id]
        assert response["articles"][0]["paragraphs"] == [raw]
    assert search_articles("公共交通", db=db, language="ja")["total"] == 1
