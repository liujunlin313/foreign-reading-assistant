"""Search current, visible versions. Keep CJK substrings intact even inside FTS tokens."""
from collections import defaultdict
from functools import lru_cache
import re

from sqlalchemy import func, or_, select, text

from app.models.entities import Article, Paragraph
from app.services.catalog_access import visible_articles
from app.services.title_search import title_rank


@lru_cache(maxsize=1)
def traditional_converter():
    from opencc import OpenCC
    return OpenCC("s2t")


def search(db, actor, query, language, source, low, high, limit, topic=None):
    filters = [visible_articles(actor), Article.status == "ready", Article.is_archived.is_(False)]
    if language:
        filters.append(Article.language == language)
    if topic:
        filters.append(Article.category == topic)
    if source:
        filters.append(Article.source_name == source)
    if low is not None:
        filters.append(Article.difficulty_level >= low)
    if high is not None:
        filters.append(Article.difficulty_level <= high)
    terms = [query]
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]", query):
        if language in (None, "", "zh"):
            from reader_lexicon import chinese_converter
            terms = list(dict.fromkeys([query, chinese_converter().convert(query), traditional_converter().convert(query)]))
        candidate = select(Paragraph.version_id.label("version_id"), Paragraph.content.label("body"),
                           Paragraph.paragraph_index.label("position")).where(
            or_(*(func.instr(Paragraph.content, t) > 0 for t in terms))).subquery()
    else:
        phrase = " AND ".join('"' + word.replace('"', '""') + '"' for word in query.split())
        candidate = text("SELECT version_id, content AS body, rowid AS position FROM paragraph_fts "
                         "WHERE paragraph_fts MATCH :phrase").bindparams(phrase=phrase).columns(
            version_id=Paragraph.version_id.type, body=Paragraph.content.type, position=Paragraph.paragraph_index.type).subquery()
    # Apply language, account visibility and publication filters before limiting the number of materials.
    content_match = select(candidate.c.version_id).where(candidate.c.version_id == Article.current_version_id).exists()
    title_match = or_(*(title_rank(db, t, Article.title, Article.author).is_not(None) for t in terms))
    rows = db.scalars(select(Article).where(*filters, or_(title_match, content_match))
                      .order_by(Article.title, Article.id).limit(limit)).all()
    ids = [row.current_version_id for row in rows]
    excerpts = defaultdict(list)
    if ids:
        ranked = select(candidate.c.version_id, candidate.c.body, func.row_number().over(
            partition_by=candidate.c.version_id, order_by=candidate.c.position).label("n")).where(
            candidate.c.version_id.in_(ids)).subquery()
        for vid, body in db.execute(select(ranked.c.version_id, ranked.c.body).where(ranked.c.n <= 3)
                                    .order_by(ranked.c.version_id, ranked.c.n)):
            excerpts[vid].append(body)
    return {"articles": [{"id": row.id, "title": row.title, "language": row.language, "source_name": row.source_name,
                          "source_url": row.source_url, "difficulty_level": row.difficulty_level,
                          "paragraphs": excerpts[row.current_version_id]} for row in rows], "total": len(rows)}
