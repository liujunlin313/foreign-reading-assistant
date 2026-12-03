"""Resolve one reader's last visit to a versioned passage and its cover."""
from datetime import timezone
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.library import library_get
from app.core.database import get_db
from app.core.identity import current_user_id
from app.models.bookmarks import LastRead
from app.models.entities import Article, ArticleVersion, Paragraph, ReadingProgress, StudyRecord
from app.services.catalog_access import can_read

router = APIRouter(prefix="/reading", tags=["reading"])


def milliseconds(value):
    # SQLite returns naïve UTC datetimes.
    return int((value if value.tzinfo else value.replace(tzinfo=timezone.utc)).timestamp() * 1000)


def recent_locations(db, user):
    recent = db.get(LastRead, user)
    candidates = [(recent.read_at_ms, recent.location)] if recent else []
    # Installations predating the last-read pointer already recorded dated reading intervals.
    event = db.scalar(select(StudyRecord).where(StudyRecord.user_id == user,
                      StudyRecord.event_type == "reading_interval").order_by(StudyRecord.created_at.desc()).limit(1))
    if event and event.metadata_json.get("location"):
        candidates.append((milliseconds(event.created_at), event.metadata_json["location"]))
    # Opening a book flushes the previous article in a parallel request. Its server
    # update time can be later than the actual visit to the book.
    if candidates:
        return sorted(candidates, key=lambda item: item[0], reverse=True)
    progress = db.scalar(select(ReadingProgress).where(ReadingProgress.user_id == user,
                         ReadingProgress.current_paragraph_id.is_not(None)).order_by(ReadingProgress.updated_at.desc()).limit(1))
    if progress:
        candidates.append((milliseconds(progress.updated_at), {
            "kind": "article", "id": progress.article_id, "version_id": progress.version_id,
            "paragraph_id": progress.current_paragraph_id, "section": 0,
        }))
    return candidates


async def describe(db, user, location):
    loc = dict(location)
    if loc["kind"] == "article":
        article = db.get(Article, loc["id"])
        if not can_read(db, article, user):
            return None
        paragraph = db.scalar(select(Paragraph).where(Paragraph.version_id == loc["version_id"],
                              Paragraph.id == loc.get("paragraph_id"))) if loc.get("paragraph_id") else None
        if paragraph is None:
            return None
        edition = db.get(ArticleVersion, paragraph.version_id)
        if not edition or edition.article_id != article.id:
            return None
        loc.update(title=article.title, block_no=paragraph.paragraph_index)
        return dict(location=loc, chapter=paragraph.section_title, excerpt=paragraph.content[:180],
                    cover_url=None, byline=article.author)
    identifier = str(loc.get("id", ""))
    if not identifier.isascii() or not identifier.isdigit() or len(identifier) > 10:
        return None
    route = f"/books/{int(identifier)}"
    try:
        toc = await library_get(route + "/contents", version=loc["version_id"])
        page = await library_get(route + "/read", version=loc["version_id"], section=loc["section"],
                                 offset=loc["block_no"], limit=1)
    except HTTPException as exc:
        if exc.status_code in {400, 404}:
            return None
        raise
    section = next((s for s in toc["sections"] if s["section_no"] == loc["section"]), None)
    if not section or not page["blocks"]:
        return None
    loc["title"] = toc["book"]["title"]
    return dict(location=loc, chapter=section["title"], excerpt=page["blocks"][0]["body"][:180],
                cover_url=f"/api/v1/reading/covers/{identifier}", byline=" · ".join(toc["book"]["authors"]))


@router.get("/last-visit")
async def last_visit(db: Session = Depends(get_db)):
    user = current_user_id()
    for timestamp, location in recent_locations(db, user):
        item = await describe(db, user, location)
        if item:
            return {"visit": {**item, "read_at_ms": timestamp}}
    return {"visit": None}


@router.get("/covers/{book_id}")
def book_cover(book_id: int):
    if not 0 < book_id <= 2147483647:
        raise HTTPException(404)
    directory = Path("data/covers")
    target = directory / f"{book_id}.jpg"
    if not target.exists():
        # Keep a small local JPEG for later visits, including when the source is offline.
        url = f"https://gutenberg.pglaf.org/cache/epub/{book_id}/pg{book_id}.cover.medium.jpg"
        try:
            with httpx.stream("GET", url, headers={"User-Agent": "ForeignReader/1.0", "Accept": "image/jpeg"},
                              timeout=6) as response:
                if response.status_code != 200:
                    raise HTTPException(404)
                data = bytearray()
                for chunk in response.iter_bytes(65536):
                    data.extend(chunk)
                    if len(data) > 2_000_000:
                        raise HTTPException(404)
            with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as cover:
                if cover.width * cover.height > 8_000_000:
                    raise HTTPException(404)
                cover.thumbnail((320, 480))
                directory.mkdir(parents=True, exist_ok=True)
                with NamedTemporaryFile(dir=directory, delete=False) as tmp:
                    path = Path(tmp.name)
                try:
                    cover.convert("RGB").save(path, format="JPEG", quality=82)
                    path.replace(target)
                finally:
                    path.unlink(missing_ok=True)
        except (httpx.HTTPError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
            raise HTTPException(404) from exc
    return FileResponse(target, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=604800"})
