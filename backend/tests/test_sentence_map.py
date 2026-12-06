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


def test_introductory_clause_does_not_discard_anchored_main_clause():
    text = "Although it rained, we opened the window."
    data = dict(translation="尽管下雨了，我们还是打开了窗户。", backbone="我们打开窗户。",
                skeleton=[span("从句",1,3,"Although it rained"), span("主语",5,5,"we"),
                          span("谓语",6,6,"opened"), span("宾语",7,8,"the window")])
    result = annotated(text, SentenceMap(**data))
    assert not result["unplaced"]
    assert [text[s["start"]:s["end"]] for s in result["skeleton"]] == ["we", "opened", "the window"]
    data["skeleton"] = data["skeleton"][:1]
    assert annotated(text, SentenceMap(**data))["unplaced"] == ["主干"]


def test_relative_marker_is_on_its_clause_and_not_another_who():
    text = "People who study help friends who struggle."
    data = dict(translation="用功的人帮助遇到困难的朋友。", backbone="人帮助朋友。",
        skeleton=[span("谓语",4,4,"help")], layers=[dict(kind="从句",title="修饰朋友的定语从句",
        explanation="who 指向 friends。", spans=[span("从句",6,7,"who struggle"),span("关联对象",5,5,"friends")])])
    layer = annotated(text, SentenceMap(**data))["layers"][0]
    marker = next(s for s in layer["spans"] if s["role"] == "引导词")
    assert text[marker["start"]:marker["end"]] == "who" and marker["start"] == text.rindex("who")


@pytest.mark.asyncio
async def test_book_uses_edition_section_and_full_sentence(db, monkeypatch):
    from app.api import context_ai

    text = "Birds gather. " + SENTENCE
    calls = []
    language = "en"

    async def library(path, **params):
        calls.append((path,params))
        if path.endswith("/contents"):
            return {"book":{"title":"Meadow", "language":language}}
        return {"version_id":"v2", "blocks":[{"block_no":32, "body":text}]}

    async def chat(self,messages):
        return {"choices":[{"message":{"content":json.dumps(answer())}}]}

    ensure_user(db)
    monkeypatch.setattr(context_ai, "library_get", library)
    monkeypatch.setattr(api, "library_get", library)
    monkeypatch.setattr(api.DeepSeekClient, "chat", chat)
    req = api.SentenceSelection(kind="book", id="42", version="v2", section=5, block_no=32,
                                start=text.index(SENTENCE), end=len(text), sentence=SENTENCE)
    assert len((await api.sentence_analysis(req,db))["layers"]) == 2
    assert calls[:2] == [("/books/42/read",dict(version="v2", section=5, offset=31, limit=3)),
                         ("/books/42/contents",dict(version="v2"))]
    language = "fr"
    with pytest.raises(HTTPException) as mismatch:
        await api.sentence_analysis(req,db)
    assert mismatch.value.status_code == 422
    with pytest.raises(HTTPException) as position:
        await api.sentence_analysis(req.model_copy(update={"block_no":30}),db)
    assert position.value.status_code == 409
