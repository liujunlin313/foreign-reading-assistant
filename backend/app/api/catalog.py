"""Find published editions without exposing the owners or activity of their readers."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.identity import active_user
from app.models.catalog import PublicArticle
from app.models.entities import Article, ArticleVersion, Paragraph
from app.services.catalog_topics import TOPICS
from app.services.catalog_access import can_read
from app.services.editions import EDITION_LABELS
from app.services.title_search import title_rank

router = APIRouter(tags=["catalog"])


def brief(article, entry, excerpt=None):
    return {"article_id": article.id, "id": article.id, "kind": "article", "title": article.title,
            "language": article.language, "version_id": article.current_version_id, "source_url": article.source_url,
            "source_name": article.source_name, "provider": entry.provider, "published_at": article.published_at,
            "author": article.author, "license_name": article.license_name, "difficulty_level": article.difficulty_level,
            "topic": article.category, "topic_name": TOPICS.get(article.category, article.category),
            "summary": ((excerpt[:180].rstrip() + "…") if excerpt and len(excerpt) > 180 else excerpt) or ""}


@router.get("/catalog")
def catalog(q: str = Query("", max_length=150), language: str = "", provider: str = "",
            topic: str = "", difficulty: int | None = Query(None, ge=1, le=5), limit: int = Query(24, ge=1, le=100),
            offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    # Pick the first substantial paragraph; short datelines and section headings are skipped.
    excerpt = select(func.substr(Paragraph.content, 1, 181)).where(Paragraph.version_id == Article.current_version_id).order_by(
        (func.length(Paragraph.content) >= 45).desc(), Paragraph.paragraph_index).limit(1).correlate(Article).scalar_subquery()
    base = select(Article, PublicArticle, excerpt).join(PublicArticle, Article.id == PublicArticle.article_id)
    if topic:
        base = base.where(Article.category == topic)
    ordering = [Article.published_at.desc(), Article.id]
    if q.strip():
        rank = title_rank(db, q.strip(), Article.title, Article.author)
        base = base.where(rank.is_not(None))
        ordering.insert(0, rank)
    if language:
        base = base.where(PublicArticle.language == language)
    if provider:
        base = base.where(PublicArticle.provider == provider)
    if difficulty:
        base = base.where(Article.difficulty_level == difficulty)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.execute(base.order_by(*ordering).limit(limit).offset(offset)).all()
    facets = db.execute(select(PublicArticle.language, PublicArticle.provider, Article.source_name, Article.category)
                        .join(Article, Article.id == PublicArticle.article_id).distinct()).all()
    return {"total": total, "items": [brief(a, e, excerpt) for a, e, excerpt in rows],
            "topics": [{"id": k, "name": TOPICS.get(k,k)} for k in sorted({x[3] for x in facets if x[3]})],
            "languages": [{"code": code, "name": EDITION_LABELS.get(code, code)} for code in sorted({x[0] for x in facets})],
            "sources": [{"id": key, "name": label} for key, label in sorted({(x[1],x[2]) for x in facets})]}


@router.get("/articles/{article_id}/translations")
def translations(article_id: str, db: Session = Depends(get_db)):
    article = db.get(Article, article_id)
    if not can_read(db, article, active_user.get()):
        raise HTTPException(404, "文章不存在")
    entry = db.get(PublicArticle, article_id)
    if not entry or not entry.translation_group:
        return {"items": []}
    rows = db.execute(select(Article, PublicArticle).join(PublicArticle, Article.id == PublicArticle.article_id)
                      .where(PublicArticle.translation_group == entry.translation_group).order_by(Article.language))
    return {"items": [brief(a, e) for a, e in rows]}


@router.get("/catalog/{article_id}/versions")
def versions(article_id: str, db: Session = Depends(get_db)):
    if db.get(PublicArticle, article_id) is None:
        raise HTTPException(404, "未找到公共文章")
    rows = db.scalars(select(ArticleVersion).where(ArticleVersion.article_id == article_id)
                      .order_by(ArticleVersion.version_number.desc()))
    return {"items": [{"version_id": row.id, "number": row.version_number, "sha256": row.content_hash,
                       "created_at": row.created_at} for row in rows]}
