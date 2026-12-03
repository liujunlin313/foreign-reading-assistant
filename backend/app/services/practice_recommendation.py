"""Resolve explicit English exam reading requests against the reader's own and public articles."""
import re
import unicodedata

from sqlalchemy import func, select

from app.models.entities import Article, ArticleVersion
from app.services.catalog_access import visible_articles


BANDS = {1: "基础阅读", 2: "四级参考（CET-4）", 3: "六级参考（CET-6）",
         4: "专四参考（TEM-4）", 5: "专八参考（TEM-8）"}
EXAM_PATTERNS = (
    (4, r"tem[\s-]*4(?!\d)|专四|专业(?:英语)?[四4]级"),
    (5, r"tem[\s-]*8(?!\d)|专八|专业(?:英语)?[八8]级"),
    (2, r"cet[\s-]*4(?!\d)|[四4]级"),
    (3, r"cet[\s-]*6(?!\d)|[六6]级"),
)


def requested_band(message):
    text = unicodedata.normalize("NFKC", message).casefold()
    if not re.search(r"推荐|帮我找|给我找|想读|想看|找一篇|\b(?:recommend|suggest|find)\b", text):
        return None
    if not re.search(r"文章|外刊|短文|材料|一篇|\b(?:article|passage|reading)s?\b", text):
        return None
    if re.search(r"本文|文中|这段|这一段|原文中|作者为何|作者为什么|日语|日文|法语|德语|韩语", text):
        return None
    return next((level for level, pattern in EXAM_PATTERNS if re.search(pattern, text)), None)


def recommend_article(db, actor, target):
    edition = ArticleVersion
    row = db.execute(
        select(Article.id, Article.title, Article.current_version_id, Article.difficulty_level,
               Article.source_name, edition.word_count)
        .join(edition, (edition.id == Article.current_version_id) & (edition.article_id == Article.id))
        .where(visible_articles(actor), Article.status == "ready", Article.is_archived.is_(False),
               Article.language == "en", Article.difficulty_level.is_not(None), edition.paragraph_count > 0)
        .order_by(func.abs(Article.difficulty_level - target), Article.difficulty_level,
                  Article.updated_at.desc(), Article.id)
        .limit(1)
    ).first()
    result = {"mode": "recommendation", "materials": []}
    if row is None:
        return {**result, "answer": "你的书架和公共书架里暂时没有已评定难度的英语文章。"}
    if row.difficulty_level == target:
        answer = f"这篇英语文章的阅读难度在{BANDS[target]}档。"
    else:
        answer = f"当前可读文章里没有{BANDS[target]}档的英语文章。最接近的一篇是{BANDS[row.difficulty_level]}档。"
    return {**result, "answer": answer, "materials": [
        {"kind": "article", "id": row.id, "title": row.title, "version_id": row.current_version_id,
         "difficulty_level": row.difficulty_level, "language": "en",
         "source_name": row.source_name, "word_count": row.word_count}
    ]}
