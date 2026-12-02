"""Open-journal discovery and durable acquisition of selected articles."""
import re
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.identity import current_user_id
from app.core.database import get_db
from app.models.entities import Article, PeriodicalTask, User
from app.services import plos
from app.services.article_import import import_article
from app.services.publication import publish
from app.services.catalog_access import visible_articles

router = APIRouter(tags=["periodicals"])


class Selection(BaseModel):
    id: str = Field(pattern=r"^PMC[1-9][0-9]{0,10}$")
    prefer_local: bool = False


@router.get("/periodicals/search")
def discover(q: str = Query(min_length=1, max_length=150), limit: int = Query(8, ge=1, le=20)):
    try:
        return {"items": plos.search(q, limit), "source": plos.JOURNAL}
    except plos.SourceError as exc:
        raise HTTPException(502, str(exc)) from exc


def _task(db, source_id):
    row = db.get(PeriodicalTask, (current_user_id(), source_id))
    if row is None:
        raise HTTPException(404, "采集任务不存在")
    return {"task_id": source_id, "status": row.status, "article_id": row.article_id,
            "attempts": row.attempts, "error": row.error,
            "retryable": row.status == "failed" or
            (row.status == "fetching" and row.lease_until <= time.time())}


@router.get("/periodicals/tasks/{task_id}")
@router.get("/crawler/tasks/{task_id}")
def task_status(task_id: str, db: Session = Depends(get_db)):
    return _task(db, task_id)


def _acquire(source_id, db):
    user_id = current_user_id()
    token = str(uuid.uuid4())
    now = int(time.time())
    from app.api.routes import ensure_user
    ensure_user(db)
    work = insert(PeriodicalTask).values(
        user_id=user_id, source_id=source_id, status="fetching", attempts=1,
        lease_until=now + 180, attempt_token=token)
    claimed = db.execute(work.on_conflict_do_update(
        index_elements=["user_id", "source_id"],
        set_={"status": "fetching", "attempts": PeriodicalTask.attempts + 1,
              "error": None, "lease_until": now + 180, "attempt_token": token},
        where=(PeriodicalTask.status != "fetching") | (PeriodicalTask.lease_until <= now)))
    db.commit()
    if claimed.rowcount != 1:
        raise HTTPException(409, "同一篇文章正在获取，可稍后查看采集状态")

    owned = update(PeriodicalTask).where(
        PeriodicalTask.user_id == user_id, PeriodicalTask.source_id == source_id,
        PeriodicalTask.attempt_token == token)
    try:
        paper = plos.download(source_id)
        # Claim the write transaction after the network request. A late worker
        # cannot overwrite results published by a newer attempt.
        owner = db.execute(owned.values(lease_until=0))
        if owner.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "本次获取已由新的尝试接替")
        if paper.get("author") and (paper.get("license_name") or "").startswith(("http://creativecommons.org/", "https://creativecommons.org/")):
            article, action = publish(db, "plos-one", source_id, paper)
        else:
            article, action = import_article(db, user_id, paper, commit=False)
        db.execute(owned.values(status=action, article_id=article.id, attempt_token=None))
        db.commit()
    except (plos.SourceError, SQLAlchemyError, ValueError) as exc:
        db.rollback()
        message = str(exc) if isinstance(exc, plos.SourceError) else "文章未能保存，请重试"
        db.execute(owned.values(status="failed", error=message, lease_until=0, attempt_token=None))
        db.commit()
        raise HTTPException(502, message) from exc
    return _task(db, source_id)


@router.post("/periodicals/acquire")
def acquire(selection: Selection, db: Session = Depends(get_db)):
    if selection.prefer_local:
        article_id = db.scalar(select(Article.id).where(
            visible_articles(current_user_id()), Article.source_url == plos.source_url(selection.id),
            Article.source_name == plos.JOURNAL, Article.status == "ready", Article.is_archived.is_(False)))
        if article_id:
            return {"status": "local", "article_id": article_id, "task_id": selection.id}
    return _acquire(selection.id, db)


@router.post("/periodicals/tasks/{task_id}/retry")
@router.post("/crawler/tasks/{task_id}/retry")
def retry(task_id: str, db: Session = Depends(get_db)):
    _task(db, task_id)
    return _acquire(task_id, db)


def acquire_url(url: str, db: Session):
    match = re.fullmatch(r"https://europepmc\.org/articles/(PMC[1-9][0-9]{0,10})/?", url)
    if not match:
        raise HTTPException(422, "请使用 Europe PMC 的 PLOS ONE 文章链接或通过在线检索选择文章")
    return _acquire(match.group(1), db)

