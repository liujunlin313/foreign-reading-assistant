"""Analyze user selections locally; chapter packets keep the same anchors on offline devices."""
import asyncio
import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from reader_lexicon import coverage
from reader_lexicon.analysis import anchors, selection
from app.agent.deepseek import DeepSeekClient, DeepSeekError
from app.core.config import settings
from app.services.lexical_entries import entry_for_anchor

router=APIRouter(prefix="/dictionary",tags=["vocabulary"])
LANGUAGE=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}$"


class Selection(BaseModel):
    language: str = Field(pattern=LANGUAGE)
    text: str = Field(min_length=1,max_length=100000)
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def valid_span(self):
        if not self.start < self.end <= len(self.text) or self.end-self.start>100:
            raise ValueError("选区超出正文，或超过 100 个字符")
        return self


@router.get("/coverage")
def capabilities():
    return {"languages":[coverage(lang) for lang in ("en","ja","zh")],"offset_unit":"unicode_code_point"}


@router.post("/selection")
def resolve(payload:Selection):
    entries=[]
    seen=set()
    for hit in selection(payload.text,payload.start,payload.end,payload.language):
        key=(hit.start,hit.end,hit.lemma)
        if key in seen:continue
        seen.add(key)
        value=entry_for_anchor(hit,payload.language,payload.text)
        entries.append({**(value or {"definition":None,"term_language":payload.language,"definition_language":None}),
                        "lemma":hit.lemma,"surface":payload.text[hit.start:hit.end],"kind":hit.kind,
                        "start":hit.start,"end":hit.end})
    return {"options":entries,"coverage":coverage(payload.language),
            "can_supplement":bool(settings.deepseek_api_key)}


class BilingualSelection(Selection):
    lemma: str = Field(min_length=1, max_length=100)


@router.post("/selection/bilingual")
async def fill_gloss(payload: BilingualSelection):
    """Fill dictionary gaps on demand, using only a short excerpt around this selection."""
    span = next((hit for hit in selection(payload.text, payload.start, payload.end, payload.language)
                 if (hit.start, hit.end, hit.lemma) == (payload.start, payload.end, payload.lemma)), None)
    if not span:
        raise HTTPException(422, "所选词形与正文不符")
    entry = entry_for_anchor(span, payload.language, payload.text) or {}
    if (entry.get("gloss_zh") and entry.get("detail_en")) or (entry.get("acronym") and not entry.get("full_form")):
        return entry
    if not settings.deepseek_api_key:
        return entry
    prompt = ("你编写双语阅读词卡。以下 JSON 是待释义的材料。根据选词及其语境，"
              "输出 JSON 对象，gloss_zh 为简短中文解释，detail_en 为一至两句英文释义。"
              "有词典释义时保持该词义，有全称时按给出的全称释义。证据不足时将相应项填 null。")
    excerpt = {"language": payload.language, "term": payload.text[span.start:span.end],
               "context": payload.text[max(0, span.start - 220):span.end + 220],
               "lemma": span.lemma, "full_form": entry.get("full_form"),
               "dictionary": entry.get("detail_en") or entry.get("gloss_zh")}
    try:
        async with asyncio.timeout(18):
            result = await DeepSeekClient(timeout=16).chat([{"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(excerpt, ensure_ascii=False)}])
        raw = result["choices"][0]["message"]["content"].strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]
        data = json.loads(raw)
        zh, en = data.get("gloss_zh"), data.get("detail_en")
        zh = entry.get("gloss_zh") or (zh.strip()[:140] if isinstance(zh, str) and any("\u3400" <= c <= "\u9fff" for c in zh) else None)
        en = entry.get("detail_en") or (en.strip()[:600] if isinstance(en, str) and any("a" <= c.lower() <= "z" for c in en) else None)
        if not zh and not en:
            return entry
        return {**entry, "gloss_zh": zh, "detail_en": en, "definition": zh or en,
                "definition_language": "zh" if zh else "en", "term_language": payload.language,
                "source": " · ".join(filter(None, (entry.get("source"), "AI 辅助释义")))}
    except (TimeoutError, DeepSeekError, KeyError, ValueError, TypeError, AttributeError, IndexError):
        return entry


class Paragraph(BaseModel):
    block_no: int = Field(ge=0)
    offset: int = Field(default=0,ge=0)
    text: str = Field(max_length=10000)


class Packet(BaseModel):
    language: str = Field(pattern=LANGUAGE)
    paragraphs: list[Paragraph] = Field(max_length=50)


@router.post("/offline")
def offline_packet(payload:Packet):
    if sum(len(p.text) for p in payload.paragraphs)>50000:
        raise HTTPException(422,"每批离线词典最多处理 50,000 个字符")
    rows,entries=[],{}
    for para in payload.paragraphs:
        spans=[]
        seen=set()
        for hit in anchors(para.text,payload.language):
            if hit in seen:continue
            seen.add(hit)
            entry=entry_for_anchor(hit,payload.language,para.text)
            if entry:
                # A paragraph may define an abbreviation differently from another.
                key = hit.lemma
                span = [para.offset+hit.start, para.offset+hit.end, hit.lemma, hit.kind]
                if hit.kind == "acronym" and entry.get("full_form"):
                    key = hit.lemma + ":" + entry["full_form"]
                    span.append(key)
                entries[key] = entry
                spans.append(span)
        rows.append({"block_no":para.block_no,"spans":spans})
    return {"paragraphs":rows,"entries":entries,"coverage":coverage(payload.language)}

