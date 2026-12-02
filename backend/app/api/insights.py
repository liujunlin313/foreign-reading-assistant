from collections import OrderedDict
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.library import library_get
from app.core.identity import current_user_id
from app.core.database import get_db
from app.models.entities import Article, ArticleVersion, Paragraph, Vocabulary
from reading_metrics import reading_difficulty
from reading_terms import profile

router = APIRouter(prefix="/insights", tags=["learning"])
_profiles = OrderedDict()
_lock = Lock()


def owned_edition(db, material, version):
    article = db.get(Article, material)
    if article is None or article.user_id != current_user_id():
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
        lang, level, version_id, keywords = "en", result["difficulty_level"], result["version_id"], result["keywords"]
    else:
        article, edition = owned_edition(db, material, version)
        lang, version_id = article.language, edition.id
        level = (article.difficulty_level if edition.id == article.current_version_id else
                 reading_difficulty(edition.plain_text, lang)[0])
        keywords = article_profile(db, article, edition)
    terms = [row["term"] for row in keywords]
    mastery = dict(db.execute(select(Vocabulary.normalized_term, Vocabulary.mastery_level).where(
        Vocabulary.user_id == user, Vocabulary.normalized_term.in_(terms))).all())
    known = sum(v >= 4 for v in mastery.values())
    familiarity = round(known / len(mastery), 3) if mastery else None
    ranked = sorted(keywords, key=lambda row: (mastery.get(row["term"], 0) >= 4, -row["count"], row["term"]))
    if mastery:
        reason = f"候选关键词中有 {len(mastery)} 个在你的生词本，{known} 个已熟悉；优先显示其他高频词。"
    else:
        reason = "目前没有重合的个人词汇记录，先按本文出现频率推荐。"
    return {"version_id":version_id, "language":lang, "difficulty_level":level,
            "familiarity":familiarity, "reason":reason, "keywords":ranked[:12]}
