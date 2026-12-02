"""Analyze user selections locally; chapter packets keep the same anchors on offline devices."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from reader_lexicon import coverage
from reader_lexicon.analysis import anchors, selection
from app.services.lexical_entries import local_entry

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
        value=local_entry(hit.lemma,payload.language)
        entries.append({**(value or {"definition":None,"term_language":payload.language,"definition_language":None}),
                        "lemma":hit.lemma,"surface":payload.text[hit.start:hit.end],"kind":hit.kind,
                        "start":hit.start,"end":hit.end})
    return {"options":entries,"coverage":coverage(payload.language)}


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
            entry=local_entry(hit.lemma,payload.language)
            if entry:
                entries[hit.lemma]=entry
                spans.append([para.offset+hit.start,para.offset+hit.end,hit.lemma,hit.kind])
        rows.append({"block_no":para.block_no,"spans":spans})
    return {"paragraphs":rows,"entries":entries,"coverage":coverage(payload.language)}

