import pytest
from fastapi import HTTPException
from app.api import editions as api
from app.services import editions as sources


def test_language_routes_and_real_text_dedup(db, monkeypatch):
    listing = api.languages()
    assert len({row["code"] for row in listing["languages"]}) > 10
    assert next(row for row in listing["languages"] if row["code"] == "ar")["rtl"]
    with pytest.raises(HTTPException):
        api.validate("plos-biology", "ja")
    post = {"id": 330, "status": "publish", "title": {"rendered": "日本の街"},
            "link": "https://jp.globalvoices.org/2026/02/03/330/", "date_gmt": "2026-02-03T00:00:00",
            "content": {"rendered": "<p>都市の公共交通を調べます。</p><p>次の段落です。</p>"},
            "_embedded": {"author": [{"name": "Author"}]}}
    monkeypatch.setattr(sources, "_request", lambda url: post)
    selection = api.Selection(source="global-voices", language="ja", id="330")
    first = api.acquire(selection, db)
    monkeypatch.setattr(sources, "_request", lambda _: pytest.fail("local repeat called publisher"))
    again = api.acquire(selection, db)
    assert first["article_id"] == again["article_id"] and again["status"] == "local"
