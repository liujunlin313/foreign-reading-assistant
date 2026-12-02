import pytest
from fastapi import HTTPException
from app.api import context_ai
from app.core.config import settings
from app.core.identity import current_user_id
from app.models.entities import User
from app.services.article_import import import_article


@pytest.mark.asyncio
async def test_ai_uses_local_versioned_text_and_only_valid_citations(db, monkeypatch):
    user = current_user_id()
    db.add(User(id=user, username="source-test")); db.commit()
    article,_=import_article(db,user,{"title":"Trees","content":"An oak grew here.\n\nIt sheltered birds."})
    req=context_ai.Question(kind="article", id=article.id, version=article.current_version_id, block_no=1,
                            start=0,end=2,question="it 指什么？")
    monkeypatch.setattr(settings,"deepseek_api_key","")
    local=await context_ai.explain(req,db)
    assert local["mode"]=="source_only" and local["citations"][0]["text"]=="An oak grew here."
    monkeypatch.setattr(settings,"deepseek_api_key","test")
    async def fake(self, messages):
        assert '"selection": "It"' in messages[-1]["content"]
        return {"choices":[{"message":{"content":'{"answer":"指前段的橡树。","citations":[1]}'}}]}
    monkeypatch.setattr(context_ai.DeepSeekClient,"chat",fake)
    output=await context_ai.explain(req,db)
    assert output["mode"]=="model" and output["citations"][0]["block_no"]==0
    req.end=9000
    with pytest.raises(HTTPException) as error:
        await context_ai.explain(req,db)
    assert error.value.status_code==422
