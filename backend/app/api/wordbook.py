"""Dictionary lookup and vocabulary passages shared by book and article readers."""
import re
from functools import lru_cache
from uuid import UUID
from app.services.word_memory import location_key
from app.models.entities import WordEncounter, WordLookupReceipt
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session
from typing import Literal

from app.api.routes import ensure_user
from app.core.config import settings
from app.core.identity import current_user_id
from reading_terms import vocabulary_key
from reader_lexicon.basic import LOCAL
from app.services.lexical_entries import local_entry
from reader_lexicon import base_language
from reader_lexicon.acronyms import acronym_key
from reader_lexicon.analysis import selection
from app.core.database import get_db
from app.services.catalog_access import can_read
from app.models.entities import Article, ArticleVersion, Paragraph, Sentence
from app.models.entities import PassageSurface, Vocabulary, VocabularyLexeme, VocabularyPassage, VocabularySource, uid

router = APIRouter(tags=["vocabulary"])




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
    found = local_entry(term.strip(),language)
    if found:
        return {**found,"term":term}
    if base_language(language) != "en":
        from app.services.editions import EDITION_LABELS
        if language not in EDITION_LABELS or not normalized or not any(c.isalpha() for c in normalized):
            raise HTTPException(422, "无效的词条或语种")
        result = multilingual_entry(normalized, base_language(language))
        return {**result,"term_language":language,"definition_language":"en","local":False}
    if not re.fullmatch(r"[a-z]+(?:[ '-][a-z]+)*", normalized):
        raise HTTPException(422, "请选中一个英文单词或短语")
    return {**dictionary_entry(normalized),"term_language":language,"definition_language":"en","local":False}


class Passage(BaseModel):
    event_id: UUID | None = None
    ai_definition: str | None = Field(default=None, max_length=2500)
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
    lemma: str | None = Field(default=None, min_length=1, max_length=100)
    definition_language: str | None = Field(default=None, pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")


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
    language = article.language if payload.kind == "article" else payload.language
    term = payload.term
    if payload.lemma:
        valid = any(hit.start == payload.start and hit.end == payload.end and hit.lemma == payload.lemma
                    for hit in selection(text, payload.start, payload.end, language))
        if not valid:
            raise HTTPException(422, "词形与当前原文选区不匹配")
        term = payload.lemma
    key = location_key(payload.kind, payload.id, payload.version_id, payload.section,
                       payload.block_no, payload.start, payload.end)
    item = store_word(db, payload, term, language, key)
    if item is None:
        return {"id": None, "term": term, "inactive": True}
    passage_id = uid()
    added = db.execute(insert(VocabularyPassage).values(id=passage_id,
        vocabulary_id=item.id, kind=payload.kind, material_id=payload.id, version_id=payload.version_id,
        title=title, section=payload.section, block_no=payload.block_no, paragraph_id=payload.paragraph_id,
        start=payload.start, end=payload.end, context_text=context).on_conflict_do_nothing())
    if added.rowcount == 1:
        db.add(PassageSurface(passage_id=passage_id,surface=payload.term))
    if payload.ai_definition:
        db.execute(update(VocabularyPassage).where(
            VocabularyPassage.vocabulary_id == item.id, VocabularyPassage.kind == payload.kind,
            VocabularyPassage.material_id == payload.id, VocabularyPassage.version_id == payload.version_id,
            VocabularyPassage.section == payload.section, VocabularyPassage.block_no == payload.block_no,
            VocabularyPassage.start == payload.start, VocabularyPassage.end == payload.end
        ).values(ai_definition=payload.ai_definition))
    db.commit()
    return {"id": item.id, "term": item.term, "lookup_count": item.lookup_count}


class AskedWord(BaseModel):
    event_id: UUID
    term: str = Field(min_length=1, max_length=100)
    language: str = Field(default="en", pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")
    definition: str = Field(min_length=1, max_length=2500)
    definition_language: Literal["en", "zh"]


@router.post("/vocabulary/asked", status_code=201)
def save_asked_word(payload: AskedWord, db: Session = Depends(get_db)):
    ensure_user(db)
    term = payload.term.strip()
    if not term or not any(ch.isalpha() for ch in term):
        raise HTTPException(422, "请输入单词或短语")
    key = location_key("ask", term, payload.language, 0, 0, 0, 0)
    item = store_word(db, payload, term, payload.language, key)
    if item is None:
        return {"id": None, "inactive": True}
    db.commit()
    return {"id": item.id, "term": item.term, "lookup_count": item.lookup_count}


def store_word(db, payload, term, language, key):
    normalized = vocabulary_key(term, language)
    actor = current_user_id()
    new_id = uid()
    receipt = None
    if payload.event_id:
        # Take the write lock before looking up the card, including on retries.
        inserted = db.execute(insert(WordLookupReceipt).values(user_id=actor, event_id=str(payload.event_id),
            vocabulary_id=new_id, location_key=key).on_conflict_do_nothing())
        if not inserted.rowcount:
            receipt = db.get(WordLookupReceipt, (actor, str(payload.event_id)))
            old = db.get(Vocabulary, receipt.vocabulary_id)
            if receipt.location_key != key or (old and old.normalized_term != normalized):
                raise HTTPException(409, "该查词事件已用于其他词或位置")
            if not old or old.status == "mastered":
                db.rollback()
                return None
    if acronym_key(term):
        # Adopt an unambiguous legacy uppercase card without disturbing a
        # lowercase homograph or splitting its existing review history.
        previous = vocabulary_key(term.lower(), language)
        db.execute(update(Vocabulary).prefix_with("OR IGNORE").where(
            Vocabulary.user_id == current_user_id(), Vocabulary.normalized_term == previous,
            Vocabulary.term == term).values(normalized_term=normalized))
    db.execute(insert(Vocabulary).values(
        id=new_id, user_id=actor, term=term, normalized_term=normalized,
        base_definition=payload.definition).on_conflict_do_nothing(index_elements=["user_id", "normalized_term"]))
    item = db.scalar(select(Vocabulary).where(Vocabulary.user_id == current_user_id(),
                                              Vocabulary.normalized_term == normalized))
    if payload.event_id and receipt is None:
        db.execute(update(WordLookupReceipt).where(WordLookupReceipt.user_id == actor,
            WordLookupReceipt.event_id == str(payload.event_id)).values(vocabulary_id=item.id))
        item.lookup_count += 1
        item.unqueried_count = 0
        if item.status == "mastered":
            item.status, item.mastery_level, item.repetition_count = "learning", 0, 0
            item.review_interval, item.next_review_at, item.last_review_at = 0, None, None
        db.execute(insert(WordEncounter).values(vocabulary_id=item.id, location_key=key).on_conflict_do_nothing())
    if payload.definition and (not item.base_definition or
            (payload.definition_language == "zh" and item.definition_language != "zh")):
        item.base_definition = payload.definition
    lexical = insert(VocabularyLexeme).values(vocabulary_id=item.id, lemma=term,
                term_language=language, definition_language=payload.definition_language if payload.definition else None)
    db.execute(lexical.on_conflict_do_nothing())
    if payload.definition_language and payload.definition and item.base_definition == payload.definition:
        db.execute(update(VocabularyLexeme).where(VocabularyLexeme.vocabulary_id == item.id)
                   .values(definition_language=payload.definition_language))
    return item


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
    passages = db.execute(select(VocabularyPassage,PassageSurface.surface).outerjoin(PassageSurface, PassageSurface.passage_id == VocabularyPassage.id)
                          .where(VocabularyPassage.vocabulary_id == row.id)
                          .order_by(VocabularyPassage.added_at.desc())).all()
    result = [{"kind": p.kind, "id": p.material_id, "version_id": p.version_id, "title": p.title,
               "section": p.section, "block_no": p.block_no, "paragraph_id": p.paragraph_id,
               "start": p.start, "end": p.end, "context": p.context_text,
               "surface":surface or row.term, "language":row.language, "ai_definition":p.ai_definition} for p,surface in passages]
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

