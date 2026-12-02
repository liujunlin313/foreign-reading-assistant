"""A private, topic-organized list of materials to read later."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.catalog_access import can_read
from app.core.identity import current_user_id
from app.models.entities import Article
from app.models.shelf import SavedMaterial

router = APIRouter(prefix="/shelf", tags=["learning"])


class ShelfEntry(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    topic: str = Field(default="", max_length=100)
    language: str = Field(default="und", max_length=16)


@router.get("")
def shelf(db: Session = Depends(get_db)):
    items = db.scalars(select(SavedMaterial).where(SavedMaterial.user_id == current_user_id())
                       .order_by(SavedMaterial.topic, SavedMaterial.title))
    return {"items": [{"kind": item.kind, "id": item.material_id, "title": item.title,
                       "topic": item.topic, "language": item.language} for item in items]}


@router.put("/{kind}/{material_id}")
def save_material(kind: Literal["book", "article"], material_id: str, body: ShelfEntry, db: Session = Depends(get_db)):
    actor = current_user_id()
    if len(material_id) > 128:
        raise HTTPException(422, "材料编号过长")
    if kind == "article":
        article = db.get(Article, material_id)
        if not can_read(db, article, actor):
            raise HTTPException(404, "找不到这篇文章")
    elif not material_id.isascii() or not material_id.isdigit() or int(material_id) <= 0:
        raise HTTPException(422, "无效书号")
    values = body.model_dump()
    stmt = insert(SavedMaterial).values(user_id=actor, kind=kind, material_id=material_id, **values)
    db.execute(stmt.on_conflict_do_update(index_elements=["user_id", "kind", "material_id"], set_=values))
    db.commit()
    return {"saved": True}


@router.delete("/{kind}/{material_id}", status_code=204)
def remove_material(kind: Literal["book", "article"], material_id: str, db: Session = Depends(get_db)):
    db.execute(delete(SavedMaterial).where(SavedMaterial.user_id == current_user_id(),
                                           SavedMaterial.kind == kind, SavedMaterial.material_id == material_id))
    db.commit()
