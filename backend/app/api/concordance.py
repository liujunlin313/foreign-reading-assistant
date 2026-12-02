"""Find literal word/phrase occurrences at precise positions in a saved version."""
import re
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.library import library_get
from app.core.config import settings
from app.core.identity import current_user_id
from app.core.database import get_db
from app.services.catalog_access import can_read
from app.models.entities import Article, ArticleVersion, Paragraph

router = APIRouter(tags=["search"])


@router.get("/analysis/contexts")
@router.get("/search/term-frequency")
@router.get("/search/contexts")
async def concordance(kind: Literal["book", "article"], id: str, term: str = Query(min_length=1, max_length=100),
                      version: str | None = None, offset: int = Query(0, ge=0),
                      limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    term = term.strip()
    if not term:
        raise HTTPException(422, "请输入要定位的单词或词组")
    if kind == "book":
        if not re.fullmatch(r"[1-9][0-9]{0,9}", id):
            raise HTTPException(422, "无效的书号")
        return await library_get(f"/books/{id}/contexts", term=term, version=version, offset=offset, limit=limit)

    article = db.get(Article, id)
    if not can_read(db, article, current_user_id()):
        raise HTTPException(404, "文章不存在")
    edition = db.get(ArticleVersion, version or article.current_version_id)
    if edition is None or edition.article_id != id:
        raise HTTPException(404, "文章版本不存在")
    paragraphs = db.scalars(select(Paragraph).where(Paragraph.version_id == edition.id)
                            .order_by(Paragraph.paragraph_index).execution_options(yield_per=100))
    literal = re.escape(term)
    if article.language not in {"zh", "ja"}:
        literal = r"(?<!\w)" + literal + r"(?!\w)"
    pattern = re.compile(literal, re.IGNORECASE)
    frequency, matches = 0, []
    for para in paragraphs:
        for occurrence in pattern.finditer(para.content):
            if offset <= frequency < offset + limit:
                matches.append({"paragraph_id": para.id, "block_no": para.paragraph_index, "section": 0,
                                "text": para.content, "start": occurrence.start(), "end": occurrence.end()})
            frequency += 1
    return {"version_id": edition.id, "frequency": frequency, "matches": matches,
            "next_offset": offset + limit if offset + limit < frequency else None}
