from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.api.routes import ensure_user
from app.core.database import get_db
from app.models.entities import Article, PeriodicalTask, User
from app.services import editions
from app.services.article_import import import_article
from app.services.plos import SourceError

router = APIRouter(prefix="/editions", tags=["editions"])


def validate(source, language):
    if language not in editions.LANGUAGES:
        raise HTTPException(422, "此语种尚未接入")
    if source != editions.GV and (source not in editions.JOURNALS or language != "en"):
        raise HTTPException(422, "该刊源没有所选语种")


@router.get("/languages")
def languages():
    return editions.catalogue()


@router.get("/search")
def search(language: str = "en", source: str = editions.GV, q: str = Query("", max_length=150),
           limit: int = Query(8, ge=1, le=12)):
    validate(source, language)
    try:
        return {"items": editions.search(source, language, q.strip(), limit)}
    except (SourceError, ValueError, KeyError) as exc:
        raise HTTPException(502, "未能读取这个语种的刊源，请重试") from exc


class Selection(BaseModel):
    source: str
    language: str
    id: str = Field(min_length=1, max_length=14)
    refresh: bool = False


@router.post("/acquire")
def acquire(selection: Selection, db: Session = Depends(get_db)):
    validate(selection.source, selection.language)
    user = ensure_user(db)
    key = (f"gv:{selection.language}:{selection.id}" if selection.source == editions.GV else selection.id)
    task = db.get(PeriodicalTask, (user.id, key))
    if not selection.refresh and task and task.article_id:
        article = db.get(Article, task.article_id)
        expected = "Global Voices" if selection.source == editions.GV else editions.JOURNALS[selection.source][0]
        if article and article.user_id == user.id and article.source_name == expected and article.language == selection.language:
            return {"article_id": article.id, "status": "local"}
    try:
        paper = editions.download(selection.source, selection.language, selection.id, refresh=selection.refresh)
    except SourceError as exc:
        raise HTTPException(502, str(exc)) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(422, "刊源或文章编号无效") from exc
    # Serialize the identity check with publication, after the network request.
    db.execute(update(User).where(User.id == user.id).values(username=User.username))
    article, status = import_article(db, user.id, paper, commit=False)
    task = db.get(PeriodicalTask, (user.id, key), populate_existing=True)
    if task is None:
        task = PeriodicalTask(user_id=user.id, source_id=key, attempts=0)
        db.add(task)
    task.article_id, task.status, task.lease_until = article.id, status, 0
    task.attempts += 1
    db.commit()
    return {"article_id": article.id, "status": status}
