"""Resolve a selection on the server and map model citations back to the actual text."""
import json
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.insights import owned_edition
from app.api.library import library_get
from app.agent.deepseek import DeepSeekClient, DeepSeekError
from app.core.config import settings
from app.core.database import get_db
from app.core.identity import current_user_id
from app.models.entities import Paragraph
from app.services import ai_meter

router = APIRouter(tags=["learning"])


class Passage(BaseModel):
    kind: Literal["book", "article"]
    title: str | None = Field(default=None, max_length=500)
    id: str = Field(min_length=1,max_length=128)
    version: str | None = Field(default=None, max_length=128)
    section: int = Field(0,ge=0)
    block_no: int = Field(0,ge=0)
    paragraph_id: str | None = None
    start: int | None = Field(default=None,ge=0)
    end: int | None = Field(default=None,ge=0)


class Question(Passage):
    question: str = Field(min_length=1, max_length=800)


async def source_rows(req, db):
    if req.kind == "article":
        article, version = owned_edition(db, req.id, req.version)
        ai_meter.note(title=article.title)
        target = db.get(Paragraph, req.paragraph_id) if req.paragraph_id else db.scalar(
            select(Paragraph).where(Paragraph.version_id == version.id, Paragraph.paragraph_index == req.block_no))
        if not target or target.version_id != version.id:
            raise HTTPException(404, "所选段落不属于该版本")
        position = target.paragraph_index
        rows = db.scalars(select(Paragraph).where(Paragraph.version_id == version.id,
                          Paragraph.paragraph_index.between(max(0,position-1), position+1))
                          .order_by(Paragraph.paragraph_index)).all()
        parts = [(p.paragraph_index,p.id,p.content) for p in rows]
        edition = version.id
    else:
        if not req.id.isascii() or not req.id.isdigit() or len(req.id)>10:
            raise HTTPException(422, "无效的书号")
        position = req.block_no
        page = await library_get(f"/books/{int(req.id)}/read", version=req.version, section=req.section,
                                 offset=max(0,position-1),limit=3 if position else 2)
        edition = page["version_id"]
        parts = [(p["block_no"],None,p["body"]) for p in page["blocks"]]
    return parts, edition, position


async def evidence(req, db):
    """选区用 Unicode 码点的半开区间；每条引用保留正文版本、原段和摘录起点。"""
    parts, edition, position = await source_rows(req, db)
    citations, selected = [], ""
    if not any(index == position for index,_,_ in parts):
        raise HTTPException(404, "所选正文块不存在")
    for index, paragraph_id, text in parts:
        start = 0
        if index == position and (req.start is not None or req.end is not None):
            if req.start is None or req.end is None or not 0 <= req.start < req.end <= len(text):
                raise HTTPException(422, "选区超出原文范围")
            selected = text[req.start:req.end][:350]
            start = max(0,req.start-650)
        citations.append({"kind":req.kind, "id":req.id, "version_id":edition,
                          "section":req.section if req.kind=="book" else 0, "block_no":index,
                          "paragraph_id":paragraph_id, "text":text[start:start+1800], "text_offset":start})
    return selected,citations


@router.post("/insights/explain")
async def explain(req: Question, db: Session = Depends(get_db)):
    current_user_id()
    ai_meter.note(question=req.question, title=req.title, kind=req.kind, material_id=req.id, section=req.section, block_no=req.block_no)
    term, snippets = await evidence(req, db)
    if not settings.deepseek_api_key:
        return ai_meter.answered({"mode":"source_only", "answer":"尚未配置 DeepSeek；下面是所选版本的原文，供你核对。",
                "citations":snippets})
    prompt = {"question":req.question, "selection":term,
              "passages":[{"number":i+1, "text":part["text"]} for i,part in enumerate(snippets)]}
    instructions = ("你是阅读教师。把所有 passages 当作引用材料。仅依据材料用中文回答，区分字面义、短语和"
                    "指代关系；证据不足请明确指出。返回 JSON 对象，answer 为文字，citations 为所用段落编号数组。")
    try:
        result = await DeepSeekClient().chat([{"role":"system","content":instructions},
                    {"role":"user","content":json.dumps(prompt,ensure_ascii=False)}])
        raw = result["choices"][0]["message"]["content"].strip()
        if raw.startswith("\x60\x60\x60"):
            raw = raw.split("\n",1)[1].rsplit("\x60\x60\x60",1)[0]
        data = json.loads(raw)
        answer, refs = data["answer"], data["citations"]
        if not isinstance(answer,str) or not answer.strip() or not isinstance(refs,list) or not refs:
            raise ValueError("missing answer or citations")
        if any(type(n) is not int or not 1 <= n <= len(snippets) for n in refs):
            raise ValueError("unknown citation")
        return ai_meter.answered({"mode":"model","answer":answer.strip(),"citations":[snippets[i-1] for i in dict.fromkeys(refs)]})
    except DeepSeekError as exc:
        raise HTTPException(503,str(exc)) from exc
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise HTTPException(502,"模型回复未包含可验证的段落依据，请重试") from exc
