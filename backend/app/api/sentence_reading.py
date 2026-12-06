from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy.orm import Session

from app.agent.deepseek import DeepSeekClient, DeepSeekError
from app.api.context_ai import Passage, source_rows
from app.api.library import library_get
from app.core.database import get_db
from app.core.identity import current_user_id
from app.models.entities import Article
from app.services import ai_meter
from app.services.analysis import AnalysisService

router = APIRouter(tags=["learning"])


class SentenceSelection(Passage):
    version: str = Field(min_length=1, max_length=128)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    sentence: str = Field(min_length=1, max_length=6000)


@router.post("/reading/sentence-analysis")
async def sentence_analysis(req: SentenceSelection, db: Session = Depends(get_db)):
    actor = current_user_id()
    rows, version, position = await source_rows(req, db)
    row = next((r for r in rows if r[0] == req.block_no), None)
    if (version != req.version or position != req.block_no or not row or
            (req.paragraph_id and req.paragraph_id != row[1]) or
            not 0 <= req.start < req.end <= len(row[2]) or row[2][req.start:req.end] != req.sentence):
        raise HTTPException(409, "句子位置或原文版本已改变，请重新选择。")
    if req.kind == "article":
        language = db.get(Article,req.id).language
        source = {"article_id":req.id, "version_id":version, "paragraph_id":row[1]}
    else:
        toc = await library_get(f"/books/{int(req.id)}/contents",version=version)
        language = toc["book"].get("language") or "en"
        source = {}
    if language.lower().split("-")[0] != "en":
        raise HTTPException(422, "本句解析目前支持英语。")
    context = "\n".join(r[2][-360:] if r[0]<position else r[2][:360] if r[0]>position else
                        r[2][max(0,req.start-240):req.start] + " […] " + r[2][req.end:req.end+240]
                        for r in rows)
    ai_meter.note(question="解析本句", kind=req.kind, material_id=req.id, title=req.title,
                  section=req.section, block_no=position)
    try:
        result = await AnalysisService(db, DeepSeekClient(), actor).map_sentence(req.sentence,context,**source)
    except DeepSeekError as exc:
        raise HTTPException(503,str(exc)) from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(502,"解析结果未能通过校验，请重试。") from exc
    ai_meter.note(answer=result["translation"], mode="sentence_map")
    return result
