"""Dictionary lookup and vocabulary passages shared by book and article readers."""
import re
from functools import lru_cache
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session
from typing import Literal

from app.api.routes import ensure_user
from app.core.config import settings
from app.core.identity import current_user_id
from reading_terms import vocabulary_key
from app.core.database import get_db
from app.services.catalog_access import can_read
from app.models.entities import Article, ArticleVersion, Paragraph, Sentence
from app.models.entities import Vocabulary, VocabularyPassage, VocabularySource, uid

router = APIRouter(tags=["vocabulary"])

# Original concise glosses for common reading terms. Larger English vocabulary
# is served by Free Dictionary API with attribution kept alongside the gloss.
LOCAL = {
    "bank": "银行；河岸", "account": "账户；记述；解释", "take into account": "把……考虑在内",
    "set out": "出发；着手；阐明", "in turn": "依次；转而", "lead": "引导；领先；铅",
    "novel": "小说；新颖的", "research": "研究；调查", "study": "学习；研究",
    "evidence": "证据；依据", "science": "科学", "scientific": "科学的",
    "climate": "气候", "change": "变化；改变", "environment": "环境",
    "urban": "城市的", "impact": "影响；冲击", "sleep": "睡眠", "health": "健康",
    "war": "战争", "peace": "和平", "society": "社会", "learning": "学习",
    "artificial intelligence": "人工智能", "economy": "经济", "value": "价值；重视",
    "matter": "物质；事情；要紧", "record": "记录；记载", "context": "语境；背景",
    "light": "光；轻的；点亮", "spring": "春天；泉水；弹簧", "read": "阅读",
}


@lru_cache(maxsize=1024)
def dictionary_entry(term: str):
    if term in LOCAL:
        return {"term": term, "definition": LOCAL[term], "source": "内置基础词表"}
    try:
        with httpx.Client(timeout=4.0, follow_redirects=False) as client:
            response = client.get("https://api.dictionaryapi.dev/api/v2/entries/en/" + quote(term, safe=""))
        if response.status_code == 404:
            return {"term": term, "definition": None, "source": "Free Dictionary API"}
        response.raise_for_status()
        rows = response.json()
        for entry in rows:
            for meaning in entry.get("meanings", []):
                definitions = [item["definition"] for item in meaning.get("definitions", []) if item.get("definition")]
                if definitions:
                    return {"term": term, "definition": " / ".join(definitions[:2]),
                            "part_of_speech": meaning.get("partOfSpeech"), "source": "Free Dictionary API",
                            "source_url": "https://en.wiktionary.org/wiki/" + quote(term, safe=""),
                            "license": entry.get("license", {}).get("name")}
        return {"term": term, "definition": None, "source": "Free Dictionary API"}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(503, "词典服务暂时无法连接，可先收藏原句，再重新查询。") from exc


@lru_cache(maxsize=512)
def multilingual_entry(term, language):
    from lxml.html import fragment_fromstring
    url = "https://en.wiktionary.org/wiki/" + quote(term, safe="")
    try:
        response = httpx.get("https://en.wiktionary.org/api/rest_v1/page/definition/" + quote(term, safe=""),
                             headers={"User-Agent": "LinguaFlow-Reader/1.0"}, timeout=7)
        if response.status_code == 404:
            entries = []
        else:
            response.raise_for_status()
            entries = response.json().get(language, [])
        meanings = [fragment_fromstring(d["definition"], create_parent="div").text_content()
                    for entry in entries for d in entry.get("definitions", []) if d.get("definition")]
        return {"term": term, "definition": " / ".join(meanings[:2]) or None,
                "source": "Wiktionary", "source_url": url, "license": "CC BY-SA"}
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, "多语词典暂时无法连接，可先收藏原句") from exc


@router.get("/dictionary")
def lookup(term: str = Query(min_length=1, max_length=100), language: str = "en"):
    normalized = " ".join(term.lower().split()).replace("’", "'")
    if language != "en":
        from app.services.editions import EDITION_LABELS
        if language not in EDITION_LABELS or not normalized or not any(c.isalpha() for c in normalized):
            raise HTTPException(422, "无效的词条或语种")
        return multilingual_entry(normalized, language)
    if not re.fullmatch(r"[a-z]+(?:[ '-][a-z]+)*", normalized):
        raise HTTPException(422, "请选中一个英文单词或短语")
    return dictionary_entry(normalized)


class Passage(BaseModel):
    kind: Literal["article", "book"]
    id: str = Field(min_length=1, max_length=128)
    version_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=500)
    language: str = Field(default='en', pattern=r'^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$')
    section: int = Field(default=0, ge=0)
    block_no: int = Field(ge=0)
    paragraph_id: str | None = Field(default=None, max_length=64)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=100000)
    term: str = Field(min_length=1, max_length=100)
    definition: str | None = Field(default=None, max_length=2500)


@router.post("/vocabulary/passages", status_code=201)
def save_passage(payload: Passage, db: Session = Depends(get_db)):
    text = payload.text
    title = payload.title
    sentence = None
    if payload.kind == "article":
        paragraph = db.get(Paragraph, payload.paragraph_id) if payload.paragraph_id else None
        version = db.get(ArticleVersion, payload.version_id)
        article = db.get(Article, payload.id)
        if (not can_read(db, article, current_user_id()) or not version or version.article_id != article.id
                or not paragraph or paragraph.version_id != version.id or paragraph.paragraph_index != payload.block_no):
            raise HTTPException(422, "所选位置与文章版本不匹配")
        text, title = paragraph.content, article.title
        sentence = db.scalar(select(Sentence).where(
            Sentence.paragraph_id == paragraph.id, Sentence.char_start <= paragraph.char_start + payload.start,
            Sentence.char_end >= paragraph.char_start + payload.end))
    if payload.end > len(text) or text[payload.start:payload.end] != payload.term or not payload.term.strip():
        raise HTTPException(422, "选区和原文不一致，请重新选择")
    context = sentence.content if sentence else _excerpt(text, payload.start, payload.end)
    ensure_user(db)
    normalized = vocabulary_key(payload.term, article.language if payload.kind == "article" else payload.language)
    db.execute(insert(Vocabulary).values(
        id=uid(), user_id=current_user_id(), term=payload.term, normalized_term=normalized,
        base_definition=payload.definition).on_conflict_do_nothing(index_elements=["user_id", "normalized_term"]))
    item = db.scalar(select(Vocabulary).where(Vocabulary.user_id == current_user_id(),
                                              Vocabulary.normalized_term == normalized))
    if payload.definition and not item.base_definition:
        item.base_definition = payload.definition
    db.execute(insert(VocabularyPassage).values(
        vocabulary_id=item.id, kind=payload.kind, material_id=payload.id, version_id=payload.version_id,
        title=title, section=payload.section, block_no=payload.block_no, paragraph_id=payload.paragraph_id,
        start=payload.start, end=payload.end, context_text=context).on_conflict_do_nothing())
    db.commit()
    return {"id": item.id, "term": item.term}


def _excerpt(text, start, end):
    before = list(re.finditer(r"[.!?](?:[”’\"])?\s+", text[:start]))
    after = re.search(r"[.!?](?=\s|$)", text[end:])
    left = before[-1].end() if before else 0
    right = end + after.end() if after else len(text)
    return text[max(left, start - 350):min(right, end + 350)].strip()


def owned(db, vocabulary_id):
    row = db.get(Vocabulary, vocabulary_id)
    if not row or row.user_id != current_user_id():
        raise HTTPException(404, "生词不存在")
    return row


@router.get("/vocabulary/{vocabulary_id}/sources")
def sources(vocabulary_id: str, db: Session = Depends(get_db)):
    row = owned(db, vocabulary_id)
    passages = db.scalars(select(VocabularyPassage).where(VocabularyPassage.vocabulary_id == row.id)
                          .order_by(VocabularyPassage.added_at.desc())).all()
    result = [{"kind": p.kind, "id": p.material_id, "version_id": p.version_id, "title": p.title,
               "section": p.section, "block_no": p.block_no, "paragraph_id": p.paragraph_id,
               "start": p.start, "end": p.end, "context": p.context_text} for p in passages]
    for previous in row.sources:
        article = db.get(Article, previous.article_id)
        if not can_read(db, article, current_user_id()):
            continue
        sentence = db.get(Sentence, previous.sentence_id) if previous.sentence_id else None
        result.append({"kind": "article", "id": previous.article_id, "version_id": previous.version_id,
                       "title": article.title if article else "文章", "context": previous.context_text,
                       "paragraph_id": sentence.paragraph_id if sentence else None})
    return result


class Mastery(BaseModel):
    mastery_level: int = Field(ge=0, le=5)


@router.patch("/vocabulary/{vocabulary_id}")
def mark(vocabulary_id: str, payload: Mastery, db: Session = Depends(get_db)):
    row = owned(db, vocabulary_id)
    row.mastery_level = payload.mastery_level
    row.status = "mastered" if payload.mastery_level == 5 else "learning"
    db.commit()
    return {"id": row.id, "mastery_level": row.mastery_level, "status": row.status}


@router.delete("/vocabulary/{vocabulary_id}", status_code=204)
def remove(vocabulary_id: str, db: Session = Depends(get_db)):
    row = owned(db, vocabulary_id)
    db.execute(delete(VocabularyPassage).where(VocabularyPassage.vocabulary_id == row.id))
    db.delete(row)
    db.commit()

