import pytest
from fastapi import HTTPException
from app.api import editions as api
from app.services import debian_news


def test_catalogue_limits_lingua_and_localized_acquisition(db, monkeypatch):
    for lang in ("cs", "ko", "sv"):
        api.validate(debian_news.SOURCE, lang)
        with pytest.raises(HTTPException):
            api.validate("global-voices", lang)
    with pytest.raises(HTTPException):
        api.validate(debian_news.SOURCE, "ar")
    markup = """<html lang="ko"><div id="content"><h1>새 공지</h1><p>공개된 한국어 본문입니다.</p>
               <p>두 번째 문단입니다.</p></div><div id="fineprint">© 2023-2026 SPI
               <a href="../../license" rel="copyright">License</a></div></html>""".encode()
    monkeypatch.setattr(debian_news, "_read", lambda url, limit: markup)
    debian_news._paper.cache_clear()
    selection = api.Selection(source=debian_news.SOURCE, language="ko", id="20230610")
    first = api.acquire(selection, db)
    again = api.acquire(selection, db)
    assert first["article_id"] == again["article_id"] and again["status"] == "local"
    assert "2023-2026" in debian_news.download("ko", selection.id)["author"]
    with pytest.raises(debian_news.SourceError, match="语种"):
        debian_news.download("fr", selection.id)
    with pytest.raises(ValueError):
        debian_news.download("ko", "20110101")
    debian_news._paper.cache_clear()


def test_discover_uses_the_language_translation_directory(monkeypatch):
    def tree(path, bucket, ref=None):
        if path == "korean/News":
            return [{"type": "tree", "name": "2023"}]
        assert path == "korean/News/2023"
        return [{"type": "blob", "name": "20230610.wml"}, {"type": "blob", "name": "index.wml"}]
    monkeypatch.setattr(debian_news, "_tree", tree)
    monkeypatch.setattr(debian_news, "_paper", lambda lang, id, bucket:
                        {"title": "새 소식", "content": "공개된 공지", "source_url": "https://www.debian.org/",
                         "author": "Debian", "published_at": debian_news._day(id)})
    assert debian_news.search("ko", "공지", 1)[0]["id"] == "20230610"
    assert debian_news.search("ko", "다른", 1) == []
