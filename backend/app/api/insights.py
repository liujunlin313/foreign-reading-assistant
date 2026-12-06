"""在读者可访问的材料版本上统计关键词、估计难度并生成阅读推荐。"""

from collections import OrderedDict
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.library import library_get
from app.core.identity import current_user_id
from app.core.database import get_db
from app.services.catalog_access import can_read, visible_articles
from app.models.entities import Article, ArticleVersion, Paragraph, Vocabulary
from reading_metrics import reading_difficulty
from reading_terms import profile, vocabulary_key

router = APIRouter(prefix="/insights", tags=["learning"])
recommendations_router = APIRouter(tags=["learning"])
_profiles = OrderedDict()
_lock = Lock()


def owned_edition(db, material, version):
    article = db.get(Article, material)
    if not can_read(db, article, current_user_id()):
        raise HTTPException(404, "材料不存在")
    edition = db.get(ArticleVersion, version or article.current_version_id)
    if edition is None or edition.article_id != article.id:
        raise HTTPException(404, "材料版本不存在")
    return article, edition


def article_profile(db, article, version):
    key = article.user_id, article.id, version.id
    with _lock:
        if key in _profiles:
            _profiles.move_to_end(key)
            return _profiles[key]
    rows = db.execute(select(Paragraph.paragraph_index, Paragraph.id, Paragraph.content)
                      .where(Paragraph.version_id == version.id).order_by(Paragraph.paragraph_index)
                      .execution_options(yield_per=100))
    value = profile((0, block, pid, body) for block, pid, body in rows)
    with _lock:
        _profiles[key] = value
        if len(_profiles) > 128:
            _profiles.popitem(last=False)
    return value


@router.get("/{kind}/{material}")
async def insights(kind: Literal["book","article"], material: str, version: str | None = None,
                   db: Session = Depends(get_db)):
    user = current_user_id()
    if kind == "book":
        if not material.isascii() or not material.isdigit() or len(material) > 10:
            raise HTTPException(422, "无效的书号")
        result = await library_get(f"/books/{int(material)}/keywords", version=version)
        lang, level, version_id, keywords = result.get("language") or "en", result["difficulty_level"], result["version_id"], result["keywords"]
    else:
        article, edition = owned_edition(db, material, version)
        lang, version_id = article.language, edition.id
        level = (article.difficulty_level if edition.id == article.current_version_id else
                 reading_difficulty(edition.plain_text, lang)[0])
        keywords = article_profile(db, article, edition)
    return personalize(db, user, lang, level, version_id, keywords)


def personalize(db, user, lang, level, version_id, keywords):
    keys = {vocabulary_key(row["term"], lang): row["term"] for row in keywords}
    matches = db.execute(select(Vocabulary.normalized_term, Vocabulary.mastery_level).where(
        Vocabulary.user_id == user, Vocabulary.normalized_term.in_(keys))).all()
    mastery = {keys[key]: score for key, score in matches}
    known = sum(score >= 4 for score in mastery.values())
    overlap = len(mastery)
    familiarity = round(known / overlap, 3) if overlap else None
    personal_level = None
    if overlap >= 3 and level is not None:
        adjustment = -1 if familiarity >= 0.75 else (1 if familiarity <= 0.25 else 0)
        personal_level = min(5, max(1, level + adjustment))
    ranked = sorted(keywords, key=lambda row: (mastery.get(row["term"], 0) >= 4, -row["count"], row["term"]))
    reason = f"有 {overlap} 个关键词在你的生词本，其中 {known} 个已熟悉。" if overlap else "本文关键词和你的生词本暂无重合。"
    if personal_level is None:
        reason += "重合词少于三个时，推荐采用材料基础难度。"
    else:
        reason += "已结合这些词的掌握情况估算个人难度。"
    return {"version_id": version_id, "language": lang, "difficulty_level": level,
            "personal_difficulty_level": personal_level, "familiarity": familiarity,
            "reason": reason, "keywords": ranked[:12]}


@recommendations_router.get("/recommendations")
def recommendations(target: int = Query(3, ge=1, le=5), language: str | None = None,
                    db: Session = Depends(get_db)):
    user = current_user_id()
    query = select(Article).where(visible_articles(user), Article.is_archived.is_(False),
                                  Article.status == "ready", Article.current_version_id.is_not(None))
    if language:
        query = query.where(Article.language == language)
    candidates = db.scalars(query.order_by(Article.updated_at.desc(), Article.id).limit(24))
    results = []
    for article in candidates:
        version = db.get(ArticleVersion, article.current_version_id)
        if version is None:
            continue
        suggestion = personalize(db, user, article.language, article.difficulty_level,
                                 version.id, article_profile(db, article, version))
        suggestion.pop("keywords")
        results.append({"id": article.id, "title": article.title, **suggestion})
    def distance(item):
        level = item["personal_difficulty_level"] or item["difficulty_level"]
        return (abs(level - target) if level else 6, item["personal_difficulty_level"] is None)
    results.sort(key=distance)
    return {"target": target, "candidate_count": len(results), "items": results[:8]}
