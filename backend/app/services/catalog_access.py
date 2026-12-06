"""统一文章可见性判断，使公共版本与个人导入遵循各自的访问范围。"""

from sqlalchemy import or_, select
from app.models.catalog import PublicArticle
from app.models.entities import Article


def visible_articles(actor):
    public = select(PublicArticle.article_id).where(PublicArticle.article_id == Article.id).exists()
    return or_(Article.user_id == actor, public) if actor else public


def can_read(db, article, actor):
    return article is not None and (article.user_id == actor or db.get(PublicArticle, article.id) is not None)
