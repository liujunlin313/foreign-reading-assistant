import json
import pytest
from fastapi import HTTPException
from app.api import sentence_reading as api
from app.api.routes import ensure_user
from app.core.identity import active_user
from app.models.entities import Paragraph
from app.services.article_import import import_article
from app.services.sentence_map import SentenceMap, annotated

SENTENCE = "Birds and bees move and rest."
def span(role, first, last, quote):
    return dict(role=role, first=first, last=last, quote=quote)


def answer():
    return dict(translation="鸟和蜜蜂会活动，也会休息。", backbone="并列主语共同执行两个动作。",
        skeleton=[span("主语",1,3,"Birds and bees"), span("谓语",4,6,"move and rest")],
        layers=[dict(kind="并列",title=title,explanation="两项形成并列。",spans=[
            span("并列项",n,n,a),span("连接词",n+1,n+1,"and"),span("并列项",n+2,n+2,b)])
            for n,a,b,title in [(1,"Birds","bees","并列主语"),(4,"move","rest","并列谓语")]])


def test_two_occurrences_and_rejected_anchors():
    result=answer()
    a,b=annotated(SENTENCE,SentenceMap(**result))["layers"]
    assert [x["spans"][1]["start"] for x in (a,b)] == [6,20]
    result["layers"][1]["spans"][1]["first"]=2
    result["layers"][1]["spans"][1]["last"]=2
    good=annotated(SENTENCE,SentenceMap(**result))
    assert len(good["layers"])==1 and good["unplaced"]==["并列谓语"]
    result["layers"][0]["spans"][0]["quote"]="Bird"
    assert not annotated(SENTENCE,SentenceMap(**result))["layers"]


@pytest.mark.asyncio
async def test_version_source_access_cache_and_repair(db,monkeypatch):
    actor=ensure_user(db)
    content="😀 Before. "+SENTENCE+" After."
    article,_=import_article(db,actor.id,{"title":"Meadow","content":content,"source_type":"upload"})
    para=db.query(Paragraph).filter_by(version_id=article.current_version_id).one()
    start=content.index(SENTENCE)
    req=api.SentenceSelection(kind="article",id=article.id,version=para.version_id,paragraph_id=para.id,
        block_no=0,start=start,end=start+len(SENTENCE),sentence=SENTENCE)
    calls=[]
    async def chat(self,messages):
        calls.append(True)
        data=answer()
        if len(calls)==1:
            data["layers"][0]["spans"][1]["quote"]="or"
        return {"choices":[{"message":{"content":json.dumps(data)}}]}
    monkeypatch.setattr(api.DeepSeekClient,"chat",chat)
    assert not (await api.sentence_analysis(req,db))["cached"]
    assert (await api.sentence_analysis(req,db))["cached"] and len(calls)==2
    with pytest.raises(HTTPException) as mismatch:
        await api.sentence_analysis(req.model_copy(update={"start":0}),db)
    assert mismatch.value.status_code==409
    token=active_user.set("other-reader")
    try:
        with pytest.raises(HTTPException) as private:
            await api.sentence_analysis(req,db)
        assert private.value.status_code==404
    finally:
        active_user.reset(token)
